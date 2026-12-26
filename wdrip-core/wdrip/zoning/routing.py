# -*- coding: utf-8 -*-
"""树状主管的避让布线（纯 numpy）。

规划器的树状主管是进水口之间的直线连接（造价 / 水头估算口径）。落到管网
模型里时，直线边会横穿上游分区的支管，与上游分区的行向相同时还会跟它的
阀门短管、竖引水管重合——拓扑构建在交叉点建立连接，分区阀门就被旁路了。

这里把每条树边沿可见图重新布线：绕开全部分区的支管 / 竖引水管 / 阀门短管
并留出安全间距；布线后的实际长度交回选径与造价。障碍用线段数组表示，
不依赖 GEOS / shapely。

树节点（阀门上游点）上相接的是该分区自己的阀门短管。从节点出发的管线不可
能与这段短管保持间距，所以短管在节点一侧视为缩短一个间距：管线只要不与
短管重叠、离开节点一个间距以外不贴近它即可——等价于管线只能朝背离阀门的
一侧引出。

端部进水的分区成排相邻时，阀门上游点落在两个分区的支管端头之间（缝宽约
1.5 m），与对面支管的端头恰好只隔一个间距：按完整间距算，能引出的方向只剩
垂直于支管的一条线，布线找不到。所以按完整间距接不出的边，改让节点进出的
短程（长度 ≤ NODE_APPROACH_M 个间距；节点周围另加一圈接出点供选用）把间距
放宽到 NODE_CLEARANCE_FACTOR 倍重试；其余线段仍按完整间距校验，接出点本身
也要与全部障碍保持完整间距。布得出来的边不会用到放宽。

短管的节点端豁免是对全部树边生效的（相邻两个进水口的阀门短管相对而立时，
只有两边都豁免才接得进来）。为了别的边不从某个进水口的阀门旁边擦过去——
拓扑构建会把 1 cm 内的阀门端点吸附到主管上，多切出一个三通——每条树边
另外把其他树节点的短管豁免段当作小障碍，保持 NODE_POINT_CLEARANCE_M 的间距；
本边自己两端的节点除外。

坐标系：任意米制坐标；按坐标差计算，UTM 量级的坐标也可用。
"""

import heapq
import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

DEFAULT_CLEARANCE_M = 0.5     # 主管与分区硬件的最小间距（m）
NODE_CLEARANCE_FACTOR = 0.8   # 树节点进出短程的间距放宽系数
NODE_APPROACH_M = 1.5         # 进出短程的最大长度（× 间距）
NODE_POINT_CLEARANCE_M = 0.1  # 主管与其他树节点的阀门上游点（短管豁免段）的最小间距（m）；
                               # 须大于拓扑构建的吸附容差（1 cm），否则主管会被吸附出一个三通
_APPROACH_DIRS = 32           # 节点周围接出点的方向数
Pt = Tuple[float, float]
Path = List[Pt]


# ---------------------------------------------------------------- #
# 几何
# ---------------------------------------------------------------- #
def _orient(p, q, r):
    return (q[..., 0] - p[..., 0]) * (r[..., 1] - p[..., 1]) \
        - (q[..., 1] - p[..., 1]) * (r[..., 0] - p[..., 0])


def _pt_seg(px, py, ax, ay, bx, by):
    """点到线段的最小距离（各参数可广播）"""
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = np.clip(((px - ax) * dx + (py - ay) * dy) / np.maximum(l2, 1e-18), 0.0, 1.0)
    return np.hypot(px - (ax + t * dx), py - (ay + t * dy))


def seg_seg_distance(a, b, c, d):
    """线段 ab 与 cd 的最小距离；a…d 为 (..., 2) 数组，可广播；相交为 0"""
    cross = (_orient(a, b, c) * _orient(a, b, d) < 0) \
        & (_orient(c, d, a) * _orient(c, d, b) < 0)
    dist = np.minimum.reduce([
        _pt_seg(a[..., 0], a[..., 1], c[..., 0], c[..., 1], d[..., 0], d[..., 1]),
        _pt_seg(b[..., 0], b[..., 1], c[..., 0], c[..., 1], d[..., 0], d[..., 1]),
        _pt_seg(c[..., 0], c[..., 1], a[..., 0], a[..., 1], b[..., 0], b[..., 1]),
        _pt_seg(d[..., 0], d[..., 1], a[..., 0], a[..., 1], b[..., 0], b[..., 1])])
    return np.where(cross, 0.0, dist)


def path_length(path: Sequence[Pt]) -> float:
    pts = np.asarray(path, float)
    if len(pts) < 2:
        return 0.0
    return float(np.hypot(*(np.diff(pts, axis=0).T)).sum())


