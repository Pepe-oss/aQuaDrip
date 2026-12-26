# -*- coding: utf-8 -*-
"""树状主管（MST）设计。

移植自 LateralML（论文《分区代理计划》配套代码）planner/mainline_tree.py；
糙率、绕行系数、损失上限、管径档与单价由参数给入（原文为模块常数）。

分区轮灌时一次只开一个区，所以树边流量取该边下游各分区设计流量的
最大值而非总和。管径在固定树上按"水源到各进水口的水头损失 ≤ 上限"
选择：贪心（design_tree）或按水头损失预算做动态规划取最低造价
（design_tree_optimal）。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .solver import hw_loss

DEFAULT_DIAMETERS = (90.0, 110.0, 140.0, 160.0, 200.0, 250.0, 315.0, 400.0)
# 元/m，按管径 mm；250 mm 以下沿用原文的 2026-11 市场价，315/400 mm 为外推价。
# 16/63 两档供规划器计算毛管、支管造价用。
DEFAULT_PRICE = {16.0: 0.06, 63.0: 0.52, 90.0: 0.98, 110.0: 1.45,
                 140.0: 2.15, 160.0: 2.70, 200.0: 3.90, 250.0: 5.60,
                 315.0: 8.50, 400.0: 13.00}
DEFAULT_HF_CAP = 1.5          # 单个进水口允许的主管水头损失（m）
DEFAULT_ROUTE = 1.2           # 绕行系数
DEFAULT_ROUGHNESS = 140.0


@dataclass
class MainlineEdge:
    parent: int                  # 上游节点索引（0 = 水源）
    child: int                   # 下游节点索引（1..n 对应分区）
    length: float                # 管长（m；直线口径含绕行系数，或避让布线后的实际长度）
    flow: float                  # 设计流量（m³/s，下游分区最大值）
    d_mm: float                  # 管径（mm）
    h_loss: float                # 水头损失（m）
    cost: float                  # 造价（元）
    # 以下两项由 design_mainline(avoid=True) 填充
    path: Optional[List[Tuple[float, float]]] = None   # 落图折线（局部系）；None = 两端直线，[] = 不必落图
    blocked: bool = False        # 绕不开分区硬件，未布线（不应落图）


@dataclass
class MainlineDesign:
    hf: np.ndarray               # (n,) 水源到各进水口的主管水头损失（m）
    edges: List[MainlineEdge]
    cost: float                  # 主管总造价（元）
    length: float                # 主管总长（m）
    zone_cost: np.ndarray        # (n,) 分摊到各分区的造价（元）
    parent: np.ndarray           # MST 父节点
    feasible: bool               # 各进水口损失均 ≤ 上限
    n_over_cap: int
    method: str                  # greedy / dp / greedy-fallback
    fallback: bool = False
    n_detour: int = 0            # 避让布线中绕了路的树边数
    n_blocked: int = 0           # 绕不开、未布线的树边数
    n_trunk_undersized: int = 0  # 从三通接出、管径却比所接干管大的树边数（诊断用）


def _price_of(price: Dict[float, float], d_mm: float) -> float:
    """按管径取单价；无精确档位时取最近档。"""
    if d_mm in price:
        return price[d_mm]
    return price[min(price, key=lambda k: abs(k - d_mm))]


def _edge_length(nodes: np.ndarray, p: int, j: int, route: float,
                 edge_lengths: Optional[Dict[Tuple[int, int], float]]) -> float:
    """树边管长：调用方给定的实际长度优先，否则直线距离 × 绕行系数。"""
    if edge_lengths and (int(p), int(j)) in edge_lengths:
        return float(edge_lengths[(int(p), int(j))])
    return float(np.linalg.norm(nodes[j] - nodes[p])) * route


def _dist_matrix(nodes: np.ndarray) -> np.ndarray:
    diff = nodes[:, None, :] - nodes[None, :, :]
    return np.sqrt((diff ** 2).sum(axis=-1))


def mst_parents(nodes: Sequence[Sequence[float]], root: int = 0,
                traversable=None) -> np.ndarray:
    """完全图上的 Prim 最小生成树。`parent[root] == -1`。

    traversable 为 shapely 多边形时，只有整段落在其内的直线边才允许
    （田块边界约束）；此时应先把多边形外的节点吸附到其内部。
    """
    xy = np.asarray(nodes, dtype=float)
    n = len(xy)
    d = _dist_matrix(xy)
    if traversable is not None:
        from shapely.geometry import LineString
        for i in range(n):
            for j in range(i + 1, n):
                if not traversable.covers(LineString([xy[i], xy[j]])):
                    d[i, j] = d[j, i] = np.inf
    in_tree = np.zeros(n, dtype=bool)
    in_tree[root] = True
    parent = np.full(n, -1, dtype=int)
    best = d[root].copy()               # 到当前树的距离
    edge_to = np.full(n, root, dtype=int)   # 最近的树节点
    best[root] = np.inf
    for _ in range(n - 1):
        cand = np.where(in_tree, np.inf, best)
        j = int(np.argmin(cand))
        if not np.isfinite(cand[j]):
            break                       # 不连通（重复坐标）
        parent[j] = int(edge_to[j])
        in_tree[j] = True
        upd = (~in_tree) & (d[j] < best)
        best[upd] = d[j, upd]
        edge_to[upd] = j
    return parent


def _bfs_order(parent: np.ndarray, root: int = 0) -> List[int]:
    children: List[List[int]] = [[] for _ in range(len(parent))]
    for j, p in enumerate(parent):
        if p >= 0:
            children[p].append(j)
    order, queue = [], [root]
    while queue:
        u = queue.pop(0)
        order.append(u)
        queue.extend(sorted(children[u]))
    return order


def route_order(parent: np.ndarray, order: List[int], subtree_flow) -> List[int]:
    """布线顺序：仍自上而下（父边先于子边），但同一节点的各子边按子树最大流量
    从大到小。

    共用的干管段归先布的那条边所有（后布的从三通接出），让流量大的边先布，
    干管段才取得到大管径；小流量的边借用这段干管只会更安全。
    """
    rank = {u: i for i, u in enumerate(order)}
    return sorted(order, key=lambda j: (rank[int(parent[j])] if parent[j] >= 0 else -1,
                                        -float(subtree_flow[j]), rank[j]))


def _children_of(parent: np.ndarray) -> List[List[int]]:
    children: List[List[int]] = [[] for _ in range(len(parent))]
    for j, p in enumerate(parent):
        if p >= 0:
            children[p].append(j)
    return children


def _downstream_max(flows: np.ndarray, parent: np.ndarray,
                    order: List[int]) -> np.ndarray:
    """各节点子树内的最大分区流量（轮灌：一次只开一个区）。"""
    down_max = flows.copy()
    for j in reversed(order[1:]):
        p = parent[j]
        if p >= 0:
            down_max[p] = max(down_max[p], down_max[j])
    return down_max


def _allocate(edges: Sequence[MainlineEdge], children: List[List[int]],
              n_zones: int) -> np.ndarray:
    """每条边的造价在其下游各分区间均摊。"""
    zone_cost = np.zeros(n_zones)

    def subtree(idx: int) -> List[int]:
        out, stack = [], [idx]
        while stack:
            u = stack.pop()
            if u > 0:
                out.append(u - 1)
            stack.extend(children[u])
        return out

    for e in edges:
        members = subtree(e.child)
        if members:
            share = e.cost / len(members)
            for k in members:
                zone_cost[k] += share
    return zone_cost


def _validate(diameters: Optional[Sequence[float]],
              price: Optional[Dict[float, float]]) -> Tuple[Sequence[float], Dict[float, float]]:
    diameters = DEFAULT_DIAMETERS if diameters is None else tuple(diameters)
    price = DEFAULT_PRICE if price is None else price
    if not diameters:
        raise ValueError("管径档为空")
    missing = [d for d in diameters if d not in price]
    if missing:
        raise ValueError(f"管径档 {missing} 无单价")
    return diameters, price


def design_tree(inlet_xy: Sequence[Sequence[float]],
                inlet_flow: Sequence[float],
                src_xy: Sequence[float],
                hf_cap: float = DEFAULT_HF_CAP,
                route: float = DEFAULT_ROUTE,
                diameters: Sequence[float] = DEFAULT_DIAMETERS,
                price: Optional[Dict[float, float]] = None,
                roughness: float = DEFAULT_ROUGHNESS,
                traversable=None,
                parent: Optional[Sequence[int]] = None,
                edge_lengths: Optional[Dict[Tuple[int, int], float]] = None) -> MainlineDesign:
    """MST 主管 + 贪心选径（从最小档起，取使上游累计损失不超上限的最小档）。

    inlet_xy   : (n, 2) 各分区进水口坐标（m，同一坐标系）
    inlet_flow : (n,)   各分区设计流量（m³/s）
    src_xy     : (2,)   水源坐标（m）
    parent     : 给定树结构时不再求 MST（节点 0 为水源）
    edge_lengths: {(父节点, 子节点): 管长}，给定者不再按直线距离 × route 计
    """
    price = price or DEFAULT_PRICE
    diameters, price = _validate(diameters, price)
    inlet_xy = np.asarray(inlet_xy, dtype=float)
    inlet_flow = np.asarray(inlet_flow, dtype=float)
    nodes = np.vstack([np.asarray(src_xy, dtype=float)[None, :], inlet_xy])
    flows = np.concatenate([[0.0], inlet_flow])

    parent = mst_parents(nodes, root=0, traversable=traversable) \
        if parent is None else np.asarray(parent, dtype=int)
    order = _bfs_order(parent, root=0)
    down_max = _downstream_max(flows, parent, order)

    hf = np.zeros(len(nodes))
    edges: List[MainlineEdge] = []
    for j in order[1:]:
        p = parent[j]
        length = _edge_length(nodes, p, j, route, edge_lengths)
        q = float(down_max[j])
        d_sel, h_sel = diameters[-1], hw_loss(length, q, diameters[-1], roughness)
        for dd in diameters:
            h = hw_loss(length, q, dd, roughness)
            if hf[p] + h <= hf_cap:
                d_sel, h_sel = dd, h
                break
        hf[j] = hf[p] + h_sel
        edges.append(MainlineEdge(parent=int(p), child=int(j), length=length,
                                  flow=q, d_mm=float(d_sel),
                                  h_loss=float(h_sel),
                                  cost=float(length * _price_of(price, d_sel))))

    zone_cost = _allocate(edges, _children_of(parent), len(inlet_xy))
    hf_in = hf[1:]
    return MainlineDesign(hf=hf_in, edges=edges,
                          cost=float(sum(e.cost for e in edges)),
                          length=float(sum(e.length for e in edges)),
                          zone_cost=zone_cost, parent=parent,
                          feasible=bool(hf_in.max() <= hf_cap + 1e-9),
                          n_over_cap=int((hf_in > hf_cap + 1e-9).sum()),
                          method="greedy")


def star_design(inlet_xy: Sequence[Sequence[float]],
                inlet_flow: Sequence[float],
                src_xy: Sequence[float],
                hf_cap: float = DEFAULT_HF_CAP,
                route: float = DEFAULT_ROUTE,
                diameters: Sequence[float] = DEFAULT_DIAMETERS,
                roughness: float = DEFAULT_ROUGHNESS) -> dict:
    """星形主管（每个进水口一根专用管）——规划器评分时用的估算口径。"""
    diameters = DEFAULT_DIAMETERS if diameters is None else tuple(diameters)
    inlet_xy = np.asarray(inlet_xy, dtype=float)
    inlet_flow = np.asarray(inlet_flow, dtype=float)
    src = np.asarray(src_xy, dtype=float)
    hf, d_list = [], []
    for xy, q in zip(inlet_xy, inlet_flow):
        L = float(np.linalg.norm(xy - src)) * route
        d_sel, h_sel = diameters[-1], hw_loss(L, q, diameters[-1], roughness)
        for dd in diameters:
            h = hw_loss(L, q, dd, roughness)
            if h <= hf_cap:
                d_sel, h_sel = dd, h
                break
        hf.append(h_sel)
        d_list.append(d_sel)
    return dict(hf=np.asarray(hf), d_mm=np.asarray(d_list))


def design_tree_optimal(inlet_xy: Sequence[Sequence[float]],
                        inlet_flow: Sequence[float],
                        src_xy: Sequence[float],
                        hf_cap: float = DEFAULT_HF_CAP,
                        route: float = DEFAULT_ROUTE,
                        step: float = 0.005,
                        diameters: Sequence[float] = DEFAULT_DIAMETERS,
                        price: Optional[Dict[float, float]] = None,
                        roughness: float = DEFAULT_ROUGHNESS,
                        traversable=None,
                        parent: Optional[Sequence[int]] = None,
                        edge_lengths: Optional[Dict[Tuple[int, int], float]] = None) -> MainlineDesign:
    """固定 MST 上的最低造价管径（按水头损失预算做动态规划）。

    "水源到每个进水口损失 ≤ hf_cap" 在树上可分解：节点 u 的各子树相互独立。
    g_u(b) = 使 u 子树内各进水口损失都不超过 b 的最小造价，按离散预算递推。
    预算内无解时退回贪心解。parent / edge_lengths 的含义同 design_tree。
    """
    price = price or DEFAULT_PRICE
    diameters, price = _validate(diameters, price)
    inlet_xy = np.asarray(inlet_xy, dtype=float)
    inlet_flow = np.asarray(inlet_flow, dtype=float)
    nodes = np.vstack([np.asarray(src_xy, dtype=float)[None, :], inlet_xy])
    flows = np.concatenate([[0.0], inlet_flow])

    parent = mst_parents(nodes, root=0, traversable=traversable) \
        if parent is None else np.asarray(parent, dtype=int)
    order = _bfs_order(parent, root=0)
    children = _children_of(parent)
    down_max = _downstream_max(flows, parent, order)

    n_grid = int(round(hf_cap / step)) + 1

    def idx_of(b: float) -> int:
        # 剩余预算向下取整：只能少不能多（四舍五入会让个别进水口超出上限
        # 不超过 step/2，使 feasible 失真）
        return int(np.clip(np.floor(b / step + 1e-9), 0, n_grid - 1))

    g = {u: np.zeros(n_grid) for u in range(len(nodes))}
    choice: Dict[Tuple[int, int], np.ndarray] = {}
    for u in reversed(order):
        if not children[u]:
            continue
        acc = np.zeros(n_grid)
        for v in children[u]:
            L = _edge_length(nodes, u, v, route, edge_lengths)
            q = float(down_max[v])
            h = np.array([hw_loss(L, q, dd, roughness) for dd in diameters])
            c = np.array([L * _price_of(price, dd) for dd in diameters])
            best = np.full(n_grid, np.inf)
            pick = np.zeros(n_grid, dtype=int)
            for i in range(n_grid):
                b = i * step
                for k in range(len(diameters)):
                    rem = b - h[k]
                    if rem < -1e-12:
                        continue
                    val = c[k] + g[v][idx_of(rem)]
                    if val < best[i] - 1e-9:
                        best[i], pick[i] = val, k
            choice[(u, v)] = pick
            acc = acc + best
        g[u] = acc

    if not np.isfinite(g[0][idx_of(hf_cap)]):
        fallback = design_tree(inlet_xy, inlet_flow, src_xy, hf_cap=hf_cap,
                               route=route, diameters=diameters, price=price,
                               roughness=roughness, traversable=traversable,
                               parent=parent, edge_lengths=edge_lengths)
        fallback.fallback = True
        fallback.method = "greedy-fallback"
        return fallback

    # 自顶向下回溯选径
    hf = np.zeros(len(nodes))
    edges: List[MainlineEdge] = []
    stack = [(0, hf_cap)]
    while stack:
        u, b = stack.pop()
        for v in children[u]:
            L = _edge_length(nodes, u, v, route, edge_lengths)
            q = float(down_max[v])
            k = int(choice[(u, v)][idx_of(b)])
            dd = diameters[k]
            h = hw_loss(L, q, dd, roughness)
            hf[v] = hf[u] + h
            edges.append(MainlineEdge(parent=int(u), child=int(v), length=L,
                                      flow=q, d_mm=float(dd), h_loss=float(h),
                                      cost=float(L * _price_of(price, dd))))
            stack.append((v, b - h))

    zone_cost = _allocate(edges, children, len(inlet_xy))
    hf_in = hf[1:]
    return MainlineDesign(hf=hf_in, edges=edges,
                          cost=float(sum(e.cost for e in edges)),
                          length=float(sum(e.length for e in edges)),
                          zone_cost=zone_cost, parent=parent,
                          feasible=bool(hf_in.max() <= hf_cap + 1e-9),
                          n_over_cap=int((hf_in > hf_cap + 1e-9).sum()),
                          method="dp")
