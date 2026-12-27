# -*- coding: utf-8 -*-
"""优先度分区规划器（确定性 P4 规划器）。

移植自 LateralML（论文《分区代理计划》配套代码）planner/zone_planner3.py，
算法逐行保留：优先度连通块分域 → 逐域旋转重投影 + DP 切带 → 等面积切段 →
逐区查询最小进口水头（代理 / 精确）→ 评分（不可行区数、不纯度、区数、
造价、所需水头）取最优。去掉了原文的模块级全局量、环境变量开关、JSON
写盘与 signal.alarm；水源水头、面积帽、规格、单价等都走 PlannerConfig。

四个条件开关：
  priority_grouping  0 = 不分域，DP 优化几何均匀性，不纯度降为软目标；
                     1 = 按优先度连通块分域，DP 最小化域内不纯度
  absorption         0 = 未分配像素独立成碎片区；1 = 吸收入最近域
  local_theta        0 = 全场统一行向；1 = 逐域独立选行向
  minimize_zones     0 = 区数不进评分；1 = 进评分元组

求解引擎：
  hybrid     逐区判断（默认）：规格在代理训练域内、且分区面积落在可信范围内
             （trust_min_area_m2 ～ trust_max_area_m2）的区用代理模型，其余的区用
             小区求解器精确求解
  surrogate  全部进口候选用代理模型（规划后 verify() 逐区精确复核）
  exact      全部进口候选用小区求解器二分

规格超出代理训练域、或代理模型不可用时，整份规划改为精确求解（见 resolve_engine）。

进度与取消通过 progress(fraction, message) / cancel() 钩子接入；
取消时抛 ZoningCancelled。
"""

from __future__ import annotations

import dataclasses
import math
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy import ndimage

from .geometry import MU, convex_hull, poly_area
from .mainline import (DEFAULT_PRICE, DEFAULT_ROUTE, MainlineDesign,
                       _bfs_order, _downstream_max, design_tree, design_tree_optimal,
                       mst_parents, route_order, star_design)
from .routing import DEFAULT_CLEARANCE_M, route_tree
from .solver import (P_GRID_WIDE, ZoneSolver, ZoneSolution, ZoneSpec,
                     ZoningCancelled, build_zone, coverage_ratio, hw_loss,
                     inlet_candidates)
from .surrogate import (PRED_MAX_M, NumpySurrogate, correct_roughness,
                        feature_rows, in_domain, load_surrogate)

MIN_CELL_AREA_M2 = 300.0          # 区的最小面积（m²）
SPLIT_MIN_BINS = 12               # η 不达标段递归对半的最小宽度（m，bin=1 m）
UNREACHABLE_H_REQ = 99.0
VALVE_STUB_M = 1.0                # 分区阀门短管长度（m，落在分区进水口外侧）

ENGINES = ("hybrid", "surrogate", "exact")
ProgressFn = Callable[[float, str], None]
CancelFn = Callable[[], bool]

# 小区求解 / 几何构建在这些异常下视为该候选不可解
_SOLVE_ERRORS = (ValueError, ZeroDivisionError, FloatingPointError, np.linalg.LinAlgError)


# ---------------------------------------------------------------- #
# 配置
# ---------------------------------------------------------------- #
@dataclass
class PlannerConfig:
    priority_grouping: bool = True
    absorption: bool = True
    local_theta: bool = True
    minimize_zones: bool = True
    # 几何
    thetas: Tuple[int, ...] = tuple(range(0, 180, 15))     # 行向候选（°）
    band_height_m: Tuple[float, float] = (40.0, 84.0)      # 带高范围
    band_max_height_m: float = 84.0                        # 带高上限（2×44 m 毛管）
    zone_width_m: Tuple[float, float] = (50.0, 170.0)      # 分区宽度范围
    zone_cap_area_m2: float = 6.5 * MU                     # 单区面积帽
    min_domain_area_m2: float = 3.0 * MU                   # 优先度连通块成域的最小面积
    bin_m: float = 1.0                                     # 旋转重投影的格元（m）
    # 水力
    source_head_m: float = 15.0                            # 水源水头（m）
    h_min_req_m: float = 8.0                               # 最不利滴头最低压力（m）
    h_lo_bracket: Tuple[float, float] = (4.0, 18.0)        # H_lo 二分区间
    h_lo_iters: int = 7                                    # 二分次数（7 → ≤0.055 m）
    eta_min: float = 0.90                                  # 覆盖率下限
    # 求解引擎
    engine: str = "hybrid"                                  # hybrid | surrogate | exact
    trust_min_area_m2: float = 0.13e4                      # hybrid：小于此面积的区用小区求解器
    trust_max_area_m2: float = 0.80e4                      # hybrid：大于此面积的区用小区求解器
    # 主管（评分时的星形估算；MST 另由 mainline 模块设计）
    main_route_factor: float = 1.2                         # 绕行系数
    main_loss_cap_m: float = 1.5                           # 单区主管损失预算（m）
    main_diameters: Tuple[float, ...] = (90.0, 110.0, 140.0, 160.0, 200.0, 250.0)
    # 造价（元/m，按管径 mm）
    pipe_price: Dict[float, float] = field(default_factory=lambda: dict(DEFAULT_PRICE))
    valve_price: float = 30.0
    # 滴灌规格
    spec: ZoneSpec = field(default_factory=lambda: ZoneSpec(submain_d_mm=110.0))

    @classmethod
    def from_string(cls, s: str, **kwargs) -> "PlannerConfig":
        """由 4 位 0/1 字符串构造（顺序同上）。"""
        if len(s) != 4 or any(c not in "01" for c in s):
            raise ValueError(f"开关串须为 4 位 0/1，如 1111，收到 {s!r}")
        return cls(priority_grouping=s[0] == "1", absorption=s[1] == "1",
                   local_theta=s[2] == "1", minimize_zones=s[3] == "1", **kwargs)

    def tag(self) -> str:
        return (str(int(self.priority_grouping)) + str(int(self.absorption))
                + str(int(self.local_theta)) + str(int(self.minimize_zones)))

    def desc(self) -> str:
        parts = []
        parts.append("优先度硬分域" if self.priority_grouping else "几何均匀切带")
        parts.append("吸收" if self.absorption else "碎片独立")
        parts.append("逐域行向" if self.local_theta else "全场统一行向")
        parts.append("区数最少" if self.minimize_zones else "不限区数")
        return " + ".join(parts)

    def price(self, d_mm: float) -> float:
        """按管径取单价；无精确档位时取最近档。"""
        p = self.pipe_price
        if d_mm in p:
            return p[d_mm]
        if not p:
            raise ValueError("单价表为空")
        return p[min(p, key=lambda k: abs(k - d_mm))]

    def zone_flow(self, area_m2: float) -> float:
        """分区设计流量（m³/s，滴头按额定出流）。"""
        s = self.spec
        return area_m2 / (s.lateral_spacing * s.emitter_spacing) * (s.emitter_q_lph / 3.6e6)

    def validate(self) -> List[str]:
        errs = self.spec.validate()
        if self.engine not in ENGINES:
            errs.append(f"engine={self.engine!r} 不在 {ENGINES} 内")
        if not (0.0 <= self.trust_min_area_m2 <= self.trust_max_area_m2):
            errs.append("代理可信面积范围非法（下限须 ≥ 0 且不大于上限）")
        if not self.thetas:
            errs.append("行向候选为空")
        if not (0 < self.band_height_m[0] <= self.band_height_m[1] <= self.band_max_height_m):
            errs.append("带高范围非法")
        if not (0 < self.zone_width_m[0] <= self.zone_width_m[1]):
            errs.append("分区宽度范围非法")
        if self.zone_cap_area_m2 <= 0 or self.bin_m <= 0:
            errs.append("面积帽 / 格元须为正")
        if self.h_lo_bracket[0] >= self.h_lo_bracket[1]:
            errs.append("H_lo 二分区间非法")
        if not (0.0 < self.eta_min <= 1.0):
            errs.append("覆盖率下限应在 (0, 1] 内")
        if self.h_lo_bracket[1] <= self.h_min_req_m:
            errs.append("二分上界必须高于最低压力阈值")
        return errs


