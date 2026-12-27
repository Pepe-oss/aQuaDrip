# -*- coding: utf-8 -*-
"""分区水力代理（纯 numpy 推理）与适用域判定。

移植自 LateralML（论文《分区代理计划》配套代码）planner/zone_surrogate.py
（特征列序不变）、surrogate_np.py（MLP 39→256→256→256→4，SiLU）与模型权重
zone_surrogate.npz（由 torch 检查点导出）。输入：形状描述子 30 维 + 规格
无量纲组 6 维 + 进口编码 3 维；输出头 0 = 最小进口水头 H_lo（Hmin≥8 m 口径），
头 2 = 流量帽水头 H_cap（未在插件中使用）。

代理只在训练域内可信：毛管间距 = 滴头间距 ∈ {0.25, 0.30, 0.40} m、
x ∈ {0.5, 0.15}、额定流量 1.4–3.2 L/h、毛管 Φ16/20、支管 Φ63–110、平地。
域外实测偏差：Φ12 毛管 −0.95 m、C=130 −0.24 m、垄作布置 MAE 0.30 m。
"""

from __future__ import annotations

import math
import os
from typing import List, Optional, Sequence, Tuple

import numpy as np

from .geometry import MU, col_spans, poly_area, row_span
from .solver import ZoneSpec, inlet_candidates, inlet_xfrac

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "data", "zone_surrogate.npz")
H_CENSOR = 18.5          # 训练标签截尾值（>17.9 记为截尾）
PRED_MAX_M = 25.0        # 规划器接受的预测上限（超过视为该候选不可用）

N_SHAPE_FEAT = 30        # 8 宽(7 分位 + 支管处) + 15 长分位 + 7 全局
N_SPEC_FEAT = 6          # log s, x, log q, log D_lat, log D_man, log A
N_INLET_FEAT = 3         # x_frac, y_frac, mode 独热
N_FEATURES = N_SHAPE_FEAT + N_SPEC_FEAT + N_INLET_FEAT

_Y_QUANT = (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8)
_L_QUANT = (0.1, 0.25, 0.5, 0.75, 0.9)

# 训练网格
TRAIN_SPACING_M = (0.25, 0.30, 0.40)
TRAIN_EMITTER_X = (0.5, 0.15)
TRAIN_Q_LPH = (1.4, 3.2)
TRAIN_LATERAL_D_MM = (16.0, 20.0)
TRAIN_SUBMAIN_D_MM = (63.0, 75.0, 90.0, 110.0)
TRAIN_ROUGHNESS = (120.0, 150.0)
REF_ROUGHNESS = 140.0
HW_EXP = 1.852


def shape_features(poly, y_frac: float) -> List[float]:
    """(多边形, 支管高度分位) → 30 维几何描述子。

    y 剖面行宽（H_lo 主导量）+ 该高度列毛管长分布 + 全局量 + η。
    连续量（米），与毛管间距无关；列数由规格换算进规格特征。
    """
    ys = [p[1] for p in poly]
    y_lo, y_hi = min(ys), max(ys)
    H = y_hi - y_lo
    y_man = y_lo + y_frac * H

    widths = []
    for q in _Y_QUANT:
        rs = row_span(poly, y_lo + q * H)
        widths.append(0.0 if rs is None else rs[1] - rs[0])
    sp = row_span(poly, y_man)
    w_man = 0.0 if sp is None else sp[1] - sp[0]

    # 列毛管长（连续切割，步长 0.3 m 网格近似分位数）
    ups, dns, spans = [], [], []
    if sp is not None:
        k0 = math.ceil(sp[0] / 0.3)
        k1 = math.floor(sp[1] / 0.3)
        lo, hi, ok = col_spans(poly, 0.3 * np.arange(k0, k1 + 1))
        b = hi[ok] - y_man                        # 支管线以上的毛管长
        a = y_man - lo[ok]                        # 支管线以下
        ups = b[b >= 0.3]
        dns = a[a >= 0.3]
        spans = hi[ok] - lo[ok]

    def q_of(arr):
        if len(arr) == 0:
            return [0.0] * len(_L_QUANT)
        return [float(np.quantile(arr, q)) for q in _L_QUANT]

    covered = 0.0
    for v in spans.tolist():                    # 逐项累加（与原实现同序；不用 sum()——
        covered += v                            # 3.12 起它对 float 做补偿求和，末位会不同）
    covered *= 0.3
    area = poly_area(poly)
    xs = [p[0] for p in poly]
    bbox_w = max(xs) - min(xs)
    return (widths + [w_man]
            + q_of(ups) + q_of(dns) + q_of(spans)
            + [len(spans), area / 1e4, H, bbox_w,
               area / max(bbox_w * H, 1e-9), len(poly),
               covered / max(area, 1e-9)])


def spec_features(s_lat, emit_x, emit_q, lat_d, man_d, area_mu) -> List[float]:
    """规格无量纲组 [log s, x, log q, log D_lat, log D_man, log A(亩)]。"""
    return [math.log(s_lat), emit_x, math.log(emit_q),
            math.log(lat_d), math.log(man_d), math.log(area_mu)]