def _clear(S: np.ndarray, O: np.ndarray, m, tol: float = 1e-9) -> np.ndarray:
    """S (N,2,2) 的每条线段是否与全部障碍 O (M,2,2) 保持足够间距 → (N,)。

    m 为标量（对全部障碍）或与 O 对齐的数组（每个障碍各自的间距）。
    """
    n = len(S)
    if n == 0:
        return np.zeros(0, bool)
    if len(O) == 0:
        return np.ones(n, bool)
    m = np.broadcast_to(np.asarray(m, float), (len(O),))
    smin, smax = S.min(axis=1), S.max(axis=1)
    omin, omax = O.min(axis=1), O.max(axis=1)
    # 包络盒预筛：只有包络盒（外扩 m）相交的线段对才需要算精确距离
    overlap = ((smin[:, None, 0] <= omax[None, :, 0] + m[None, :])
               & (omin[None, :, 0] <= smax[:, None, 0] + m[None, :])
               & (smin[:, None, 1] <= omax[None, :, 1] + m[None, :])
               & (omin[None, :, 1] <= smax[:, None, 1] + m[None, :]))
    ok = np.ones(n, bool)
    ii, jj = np.nonzero(overlap)
    if len(ii):
        d = seg_seg_distance(S[ii, 0], S[ii, 1], O[jj, 0], O[jj, 1])
        bad = np.zeros(n, bool)
        bad[ii[d < m[jj] - tol]] = True
        ok &= ~bad
    return ok


def _visible(p, q, O: np.ndarray, m: float) -> bool:
    return bool(_clear(np.asarray([[p, q]], float), O, m)[0])


def _node_hits(O: np.ndarray, node_points: Sequence[Pt], m: float):
    """障碍端点落在树节点上的那些端。

    返回 (障碍行号, 节点端下标, 另一端下标, 所属节点下标, 缩短比例)，缩短比例 =
    min(m, 障碍长度) / 障碍长度。
    """
    rows, i0s, i1s, ks, ts = [], [], [], [], []
    for k, (px, py) in enumerate(node_points):
        for i0, i1 in ((0, 1), (1, 0)):
            hit = np.nonzero(np.hypot(O[:, i0, 0] - px, O[:, i0, 1] - py) <= 1e-6)[0]
            if not len(hit):
                continue
            length = np.hypot(O[hit, i1, 0] - O[hit, i0, 0],
                              O[hit, i1, 1] - O[hit, i0, 1])
            rows.append(hit)
            i0s.append(np.full(len(hit), i0))
            i1s.append(np.full(len(hit), i1))
            ks.append(np.full(len(hit), k))
            ts.append(np.minimum(m, length) / np.maximum(length, 1e-18))
    if not rows:
        empty = np.zeros(0, int)
        return empty, empty, empty, empty, np.zeros(0)
    return (np.concatenate(rows), np.concatenate(i0s), np.concatenate(i1s),
            np.concatenate(ks), np.concatenate(ts))


def trimmed_obstacles(obstacles, node_points: Sequence[Pt], m: float) -> np.ndarray:
    """把端点落在树节点上的障碍在节点端缩短 m（见模块说明）→ (M, 2, 2)"""
    O = np.asarray(obstacles, float).reshape(-1, 2, 2).copy()
    if not len(O):
        return O
    rows, i0s, i1s, _, ts = _node_hits(O, node_points, m)
    O[rows, i0s, 0] += (O[rows, i1s, 0] - O[rows, i0s, 0]) * ts
    O[rows, i0s, 1] += (O[rows, i1s, 1] - O[rows, i0s, 1]) * ts
    return O


def _stub_tips(obstacles, node_points: Sequence[Pt], m: float):
    """各树节点上相接的短管在节点一侧的前 m 段（全局修剪对它们免除了间距）。

    返回 (K, 2, 2) 的线段数组和所属节点下标 (K,)。
    """
    O = np.asarray(obstacles, float).reshape(-1, 2, 2)
    if not len(O):
        return np.zeros((0, 2, 2)), np.zeros(0, int)
    rows, i0s, i1s, ks, ts = _node_hits(O, node_points, m)
    start = O[rows, i0s]
    tips = np.stack([start, start + (O[rows, i1s] - start) * ts[:, None]], axis=1)
    return tips, ks