@dataclass
class PriorityGrid:
    """优先度分析网格。

    局部坐标系（规划器内部使用，单位 m）：格元 (row, col) 中心位于
    x = (col + 0.5)·cell_m，y = −(row + 0.5)·cell_m（行号向下增大）。
    地图坐标 = 局部坐标 + (origin_x, origin_y)。
    priority 为整数类标签，0 = 田块外。
    """
    mask: np.ndarray
    priority: np.ndarray
    cell_m: float
    origin_x: float = 0.0
    origin_y: float = 0.0

    def __post_init__(self):
        self.mask = np.asarray(self.mask, bool)
        self.priority = np.asarray(self.priority)
        if self.mask.shape != self.priority.shape:
            raise ValueError("mask 与 priority 形状不一致")
        if self.mask.size == 0:
            raise ValueError("分析网格为空")
        if not self.mask.any():
            raise ValueError("分析网格中没有田块格元")

    @property
    def area_m2(self) -> float:
        return float(self.mask.sum()) * self.cell_m ** 2

    def to_map(self, x: float, y: float) -> Tuple[float, float]:
        return (self.origin_x + x, self.origin_y + y)

    def default_source(self) -> Tuple[float, float]:
        """缺省水源：田块下缘中点外 5 个格元。"""
        rr, cc = np.nonzero(self.mask)
        return ((cc.max() + cc.min()) / 2 * self.cell_m,
                -(rr.max() + 5) * self.cell_m)


@dataclass
class DomainSummary:
    label: int
    theta: float
    n_zones: int
    imp_frac: float
    h_req: float
    fallback: bool
    area_m2: float = 0.0


@dataclass
class PlannedZone:
    """一个规划分区。(u, v) 为该域旋转坐标系（毛管沿 v，支管沿 u）。"""
    label: int                               # 优先度类标签
    imp: float                               # 域内不纯度
    eta: float                               # 覆盖率
    h_lo: float                              # 最小进口水头（规划口径，m）
    h_eff_need: float                        # 所需水源水头 = H_lo + 主管损失（m）
    hf_over: bool                            # 主管损失超预算
    feasible: bool
    inlet: str                               # 进口候选 id（endL / endR / mid25 … / ywide）
    inlet_mode: str
    inlet_x: Optional[float]                 # 汇合点 x（端部进水为 None）
    y_man: float                             # 支管线高度
    inlet_uv: Tuple[float, float]            # 主管接驳点（u, v）
    area_m2: float
    area_mu: float
    q_m3s: float                             # 设计流量
    cost: float
    cost_man: float
    cost_lat: float
    cost_valve: float
    cost_main: float
    theta: float                             # 行向（°）
    band: int
    sec: int
    dom: int                                 # 所属域序号
    ood: bool                                # 回退带（区几何可能在训练箱外）
    u_range: Tuple[int, int]
    v_range: Tuple[int, int]
    polygon_uv: List[Tuple[float, float]]    # 区多边形（凸包，旋转系）
    d_main_m: float                          # 星形主管估算长度（m）
    hf_main: float                           # 星形主管估算损失（m）
    d_main_mm: float                         # 星形主管估算管径
    method: str                              # surrogate | exact
    # 几何细节（plan 末尾按 build_zone 填充）
    submain_x0: Optional[float] = None       # 支管首节点 u
    submain_x1: Optional[float] = None       # 支管末节点 u
    main_len: Optional[float] = None         # 竖直引水管长（端部进水 = 0）
    n_emitters: Optional[int] = None
    inlet_point_uv: Optional[Tuple[float, float]] = None   # H_lo 所在点（u, v）
    # 精确复核（verify 填充）
    h_lo_exact: Optional[float] = None
    h_min_exact: Optional[float] = None      # 可用水头下的最不利滴头压力
    cu: Optional[float] = None               # 可用水头下的区级 CU（%）
    q_lph: Optional[float] = None            # 可用水头下的区流量（L/h）
    hf_main_mst: Optional[float] = None      # 树状主管损失（design_mainline 填充）
    feasible_exact: Optional[bool] = None
    # 局部坐标系几何（to_local 填充）
    polygon_xy: Optional[List[Tuple[float, float]]] = None
    inlet_xy: Optional[Tuple[float, float]] = None
    inlet_point_xy: Optional[Tuple[float, float]] = None   # H_lo 所在点（局部系）

    def to_local(self) -> None:
        """把 (u, v) 系几何反旋转到网格局部坐标系。"""
        th = math.radians(self.theta)
        ct, st = math.cos(th), math.sin(th)
        self.polygon_xy = [(u * ct - v * st, u * st + v * ct)
                           for u, v in self.polygon_uv]
        iu, iv = self.inlet_uv
        self.inlet_xy = (iu * ct - iv * st, iu * st + iv * ct)
        if self.inlet_point_uv is not None:
            pu, pv = self.inlet_point_uv
            self.inlet_point_xy = (pu * ct - pv * st, pu * st + pv * ct)

    def uv_to_xy(self, pts) -> List[Tuple[float, float]]:
        """(u, v) 系的点反旋转到网格局部坐标系。"""
        th = math.radians(self.theta)
        ct, st = math.cos(th), math.sin(th)
        return [(u * ct - v * st, u * st + v * ct) for u, v in pts]

    def hardware_uv(self, spec: "ZoneSpec") -> dict:
        """落图用的分区硬件线段（u, v 坐标，各为 ((x0, y0), (x1, y1))）：

        submain  支管
        valve    分区阀门短管（下游点 = 进水口，上游点在外侧 1 m）
        riser    底 / 顶边进水时从进水口到支管的竖引水管；端部进水为 None
        """
        sub = ((float(self.submain_x0), float(self.y_man)),
               (float(self.submain_x1), float(self.y_man)))
        if self.inlet_mode in ("mid_bottom", "mid_top"):
            s = spec.lateral_spacing
            ru = (self.inlet_point_uv[0] if self.inlet_point_uv is not None
                  else self.inlet_x) + 0.5 * s      # 落在两条毛管之间
            v_b = self.inlet_point_uv[1] if self.inlet_point_uv is not None \
                else self.y_man
            dv = -VALVE_STUB_M if self.inlet_mode == "mid_bottom" else VALVE_STUB_M
            valve = ((ru, v_b + dv), (ru, v_b))
            riser = ((ru, v_b), (ru, float(self.y_man)))
        else:
            base = self.submain_end_uv
            du = -VALVE_STUB_M if self.inlet == "endL" else VALVE_STUB_M
            valve = ((base[0] + du, base[1]), base)
            riser = None
        return dict(submain=sub, valve=valve, riser=riser)

    def hardware_xy(self, spec: "ZoneSpec") -> List[Tuple[float, float, float, float]]:
        """hardware_uv 换到局部坐标系，展平成 [(x0, y0, x1, y1), …]（riser 可无）。"""
        hw = self.hardware_uv(spec)
        segs = [hw["submain"], hw["valve"]] + ([hw["riser"]] if hw["riser"] else [])
        return [(a[0], a[1], b[0], b[1]) for a, b in (self.uv_to_xy(s) for s in segs)]

    def valve_points_xy(self, spec: "ZoneSpec") -> Tuple[Tuple[float, float], Tuple[float, float]]:
        """分区阀门两端（局部系）：(上游点 = 主管接驳点, 下游点 = 进水口)。"""
        up, down = self.uv_to_xy(self.hardware_uv(spec)["valve"])
        return up, down

    @property
    def submain_end_uv(self) -> Tuple[float, float]:
        """端部进水时支管上离进口最近的一端（u, v）。"""
        if self.inlet == "endR":
            return (float(self.submain_x1), float(self.y_man))
        return (float(self.submain_x0), float(self.y_man))

    def inlet_point_of(self, geom) -> Tuple[float, float]:
        """H_lo 所在点（分区阀门 / 主管接驳点）的 (u, v)。

        端部进水 = 支管端节点；底 / 顶边进水 = 竖引水管与分区边界的交点
        （区模型里的进口水头定义在此，引水管损失已含在 H_lo 内）。
        """
        if self.inlet_mode in ("mid_bottom", "mid_top"):
            v = geom.y_man - geom.main_len if self.inlet_mode == "mid_bottom" \
                else geom.y_man + geom.main_len
            return (float(geom.inlet_x), float(v))
        return self.submain_end_uv