def feature_rows(poly, spec: ZoneSpec, cands=None):
    """一个（凸多边形, 规格）→ (特征行, 进口候选元数据)。与训练侧同口径。

    cands 给定时直接用它作进口候选（inlet_candidates(poly, full=True) 的结果），
    规划器对同一个多边形已经算过候选表时避免重复计算。
    """
    ys = [p[1] for p in poly]
    a_poly = poly_area(poly)
    sf = spec_features(spec.lateral_spacing, spec.emitter_x,
                       spec.emitter_q_lph, spec.lateral_d_mm,
                       spec.submain_d_mm, 8.0)
    sf[5] = math.log(max(a_poly / MU, 0.5))
    rows, metas = [], []
    for cid, mode, ix, y in (inlet_candidates(poly, full=True) if cands is None else cands):
        yf = (y - min(ys)) / max(max(ys) - min(ys), 1e-9)
        xf = inlet_xfrac(cid)
        rows.append(shape_features(poly, yf) + sf
                    + [xf, yf, 0.0 if "end" in cid else 1.0])
        metas.append((cid, mode, ix, y))
    return rows, metas


class NumpySurrogate:
    """分区代理的 numpy 推理（无 torch 依赖）。"""

    def __init__(self, path: Optional[str] = None):
        path = MODEL_PATH if path is None else path
        if not os.path.exists(path):
            raise FileNotFoundError(f"未找到代理模型文件：{path}")
        self.path = path
        with np.load(path) as z:
            self.mu = z["mu"].astype(np.float32)
            self.sd = z["sd"].astype(np.float32)
            self.W = [np.asarray(z[f"W{i}"], np.float32) for i in range(4)]
            self.b = [np.asarray(z[f"b{i}"], np.float32) for i in range(4)]
        if self.mu.shape[0] != N_FEATURES or self.W[0].shape[1] != N_FEATURES:
            raise ValueError("代理模型特征维度与代码不一致")

    @staticmethod
    def _silu(x):
        return x * 0.5 * (1.0 + np.tanh(0.5 * x))   # 稳定 sigmoid

    def predict(self, x):
        """原始 4 头输出 [H_lo, 截尾标志, H_cap, 截尾标志]（后两头未训练）。"""
        h = (np.asarray(x, np.float32) - self.mu) / self.sd
        for i in range(4):
            h = h @ self.W[i].T + self.b[i]
            if i < 3:
                h = self._silu(h)
        return h

    def predict_hlo(self, rows) -> np.ndarray:
        """逐行预测最小进口水头 H_lo（m）。"""
        return self.predict(rows)[:, 0].astype(np.float64)


def load_surrogate(path: Optional[str] = None) -> Optional[NumpySurrogate]:
    """加载包内代理模型；文件缺失或损坏时返回 None（调用方退化为精确求解）。"""
    try:
        return NumpySurrogate(path)
    except (OSError, ValueError, KeyError):
        return None


def _near(v: float, targets: Sequence[float], tol: float) -> bool:
    return any(abs(v - t) <= tol for t in targets)


def in_domain(spec: ZoneSpec) -> Tuple[bool, List[str]]:
    """规格是否落在代理训练域内。返回 (是否域内, 域外原因列表)。"""
    reasons: List[str] = []
    if abs(spec.lateral_spacing - spec.emitter_spacing) > 1e-9:
        reasons.append(f"毛管间距 {spec.lateral_spacing:g} m ≠ 滴头间距 "
                       f"{spec.emitter_spacing:g} m（代理只学过等距布置）")
    elif not _near(spec.lateral_spacing, TRAIN_SPACING_M, 1e-3):
        reasons.append(f"毛管间距 {spec.lateral_spacing:g} m 不在训练网格 "
                       "{{{', '.join(f'{s:g}' for s in TRAIN_SPACING_M)}}} m 内")
    if not _near(spec.emitter_x, TRAIN_EMITTER_X, 1e-3):
        reasons.append(f"流态指数 x={spec.emitter_x:g} 不在训练值 "
                       "{{0.5, 0.15}} 内（压力补偿滴头须精确求解）")
    if not (TRAIN_Q_LPH[0] - 1e-9 <= spec.emitter_q_lph <= TRAIN_Q_LPH[1] + 1e-9):
        reasons.append(f"额定滴头流量 {spec.emitter_q_lph:g} L/h 不在 "
                       f"{TRAIN_Q_LPH[0]:g}–{TRAIN_Q_LPH[1]:g} L/h 内")
    if not _near(spec.lateral_d_mm, TRAIN_LATERAL_D_MM, 0.5):
        reasons.append(f"毛管 Φ{spec.lateral_d_mm:g} 不在训练值 "
                       "{{16, 20}} 内")
    if not _near(spec.submain_d_mm, TRAIN_SUBMAIN_D_MM, 0.5):
        reasons.append(f"支管 Φ{spec.submain_d_mm:g} 不在训练值 "
                       "{{63, 75, 90, 110}} 内")
    if not (TRAIN_ROUGHNESS[0] <= spec.roughness <= TRAIN_ROUGHNESS[1]):
        reasons.append(f"糙率 C={spec.roughness:g} 超出 "
                       f"{TRAIN_ROUGHNESS[0]:g}–{TRAIN_ROUGHNESS[1]:g}"
                       f"（代理按 C={REF_ROUGHNESS:g} 训练）")
    return (not reasons), reasons


def roughness_factor(roughness: float) -> float:
    """糙度修正系数 (140/C)^1.852（沿程损失与 C^-1.852 成正比）。"""
    return (REF_ROUGHNESS / roughness) ** HW_EXP


def correct_roughness(h_lo: float, roughness: float,
                      h_min_req: float = 8.0) -> float:
    """把 C=140 口径的代理预测换算到实际糙率：只缩放阈值以上的损失部分。"""
    if abs(roughness - REF_ROUGHNESS) <= 1e-9:
        return float(h_lo)
    return float(h_min_req + (h_lo - h_min_req) * roughness_factor(roughness))