def _edge_obstacles(O: np.ndarray, tips: np.ndarray, ks: np.ndarray, own: Sequence[int], m: float):
    """一条树边的障碍与各自的间距 → (O_e, m_e)。

    修剪后的障碍按主间距 m；其他树节点的短管豁免段按 NODE_POINT_CLEARANCE_M
    （本边两端节点的豁免段不算，否则接不到自己的节点）。
    """
    sel = ~np.isin(ks, list(own)) if len(ks) else np.zeros(0, bool)
    if not sel.any():
        return O, m
    return (np.vstack([O, tips[sel]]),
            np.concatenate([np.full(len(O), float(m)),
                            np.full(int(sel.sum()), NODE_POINT_CLEARANCE_M)]))


def _main(m) -> float:
    """主间距：m 为数组时取最大值（豁免段的间距只会更小）"""
    return float(np.max(m))


def _corner_nodes(O: np.ndarray, m: float) -> np.ndarray:
    """障碍端点周围的候选转折点（半径 1.1 m 的 8 个方向），只留与障碍有间距的"""
    r = 1.1 * _main(m)
    ang = math.radians(22.5) + np.arange(8) * math.radians(45.0)
    off = r * np.stack([np.cos(ang), np.sin(ang)], axis=1)
    ends = np.concatenate([O[:, 0, :], O[:, 1, :]], axis=0)
    P = (ends[:, None, :] + off[None, :, :]).reshape(-1, 2)
    P = P[_clear(np.stack([P, P], axis=1), O, m)]
    return np.unique(np.round(P, 6), axis=0)


MAX_REGION_OBSTACLES = 100      # 单条树边建图时最多考虑的障碍数（转折点 ≈ 16 × 障碍数）


def _approach_nodes(p, O: np.ndarray, m: float) -> np.ndarray:
    """树节点周围的接出点（半径 NODE_APPROACH_M·m 的一圈）→ (K, 2)。

    接出点本身要与全部障碍保持完整间距，节点到它的短程按放宽间距校验；
    一个都没有的节点就是被围死的。
    """
    r = NODE_APPROACH_M * _main(m)
    p = np.asarray(p, float)
    ang = np.arange(_APPROACH_DIRS) * (2.0 * math.pi / _APPROACH_DIRS)
    q = p[None, :] + r * np.stack([np.cos(ang), np.sin(ang)], axis=1)
    q = q[_clear(np.stack([q, q], axis=1), O, m)]
    if len(q):
        S = np.stack([np.broadcast_to(p, q.shape), q], axis=1)
        q = q[_clear(S, O, NODE_CLEARANCE_FACTOR * m)]
    return q


def _leg_ok(path: Path, i: int, j: int, O: np.ndarray, m: float, relax: bool = False) -> bool:
    """折线 path[i] → path[j] 这一段是否合规。

    折线总是从树节点 a 到树节点 b。relax 时，从 a 出发、到 b 为止且长度不超过
    NODE_APPROACH_M·m 的短程按放宽间距；其余线段（以及不放宽时的全部线段）
    按完整间距。
    """
    if relax:
        short = math.hypot(path[j][0] - path[i][0], path[j][1] - path[i][1]) \
            <= NODE_APPROACH_M * _main(m) * (1 + 1e-9)
        if short and (i == 0 or j == len(path) - 1):
            return _visible(path[i], path[j], O, NODE_CLEARANCE_FACTOR * m)
    return _visible(path[i], path[j], O, m)


def _path_ok(path: Path, O: np.ndarray, m: float, relax: bool = False) -> bool:
    return all(_leg_ok(path, i, i + 1, O, m, relax) for i in range(len(path) - 1))


def _astar(a, b, P, O, m, relax: bool = False):
    """可见图上 a → b 的最短路径（欧氏距离，A*）；无路返回 None。

    线段间距按 _leg_ok 的口径：relax 时离开 a、到达 b 的短程可放宽（P 里
    含两端的接出点），其余线段一律按完整间距。
    """
    pts = np.vstack([P, a[None], b[None]])
    n = len(P)
    ia, ib = n, n + 1
    r = NODE_APPROACH_M * _main(m) * (1 + 1e-9)
    h = np.hypot(pts[:, 0] - b[0], pts[:, 1] - b[1])
    g = np.full(n + 2, np.inf)
    g[ia] = 0.0
    parent = np.full(n + 2, -1)
    closed = np.zeros(n + 2, bool)
    heap = [(float(h[ia]), ia)]
    while heap:
        _, u = heapq.heappop(heap)
        if closed[u]:
            continue
        if u == ib:
            break
        closed[u] = True
        idx = np.nonzero(~closed)[0]
        if not len(idx):
            continue
        S = np.stack([np.broadcast_to(pts[u], (len(idx), 2)), pts[idx]], axis=1)
        ok = _clear(S, O, m)
        d = np.hypot(pts[idx, 0] - pts[u, 0], pts[idx, 1] - pts[u, 1])
        if relax:
            k = np.nonzero(((u == ia) | (idx == ib)) & (d <= r))[0]
            if len(k):
                ok[k] = _clear(S[k], O, NODE_CLEARANCE_FACTOR * m)
        ng = g[u] + d
        for k in np.nonzero(ok & (ng < g[idx] - 1e-12))[0]:
            v = idx[k]
            g[v] = ng[k]
            parent[v] = u
            heapq.heappush(heap, (ng[k] + h[v], v))
    if not np.isfinite(g[ib]):
        return None
    out = []
    u = ib
    while u != -1:
        out.append((float(pts[u, 0]), float(pts[u, 1])))
        u = parent[u]
    return out[::-1]


