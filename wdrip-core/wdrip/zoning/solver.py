# -*- coding: utf-8 -*-
"""轮灌小区（分区）水力求解器。

移植自 LateralML（论文《分区代理计划》配套代码）planner/zone_irregular.py、
zone_atlas.py（进口候选）。Newton 链解、响应曲线、支管/主管两级求解逐行
移植，数值口径与原文一致；竖直主管改为闭式解（流量沿管不变，直接用
Hazen-Williams 公式），不再依赖原文的 fishbone 链解器。

表示约定——形状按毛管坐标系给入：毛管竖直（沿 y），支管水平（沿 x），毛管
列落在全局 s_lat 网格上。凸多边形被高度 y_man 的支管线穿过，列 x_i 的毛管长
由多边形上下包络与支管线之差给出，并按滴头数整数化（n = round(L/s_emit)）。
平地、Hazen-Williams。

链解有三条路，解的是同一组方程、同一收敛判据（最大残差 < 1e-9）：
_newton_chain（Newton + 投影线搜，逐根，移植口径）、_newton_chain_batch（同一根链
在多个进口水头下一起做 Newton 步，结果与逐根逐位一致）、_picard_chain_batch（向量化
的不动点扫描，solve_chain_batch 先用它、未收敛的行再回退 Newton）。ZoneSolver 默认
把一个分区的全部毛管放进同一次批量求解（batch=False 保留逐根的参考实现）。

进口模式：
  end_left / end_right : 支管端部进水（进口水头直接给在端节点，无主管）
  mid_bottom / mid_top : 底/顶边界进水，竖直主管到汇合节点 (x_j, y_man)，
                         主管携带全区流量

缓存放在 ZoneSolver 实例里（每个规划任务各建一个，线程间不共享状态）。
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

import numpy as np

from .geometry import (MU, col_span, col_spans, convex_hull, is_convex, poly_area,
                       row_span)

HW_COEF = 10.67
HW_EXP = 1.852
HW_DIA_EXP = 4.87

# 毛管响应网格的压力点（m）
P_GRID_WIDE = np.array([0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0,
                        10.0, 11.0, 12.0, 13.0, 15.0, 17.0])

INLET_MODES = ("end_left", "end_right", "mid_bottom", "mid_top")


class ZoningCancelled(Exception):
    """调用方请求取消（cancel 钩子返回 True）。"""


def hw_loss(length_m: float, flow_m3s: float, d_mm: float,
            roughness: float) -> float:
    """Hazen-Williams 沿程水头损失（m）。"""
    return (HW_COEF * length_m * abs(flow_m3s) ** HW_EXP
            / (roughness ** HW_EXP * (d_mm / 1000.0) ** HW_DIA_EXP))


def christiansen_cu(q_lph) -> float:
    """克里斯琴森均匀度 CU（%）；与 wdrip.analysis.UniformityAnalyzer.cu 同式。

    只计正出流滴头；无有效滴头返回 nan。
    """
    q = np.asarray(q_lph, float)
    q = q[q > 0]
    if q.size == 0:
        return float("nan")
    qbar = q.mean()
    if qbar <= 0:
        return float("nan")
    return float(max(0.0, 100.0 * (1.0 - np.sum(np.abs(q - qbar))
                                   / (q.size * qbar))))


# ---------------------------------------------------------------- #
# 链解器
# ---------------------------------------------------------------- #
def _newton_chain(h_in: float, q_of, lengths: np.ndarray, d_mm,
                  c_factor: float, iters: int = 80, tol: float = 1e-9):
    """链水力 Newton 解（节点 0 进口，平地），q_of(H)->(q, g) 任意出流律。

    r_i = H_{i-1} − H_i − a·Q_i^m，Q_i = Σ_{j≥i} q_j；解析 Jacobian
    （双对角 + 上三角外积），投影线搜（H ≥ 0）。返回 H[n]。
    """
    if q_of.n_nodes <= 1:
        return np.array([float(h_in)])
    lengths = np.asarray(lengths, float)
    a = HW_COEF * lengths / (c_factor ** HW_EXP * (d_mm / 1000.0) ** HW_DIA_EXP)
    m = HW_EXP

    def resid(Hv):
        q, _ = q_of(Hv)
        Q = np.cumsum(q[::-1])[::-1][1:]
        return (Hv[:-1] - Hv[1:]) - a * np.abs(Q) ** m, q

    H = np.full(q_of.n_nodes, float(h_in))
    for _ in range(iters):
        r, q = resid(H)
        if np.max(np.abs(r)) < tol:
            break
        Q = np.cumsum(q[::-1])[::-1][1:]
        _, g = q_of(H)
        coef = a * m * np.maximum(np.abs(Q), 1e-12) ** (m - 1.0)
        nn = len(H) - 1
        J = -np.eye(nn)
        idx = np.arange(1, nn)
        J[idx, idx - 1] += 1.0
        J -= np.triu(np.outer(coef, g[1:]), 0)
        try:
            dU = np.linalg.solve(J, -r)
        except np.linalg.LinAlgError:
            dU = np.linalg.lstsq(J, -r, rcond=None)[0]
        step, r_norm = 1.0, np.max(np.abs(r))
        for _ls in range(8):
            H_try = H.copy()
            H_try[1:] = np.maximum(H[1:] + step * dU, 0.0)
            if np.max(np.abs(resid(H_try)[0])) < r_norm or step < 0.05:
                H = H_try
                break
            step *= 0.5
    return H


def _newton_chain_batch(h_in, q_of, lengths, d_mm, c_factor,
                        iters: int = 80, tol: float = 1e-9) -> np.ndarray:
    """_newton_chain 的批量版：同一根链（同出流律、同管长）在不同进口水头下一起解。

    h_in (B,) → H (B, n)。每行的算式、迭代次序与步长回溯和 _newton_chain 逐个
    求解完全一致（已收敛的行不再更新），只是把几百根同长度毛管的牛顿步合并成
    一次批量线性求解。q_of 须是 _PowerLaw；B = 1 且 k 为一维时直接走 _newton_chain。
    """
    h_in = np.asarray(h_in, float)
    n = q_of.n_nodes
    if n <= 1:
        return h_in.reshape(-1, 1)
    if len(h_in) == 1 and np.ndim(q_of.k) == 1:
        return _newton_chain(float(h_in[0]), q_of, lengths, d_mm, c_factor,
                             iters, tol)[None, :]
    lengths = np.asarray(lengths, float)
    a = HW_COEF * lengths / (c_factor ** HW_EXP * (d_mm / 1000.0) ** HW_DIA_EXP)
    m = HW_EXP
    nn = n - 1
    base = -np.eye(nn)
    idx = np.arange(1, nn)
    base[idx, idx - 1] += 1.0
    upper = np.tri(nn, nn, 0).T.astype(bool)       # 含对角线的上三角

    def resid(Hv):
        q, _ = q_of(Hv)
        Q = np.cumsum(q[:, ::-1], axis=1)[:, ::-1][:, 1:]
        return (Hv[:, :-1] - Hv[:, 1:]) - a * np.abs(Q) ** m, q

    H = np.repeat(h_in[:, None], n, axis=1)
    active = np.ones(len(h_in), bool)
    for _ in range(iters):
        r, q = resid(H)
        active &= np.max(np.abs(r), axis=1) >= tol
        if not active.any():
            break
        rows = np.nonzero(active)[0]
        Hs, qs, rs = H[rows], q[rows], r[rows]
        Q = np.cumsum(qs[:, ::-1], axis=1)[:, ::-1][:, 1:]
        _, g = q_of(Hs)
        coef = a * m * np.maximum(np.abs(Q), 1e-12) ** (m - 1.0)
        J = np.broadcast_to(base, (len(rows), nn, nn)) - coef[:, :, None] * g[:, None, 1:] * upper
        try:
            dU = np.linalg.solve(J, -rs[:, :, None])[:, :, 0]
        except np.linalg.LinAlgError:            # 逐行回退，口径同 _newton_chain
            dU = np.empty_like(rs)
            for i in range(len(rows)):
                try:
                    dU[i] = np.linalg.solve(J[i], -rs[i])
                except np.linalg.LinAlgError:
                    dU[i] = np.linalg.lstsq(J[i], -rs[i], rcond=None)[0]
        step = np.ones(len(rows))
        r_norm = np.max(np.abs(rs), axis=1)
        pending = np.ones(len(rows), bool)         # 尚未接受的行；已接受的行不再改动
        for _ls in range(8):
            H_try = Hs.copy()
            H_try[pending, 1:] = np.maximum(Hs[pending, 1:]
                                            + step[pending, None] * dU[pending], 0.0)
            accept = pending & ((np.max(np.abs(resid(H_try)[0]), axis=1) < r_norm)
                                | (step < 0.05))
            Hs[accept] = H_try[accept]
            pending &= ~accept
            if not pending.any():
                break
            step[pending] *= 0.5
        H[rows] = Hs
    return H


def _picard_chain_batch(h_in, k, x, lengths, d_mm, c_factor, eps: float = 1e-4,
                        tol: float = 1e-9, sweeps: int = 60):
    """同一根幂律链在不同进口水头下一起解（Picard 扫描，向量化）。

    每轮扫描：由当前压力算滴头流量与各管段流量（一次反向累加），再沿管累加
    沿程损失得到新的压力剖面（一次正向累加）。这是线性收敛的不动点迭代，
    收缩因子约 1.852·x·Δh/H（常规工况 x = 0.5、Δh/H ≈ 0.2 时约 0.2），十几轮
    即可到 1e-9；收敛判据与 _newton_chain 相同（最大残差 < tol），解的是同一组
    方程。返回 (H (B, n), 是否收敛 (B,))，未收敛的行由调用方交给 Newton。
    """
    h_in = np.asarray(h_in, float)
    k = np.asarray(k, float)
    n = np.shape(k)[-1]
    if n <= 1:
        return h_in.reshape(-1, 1), np.ones(len(h_in), bool)
    lengths = np.asarray(lengths, float)
    a = HW_COEF * lengths / (c_factor ** HW_EXP * (d_mm / 1000.0) ** HW_DIA_EXP)
    m = HW_EXP
    H = np.repeat(h_in[:, None], n, axis=1)
    ok = np.zeros(len(h_in), bool)
    for _ in range(sweeps):
        q = k * np.maximum(H, eps) ** x
        Q = np.cumsum(q[:, ::-1], axis=1)[:, ::-1][:, 1:]
        loss = a * np.abs(Q) ** m
        r = (H[:, :-1] - H[:, 1:]) - loss
        ok = np.max(np.abs(r), axis=1) < tol
        if ok.all():
            return H, ok
        H_new = np.empty_like(H)
        H_new[:, 0] = h_in
        H_new[:, 1:] = h_in[:, None] - np.cumsum(loss, axis=1)
        H = np.where(ok[:, None], H, H_new)        # 已收敛的行保持不动
    return H, ok


def solve_chain_batch(h_in, k, x, lengths, d_mm, c_factor, eps: float = 1e-4) -> np.ndarray:
    """同一根幂律链在多个进口水头下的解（h_in (B,) → H (B, n)）。

    k 为 (n,)；也可以是 (B, n)——某些行的末尾节点取 k = 0（没有出流的补位节点，
    压力恒等于该行最后一个实节点的压力），相当于同批求解不同长度的链。
    与逐根调用 solve_chain_robust 同口径（最大残差 < 1e-9）：先做向量化扫描，
    扫描没有收敛的行再按 _newton_chain 的 Newton 迭代（含步长回溯）求解。
    """
    h_in = np.asarray(h_in, float)
    k = np.asarray(k, float)
    H, ok = _picard_chain_batch(h_in, k, x, lengths, d_mm, c_factor, eps)
    bad = ~ok
    if bad.any():
        H[bad] = _newton_chain_batch(h_in[bad], _PowerLaw(k if np.ndim(k) == 1 else k[bad], x, eps),
                                     lengths, d_mm, c_factor)
    return H


class _PowerLaw:
    """均匀幂律出流：q = k·max(H,ε)^x（毛管内部）。"""

    def __init__(self, k, x, eps=1e-4):
        self.k, self.x, self.eps = np.asarray(k, float), x, eps
        self.n_nodes = np.shape(self.k)[-1]     # k 可带批维：(n,) 或 (B, n)

    def __call__(self, H):
        Hc = np.maximum(H, self.eps)
        return (self.k * Hc ** self.x,
                self.k * self.x * Hc ** (self.x - 1.0))


class _Curved:
    """逐节点出流曲线插值（支管链用，无幂律合并近似）。

    curves [n_node × G]（列合并上+下毛管响应）；网格内线性插值，
    网格外按 emit_x 幂律外推（H 下限 1e-3 保证斜率有界）。
    """

    def __init__(self, p_grid, curves, x_tail):
        self.p = np.asarray(p_grid, float)
        self.c = np.asarray(curves, float)
        self.xt = x_tail
        self.n_nodes = self.c.shape[0]
        self.rows = np.arange(self.n_nodes)

    def __call__(self, H):
        G = len(self.p)
        idx = np.clip(np.searchsorted(self.p, H, side="right") - 1, 0, G - 2)
        lo, hi = self.p[idx], self.p[idx + 1]
        w = (H - lo) / (hi - lo)
        q0 = self.c[self.rows, idx]
        q1 = self.c[self.rows, idx + 1]
        q = q0 * (1.0 - w) + q1 * w
        g = (q1 - q0) / (hi - lo)
        below = H < self.p[0]
        if np.any(below):
            Hb = np.maximum(H, 1e-3)
            q = np.where(below, q0 * (Hb / self.p[0]) ** self.xt, q)
            g = np.where(below, q0 * self.xt * Hb ** (self.xt - 1.0)
                         / self.p[0] ** self.xt, g)
        return q, g


def solve_chain_robust(h_in: float, k, x: float, lengths, d_mm,
                       c_factor: float, eps: float = 1e-4) -> np.ndarray:
    """幂律链稳健解（补偿滴头 x≪0.5 + 低压尾部的 Gauss-Seidel 会假收敛）。"""
    return _newton_chain(h_in, _PowerLaw(k, x, eps), lengths, d_mm, c_factor)


def _bisect_threshold(f, target, lo, hi, tol, iters=30):
    """单调增 f 的 target 交点：lo 处 < target ≤ hi 处。返回 (h, ok)。"""
    if f(lo) >= target:
        return lo, "below"                 # 下界以下即满足
    if f(hi) < target:
        return hi, "unreached"
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        if hi - lo <= tol:
            break
        if f(mid) >= target:
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi), "ok"


# ---------------------------------------------------------------- #
# 规格
# ---------------------------------------------------------------- #
@dataclass(frozen=True)
class ZoneSpec:
    """分区水力规格（显式默认值 = 论文默认规格）。

    emitter_k（L/h·m⁻ˣ）与 aQuaDrip 滴头节点同一单位：q = k·H^x。
    """
    lateral_spacing: float = 0.3       # 毛管间距（列距，m）
    emitter_spacing: float = 0.3       # 滴头间距（m）
    emitter_q_lph: float = 2.0         # 额定滴头流量（L/h）
    emitter_ref_m: float = 10.0        # 额定水头（m）
    emitter_x: float = 0.5             # 流态指数
    lateral_d_mm: float = 16.0         # 毛管内径
    submain_d_mm: float = 75.0         # 支管内径
    main_d_mm: float = 110.0           # 主管内径（mid 进口）
    roughness: float = 140.0           # Hazen-Williams C

    @property
    def emit_k(self) -> float:
        """滴头系数（m³/s·m⁻ˣ）。"""
        return (self.emitter_q_lph / 3.6e6) / self.emitter_ref_m ** self.emitter_x

    @property
    def emitter_k_lph(self) -> float:
        """滴头系数（L/h·m⁻ˣ）。"""
        return self.emitter_q_lph / self.emitter_ref_m ** self.emitter_x

    @classmethod
    def from_aquadrip(cls, emitter_k: float, emitter_x: float,
                      lateral_spacing: float, emitter_spacing: float,
                      lateral_d_mm: float = 16.0, submain_d_mm: float = 110.0,
                      main_d_mm: float = 110.0, roughness: float = 130.0,
                      emitter_ref_m: float = 10.0) -> "ZoneSpec":
        """由 aQuaDrip 滴头参数（k，x）与布置间距构造。

        emitter_k 为 aQuaDrip 的 EmitterNode.emitter_k（L/h·m⁻ˣ）。
        """
        return cls(lateral_spacing=float(lateral_spacing),
                   emitter_spacing=float(emitter_spacing),
                   emitter_q_lph=float(emitter_k) * emitter_ref_m ** emitter_x,
                   emitter_ref_m=float(emitter_ref_m),
                   emitter_x=float(emitter_x),
                   lateral_d_mm=float(lateral_d_mm),
                   submain_d_mm=float(submain_d_mm),
                   main_d_mm=float(main_d_mm),
                   roughness=float(roughness))

    def validate(self) -> List[str]:
        """返回参数错误列表（空列表 = 合法）。"""
        errs = []
        for name in ("lateral_spacing", "emitter_spacing", "emitter_q_lph",
                     "emitter_ref_m", "lateral_d_mm", "submain_d_mm",
                     "main_d_mm", "roughness"):
            v = getattr(self, name)
            if not (np.isfinite(v) and v > 0):
                errs.append(f"{name}={v!r} 应为正数")
        if not (0.0 < self.emitter_x <= 1.5):
            errs.append(f"emitter_x={self.emitter_x!r} 应在 (0, 1.5] 内")
        return errs

    def digest(self) -> tuple:
        """影响毛管响应的规格摘要（缓存键；不含支管/主管径）。"""
        return (self.lateral_spacing, self.emitter_spacing,
                round(self.emitter_q_lph, 6), self.emitter_ref_m,
                self.emitter_x, self.lateral_d_mm, self.roughness)

    def describe(self) -> str:
        return (f"毛管间距 {self.lateral_spacing:g} m / 滴头间距 "
                f"{self.emitter_spacing:g} m / {self.emitter_q_lph:g} L/h "
                f"(x={self.emitter_x:g}) / 毛管 Φ{self.lateral_d_mm:g} / "
                f"支管 Φ{self.submain_d_mm:g} / C={self.roughness:g}")


# ---------------------------------------------------------------- #
# 小区几何（列切割 + 进口）
# ---------------------------------------------------------------- #
@dataclass
class ZoneGeom:
    polygon: List[Tuple[float, float]]
    spec: ZoneSpec
    y_man: float
    inlet_mode: str                 # end_left | end_right | mid_bottom | mid_top
    x_nodes: np.ndarray             # 支管节点 x（全局 s_lat 网格，等距）
    j_idx: int                      # 进口/汇合节点索引
    main_len: float                 # 主管长（end 进口 = 0）
    col_idx: np.ndarray             # 有毛管的节点索引
    n_up: np.ndarray                # 逐列上毛管滴头段数（0=无）
    n_dn: np.ndarray
    area_poly: float = 0.0
    inlet_x: float = 0.0

    @property
    def n_cols(self) -> int:
        return int(len(self.col_idx))

    @property
    def n_emitters(self) -> int:
        """全区滴头数（含每列上/下毛管的首滴头，首滴头挂在支管节点上）。"""
        first = int(np.sum((self.n_up >= 1)) + np.sum((self.n_dn >= 1)))
        return int(np.sum(self.n_up + self.n_dn)) + first

    @property
    def area_m2(self) -> float:
        """水力一致口径面积：滴头数 × 滴头格元。"""
        return self.n_emitters * self.spec.emitter_spacing * self.spec.lateral_spacing


def build_zone(polygon, y_man: float, inlet_mode: str,
               inlet_x: Optional[float] = None,
               spec: Optional[ZoneSpec] = None) -> ZoneGeom:
    """多边形（凸）+ 支管线高度 + 进口 → 小区几何（列切割）。

    inlet_x：mid_* 模式的汇合点 x（吸附到最近全局网格点）。
    """
    spec = spec or ZoneSpec()
    s = spec.lateral_spacing
    rs = row_span(polygon, y_man)
    if rs is None:
        raise ValueError(f"y_man={y_man} 不与多边形相交")
    k0 = math.ceil(rs[0] / s - 1e-9)
    k1 = math.floor(rs[1] / s + 1e-9)
    k_j = None
    if inlet_mode in ("end_left", "end_right"):
        pass
    elif inlet_mode in ("mid_bottom", "mid_top"):
        if inlet_x is None:
            raise ValueError("mid 进口需要 inlet_x")
        k_j = int(round(float(inlet_x) / s))
        if not (rs[0] - s - 1e-9 <= k_j * s <= rs[1] + s + 1e-9):
            raise ValueError("inlet_x 距支管覆盖范围超过一个网格步")
        k0, k1 = min(k0, k_j), max(k1, k_j)
    else:
        raise ValueError(f"未知进口模式 {inlet_mode}")
    if k1 < k0:
        raise ValueError("支管高度处无可容毛管列")
    xs = s * np.arange(k0, k1 + 1)

    # 各列毛管长（上下包络与支管线之差）按滴头数整数化；交段一次算完（col_spans）
    y_lo, y_hi, ok = col_spans(polygon, xs)
    nu = np.round((y_hi - y_man) / spec.emitter_spacing).astype(int)
    nd = np.round((y_man - y_lo) / spec.emitter_spacing).astype(int)
    valid = ok & ~((nu < 1) & (nd < 1))
    if not valid.any():
        raise ValueError("多边形内无有效毛管列")
    cols = np.nonzero(valid)[0]
    nups = np.maximum(nu[valid], 0)
    ndns = np.maximum(nd[valid], 0)

    if inlet_mode in ("end_left", "end_right"):
        j_idx = 0 if inlet_mode == "end_left" else len(xs) - 1
        main_len, inlet_x = 0.0, float(xs[j_idx])
    else:
        j_idx = k_j - k0
        sp = col_span(polygon, float(xs[j_idx]))
        if sp is not None:
            yb = sp[0] if inlet_mode == "mid_bottom" else sp[1]
        else:                      # 汇合点恰在几何外（退化）：用整体极值
            ys = [p[1] for p in polygon]
            yb = min(ys) if inlet_mode == "mid_bottom" else max(ys)
        main_len = abs(y_man - yb)
        inlet_x = float(xs[j_idx])

    return ZoneGeom(polygon=[(float(a), float(b)) for a, b in polygon],
                    spec=spec, y_man=y_man,
                    inlet_mode=inlet_mode, x_nodes=xs, j_idx=j_idx,
                    main_len=main_len, col_idx=np.asarray(cols, int),
                    n_up=np.asarray(nups, int), n_dn=np.asarray(ndns, int),
                    area_poly=poly_area(polygon), inlet_x=inlet_x)

# ---------------------------------------------------------------- #
# 毛管响应与两级求解
# ---------------------------------------------------------------- #
@dataclass
class LateralResponse:
    """某滴头数毛管的压力响应（压力网格 → 总流量 / 最小压力 / CU）。"""

    p: np.ndarray
    q: np.ndarray                   # m³/s
    hmin: np.ndarray
    cu: np.ndarray

    def q_of(self, p):
        return np.interp(p, self.p, self.q)

    def hmin_of(self, p):
        return np.interp(p, self.p, self.hmin)

    def cu_of(self, p):
        return np.interp(p, self.p, self.cu)


@dataclass
class ZoneSolution:
    q_m3s: float                    # 区总流量（全剖面精确口径）
    q_curve_m3s: float              # 区总流量（等效曲线链解口径）
    h_min: float                    # 全区最不利滴头压力（m）
    cu: float                       # 区级 Christiansen CU（全滴头，%）
    p_junction: float               # 进口/汇合节点压力（m）
    area_m2: float
    n_emitters: int
    p_nodes: np.ndarray = None      # 逐支管节点压力（m）


def _main_end(h_in: float, length: float, d_mm: float, draw: float,
              roughness: float) -> float:
    """竖直主管（携带全区流量 draw）末端压力；闭式 Hazen-Williams。"""
    if length <= 1e-6:
        return h_in
    return float(h_in - hw_loss(length, draw, d_mm, roughness))


def _lateral_flows_batch(geom: ZoneGeom, p_nodes: np.ndarray) -> Tuple[np.ndarray, float]:
    """逐列精确剖面：全区毛管（每列上、下各一根）放进同一次批量求解。

    短毛管末端补出流为 0 的节点——没有出流就没有沿程损失，补出来的节点压力
    恒等于末端压力，前面各节点的方程与短毛管自身完全相同，所以结果与逐根求解
    一致，而不必按长度分组（不规则分区的毛管长度有几十上百种）。

    返回 (全区滴头出流 L/h（先各列上侧毛管、后各列下侧毛管；求和 / 取最小 / CU
    与次序无关）, 最不利滴头压力 m)。下标只在第一次调用时构建，缓存在几何对象上
    （二分的各轮用同一个几何）。
    """
    spec = geom.spec
    plan = getattr(geom, "_batch_plan", None)
    if plan is None:
        has_up, has_dn = geom.n_up >= 1, geom.n_dn >= 1
        col_of = np.concatenate([geom.col_idx[has_up], geom.col_idx[has_dn]])
        nodes = np.concatenate([geom.n_up[has_up], geom.n_dn[has_dn]]) + 1     # 首滴头挂在支管节点上
        mask = np.arange(int(nodes.max()))[None, :] < nodes[:, None]  # 实节点（其余为补的节点）
        plan = (mask, np.nonzero(mask.ravel())[0], col_of)             # 行主序取实节点
        geom._batch_plan = plan
    mask, src, col_of = plan
    k_pad = np.where(mask, spec.emit_k, 0.0)
    p_row = np.maximum(p_nodes[geom.col_idx[col_of]], 0.0)
    H = solve_chain_batch(p_row, k_pad, spec.emitter_x,
                          np.full(k_pad.shape[1] - 1, spec.emitter_spacing),
                          spec.lateral_d_mm, spec.roughness)
    h_min = float(np.where(mask, H, np.inf).min())
    return k_pad.ravel()[src] * np.maximum(H.ravel()[src], 1e-2) ** spec.emitter_x * 3.6e6, h_min


class ZoneSolver:
    """分区求解器：毛管响应网格按实例缓存。

    cancel_check：可选的无参回调，返回 True 时下一次 solve() 抛 ZoningCancelled
    （用于后台任务及时响应取消）。

    batch=True（默认）时逐列精确剖面把全区的毛管放进同一次批量求解
    （_lateral_flows_batch），与逐根求解是同一组方程、同一收敛判据；
    batch=False 保留逐根调用链解的参考实现，供对照。
    """

    def __init__(self, batch: bool = True):
        self._lat_cache = {}
        self.n_solves = 0           # 精确剖面求解次数（诊断用）
        self.cancel_check: Optional[Callable[[], bool]] = None
        self.batch = bool(batch)

    def clear_cache(self):
        self._lat_cache.clear()

    def _check_cancel(self):
        if self.cancel_check is not None and self.cancel_check():
            raise ZoningCancelled("求解已取消")

    # ---- 毛管响应 ----
    def lateral_response(self, spec: ZoneSpec, n_nodes: int,
                         p_grid=P_GRID_WIDE) -> LateralResponse:
        p_grid = np.asarray(p_grid, float)
        key = (spec.digest(), int(n_nodes), float(p_grid[0]),
               float(p_grid[-1]), len(p_grid))
        hit = self._lat_cache.get(key)
        if hit is not None:
            return hit
        kk = np.full(n_nodes, spec.emit_k)
        lens = np.full(n_nodes - 1, spec.emitter_spacing)
        if self.batch:
            Hs = solve_chain_batch(p_grid, kk, spec.emitter_x, lens,
                                   spec.lateral_d_mm, spec.roughness)
            qs_all = kk * np.maximum(Hs, 1e-2) ** spec.emitter_x
            qs = qs_all.sum(axis=1)
            hs = Hs.min(axis=1)
            cus = [christiansen_cu(q) for q in qs_all * 3.6e6]
        else:
            qs, hs, cus = [], [], []
            for p in p_grid:
                H = solve_chain_robust(float(p), kk, spec.emitter_x, lens,
                                       spec.lateral_d_mm, spec.roughness)
                q = kk * np.maximum(H, 1e-2) ** spec.emitter_x
                qs.append(float(q.sum()))
                hs.append(float(H.min()))
                cus.append(christiansen_cu(q * 3.6e6))
        resp = LateralResponse(p_grid.copy(), np.asarray(qs, float), np.asarray(hs, float),
                               np.asarray(cus, float))
        self._lat_cache[key] = resp
        return resp

    def column_curves(self, geom: ZoneGeom, p_grid=P_GRID_WIDE) -> np.ndarray:
        """逐列合并出流曲线（上+下毛管响应直加）[n_node × G]。"""
        p_grid = np.asarray(p_grid, float)
        curves = np.zeros((len(geom.x_nodes), len(p_grid)))
        for c, i in enumerate(geom.col_idx):
            for nseg in (geom.n_up[c], geom.n_dn[c]):
                if nseg >= 1:
                    curves[i] += self.lateral_response(
                        geom.spec, nseg + 1, p_grid).q
        return curves

    # ---- 支管层（廉价口径）----
    def manifold_solve(self, geom: ZoneGeom, h_in: float, p_grid=None,
                       curves: np.ndarray = None):
        """支管层求解（不含逐列精确剖面）——廉价口径，二分用。

        返回 (p_nodes, q_curve, curves)；q_z ≈ q_curve（插值误差 ~0.2%）。
        """
        spec = geom.spec
        if p_grid is None:
            p_grid = P_GRID_WIDE
        p_grid = np.asarray(p_grid, float)
        if curves is None:
            curves = self.column_curves(geom, p_grid)
        n_node = len(geom.x_nodes)
        lens = np.full(n_node - 1, spec.lateral_spacing)
        if geom.main_len <= 1e-6:                  # 端部进水：链直解
            if geom.j_idx == n_node - 1:           # end_right：链反转（入口右端）
                curves = curves[::-1]
            q_of = _Curved(p_grid, curves, spec.emitter_x)
            p_nodes = _newton_chain(h_in, q_of, lens, spec.submain_d_mm,
                                    spec.roughness)
            # q_of 期望链序（end_right 为反转序）压力，须在反回原序之前求和
            q_curve = float(q_of(p_nodes)[0].sum())
            if geom.j_idx == n_node - 1:
                p_nodes = p_nodes[::-1]
        else:                                      # mid 进口：左右半链 + 主管定点
            j = geom.j_idx
            q_r = _Curved(p_grid, curves[j:], spec.emitter_x)
            q_l = _Curved(p_grid, curves[:j + 1][::-1], spec.emitter_x)
            draw = float(np.interp(h_in, p_grid,
                                   np.maximum(curves.sum(axis=0), 1e-12)))
            p_j = h_in
            for _ in range(60):
                p_j = _main_end(h_in, geom.main_len, spec.main_d_mm, draw,
                                spec.roughness)
                Hr = _newton_chain(p_j, q_r, lens[j:], spec.submain_d_mm,
                                   spec.roughness)
                Hl = _newton_chain(p_j, q_l, lens[:j], spec.submain_d_mm,
                                   spec.roughness)
                # 汇合列出流在两条半链的 node-0 行各计一次，求和时减去一次
                qj = float(np.interp(max(p_j, 0.0), p_grid, curves[j]))
                q_new = (float(q_r(Hr)[0].sum()) + float(q_l(Hl)[0].sum())
                         - qj)
                if abs(q_new - draw) <= 1e-5 * max(q_new, 1e-6):
                    draw = q_new
                    break
                draw += 0.6 * (q_new - draw)
            p_nodes = np.empty(n_node)
            p_nodes[j:] = Hr
            p_nodes[:j + 1] = Hl[::-1]
            q_curve = draw
        return p_nodes, q_curve, curves

    # ---- 精确剖面 ----
    def solve(self, geom: ZoneGeom, h_in: float,
              p_grid=None) -> ZoneSolution:
        """给定进口水头的区级指标（Q / H_min / CU，全滴头精确口径）。"""
        spec = geom.spec
        if p_grid is None:
            p_grid = P_GRID_WIDE
        p_grid = np.asarray(p_grid, float)
        self._check_cancel()
        self.n_solves += 1
        p_nodes, q_curve, _curves = self.manifold_solve(geom, h_in, p_grid)

        # ---- 逐列精确剖面 → 区级真值（CU/H_min/Q） ----
        if self.batch:
            allq, h_min = _lateral_flows_batch(geom, p_nodes)
        else:
            flows_lph = []
            h_min = float("inf")
            for c, i in enumerate(geom.col_idx):
                p_i = float(max(p_nodes[i], 0.0))
                for nseg in (geom.n_up[c], geom.n_dn[c]):
                    if nseg >= 1:
                        n_e = nseg + 1
                        H = solve_chain_robust(p_i, np.full(n_e, spec.emit_k),
                                               spec.emitter_x,
                                               np.full(n_e - 1, spec.emitter_spacing),
                                               spec.lateral_d_mm, spec.roughness)
                        q = (np.full(n_e, spec.emit_k)
                             * np.maximum(H, 1e-2) ** spec.emitter_x)
                        flows_lph.append(q * 3.6e6)
                        h_min = min(h_min, float(H.min()))
            allq = np.concatenate(flows_lph)
        return ZoneSolution(q_m3s=float(allq.sum() / 3.6e6), q_curve_m3s=q_curve,
                            h_min=h_min, cu=float(christiansen_cu(allq)),
                            p_junction=float(p_nodes[geom.j_idx]),
                            area_m2=geom.area_m2, n_emitters=geom.n_emitters,
                            p_nodes=p_nodes)

    # ---- 水头窗口 ----
    def min_inlet_head(self, geom: ZoneGeom, h_min_req: float = 8.0,
                       lo: float = 4.0, hi: float = 18.0,
                       iters: int = 7) -> Tuple[float, bool]:
        """满足全区最不利滴头压力 ≥ h_min_req 的最小进口水头 H_lo。

        在 [lo, hi] 内二分 iters 次（默认 7 次 → 中点误差 ≤ 0.055 m）。
        lo 处已满足返回 lo；hi 处仍不满足返回 hi 且 censored=True
        （在 hi 以内够不到阈值，真值不可知）。
        """
        if self.solve(geom, lo).h_min >= h_min_req:
            return lo, False
        if self.solve(geom, hi).h_min < h_min_req:
            return hi, True
        for _ in range(iters):
            mid = 0.5 * (lo + hi)
            if self.solve(geom, mid).h_min >= h_min_req:
                hi = mid
            else:
                lo = mid
        return 0.5 * (lo + hi), False

    def max_inlet_head(self, geom: ZoneGeom, q_cap_m3s: float,
                       lo: float = 4.0, hi: float = 18.0, tol: float = 0.02):
        """区流量达到流量帽 q_cap 的进口水头 H_cap（廉价曲线口径，单调）。

        返回 (h, status)，status ∈ {"below", "ok", "unreached"}。
        """
        def q_of(h):
            return self.manifold_solve(geom, h)[1]
        return _bisect_threshold(q_of, q_cap_m3s, lo, hi, tol)


def coverage_ratio(geom: ZoneGeom) -> float:
    """覆盖率 η：水力一致口径面积 / 多边形面积（≤ 1）。"""
    return float(min(geom.area_m2 / max(geom.area_poly, 1e-9), 1.0))


# ---------------------------------------------------------------- #
# 进口候选
# ---------------------------------------------------------------- #
def y_wide_of(poly, s: float = 0.3, lat_max: float = 44.0):
    """覆盖导向支管高度：44 m 毛管预算内 η 最大的高度分位 y_frac。

    无可行高度返回 None。进口候选与代理特征共用本实现，保证 y 口径一致。
    """
    ys = [p[1] for p in poly]
    H = max(ys) - min(ys)
    best_eta, best_yf = 0.0, None
    spec = ZoneSpec(lateral_spacing=s, emitter_spacing=s)
    for i in range(2, 50):
        yf = i * 0.02
        y = min(ys) + yf * H
        rs = row_span(poly, y)
        if rs is None:
            continue
        try:
            geom = build_zone(poly, y, "mid_bottom",
                              inlet_x=0.5 * (rs[0] + rs[1]), spec=spec)
        except ValueError:
            continue
        lat = max(float(geom.n_up.max()) * s, float(geom.n_dn.max()) * s)
        if lat <= lat_max + s:
            eta = geom.area_m2 / max(geom.area_poly, 1e-9)
            if eta > best_eta:
                best_eta, best_yf = eta, yf
    return best_yf


def inlet_candidates(poly, full: bool = False) -> List[Tuple[str, str, Optional[float], float]]:
    """候选列表 (cid, mode, inlet_x, y_man)。

    首轮 5 个（endL / endR / mid25 / mid50 / mid75，支管取中高）；
    full=True 加 mid50 的 y 变体（0.4/0.6 高度）与覆盖导向候选 → 最多 8 个。
    """
    ys = [p[1] for p in poly]
    ym = 0.5 * (min(ys) + max(ys))
    rs = row_span(poly, ym)
    if rs is None:
        raise ValueError("多边形中线不相交（退化多边形）")
    cands = [("endL", "end_left", None, ym),
             ("endR", "end_right", None, ym)]
    for frac in (0.25, 0.5, 0.75):
        cands.append((f"mid{int(frac * 100)}", "mid_bottom",
                      rs[0] + frac * (rs[1] - rs[0]), ym))
    if full:
        for yf in (0.40, 0.60):
            y2 = min(ys) + yf * (max(ys) - min(ys))
            rs2 = row_span(poly, y2)
            if rs2 is not None:
                cands.append((f"mid50y{int(yf*100)}", "mid_bottom",
                              rs2[0] + 0.5 * (rs2[1] - rs2[0]), y2))
        yw = y_wide_of(poly)               # 覆盖导向候选（η_max 布置）
        if yw is not None and all(abs(yw - e) > 0.06 for e in (0.40, 0.50, 0.60)):
            y2 = min(ys) + yw * (max(ys) - min(ys))
            rs2 = row_span(poly, y2)
            if rs2 is not None:
                cands.append(("ywide", "mid_bottom",
                              rs2[0] + 0.5 * (rs2[1] - rs2[0]), y2))
    return cands


def inlet_xfrac(cid: str) -> float:
    """进口 cid → 沿支管展度的位置分数（代理特征口径）。

    mid25/50/75 = 0.25/0.5/0.75；mid50y40 / mid50y60 / ywide 恒 0.5。
    """
    if cid == "endL":
        return 0.0
    if cid == "endR":
        return 1.0
    if cid.startswith("mid") and cid[3:].isdigit():
        return int(cid[3:]) / 100.0
    return 0.5


# ---------------------------------------------------------------- #
# 单区评估（全部进口候选精确求解）
# ---------------------------------------------------------------- #
@dataclass
class InletResult:
    cid: str
    mode: str
    inlet_x: Optional[float] = None      # 汇合点 x（端部进水 = 端节点 x）
    y_man: Optional[float] = None        # 支管线高度
    eta: Optional[float] = None          # 覆盖率
    h_lo: Optional[float] = None         # 最小进口水头（m）
    censored: Optional[bool] = None      # hi 处仍达不到阈值
    h_cap: Optional[float] = None        # 流量帽对应水头（m）
    cap_status: Optional[str] = None     # below / ok / unreached
    q_lph: Optional[float] = None        # H_lo 处区流量
    cu: Optional[float] = None           # H_lo 处区级 CU（%）
    h_min: Optional[float] = None        # H_lo 处最不利滴头压力
    n_emitters: Optional[int] = None
    area_m2: Optional[float] = None
    submain_x0: Optional[float] = None   # 支管首末节点 x
    submain_x1: Optional[float] = None
    main_len: Optional[float] = None     # 竖直引水管长（端部进水 = 0）
    eligible: bool = False               # η 达标且未截尾
    error: Optional[str] = None


@dataclass
class ZoneEvaluation:
    polygon: List[Tuple[float, float]]
    spec: ZoneSpec
    area_m2: float                       # 输入多边形面积
    convex: bool
    hull_ratio: float
    h_min_req: float
    eta_min: float
    inlets: List[InletResult] = field(default_factory=list)
    best: Optional[InletResult] = None
    source_head_m: Optional[float] = None
    seconds: float = 0.0

    @property
    def meets_source(self) -> Optional[bool]:
        """最优进口在给定水源水头下是否满足最低压力（无最优候选时 None）。"""
        if self.best is None or self.best.h_lo is None:
            return None
        if self.source_head_m is None:
            return None
        return bool(self.best.h_lo <= self.source_head_m)


def evaluate_zone(polygon, spec: Optional[ZoneSpec] = None, *,
                  h_min_req: float = 8.0, q_cap_m3s: Optional[float] = None,
                  eta_min: float = 0.90, source_head_m: Optional[float] = None,
                  solver: Optional[ZoneSolver] = None,
                  progress: Optional[Callable[[float, str], None]] = None,
                  cancel: Optional[Callable[[], bool]] = None) -> ZoneEvaluation:
    """对一个分区多边形枚举全部进口候选并精确求解。

    polygon 需为凸多边形；非凸时取凸包求解并标记 convex=False。
    平地假设。q_cap_m3s 给定时同时求流量帽对应的水头上沿 H_cap。
    """
    t0 = time.perf_counter()
    errs = (spec or ZoneSpec()).validate()
    if errs:
        raise ValueError("规格非法：" + "；".join(errs))
    spec = spec or ZoneSpec()
    if len(polygon) < 3 or poly_area(polygon) <= 1e-6:
        raise ValueError("多边形面积为零")
    convex = is_convex(polygon)
    hull = list(polygon) if convex else convex_hull(polygon)
    if len(hull) < 3 or poly_area(hull) <= 1e-6:
        raise ValueError("多边形凸包面积为零")
    area_in = poly_area(polygon)
    solver = solver or ZoneSolver()
    ev = ZoneEvaluation(polygon=[(float(a), float(b)) for a, b in hull],
                        spec=spec, area_m2=area_in, convex=convex,
                        hull_ratio=area_in / max(poly_area(hull), 1e-9),
                        h_min_req=h_min_req, eta_min=eta_min,
                        source_head_m=source_head_m)
    cands = inlet_candidates(hull, full=True)
    solver.cancel_check = cancel          # 让二分中的每次求解都能及时取消
    try:
        for k, (cid, mode, ix, y) in enumerate(cands):
            if cancel is not None and cancel():
                raise ZoningCancelled("分区评估已取消")
            res = InletResult(cid=cid, mode=mode)
            try:
                geom = build_zone(hull, y, mode, inlet_x=ix, spec=spec)
                h_lo, censored = solver.min_inlet_head(geom, h_min_req)
                sol = solver.solve(geom, h_lo)
            except ZoningCancelled:
                raise
            except (ValueError, ZeroDivisionError, FloatingPointError,
                    np.linalg.LinAlgError) as e:
                res.error = f"{type(e).__name__}: {e}"
                ev.inlets.append(res)
                continue
            res.inlet_x = geom.inlet_x
            res.y_man = float(y)
            res.eta = coverage_ratio(geom)
            res.h_lo = float(h_lo)
            res.censored = bool(censored)
            if q_cap_m3s:
                res.h_cap, res.cap_status = solver.max_inlet_head(geom, q_cap_m3s)
                res.h_cap = float(res.h_cap)
            res.q_lph = float(sol.q_m3s * 3.6e6)
            res.cu = float(sol.cu)
            res.h_min = float(sol.h_min)
            res.n_emitters = int(geom.n_emitters)
            res.area_m2 = float(geom.area_m2)
            res.submain_x0 = float(geom.x_nodes[0])
            res.submain_x1 = float(geom.x_nodes[-1])
            res.main_len = float(geom.main_len)
            res.eligible = bool(res.eta >= eta_min and not res.censored
                                and res.error is None)
            ev.inlets.append(res)
            if progress is not None:
                progress((k + 1) / len(cands), f"{cid} {res.h_lo:.2f} m")
    finally:
        solver.cancel_check = None
    ok = [r for r in ev.inlets if r.eligible]
    ev.best = min(ok, key=lambda r: r.h_lo) if ok else None
    ev.seconds = time.perf_counter() - t0
    return ev