@dataclass
class PlanResult:
    tag: str
    config: PlannerConfig
    engine: str                               # 实际使用的引擎
    notes: List[str]
    n_domains: int
    n_zones: int
    imp_frac: float
    h_req: float
    infeasible: int
    cost: float
    coverage: float
    seconds: float
    thetas: List[float]
    zones: List[PlannedZone]
    domain_summaries: List[DomainSummary]
    uncovered_domains: List[dict]
    source_xy: Tuple[float, float]            # 局部系
    cell_m: float
    origin_xy: Tuple[float, float]
    n_queries: int = 0
    n_cands: int = 0
    n_solves: int = 0
    n_pruned: int = 0                         # 精确路径上被直接淘汰的进口候选数
    verified: bool = False
    seconds_verify: float = 0.0
    mainline: Optional[MainlineDesign] = None
    # 树状主管的唯一进水口 → 分区序号列表（design_mainline 填充；0 号为水源）
    mainline_members: Optional[List[List[int]]] = None

    def summary(self) -> dict:
        return dict(
            tag=self.tag, config=self.config.tag(), engine=self.engine,
            n_domains=self.n_domains, n_zones=self.n_zones,
            imp_frac=round(self.imp_frac, 4), h_req=round(self.h_req, 2),
            infeasible=self.infeasible, cost=round(self.cost),
            coverage=round(self.coverage, 4), thetas=list(self.thetas),
            seconds=round(self.seconds, 1), notes=list(self.notes))


@dataclass
class VerifyResult:
    n: int
    n_skipped: int = 0
    mae: Optional[float] = None
    p95: Optional[float] = None
    max: Optional[float] = None
    bias: Optional[float] = None
    flips: int = 0
    seconds: float = 0.0


class _Context:
    """一次规划任务的共享状态。"""

    def __init__(self, cfg: PlannerConfig, solver: ZoneSolver,
                 surrogate: Optional[NumpySurrogate],
                 progress: Optional[ProgressFn],
                 cancel: Optional[CancelFn]):
        self.cfg = cfg
        self.solver = solver
        self.surrogate = surrogate
        self.progress = progress
        self.cancel = cancel
        self.n_queries = 0
        self.n_cands = 0
        self.n_exact = 0
        self.n_surrogate = 0
        self.n_pruned = 0
        # 进度映射：当前域在全程中的区间 [base, base + span]
        self._dom_index = 0
        self._dom_total = 1
        self._dom_base = 0.0
        self._dom_span = 0.0

    def check_cancel(self):
        if self.cancel is not None and self.cancel():
            raise ZoningCancelled("规划已取消")

    def report(self, frac: float, msg: str = ""):
        if self.progress is not None:
            self.progress(max(0.0, min(1.0, frac)), msg)