def _smooth(path: Path, O: np.ndarray, m: float, relax: bool = False) -> Path:
    """拉直：只要两点之间合规就跳过中间转折点"""
    out = [path[0]]
    i = 0
    while i < len(path) - 1:
        j = len(path) - 1
        while j > i + 1 and not _leg_ok(path, i, j, O, m, relax):
            j -= 1
        out.append(path[j])
        i = j
    return out


def _search(a, b, O: np.ndarray, m: float, extra: np.ndarray, relax: bool) -> Optional[Path]:
    """A* 布线，无路返回 None。

    先只用直线附近的障碍建图（快），找不到再扩大一次；得到的路径都用全部障碍
    校验。extra 为加进可见图的节点（relax 时是两端的接出点）。
    """
    span = float(np.hypot(*(b - a)))
    line = np.stack([np.broadcast_to(a, (len(O), 2)), np.broadcast_to(b, (len(O), 2))], axis=1)
    dist = seg_seg_distance(line[:, 0], line[:, 1], O[:, 0], O[:, 1])
    for radius in (span + 12.0 * _main(m) + 5.0, 2.0 * span + 40.0):
        keep = dist <= radius
        if not keep.any():
            continue
        O_r = O[keep]
        m_r = m[keep] if np.ndim(m) else m
        if len(O_r) > MAX_REGION_OBSTACLES:
            break
        path = _astar(a, b, np.vstack([extra, _corner_nodes(O_r, m_r)]), O_r, m_r, relax)
        if path is None:
            continue
        path = _smooth(path, O_r, m_r, relax)
        if _path_ok(path, O, m, relax):
            return path
    return None


def _route(a, b, O: np.ndarray, m: float) -> Optional[Path]:
    """a → b 的最短避让路径；障碍已按树节点修剪，无路可走返回 None。

    先按完整间距布线；接不出时（典型情况见模块说明：阀门上游点被自己的短管
    和对面支管端头夹住）再让节点进出的短程放宽间距重试，其余线段仍按完整
    间距。一个接出点都没有的节点就是被围死的。
    """
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    direct = [(float(a[0]), float(a[1])), (float(b[0]), float(b[1]))]
    if not len(O) or _visible(a, b, O, m):
        return direct
    path = _search(a, b, O, m, np.zeros((0, 2)), False)
    if path is not None:
        return path
    pa, pb = _approach_nodes(a, O, m), _approach_nodes(b, O, m)
    if not (len(pa) and len(pb)):
        return None
    return _search(a, b, O, m, np.vstack([pa, pb]), True)


def route_edge(a, b, obstacles, clearance: float = DEFAULT_CLEARANCE_M,
               node_points: Optional[Sequence[Pt]] = None) -> Optional[Path]:
    """a → b 绕开障碍的最短折线（含端点，m）；无路可走返回 None。

    obstacles 为线段序列 [(x0, y0, x1, y1), …]；node_points 为全部树节点
    （阀门上游点），其上相接的短管在节点一侧不设间距（见模块说明）。
    """
    pts = list(node_points or [a, b])
    own = [k for k, p in enumerate(pts)
           if math.hypot(p[0] - a[0], p[1] - a[1]) <= 1e-6
           or math.hypot(p[0] - b[0], p[1] - b[1]) <= 1e-6]
    return _route(a, b, *_edge_obstacles(
        trimmed_obstacles(obstacles, pts, clearance),
        *_stub_tips(obstacles, pts, clearance), own, clearance))


