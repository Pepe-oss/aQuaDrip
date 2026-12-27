# -*- coding: utf-8 -*-
"""分区规划用平面几何工具。

移植自 LateralML（论文《分区代理计划》配套代码）planner/zone_irregular.py，
数值口径不变。多边形一律为顶点列表 [(x, y), ...]，坐标单位为米。
"""

import math
from typing import Iterable, List, Sequence, Tuple

import numpy as np

# 亩 → 平方米（规划器沿用的换算）
MU = 666.67


def col_span(poly: Sequence[Sequence[float]], x: float):
    """竖直线 x 与多边形的交段 (y_lo, y_hi)；无交返回 None。

    凸多边形下交点恰两个；x 恰在顶点上时相邻边给出同一 y（去重后仍对）。
    """
    ys = []
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        if abs(x1 - x0) < 1e-12:
            continue                      # 竖直边：由相邻边覆盖
        if min(x0, x1) - 1e-9 <= x <= max(x0, x1) + 1e-9:
            t = (x - x0) / (x1 - x0)
            ys.append(y0 + t * (y1 - y0))
    if len(ys) < 2:
        return None
    return min(ys), max(ys)


def row_span(poly: Sequence[Sequence[float]], y: float):
    """水平线 y 与多边形的交段 (x_lo, x_hi)；无交返回 None。"""
    xs = []
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        if abs(y1 - y0) < 1e-12:
            continue
        if min(y0, y1) - 1e-9 <= y <= max(y0, y1) + 1e-9:
            t = (y - y0) / (y1 - y0)
            xs.append(x0 + t * (x1 - x0))
    if len(xs) < 2:
        return None
    return min(xs), max(xs)


def col_spans(poly: Sequence[Sequence[float]], xs) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """多条竖直线与多边形的交段——col_span 的向量化版，逐位一致。

    xs (n,) → (y_lo, y_hi, ok)：ok[i] 为 False 表示该处无交（col_span 返回 None）。
    build_zone / shape_features 对一个多边形的几百列逐一求交段，逐列调用纯 Python 的
    col_span 是规划耗时的大头；这里把各边的插值一次性算成 (边数 × 列数) 的矩阵。
    """
    p = np.asarray(poly, float)
    q = np.roll(p, -1, axis=0)
    x0, y0, x1, y1 = p[:, 0], p[:, 1], q[:, 0], q[:, 1]
    keep = np.abs(x1 - x0) >= 1e-12                      # 竖直边：由相邻边覆盖
    x0, y0, x1, y1 = x0[keep], y0[keep], x1[keep], y1[keep]
    X = np.asarray(xs, float)[:, None]                   # (n, 1) 对 (边数,) 广播
    inside = (X >= np.minimum(x0, x1) - 1e-9) & (X <= np.maximum(x0, x1) + 1e-9)
    Y = y0 + ((X - x0) / (x1 - x0)) * (y1 - y0)
    ok = inside.sum(axis=1) >= 2
    y_lo = np.full(len(ok), np.nan)
    y_hi = np.full(len(ok), np.nan)
    if ok.any():
        ym = np.where(inside[ok], Y[ok], np.nan)
        y_lo[ok] = np.nanmin(ym, axis=1)
        y_hi[ok] = np.nanmax(ym, axis=1)
    return y_lo, y_hi, ok


def poly_area(poly: Sequence[Sequence[float]]) -> float:
    """鞋带公式面积（m²）。"""
    p = np.asarray(poly, float)
    x, y = p[:, 0], p[:, 1]
    return float(abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))) / 2.0)


def convex_hull(pts: Iterable[Sequence[float]]) -> List[Tuple[float, float]]:
    """Andrew 单调链凸包（保证随机形状严格凸）。"""
    pts = sorted(set(map(tuple, np.round(np.asarray(pts, float), 6))))

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def random_convex(rng, n_v: int = 8, area_m2: float = 8 * MU):
    """随机凸多边形（极角排序 + 半径扰动 + 凸包），面积缩放到目标。"""
    ang = np.sort(rng.uniform(0, 2 * np.pi, n_v))
    rad = 1.0 + rng.uniform(-0.35, 0.35, n_v)
    r0 = math.sqrt(area_m2 / math.pi / 0.78)   # 0.78：多边形/外接椭圆面积比经验
    pts = convex_hull([(r0 * rad[i] * math.cos(a), r0 * rad[i] * math.sin(a))
                       for i, a in enumerate(ang)])
    s = math.sqrt(area_m2 / poly_area(pts))
    return [(x * s, y * s) for x, y in pts]


def is_convex(poly: Sequence[Sequence[float]], tol: float = 1e-9) -> bool:
    """顶点按序给入的多边形是否凸（顺时针或逆时针均可）。"""
    p = np.asarray(poly, float)
    if len(p) < 3:
        return False
    d1 = np.roll(p, -1, axis=0) - p
    d2 = np.roll(p, -2, axis=0) - np.roll(p, -1, axis=0)
    cr = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    return bool(np.all(cr >= -tol) or np.all(cr <= tol))


def polygon_is_valid(poly: Sequence[Sequence[float]]) -> bool:
    """至少 3 个顶点且面积 > 0。"""
    return len(poly) >= 3 and poly_area(poly) > 1e-6