# ---------------------------------------------------------------- #
# 域分割（条件①②）
# ---------------------------------------------------------------- #
def _hull_from_mask(m: np.ndarray, scale: float):
    rr, cc = np.nonzero(m)
    step = max(1, len(rr) // 200)
    pts = [(cc[i] * scale, -rr[i] * scale) for i in range(0, len(rr), step)]
    return convex_hull(pts)


def _absorb(prio, remaining, domains, scale):
    lbl_map = np.zeros(prio.shape, np.int32)
    for i, d in enumerate(domains):
        lbl_map[d["mask"]] = i + 1
    filled = ndimage.distance_transform_edt(
        lbl_map == 0, return_distances=False, return_indices=True)
    iy, ix = filled
    filled_lbl = lbl_map[iy, ix]
    lbl_map[remaining] = filled_lbl[remaining]
    for i, d in enumerate(domains):
        d["mask"] = lbl_map == i + 1
        d["poly"] = _hull_from_mask(d["mask"], scale)
        d["area_m2"] = d["mask"].sum() * scale * scale
    return domains


def segment_domains(grid: PriorityGrid, cfg: PlannerConfig):
    """按优先度连通块分域；返回 (域列表, 全零占位数组)。"""
    mask, prio, scale = grid.mask, grid.priority, grid.cell_m
    if not cfg.priority_grouping:
        # 整块田 = 一个域
        return [dict(label=0, mask=mask, poly=_hull_from_mask(mask, scale),
                     area_m2=mask.sum() * scale * scale, theta_opt=None)]

    w_px = scale * scale
    domains = []
    remaining = mask.copy()
    classes = sorted({int(v) for v in np.unique(prio) if v > 0}, reverse=True)
    for p in classes:
        pm = remaining & (prio == p)
        if not pm.any():
            continue
        lbl, n = ndimage.label(pm)
        for k in range(1, n + 1):
            comp = lbl == k
            area = comp.sum() * w_px
            if area < cfg.min_domain_area_m2:
                continue
            domains.append(dict(label=p, mask=comp, poly=_hull_from_mask(comp, scale),
                                area_m2=area, theta_opt=None))
            remaining &= ~comp
    if not domains:
        # 没有够大的连通块：整块田成一个域
        return [dict(label=1, mask=mask, poly=_hull_from_mask(mask, scale),
                     area_m2=mask.sum() * w_px, theta_opt=None)]

    if remaining.any():
        if cfg.absorption:
            domains = _absorb(prio, remaining, domains, scale)
        else:
            # 条件②=0：碎片区独立成域
            lbl, n = ndimage.label(remaining)
            for k in range(1, n + 1):
                comp = lbl == k
                if comp.sum() < 5:
                    continue
                domains.append(dict(label=-1, mask=comp,
                                    poly=_hull_from_mask(comp, scale),
                                    area_m2=comp.sum() * scale * scale,
                                    theta_opt=None, fragment=True))
    return domains


# ---------------------------------------------------------------- #
# 旋转重投影
# ---------------------------------------------------------------- #
def rot_bins(dmask, dprio, scale, theta_deg, bin_m=1.0):
    """域掩膜旋转 theta 后按 bin_m 格元累计各类面积。无格元返回 None。"""
    h, w = dmask.shape
    rr, cc = np.nonzero(dmask)
    if len(rr) == 0:
        return None
    x = (cc + 0.5) * scale
    y = -(rr + 0.5) * scale
    th = math.radians(theta_deg)
    u = x * math.cos(th) + y * math.sin(th)
    v = -x * math.sin(th) + y * math.cos(th)
    u0, v0 = u.min(), v.min()
    nu = int((u.max() - u0) / bin_m) + 2
    nv = int((v.max() - v0) / bin_m) + 2
    ui = np.clip(((u - u0) / bin_m).astype(int), 0, nu - 1)
    vi = np.clip(((v - v0) / bin_m).astype(int), 0, nv - 1)
    p = dprio[rr, cc]
    w_px = scale * scale
    pv = tuple(sorted(int(v) for v in np.unique(p) if v > 0))
    cnt = np.zeros((len(pv), nv, nu), np.float64)
    for k, val in enumerate(pv):
        sel = p == val
        np.add.at(cnt[k], (vi[sel], ui[sel]), w_px)
    return dict(cnt=cnt, u0=u0, v0=v0, bin=bin_m, nu=nu, nv=nv,
                pv=pv, scale=scale)


def _src_uv(theta, src_xy):
    """局部系水源坐标 → 该域旋转 (u,v) 系（与 rot_bins 同一旋转）。"""
    th = math.radians(theta)
    return (src_xy[0] * math.cos(th) + src_xy[1] * math.sin(th),
            -src_xy[0] * math.sin(th) + src_xy[1] * math.cos(th))


# ---------------------------------------------------------------- #
# DP 切带（条件①控制目标函数）
# ---------------------------------------------------------------- #
def _row_prefix(F):
    """逐类行面积前缀和 (K, nv+1)，缓存于 F。"""
    if "csum" not in F:
        rs = F["cnt"].sum(axis=2)                    # (K, nv)
        csum = np.zeros((len(rs), F["nv"] + 1))
        np.cumsum(rs, axis=1, out=csum[:, 1:])
        F["csum"] = csum
    return F["csum"]


def band_cost(F, i0, i1, cfg: PlannerConfig):
    """带 [i0,i1) 的代价值：条件①=1 → 不纯度；=0 → 偏离均匀高度。"""
    c = _row_prefix(F)[:, i1] - _row_prefix(F)[:, i0]
    tot = float(c.sum())
    if tot < MIN_CELL_AREA_M2:
        return 1e15
    h = (i1 - i0) * F["bin"]
    if h > cfg.band_max_height_m or h < cfg.band_height_m[0]:
        return 1e15
    if cfg.priority_grouping:
        nz = np.nonzero(c > 0)[0]
        hi = int(nz[-1]) if len(nz) else 0
        return float(c[:hi].sum())
    # 几何均匀：代价 = 带高偏离目标值的程度
    return abs(h - cfg.band_max_height_m * 0.7)      # 目标带高 ~59 m


def dp_cuts_cfg(F, n_bands, cfg: PlannerConfig):
    """把带方向切成 n_bands 段使总代价最小；无解返回 None。"""
    nv = F["nv"]
    rs = np.diff(_row_prefix(F), axis=1)             # (K, nv) 行类面积
    nz = rs > 0
    # 逐行最高类序（K 类泛化）
    row_hi = np.where(nz.any(0), len(nz) - 1 - np.argmax(nz[::-1], axis=0), 0)
    chg = [i for i in range(1, nv) if row_hi[i] != row_hi[i - 1]]
    cands = sorted(set(list(range(0, nv, 3)) + chg + [nv]))
    M = len(cands)
    BIG = 1e15
    # 代价矩阵向量化（与 band_cost 同一 csum 口径）：
    # cmat[k,a,b] = 类 k 在 [cands[a], cands[b]) 的面积
    csum = _row_prefix(F)
    ca = csum[:, cands]                              # (K, M)
    cmat = ca[:, None, :] - ca[:, :, None]           # (K, M, M)
    cand_arr = np.asarray(cands)
    hgt = (cand_arr[None, :] - cand_arr[:, None]) * F["bin"]
    ok = ((cmat.sum(0) >= MIN_CELL_AREA_M2)
          & (hgt >= cfg.band_height_m[0]) & (hgt <= cfg.band_max_height_m))
    if cfg.priority_grouping:
        nzp = cmat > 0
        hi = np.where(nzp.any(0), len(ca) - 1 - np.argmax(nzp[::-1], axis=0), 0)
        kk = np.arange(len(ca))[:, None, None]
        imp = (cmat * (kk < hi[None])).sum(0)
        cost = np.where(ok, imp, BIG)
    else:
        cost = np.where(ok, np.abs(hgt - cfg.band_max_height_m * 0.7), BIG)
    # DP（对 a 向量化；argmin 首现 = 原严格 < 的最早 a，语义一致）
    dp = np.full((M, n_bands + 1), BIG)
    dp[0, 0] = 0.0
    pre = np.full((M, n_bands + 1), -1, dtype=np.int32)
    for k in range(1, n_bands + 1):
        prev = dp[:, k - 1]
        for b in range(1, M):
            cand = prev[:b] + cost[:b, b]
            j = int(np.argmin(cand))
            if cand[j] < BIG:
                dp[b, k] = cand[j]
                pre[b, k] = j
    if dp[M - 1, n_bands] >= BIG:
        return None
    cuts, b, k = [], M - 1, n_bands
    while k > 0:
        cuts.append((int(cand_arr[pre[b, k]]), int(cand_arr[b])))
        b, k = int(pre[b, k]), k - 1
    return list(reversed(cuts))


# ---------------------------------------------------------------- #
# 行向选择（条件③）
# ---------------------------------------------------------------- #
def _band_score(F, cuts, cfg: PlannerConfig) -> float:
    imp = sum(band_cost(F, i, j, cfg) for i, j in cuts)
    n_sec = sum(_count_sections(F, i, j, cfg) for i, j in cuts)
    return imp * 100 + n_sec * 0.1


def find_theta(domains, grid, cfg: PlannerConfig,
               ctx: Optional[_Context] = None):
    """逐域（或全场）选择行向 θ，写入 domain["theta_opt"]。"""
    if ctx is None:
        ctx = _Context(cfg, ZoneSolver(), None, None, None)

    def band_range(F):
        n_max = math.ceil(F["nv"] * F["bin"] / cfg.band_max_height_m)
        return range(max(1, n_max), max(1, n_max) + 4)

    if cfg.local_theta:
        for di, d in enumerate(domains):
            best = (1e15, cfg.thetas[0])
            for ti, theta in enumerate(cfg.thetas):
                ctx.check_cancel()
                F = rot_bins(d["mask"], grid.priority, grid.cell_m, theta, cfg.bin_m)
                if F is not None:
                    for nb in band_range(F):
                        cuts = dp_cuts_cfg(F, nb, cfg)
                        if cuts is None:
                            continue
                        sc = _band_score(F, cuts, cfg)
                        if sc < best[0]:
                            best = (sc, theta)
                ctx.report(0.05 + 0.20 * (di + (ti + 1) / len(cfg.thetas)) / len(domains),
                           f"选择行向：域 {di + 1}/{len(domains)}")
            d["theta_opt"] = best[1]
    else:
        best = (1e15, cfg.thetas[0])
        for ti, theta in enumerate(cfg.thetas):
            tot_sc = 0.0
            for d in domains:
                ctx.check_cancel()
                F = rot_bins(d["mask"], grid.priority, grid.cell_m, theta, cfg.bin_m)
                if F is None:
                    continue
                loc_best = 1e15
                for nb in band_range(F):
                    cuts = dp_cuts_cfg(F, nb, cfg)
                    if cuts is None:
                        continue
                    loc_best = min(loc_best, _band_score(F, cuts, cfg))
                tot_sc += loc_best
            ctx.report(0.05 + 0.20 * (ti + 1) / len(cfg.thetas), "选择全场统一行向")
            if tot_sc < best[0]:
                best = (tot_sc, theta)
        for d in domains:
            d["theta_opt"] = best[1]


def _count_sections(F, i0, i1, cfg: PlannerConfig):
    band_m2 = F["cnt"][:, i0:i1].sum()
    cn = (F["cnt"][:, i0:i1, :].sum(axis=(0, 1)) > 0).nonzero()[0]
    if len(cn) == 0:
        return 1
    bw = (cn.max() - cn.min() + 1) * F["bin"]
    return max(1, math.ceil(band_m2 / cfg.zone_cap_area_m2),
               math.ceil(bw / cfg.zone_width_m[1]))


def section_bounds(F, i0, i1, cfg: PlannerConfig):
    """带内等面积切段的列边界。"""
    band_m2 = F["cnt"][:, i0:i1].sum()
    cn = (F["cnt"][:, i0:i1, :].sum(axis=(0, 1)) > 0).nonzero()[0]
    if len(cn) == 0:
        return [0, F["nu"]]
    bw = (cn.max() - cn.min() + 1) * F["bin"]
    n_sec = max(1, math.ceil(band_m2 / cfg.zone_cap_area_m2),
                math.ceil(bw / cfg.zone_width_m[1]))
    col = F["cnt"][:, i0:i1, :].sum(axis=(0, 1))
    cum = np.cumsum(col)
    tot = cum[-1] if cum[-1] > 0 else 1
    bnds = [0]
    for s in range(1, n_sec):
        bnds.append(int(np.searchsorted(cum, tot * s / n_sec)) + 1)
    bnds.append(F["nu"])
    return bnds


def zone_polygon(F, i0, i1, u0, u1):
    """段 [u0,u1)×[i0,i1) 的像素足迹凸包（顶点量化到 2 m）。"""
    bin_m = F["bin"]
    vs = []
    for iu in range(u0, u1):
        col = F["cnt"][:, i0:i1, iu].sum(axis=0)
        rows = np.nonzero(col)[0]
        if len(rows) == 0:
            continue
        u = F["u0"] + (iu + 0.5) * bin_m
        vs.append((u, F["v0"] + (i0 + rows.min()) * bin_m,
                   F["v0"] + (i0 + rows.max() + 1) * bin_m))
    if len(vs) < 2:
        return None
    poly = [(u, lo) for u, lo, _h in vs] + \
           [(u, hi) for u, _l, hi in reversed(vs)]
    poly = sorted(set((round(u / 2) * 2.0, round(v / 2) * 2.0) for u, v in poly))
    return convex_hull(poly)


# ---------------------------------------------------------------- #
# 区查询（代理 / 精确）
# ---------------------------------------------------------------- #
def _hlo_exact(ctx: _Context, geom) -> float:
    """Hmin ≥ 阈值的 H_lo 二分（与 verify 同口径）。"""
    lo, hi = ctx.cfg.h_lo_bracket
    h, _censored = ctx.solver.min_inlet_head(geom, ctx.cfg.h_min_req_m, lo, hi,
                                             ctx.cfg.h_lo_iters)
    return h


def trust_surrogate(cfg: PlannerConfig, area_m2: float) -> bool:
    """hybrid 引擎下，这个面积的区是否交给代理模型。

    规格是否在训练域内由 resolve_engine 统一判断（整份规划同一种规格）；这里
    只看区的面积——训练集分区面积 0.51 ± 0.09 ha，碎片（小于下限）和过大的区
    （大于上限）都超出它学过的范围，改用小区求解器。
    """
    return cfg.trust_min_area_m2 <= area_m2 <= cfg.trust_max_area_m2


def _query_exact(ctx: _Context, poly, cands):
    """全部进口候选用小区求解器二分 H_lo，取最小；并列时取候选表中靠前的。

    候选按表序求解。设当前最优为 b：后来的候选若在 b + τ 的进口水头下最不利
    滴头仍到不了阈值，它的 H_lo 就一定高于 b（τ 是二分中点的最大偏差），直接
    淘汰，省掉整轮二分。淘汰只看"一定更差"，所以结果与逐个二分完全相同。
    """
    cfg, spec = ctx.cfg, ctx.cfg.spec
    lo, hi = cfg.h_lo_bracket
    req = cfg.h_min_req_m
    tau = (hi - lo) / 2.0 ** (cfg.h_lo_iters + 1)
    best = None
    for cid, mode, ix, y in cands:
        ctx.check_cancel()
        try:
            geom = build_zone(poly, y, mode, inlet_x=ix, spec=spec)
        except _SOLVE_ERRORS:
            continue
        eta = coverage_ratio(geom)
        if eta < cfg.eta_min:
            continue
        if best is not None and best[0] + tau < hi:
            try:
                pruned = ctx.solver.solve(geom, best[0] + tau).h_min < req
            except _SOLVE_ERRORS:
                pruned = False
            if pruned:
                ctx.n_pruned += 1
                continue
        try:
            hh = _hlo_exact(ctx, geom)
        except _SOLVE_ERRORS:
            continue
        if hh <= PRED_MAX_M and (best is None or hh < best[0]):
            best = (float(hh), cid, mode, ix, y, eta, "exact")
    return best


def query_zone(ctx: _Context, poly):
    """一个区多边形 → (H_lo, cid, mode, inlet_x, y_man, η, method) 或 None。"""
    cfg = ctx.cfg
    spec = cfg.spec
    a_poly = poly_area(poly)
    cands = inlet_candidates(poly, full=True)
    ctx.n_queries += 1
    ctx.n_cands += len(cands)
    use_exact = (cfg.engine == "exact" or ctx.surrogate is None
                 or (cfg.engine == "hybrid" and not trust_surrogate(cfg, a_poly)))
    if use_exact:
        ctx.n_exact += 1
        return _query_exact(ctx, poly, cands)

    rows, metas = feature_rows(poly, spec, cands)
    h = ctx.surrogate.predict_hlo(rows)
    if abs(spec.roughness - 140.0) > 1e-9:
        h = np.array([correct_roughness(v, spec.roughness, cfg.h_min_req_m)
                      for v in h])
    ctx.n_surrogate += 1
    best = None
    for (cid, mode, ix, y), hh in zip(metas, h):
        try:
            geom = build_zone(poly, y, mode, inlet_x=ix, spec=spec)
        except _SOLVE_ERRORS:
            continue
        eta = coverage_ratio(geom)
        if eta >= cfg.eta_min and hh <= PRED_MAX_M and (best is None or hh < best[0]):
            best = (float(hh), cid, mode, ix, y, eta, "surrogate")
    return best


# ---------------------------------------------------------------- #
# 带切分 → 段 → 区
# ---------------------------------------------------------------- #
def _star_main(cfg: PlannerConfig, d_main: float, q_flow: float):
    """评分用星形主管：各档里取损失 ≤ 预算的最小档，都超预算时取最末档实际值。"""
    hf_main, d_pipe = cfg.main_diameters[-1], cfg.main_diameters[-1]
    for dt in cfg.main_diameters:
        ht = hw_loss(d_main, q_flow, dt, cfg.spec.roughness)
        hf_main, d_pipe = ht, dt
        if ht <= cfg.main_loss_cap_m:
            break
    return hf_main, d_pipe


def build_zones(ctx: _Context, F, cuts, theta, src_uv, dom: int,
                ood: bool = False) -> List[PlannedZone]:
    """带切分 → 段 → 逐区查询、主管损耗与造价。

    段内所有进口候选 η<η_min 时沿 u 对半递归再试（碎片化域的稀疏段只有
    切小才能满足毛管覆盖），最小段宽 SPLIT_MIN_BINS 以下放弃并计入覆盖缺口。
    """
    cfg = ctx.cfg
    spec = cfg.spec
    zones: List[PlannedZone] = []
    n_est = sum(1 for _ in cuts)
    reported = 0.0                 # 进度只增不减

    def emit(bi, s, i0, i1, u0, u1):
        nonlocal reported
        if u1 <= u0:
            return
        ctx.check_cancel()
        # 空档切分：段矩形内 ≥SPLIT_MIN_BINS 的列/行空档会把像素足迹分成
        # 互不相连的块——先按列切，再按行切（每块独立成区，否则一个区跨
        # 空档取 hull，田面与模型失真）
        colmask = F["cnt"][:, i0:i1, u0:u1].sum(axis=(0, 1)) > 0
        nz = np.nonzero(colmask)[0]
        if len(nz) == 0:
            return
        split_u = [int(a) + 1 for a, b in zip(nz[:-1], nz[1:])
                   if b - a > SPLIT_MIN_BINS]
        if split_u:
            bounds = [u0] + [u0 + c for c in split_u] + [u1]
            for a, b in zip(bounds[:-1], bounds[1:]):
                emit(bi, s, i0, i1, a, b)
            return
        rowmask = F["cnt"][:, i0:i1, u0:u1].sum(axis=(1, 0)) > 0
        nzv = np.nonzero(rowmask)[0]
        split_v = [int(a) + 1 for a, b in zip(nzv[:-1], nzv[1:])
                   if b - a > SPLIT_MIN_BINS]
        if split_v:
            bounds = [i0] + [i0 + c for c in split_v] + [i1]
            for a, b in zip(bounds[:-1], bounds[1:]):
                emit(bi, s, a, b, u0, u1)
            return
        # 对角向分离兜底：像素尺度粗网格 8 连通分量——列/行切分够不到的
        # 斜向空档，按分量包围盒独立成区
        fine = F["cnt"][:, i0:i1, u0:u1].sum(axis=0) > 0
        step = max(1, int(round(F["scale"])))
        vv, uu = np.nonzero(fine)
        cg = np.zeros((fine.shape[0] // step + 2, fine.shape[1] // step + 2), bool)
        cg[vv // step, uu // step] = True
        lbl, n = ndimage.label(cg, structure=np.ones((3, 3), bool))
        if n > 1:
            comp = lbl[vv // step, uu // step]
            boxes = []
            for k in range(1, n + 1):
                sk = comp == k
                if sk.any():
                    boxes.append((int(vv[sk].min()), int(vv[sk].max()),
                                  int(uu[sk].min()), int(uu[sk].max())))
            # 仅当各分量包围盒两两不相交才按盒拆分；嵌套/交叠时矩形无法
            # 干净分离（按盒递归会死循环），罕见情形保留为单区
            disjoint = all(not (a[0] <= b[1] and b[0] <= a[1] and
                                a[2] <= b[3] and b[2] <= a[3])
                           for i, a in enumerate(boxes)
                           for b in boxes[i + 1:])
            if disjoint:
                for v0, v1, w0, w1 in boxes:
                    emit(bi, s, i0 + v0, i0 + v1 + 1, u0 + w0, u0 + w1 + 1)
                return
        poly = zone_polygon(F, i0, i1, u0, u1)
        if poly is None or len(poly) < 4:
            return
        c = F["cnt"][:, i0:i1, u0:u1]
        tot = c.sum()
        if tot < MIN_CELL_AREA_M2:
            return
        nz = np.nonzero(c.sum(axis=(1, 2)) > 0)[0]
        hi = int(nz[-1]) if len(nz) else 0
        label = int(F["pv"][hi])
        imp = float(c[:hi].sum()) / tot
        bq = query_zone(ctx, poly)
        if bq is None:
            if u1 - u0 >= SPLIT_MIN_BINS:
                mid = (u0 + u1) // 2
                emit(bi, s, i0, i1, u0, mid)
                emit(bi, s, i0, i1, mid, u1)
            return
        h_lo, cid, mode, ix, y, eta, method = bq
        ys_p = [p[1] for p in poly]
        y_mid = 0.5 * (min(ys_p) + max(ys_p))     # 支管中高（同进口候选）
        if ix is not None:
            inlet = (ix, y)
        else:
            # 端部进口：段边缘 + 支管中高（用 hull 首末顶点 y 会把进口甩到田块外）
            inlet = (F["u0"] + (u0 if cid == "endL" else u1) * F["bin"], y_mid)
        d_main = math.dist(src_uv, inlet) * cfg.main_route_factor
        area_m2 = tot
        q_flow = cfg.zone_flow(area_m2)
        hf_main, d_pipe = _star_main(cfg, d_main, q_flow)
        hf_over = bool(hf_main > cfg.main_loss_cap_m)
        h_eff = cfg.source_head_m - hf_main
        xs_p = [p[0] for p in poly]
        w_man = max(xs_p) - min(xs_p)
        man_len = w_man * (1.0 if "end" in cid else 0.5)
        cost_man = man_len * cfg.price(spec.submain_d_mm)
        cost_lat = area_m2 / spec.lateral_spacing * cfg.price(spec.lateral_d_mm)
        cost_main = d_main * cfg.price(d_pipe)
        cost = cost_man + cost_lat + cfg.valve_price + cost_main
        zones.append(PlannedZone(
            label=label, imp=round(imp, 4), eta=round(eta, 2),
            h_lo=round(h_lo, 2), h_eff_need=round(h_lo + hf_main, 2),
            hf_over=hf_over, feasible=bool(h_lo <= h_eff), inlet=cid,
            inlet_mode=mode, inlet_x=None if ix is None else float(ix),
            y_man=float(y), inlet_uv=(float(inlet[0]), float(inlet[1])),
            area_m2=float(area_m2), area_mu=round(area_m2 / MU, 1),
            q_m3s=float(q_flow), cost=float(round(cost)),
            cost_man=float(round(cost_man)), cost_lat=float(round(cost_lat)),
            cost_valve=float(cfg.valve_price), cost_main=float(round(cost_main)),
            theta=theta, band=bi, sec=s, dom=dom, ood=ood,
            u_range=(int(u0), int(u1)), v_range=(int(i0), int(i1)),
            polygon_uv=[(float(a), float(b)) for a, b in poly],
            d_main_m=float(d_main), hf_main=float(hf_main),
            d_main_mm=float(d_pipe), method=method))
        frac = ctx._dom_base + ctx._dom_span * len(zones) / max(n_est, 1)
        if frac > reported:
            reported = frac
            ctx.report(frac, f"域 {dom + 1}：已规划 {len(zones)} 个区")

    for bi, (i0, i1) in enumerate(cuts):
        bnds = section_bounds(F, i0, i1, cfg)
        n_est += len(bnds) - 2
        for s in range(len(bnds) - 1):
            emit(bi, s, i0, i1, bnds[s], min(bnds[s + 1], F["nu"]))
    return zones


def make_score(cfg: PlannerConfig, infeasible: int, imp: float, n_zones: int,
               cost: float, h_req: float):
    """评分元组（条件④控制区数是否进评分）。"""
    items = [infeasible]
    items.append(round(imp, 4) if cfg.priority_grouping else round(imp * 0.1, 4))
    if cfg.minimize_zones:
        items.append(n_zones)
    items.extend([round(cost), round(h_req, 2)])
    return tuple(items)


def _area_weighted_imp(zones: Sequence[PlannedZone]) -> float:
    return (sum(z.imp * z.area_mu for z in zones)
            / max(sum(z.area_mu for z in zones), 0.01))


def evaluate_domain(domain, grid: PriorityGrid, src_xy, ctx: _Context,
                    dom: Optional[int] = None):
    """评估一个域：在各带数方案里取评分最优者。"""
    cfg = ctx.cfg
    theta = domain["theta_opt"]
    F = rot_bins(domain["mask"], grid.priority, grid.cell_m, theta, cfg.bin_m)
    if F is None:
        return None
    src_uv = _src_uv(theta, src_xy)
    n_max = math.ceil(F["nv"] * F["bin"] / cfg.band_max_height_m)
    band_options = list(range(max(1, n_max), max(1, n_max) + 4))
    best_result = None
    for nb_i, nb in enumerate(band_options):
        ctx.check_cancel()
        cuts = dp_cuts_cfg(F, nb, cfg)
        if cuts is None:
            continue
        ctx._dom_base = 0.25 + 0.70 * (ctx._dom_index + nb_i / len(band_options)) / max(ctx._dom_total, 1)
        ctx._dom_span = 0.70 / max(ctx._dom_total, 1) / len(band_options)
        zones = build_zones(ctx, F, cuts, theta, src_uv, dom, ood=False)
        if not zones:
            continue
        total_imp = _area_weighted_imp(zones)
        h_req = max(z.h_eff_need for z in zones)
        infeasible = sum(1 for z in zones if not z.feasible)
        cost_total = sum(z.cost for z in zones)
        score = make_score(cfg, infeasible, total_imp, len(zones), cost_total, h_req)
        res = (score, dict(zones=zones, theta=theta, n_bands=nb,
                           imp_frac=total_imp, h_req=h_req, n_zones=len(zones),
                           infeasible=infeasible, cost=cost_total, fallback=False))
        if best_result is None or res[0] < best_result[0]:
            best_result = res
    if best_result is None:
        # 回退：DP 对任何带数无解（如旋转后域高 < 带高下界）→ 整域单带切段。
        # 区几何可能落在代理训练箱外（ood=True），由 verify 真值终审兜底，
        # 不再静默丢弃造成覆盖缺口。
        ctx._dom_base = 0.25 + 0.70 * (ctx._dom_index + 1) / max(ctx._dom_total, 1)
        ctx._dom_span = 0.0
        zones = build_zones(ctx, F, [(0, F["nv"])], theta, src_uv, dom, ood=True)
        if zones:
            total_imp = _area_weighted_imp(zones)
            h_req = max(z.h_eff_need for z in zones)
            infeasible = sum(1 for z in zones if not z.feasible)
            cost_total = sum(z.cost for z in zones)
            score = make_score(cfg, infeasible, total_imp, len(zones),
                               cost_total, h_req)
            best_result = (score, dict(zones=zones, theta=theta, n_bands=1,
                                       imp_frac=total_imp, h_req=h_req,
                                       n_zones=len(zones), infeasible=infeasible,
                                       cost=cost_total, fallback=True))
    return best_result[1] if best_result else None


def _fill_geometry(result: PlanResult) -> None:
    """按 build_zone 补齐各区的支管端点 / 引水管长 / 滴头数，并换算到局部系。"""
    spec = result.config.spec
    for z in result.zones:
        try:
            geom = build_zone(z.polygon_uv, z.y_man, z.inlet_mode,
                              inlet_x=z.inlet_x, spec=spec)
            z.submain_x0 = float(geom.x_nodes[0])
            z.submain_x1 = float(geom.x_nodes[-1])
            z.main_len = float(geom.main_len)
            z.n_emitters = int(geom.n_emitters)
            z.inlet_point_uv = z.inlet_point_of(geom)
        except (ValueError, ZeroDivisionError, FloatingPointError):
            pass
        z.to_local()


# ---------------------------------------------------------------- #
# 主入口
# ---------------------------------------------------------------- #
def resolve_engine(config: PlannerConfig,
                   surrogate: Optional[NumpySurrogate] = None):
    """确定实际使用的求解引擎。

    规格超出代理训练域、或代理模型不可用时整份规划改为精确求解（小区求解器）。
    返回 (生效配置, 代理或 None, 提示列表)；不修改传入的 config。
    """
    cfg = dataclasses.replace(config)
    notes: List[str] = []
    if cfg.engine != "exact":
        if surrogate is None:
            surrogate = load_surrogate()      # 包内模型；缺失时返回 None
        ok, reasons = in_domain(cfg.spec)
        if not ok:
            cfg.engine = "exact"
            notes.append("规格超出代理模型适用域，整份规划改用小区求解器（较慢）："
                         + "；".join(reasons))
        elif surrogate is None:
            cfg.engine = "exact"
            notes.append("代理模型不可用，整份规划改用小区求解器")
    if cfg.engine == "exact":
        surrogate = None
    return cfg, surrogate, notes


def plan(grid: PriorityGrid, config: Optional[PlannerConfig] = None,
         source_xy: Optional[Sequence[float]] = None, tag: str = "plan",
         progress: Optional[ProgressFn] = None,
         cancel: Optional[CancelFn] = None,
         solver: Optional[ZoneSolver] = None,
         surrogate: Optional[NumpySurrogate] = None) -> PlanResult:
    """运行分区规划。

    source_xy 为网格局部坐标系的水源坐标（见 PriorityGrid）；缺省为田块
    下缘中点。surrogate 缺省时自动加载包内模型；规格超出代理训练域、或
    代理模型不可用时，整份规划改为精确求解并记入 result.notes。
    """
    t0 = time.perf_counter()
    errs = (config or PlannerConfig()).validate()
    if errs:
        raise ValueError("规划配置非法：" + "；".join(errs))
    cfg, surrogate, notes = resolve_engine(config or PlannerConfig(), surrogate)
    solver = solver or ZoneSolver()
    ctx = _Context(cfg, solver, surrogate, progress, cancel)

    if not (grid.priority[grid.mask] > 0).any():
        raise ValueError("分析网格中没有带优先度类标签（> 0）的格元")

    if source_xy is None:
        source_xy = grid.default_source()
    source_xy = (float(source_xy[0]), float(source_xy[1]))

    ctx.report(0.0, "分割优先度连通域")
    domains = segment_domains(grid, cfg)
    ctx.check_cancel()
    find_theta(domains, grid, cfg, ctx)
    ctx.check_cancel()

    all_zones: List[PlannedZone] = []
    domain_summaries: List[DomainSummary] = []
    uncovered: List[dict] = []
    ctx._dom_total = len(domains)
    for di, d in enumerate(domains):
        ctx._dom_index = di
        res = evaluate_domain(d, grid, source_xy, ctx, dom=di)
        if res:
            domain_summaries.append(DomainSummary(
                label=int(d["label"]), theta=float(res["theta"]),
                n_zones=int(res["n_zones"]), imp_frac=round(res["imp_frac"], 4),
                h_req=round(res["h_req"], 2),
                fallback=bool(res.get("fallback", False)),
                area_m2=float(d["area_m2"])))
            all_zones.extend(res["zones"])
        else:
            uncovered.append(dict(label=int(d["label"]),
                                  area_mu=round(d["area_m2"] / MU, 2),
                                  theta=d["theta_opt"]))
    ctx.check_cancel()

    total_imp = _area_weighted_imp(all_zones)
    h_req = max((z.h_eff_need for z in all_zones), default=UNREACHABLE_H_REQ)
    infeasible = sum(1 for z in all_zones if not z.feasible)
    cost = sum(z.cost for z in all_zones)
    total_m2 = grid.area_m2
    covered_m2 = sum(z.area_mu for z in all_zones) * MU
    coverage = min(1.0, covered_m2 / max(total_m2, 1e-9))   # 区面积按 0.1 亩取整，可能略超
    result = PlanResult(
        tag=tag, config=cfg, engine=cfg.engine, notes=notes,
        n_domains=len(domain_summaries), n_zones=len(all_zones),
        imp_frac=round(total_imp, 4), h_req=round(h_req, 2),
        infeasible=int(infeasible), cost=float(round(cost)),
        coverage=round(coverage, 4),
        seconds=time.perf_counter() - t0,
        thetas=[d.theta for d in domain_summaries], zones=all_zones,
        domain_summaries=domain_summaries, uncovered_domains=uncovered,
        source_xy=source_xy, cell_m=grid.cell_m,
        origin_xy=(grid.origin_x, grid.origin_y),
        n_queries=ctx.n_queries, n_cands=ctx.n_cands, n_solves=solver.n_solves,
        n_pruned=ctx.n_pruned)
    _fill_geometry(result)
    ctx.report(1.0, "规划完成")
    return result


# ---------------------------------------------------------------- #
# 真值终审
# ---------------------------------------------------------------- #
def verify(result: PlanResult,
           progress: Optional[ProgressFn] = None,
           cancel: Optional[CancelFn] = None,
           solver: Optional[ZoneSolver] = None,
           hf_main: Optional[Sequence[float]] = None) -> VerifyResult:
    """逐区用解析求解器二分 H_lo，复核规划口径与可行性；并算可用水头下的 CU。

    hf_main 给定时用它作为各区主管损失（如树状主管的结果），否则沿用
    规划时的星形估算。结果写回 result.zones 的 *_exact / cu / q_lph 字段。
    规划时已经用小区求解器二分过的区（method == "exact"）不再重复二分。
    """
    t0 = time.perf_counter()
    cfg = result.config
    spec = cfg.spec
    solver = solver or ZoneSolver()
    lo, hi = cfg.h_lo_bracket
    zones = result.zones
    diffs: List[float] = []
    flips = 0
    n_skipped = 0
    for zi, z in enumerate(zones):
        if cancel is not None and cancel():
            raise ZoningCancelled("复核已取消")
        try:
            geom = build_zone(z.polygon_uv, z.y_man, z.inlet_mode,
                              inlet_x=z.inlet_x, spec=spec)
            if z.method == "exact":
                h_true = float(z.h_lo)        # 规划时已按同一区间、同一次数二分过
            else:
                h_true, _censored = solver.min_inlet_head(
                    geom, cfg.h_min_req_m, lo, hi, cfg.h_lo_iters)
        except _SOLVE_ERRORS:
            n_skipped += 1
            continue
        z.submain_x0 = float(geom.x_nodes[0])
        z.submain_x1 = float(geom.x_nodes[-1])
        z.main_len = float(geom.main_len)
        z.n_emitters = int(geom.n_emitters)
        loss = float(hf_main[zi]) if hf_main is not None else z.hf_main
        z.hf_main_mst = loss if hf_main is not None else None
        z.h_lo_exact = round(float(h_true), 2)
        z.feasible_exact = bool(h_true + loss <= cfg.source_head_m)
        if z.feasible_exact != z.feasible and hf_main is None:
            flips += 1
        h_eff = cfg.source_head_m - loss
        if h_eff > 0:
            sol: ZoneSolution = solver.solve(geom, h_eff)
            z.cu = round(float(sol.cu), 1)
            z.q_lph = round(float(sol.q_m3s * 3.6e6), 1)
            z.h_min_exact = round(float(sol.h_min), 2)
        else:
            z.cu = None
            z.q_lph = 0.0
            z.h_min_exact = None
        diffs.append(z.h_lo_exact - z.h_lo)
        if progress is not None:
            progress((zi + 1) / len(zones),
                     f"精确复核：区 {zi + 1}/{len(zones)}  H_lo={z.h_lo_exact:.2f} m")
    arr = np.abs(diffs)
    res = VerifyResult(
        n=len(diffs), n_skipped=n_skipped,
        mae=float(arr.mean()) if len(arr) else None,
        p95=float(np.percentile(arr, 95)) if len(arr) else None,
        max=float(arr.max()) if len(arr) else None,
        bias=float(np.mean(diffs)) if diffs else None,
        flips=flips, seconds=time.perf_counter() - t0)
    result.verified = True
    result.seconds_verify = res.seconds
    result.n_solves += solver.n_solves
    return res


# ---------------------------------------------------------------- #
# 树状主管
# ---------------------------------------------------------------- #
def design_mainline(result: PlanResult, optimal: bool = True,
                    hf_cap: Optional[float] = None,
                    route: Optional[float] = None,
                    diameters: Optional[Sequence[float]] = None,
                    price: Optional[Dict[float, float]] = None,
                    traversable=None,
                    avoid: bool = True,
                    clearance: Optional[float] = None) -> MainlineDesign:
    """对规划结果的全部进水口设计树状主管（局部坐标系）。

    进水口重合的分区共用一个树节点（同点接驳、流量取最大），树边与 hf
    按唯一进水口计；各分区的 hf_main_mst 仍逐一填写。树节点取各分区阀门
    的上游点。

    avoid=True 时每条树边先绕开全部分区的支管 / 竖引水管 / 阀门短管布线
    （间距 clearance），用布线后的实际长度选径与计价，折线记在
    MainlineEdge.path（空列表 = 整条边已在其他树边上，不必落图）；绕不开的
    边记为 blocked（落图时应跳过并提示）。子边按子树最大流量从大到小布线，
    共用的干管段归流量大的边所有（n_trunk_undersized 是兜底诊断：从三通接出
    却比所接干管粗的树边数）。
    """
    cfg = result.config
    hf_cap = cfg.main_loss_cap_m if hf_cap is None else hf_cap
    route = cfg.main_route_factor if route is None else route
    price = cfg.pipe_price if price is None else price
    clearance = DEFAULT_CLEARANCE_M if clearance is None else clearance
    if not result.zones:
        raise ValueError("规划结果中没有分区，无法设计主管")
    if any(z.inlet_point_xy is None for z in result.zones):
        raise ValueError("分区尚未换算到局部坐标系（应由 plan() 生成）")
    pts = np.array([z.valve_points_xy(cfg.spec)[0] for z in result.zones], float)
    flows = np.array([z.q_m3s for z in result.zones], float)
    _, first = np.unique(pts.round(6), axis=0, return_index=True)
    uniq_idx = np.sort(first)
    # 同点进水口：把它们合并成一个节点（流量取最大，轮灌口径）
    key = {}
    inlet_xy, inlet_flow, members = [], [], []
    for i in uniq_idx:
        key[tuple(pts[i].round(6))] = len(inlet_xy)
        inlet_xy.append(pts[i])
        inlet_flow.append(0.0)
        members.append([])
    for i, p in enumerate(pts):
        k = key[tuple(p.round(6))]
        inlet_flow[k] = max(inlet_flow[k], flows[i])
        members[k].append(i)
    src = np.asarray(result.source_xy, float)
    nodes = np.vstack([src[None, :], np.asarray(inlet_xy, float)])
    tree_parent, edge_lengths, routes = None, None, None
    if avoid:
        obstacles = np.asarray([s for z in result.zones
                                for s in z.hardware_xy(cfg.spec)], float)
        tree_parent = mst_parents(nodes, root=0)
        bfs = _bfs_order(tree_parent)
        sub_flow = _downstream_max(np.asarray([0.0] + list(inlet_flow)), tree_parent, bfs)
        routes = route_tree(nodes, tree_parent, route_order(tree_parent, bfs, sub_flow),
                            obstacles, clearance)
        edge_lengths = {(int(tree_parent[j]), j): r["length"]
                        for j, r in routes.items() if r["path"] is not None}
    fn = design_tree_optimal if optimal else design_tree
    design = fn(inlet_xy, inlet_flow, src, hf_cap=hf_cap, route=route,
                diameters=diameters, price=price,
                roughness=cfg.spec.roughness, traversable=traversable,
                parent=tree_parent, edge_lengths=edge_lengths)
    if routes:
        by_child = {int(e.child): e for e in design.edges}
        for e in design.edges:
            r = routes.get(int(e.child))
            if r is None:
                continue
            e.path = r["draw"] if r["draw"] is not None else []
            e.blocked = r["path"] is None
        straight = np.hypot(*(nodes[1:].T - nodes[tree_parent[1:]].T))
        design.n_detour = int(sum(1 for j, r in routes.items()
                                  if r["path"] is not None
                                  and r["length"] > straight[j - 1] + 1e-6))
        design.n_blocked = int(sum(1 for r in routes.values() if r["path"] is None))
        # 从三通接出、管径却比所接干管大的树边：那段干管是按小流量选的径，
        # 实际损失会略高于设计值（route_order 已让流量大的子边先布，这里只是兜底诊断）
        design.n_trunk_undersized = int(sum(
            1 for j, r in routes.items()
            if j in by_child and r.get("host") in by_child
            and by_child[j].d_mm > by_child[r["host"]].d_mm))
    for k, idxs in enumerate(members):
        for i in idxs:
            result.zones[i].hf_main_mst = float(design.hf[k])
    result.mainline = design
    result.mainline_members = members
    return design


def zone_head_demand(result: PlanResult) -> Tuple[float, int]:
    """(全场所需水源水头, 水头不足的分区数)——精确复核与树状主管优先。

    分区口径：H_lo 取精确复核值（若有），主管损失取树状主管结果（若有）。
    """
    needs = []
    for z in result.zones:
        h = z.h_lo_exact if z.h_lo_exact is not None else z.h_lo
        loss = z.hf_main_mst if z.hf_main_mst is not None else z.hf_main
        needs.append(h + loss)
    n_short = sum(1 for n in needs if n > result.config.source_head_m + 1e-9)
    return (max(needs) if needs else UNREACHABLE_H_REQ), n_short


def zone_costs(result: PlanResult) -> dict:
    """分区材料造价汇总（元）：支管 + 毛管 + 阀门 + 主管（树状优先）。"""
    man = sum(z.cost_man for z in result.zones)
    lat = sum(z.cost_lat for z in result.zones)
    val = sum(z.cost_valve for z in result.zones)
    if result.mainline is not None:
        main = result.mainline.cost
    else:
        main = sum(z.cost_main for z in result.zones)
    return dict(submain=man, lateral=lat, valve=val, mainline=main,
                total=man + lat + val + main)


def required_head(result: PlanResult, exact: bool = True) -> float:
    """全场所需水源水头：max(分区 H_lo + 主管损失)。"""
    def one(z: PlannedZone) -> float:
        h = z.h_lo_exact if (exact and z.h_lo_exact is not None) else z.h_lo
        loss = z.hf_main_mst if z.hf_main_mst is not None else z.hf_main
        return h + loss
    return max((one(z) for z in result.zones), default=UNREACHABLE_H_REQ)


__all__ = [
    "ENGINES", "PriorityGrid", "PlannerConfig", "PlannedZone", "PlanResult",
    "DomainSummary", "VerifyResult", "plan", "verify", "design_mainline",
    "zone_costs", "zone_head_demand", "required_head", "query_zone",
    "build_zones", "segment_domains", "find_theta", "evaluate_domain",
    "rot_bins", "dp_cuts_cfg", "section_bounds", "zone_polygon", "make_score",
    "star_design", "resolve_engine", "trust_surrogate",
]