# ---------------------------------------------------------------- #
# 共用干管
# ---------------------------------------------------------------- #
def _cut_at(path: Path, i: int, t: float, tol: float) -> Optional[Path]:
    """从第 i 段上距起点 t 处截取；截后只剩一个点时返回 None"""
    if t <= tol:
        return list(path[i:])
    p0, p1 = np.asarray(path[i], float), np.asarray(path[i + 1], float)
    seg = p1 - p0
    length = float(np.hypot(*seg))
    join = tuple(np.round(p0 + seg * (t / max(length, 1e-18)), 9))
    if i + 1 == len(path) - 1 and length - t <= tol:
        return None
    return [join] + list(path[i + 1:])


def _shared_start(path: Path, drawn: Sequence[Path], tol: float = 1e-6):
    """cut_shared_start 的实现：返回 (落图折线或 None, 三通所在树边在 drawn 中的下标或 None)"""
    if not drawn:
        return list(path), None
    legs = [np.stack([np.asarray(d, float)[:-1], np.asarray(d, float)[1:]], axis=1)
            for d in drawn]
    owner = np.concatenate([np.full(len(l), k) for k, l in enumerate(legs)]) \
        if drawn else np.zeros(0, int)
    prev = np.concatenate(legs, axis=0)                # (K, 2, 2)
    pd = prev[:, 1] - prev[:, 0]
    pl = np.hypot(pd[:, 0], pd[:, 1])
    keep = pl > tol
    prev, owner = prev[keep], owner[keep]
    if not len(prev):
        return list(path), None
    host = None
    for i in range(len(path) - 1):
        p0 = np.asarray(path[i], float)
        seg = np.asarray(path[i + 1], float) - p0
        length = float(np.hypot(*seg))
        if length <= tol:
            continue
        direction = seg / length
        # 与本段共线的已有线段在本段上的投影区间
        rel = prev - p0                                   # (K, 2, 2)
        coll = np.abs(rel[..., 0] * direction[1] - rel[..., 1] * direction[0]) <= tol
        coll = coll.all(axis=1)
        covered = 0.0
        if coll.any():
            idx = np.nonzero(coll)[0]
            t = rel[idx] @ direction
            lo, hi = t.min(axis=1), t.max(axis=1)
            grown = True
            while grown:                                  # 从段首起向外延伸
                grown = False
                cand = (lo <= covered + tol) & (hi > covered + tol)
                if cand.any():
                    k = int(np.argmax(np.where(cand, hi, -np.inf)))
                    covered, host = float(hi[k]), int(idx[k])
                    grown = True
        if covered < length - tol:
            return _cut_at(path, i, covered, tol), (None if host is None else int(owner[host]))
    return None, (None if host is None else int(owner[host]))


def cut_shared_start(path: Path, drawn: Sequence[Path], tol: float = 1e-6) -> Optional[Path]:
    """去掉路径开头与已画树边重合的干管段，改从重合段末端接出（三通）。

    整条路径都已在已画树边上时返回 None（该节点已在干管上）。返回的折线只用于
    落图；水力长度仍按完整路径计。
    """
    return _shared_start(path, drawn, tol)[0]


def route_tree(nodes, parent, order, obstacles, clearance: float = DEFAULT_CLEARANCE_M
               ) -> Dict[int, dict]:
    """自上而下布线全部树边。

    返回 {child: dict(path, draw, length, host, cut)}：path 为完整折线（长度用于
    选径）；draw 为落图折线（开头与已有树边重合的干管段已截掉），整条边都在干管
    上时为 None；host 为被截掉的那段干管所属的树边（child 下标，未截时 None），
    cut 为截掉的长度；无路可走时 path 与 draw 均为 None、length 取直线长度。

    共用的干管段归先布的边所有：调用方应让流量大的子边先布（见 mainline.route_order）。
    """
    nodes = np.asarray(nodes, float)
    pts = [tuple(p) for p in nodes]
    O = trimmed_obstacles(obstacles, pts, clearance)
    tips, ks = _stub_tips(obstacles, pts, clearance)
    out: Dict[int, dict] = {}
    drawn: List[Path] = []
    drawn_owner: List[int] = []
    for j in order:
        p = int(parent[j])
        if p < 0:                       # 根（水源）
            continue
        path = _route(nodes[p], nodes[j], *_edge_obstacles(O, tips, ks, (p, j), clearance))
        if path is None:
            out[int(j)] = dict(path=None, draw=None,
                               length=float(np.hypot(*(nodes[j] - nodes[p]))))
            continue
        draw, host = _shared_start(path, drawn)
        if draw:
            drawn.append(draw)
            drawn_owner.append(int(j))
        out[int(j)] = dict(path=path, draw=draw, length=path_length(path),
                           host=None if host is None else drawn_owner[host],
                           cut=path_length(path) - (path_length(draw) if draw else 0.0))
    return out
