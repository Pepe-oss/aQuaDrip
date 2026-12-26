# -*- coding: utf-8 -*-
"""树状主管避让布线测试：绕开分区硬件、树节点处只要求不重叠、共用干管截断、
design_mainline 用布线长度选径"""
import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from wdrip.zoning import (MU, PlannerConfig, PriorityGrid, ZoneSpec,  # noqa: E402
                          design_mainline, plan)
from wdrip.zoning import routing as rt  # noqa: E402
from wdrip.zoning.mainline import design_tree  # noqa: E402
from wdrip.zoning.planner import VALVE_STUB_M  # noqa: E402

M = rt.DEFAULT_CLEARANCE_M
SUB = (-10.0, 1.68, 10.0, 1.68)          # 横在 a、b 之间的支管


def pt_seg(x, u, v):
    d = v - u
    t = float(np.clip(np.dot(x - u, d) / max(float(np.dot(d, d)), 1e-18), 0.0, 1.0))
    return float(np.hypot(*(x - (u + t * d))))


def seg_dist(p, q, a, b):
    """线段 pq 与 ab 的距离（标量版，独立于被测实现）"""
    p, q, a, b = (np.asarray(k, float) for k in (p, q, a, b))

    def orient(u, v, w):
        return float((v[0] - u[0]) * (w[1] - u[1]) - (v[1] - u[1]) * (w[0] - u[0]))

    if orient(p, q, a) * orient(p, q, b) < 0 and orient(a, b, p) * orient(a, b, q) < 0:
        return 0.0
    return min(pt_seg(p, a, b), pt_seg(q, a, b), pt_seg(a, p, q), pt_seg(b, p, q))


def min_clearance(path, obstacles):
    return min(seg_dist(p, q, (o[0], o[1]), (o[2], o[3]))
               for p, q in zip(path[:-1], path[1:]) for o in obstacles)


class TestGeometry(unittest.TestCase):
    def test_seg_seg_distance(self):
        d = rt.seg_seg_distance
        self.assertEqual(float(d(np.array([0., 0.])[None], np.array([10., 0.])[None],
                                 np.array([5., -1.])[None], np.array([5., 1.])[None])[0]), 0.0)
        self.assertAlmostEqual(float(d(np.array([0., 0.])[None], np.array([10., 0.])[None],
                                      np.array([5., 1.])[None], np.array([6., 3.])[None])[0]), 1.0)
        self.assertAlmostEqual(float(d(np.array([0., 0.])[None], np.array([1., 0.])[None],
                                      np.array([2., 0.])[None], np.array([3., 0.])[None])[0]), 1.0)

    def test_trimmed_obstacles(self):
        O = rt.trimmed_obstacles([(0.0, 0.0, 0.0, 1.0), (5.0, 5.0, 6.0, 5.0)],
                                 [(0.0, 0.0)], M)
        self.assertAlmostEqual(O[0, 0, 1], M)            # 节点端缩短一个间距
        self.assertAlmostEqual(O[0, 1, 1], 1.0)
        self.assertEqual(O[1, 0, 0], 5.0)                # 无关障碍不变


class TestRouteEdge(unittest.TestCase):
    def test_straight_when_clear(self):
        path = rt.route_edge((0.0, -5.0), (0.0, 5.0), [(20.0, 0.0, 30.0, 0.0)])
        self.assertEqual([tuple(map(float, p)) for p in path], [(0.0, -5.0), (0.0, 5.0)])
        self.assertEqual(rt.route_edge((0.0, 0.0), (3.0, 4.0), []), [(0.0, 0.0), (3.0, 4.0)])

    def test_detour_around_submain(self):
        a, b = (0.0, -3.0), (0.0, 43.0)
        path = rt.route_edge(a, b, [SUB])
        self.assertIsNotNone(path)
        self.assertEqual((path[0], path[-1]), (a, b))
        self.assertGreaterEqual(min_clearance(path, [SUB]), M - 1e-9)
        straight = 46.0
        self.assertGreater(rt.path_length(path), straight)
        # 绕过支管一端：最远点越过了支管端点
        self.assertGreaterEqual(max(abs(p[0]) for p in path), 10.0)
        # 中间没有多余的转折点
        self.assertLessEqual(len(path), 5)

    def test_node_stub_only_needs_no_overlap(self):
        """从阀门上游点出发：不得沿短管 / 引水管方向走，离开后仍须保持间距"""
        stub = (0.0, 0.0, 0.0, 1.0)                   # 阀门短管，上游点 = a
        riser = (0.0, 1.0, 0.0, 1.68)                 # 竖引水管（与 a 不相接）
        a, b = (0.0, 0.0), (0.0, 43.0)
        path = rt.route_edge(a, b, [SUB, stub, riser])
        self.assertIsNotNone(path)
        stub_dir = np.array([0.0, 1.0])
        first = np.asarray(path[1]) - np.asarray(path[0])
        self.assertLessEqual(float(np.dot(first / np.linalg.norm(first), stub_dir)), 1e-9)
        # 短管只在节点一侧 M 之内不设间距；其余部分、引水管与支管都要保持间距
        self.assertGreaterEqual(min_clearance(path, [SUB, riser, (0.0, M, 0.0, 1.0)]), M - 1e-9)
        # 短管方向被挡住时不能顺着它走：只能横着出去
        self.assertGreaterEqual(abs(path[1][0]), 0.1)

    def test_node_points_trim_globally(self):
        """相邻两个进水口的阀门短管相对而立：两个节点一侧都不设间距才能接通"""
        z1, z2 = (-0.1, 0.0), (0.1, 0.0)              # 相距 0.2 m 的两个树节点
        stubs = [(-0.1, 0.0, -1.0, 0.0), (0.1, 0.0, 1.0, 0.0)]
        far = (-5.0, 5.0)
        self.assertIsNone(rt.route_edge(far, z1, stubs))         # 只修剪终点自己的短管 → 绕不开
        path = rt.route_edge(far, z1, stubs, node_points=[z1, z2])
        self.assertEqual((path[0], path[-1]), (far, z1))
        self.assertEqual(rt.route_edge(z1, z2, stubs), [z1, z2])

    def test_node_wedged_between_sections(self):
        """端部进水的分区成排相邻：阀门上游点落在两条支管端头之间（缝宽 1.5 m），
        与对面支管端头只隔一个间距——按完整间距只剩垂直一条引出线，接不出。
        这时节点进出的短程放宽到 NODE_CLEARANCE_FACTOR 倍间距，其余线段仍按完整间距"""
        own_sub = (1.0, 0.0, 60.0, 0.0)            # 本区支管，阀门短管接在左端
        stub = (0.0, 0.0, 1.0, 0.0)                # 阀门短管，上游点 = a
        other_sub = (-60.0, 0.0, -0.5, 0.0)        # 左邻分区的支管，端头离 a 只有 0.5 m
        a, b = (0.0, 0.0), (-3.0, 30.0)
        trimmed = rt.trimmed_obstacles([own_sub, stub, other_sub], [a], M)
        O = [tuple(s) for s in trimmed.reshape(-1, 4)]
        # 直线 a→b 从左邻支管端头 0.4975 m 处经过：按完整间距不可见
        self.assertFalse(rt._visible(a, b, trimmed, M))
        path = rt.route_edge(a, b, [own_sub, stub, other_sub])
        self.assertIsNotNone(path)
        self.assertEqual((path[0], path[-1]), (a, b))
        n = len(path)
        self.assertLessEqual(n, 4)
        short_legs = []
        for i, (p, q) in enumerate(zip(path[:-1], path[1:])):
            d = min_clearance([p, q], O)
            short = math.hypot(q[0] - p[0], q[1] - p[1]) <= rt.NODE_APPROACH_M * M * (1 + 1e-9)
            if short and i in (0, n - 2):
                short_legs.append(d)
                self.assertGreaterEqual(d, rt.NODE_CLEARANCE_FACTOR * M - 1e-9)
            else:
                self.assertGreaterEqual(d, M - 1e-9, f"第 {i} 段没有保持完整间距")
        # 放宽确实用上了（按完整间距这条路径不成立），而且只在节点短程上；
        # 第一段不顺着阀门短管走
        self.assertLess(min(min_clearance([p, q], O) for p, q in zip(path[:-1], path[1:])), M - 1e-6)
        self.assertTrue(short_legs)
        first = np.asarray(path[1]) - np.asarray(path[0])
        self.assertLessEqual(first[0] / np.linalg.norm(first), math.cos(math.radians(50.0)))
        self.assertLess(rt.path_length(path), math.hypot(3.0, 30.0) * 1.1)

    def test_relaxation_only_when_needed(self):
        """节点周围有余量时按完整间距走直线；放宽也只限节点进出的短程"""
        own_sub = (1.0, 0.0, 60.0, 0.0)
        stub = (0.0, 0.0, 1.0, 0.0)
        far_sub = (-60.0, 0.0, -2.5, 0.0)          # 对面支管端头离节点 2.5 m
        a, b = (0.0, 0.0), (-3.0, 30.0)
        self.assertEqual(rt.route_edge(a, b, [own_sub, stub, far_sub]), [a, b])
        # 障碍离长直线中段 0.45 m：中段不能放宽，必须绕开
        mid = (0.45, 20.0, 0.45, 21.0)
        path = rt.route_edge((0.0, 0.0), (0.0, 40.0), [mid])
        self.assertNotEqual(path, [(0.0, 0.0), (0.0, 40.0)])
        self.assertGreaterEqual(min_clearance(path, [mid]), M - 1e-9)

    def test_keeps_off_foreign_nodes(self):
        """别的进水口的阀门上游点：主管不得贴着它过去（拓扑构建会把 1 cm 内的阀门
        端点吸附到主管上，多切出一个三通），离它的短管豁免段至少
        NODE_POINT_CLEARANCE_M；本边自己两端不受此限"""
        a, b = (-5.0, 0.0), (5.0, 0.0)
        stubs = [(-5.0, 0.0, -6.0, 0.0), (5.0, 0.0, 6.0, 0.0)]
        c = (0.0, 0.03)                            # 第三个树节点，离直线 a→b 只有 3 cm
        stubs.append((0.0, 0.03, 0.0, 1.03))      # 它的阀门短管朝 +y
        path = rt.route_edge(a, b, stubs, node_points=[a, b, c])
        self.assertIsNotNone(path)
        self.assertEqual((path[0], path[-1]), (a, b))
        tip = (0.0, 0.03, 0.0, 0.53)               # 节点一侧的豁免段
        d = min(min_clearance([p, q], [tip]) for p, q in zip(path[:-1], path[1:]))
        self.assertGreaterEqual(d, rt.NODE_POINT_CLEARANCE_M - 1e-9, f"{d:.3f} m")
        self.assertGreaterEqual(min_clearance(path, [(0.0, 0.53, 0.0, 1.03)]), M - 1e-9)
        self.assertLess(rt.path_length(path), 10.5)
        # 不告诉它第三个节点时，这根短管就是普通障碍：整段都要保持完整间距
        path2 = rt.route_edge(a, b, stubs)
        self.assertNotEqual(path2, [a, b])
        self.assertGreaterEqual(min_clearance(path2, [stubs[2]]), M - 1e-9)

    def test_blocked_when_enclosed(self):
        box = [(-2.0, -2.0, 2.0, -2.0), (2.0, -2.0, 2.0, 2.0),
               (2.0, 2.0, -2.0, 2.0), (-2.0, 2.0, -2.0, -2.0)]
        self.assertIsNone(rt.route_edge((0.0, 0.0), (10.0, 0.0), box))
        self.assertIsNone(rt.route_edge((-5.0, 0.0), (0.0, 0.0), box))

    def test_utm_scale_coordinates(self):
        off = np.array([500000.0, 4200000.0])
        sub = tuple(np.concatenate([np.array(SUB[:2]) + off, np.array(SUB[2:]) + off]))
        path = rt.route_edge(tuple(off + (0.0, -3.0)), tuple(off + (0.0, 43.0)), [sub])
        self.assertGreaterEqual(min_clearance(path, [sub]), M - 1e-6)


class TestSharedTrunk(unittest.TestCase):
    def test_cut_shared_start(self):
        trunk = [(0.0, 0.0), (10.0, 0.0)]
        # 第二条边沿干管走 10 m 后拐弯 → 从拐点接出
        path = [(0.0, 0.0), (10.0, 0.0), (10.0, 5.0)]
        self.assertEqual(rt.cut_shared_start(path, [trunk]), [(10.0, 0.0), (10.0, 5.0)])
        # 只重合前 4 m → 在 4 m 处接出
        path = [(0.0, 0.0), (10.0, 0.0), (15.0, 5.0)]
        self.assertEqual(rt.cut_shared_start(path, [[(0.0, 0.0), (4.0, 0.0)]]),
                         [(4.0, 0.0), (10.0, 0.0), (15.0, 5.0)])
        # 反向重合也算（干管方向无关）
        self.assertEqual(rt.cut_shared_start(path, [[(4.0, 0.0), (0.0, 0.0)]]),
                         [(4.0, 0.0), (10.0, 0.0), (15.0, 5.0)])
        # 不重合 → 原样
        other = [(0.0, 0.0), (0.0, 8.0)]
        self.assertEqual(rt.cut_shared_start(other, [trunk]), other)
        # 整条边都在干管上 → None
        self.assertIsNone(rt.cut_shared_start([(0.0, 0.0), (6.0, 0.0)], [trunk]))
        self.assertEqual(rt.cut_shared_start(path, []), path)

    def test_route_tree(self):
        nodes = [(0.0, 0.0), (10.0, 0.0), (20.0, 0.0)]   # 0 水源；1、2 都是 0 的子节点
        parent = np.array([-1, 0, 0])
        out = rt.route_tree(nodes, parent, [0, 1, 2], [])
        self.assertEqual(set(out), {1, 2})
        self.assertEqual(out[1]["path"], [nodes[0], nodes[1]])
        self.assertEqual(out[1]["length"], 10.0)
        self.assertEqual(out[2]["draw"], [(10.0, 0.0), (20.0, 0.0)])   # 前 10 m 与 0→1 共用
        self.assertEqual(out[2]["length"], 20.0)                       # 水力长度仍计全
        self.assertEqual(out[2]["host"], 1)                            # 三通在 0→1 的树边上，截掉 10 m
        self.assertAlmostEqual(out[2]["cut"], 10.0)
        self.assertIsNone(out[1]["host"])
        # 节点 1 被围住 → 这条边无路可走，长度退回直线
        box = [(9.0, -2.0, 11.0, -2.0), (11.0, -2.0, 11.0, 2.0),
               (11.0, 2.0, 9.0, 2.0), (9.0, 2.0, 9.0, -2.0)]
        out = rt.route_tree(nodes, parent, [0, 1, 2], box)
        self.assertIsNone(out[1]["path"])
        self.assertEqual(out[1]["length"], 10.0)
        self.assertIsNotNone(out[2]["path"])                           # 0→2 绕过围栏
        self.assertGreater(out[2]["length"], 20.0)

    def test_route_order_biggest_child_first(self):
        """同一节点的子边按子树最大流量从大到小布：共用干管归流量大的边所有，
        小流量的边借用这段干管只会更安全；父边仍先于子边"""
        from wdrip.zoning.mainline import route_order
        parent = np.array([-1, 0, 0, 1, 1, 2])            # 1、2 是 0 的子节点；3、4 是 1 的；5 是 2 的
        sub = np.array([0.0, 0.02, 0.05, 0.01, 0.02, 0.05])
        order = route_order(parent, [0, 1, 2, 3, 4, 5], sub)
        pos = {j: i for i, j in enumerate(order)}
        self.assertTrue(all(pos[p] < pos[j] for j, p in enumerate(parent) if p >= 0))
        self.assertLess(pos[2], pos[1])                   # 2 的子树流量 0.05 > 1 的 0.02
        self.assertLess(pos[4], pos[3])                   # 4 的 0.02 > 3 的 0.01


class TestDesign(unittest.TestCase):
    """合成田块：200 × 160 m，左右两半各一个优先度类"""

    @classmethod
    def setUpClass(cls):
        nx, ny = 100, 80
        mask = np.ones((ny, nx), bool)
        prio = np.where(np.arange(nx)[None, :] < nx // 2, 2, 1).astype(np.int16) * mask
        grid = PriorityGrid(mask, prio, 2.0)
        cfg = PlannerConfig(zone_cap_area_m2=6.5 * MU, source_head_m=15.0,
                            spec=ZoneSpec(submain_d_mm=110.0, roughness=130.0))
        cls.cfg = cfg
        cls.res = plan(grid, cfg, source_xy=(100.0, -360.0), tag="rt")

    def test_design_tree_fixed_inputs(self):
        """parent / edge_lengths 给定后不再求 MST、不再按直线距离计长"""
        inlets = [[100.0, 0.0], [0.0, 100.0]]
        flows = [0.02, 0.02]
        auto = design_tree(inlets, flows, [0.0, 0.0])
        fixed = design_tree(inlets, flows, [0.0, 0.0], parent=auto.parent,
                            edge_lengths={(0, 1): 50.0, (0, 2): 300.0})
        self.assertEqual([e.parent for e in fixed.edges], [e.parent for e in auto.edges])
        self.assertEqual(sorted(e.length for e in fixed.edges), [50.0, 300.0])
        self.assertAlmostEqual(fixed.hf[0] + fixed.hf[1],
                               sum(e.h_loss for e in fixed.edges), places=9)
        self.assertGreater(fixed.cost, auto.cost)       # 300 m 的边比直线长

    def _obstacles(self):
        return [s for z in self.res.zones for s in z.hardware_xy(self.cfg.spec)]

    def _nodes(self):
        return [tuple(self.res.source_xy)] + [
            self.res.zones[m[0]].valve_points_xy(self.cfg.spec)[0]
            for m in self.res.mainline_members]

    def test_avoid_keeps_clear_of_hardware(self):
        from wdrip.zoning.mainline import _bfs_order, route_order
        from wdrip.zoning.solver import hw_loss
        res = self.res
        design = design_mainline(res, optimal=True, avoid=True)
        self.assertEqual(design.n_blocked, 0)
        self.assertGreater(design.n_detour, 0)
        nodes = self._nodes()
        obstacles = self._obstacles()
        sub_flow = np.zeros(len(design.parent))              # 各节点子树最大流量 = 通向它的树边的设计流量
        for e in design.edges:
            sub_flow[e.child] = e.flow
        order = route_order(design.parent, _bfs_order(design.parent), sub_flow)
        routes = rt.route_tree(nodes, design.parent, order, obstacles)
        # 间距口径与布线一致：阀门短管在树节点一侧 M 之内不设间距
        trimmed = [tuple(s) for s in rt.trimmed_obstacles(obstacles, nodes, M).reshape(-1, 4)]
        C = self.cfg.spec.roughness
        hf = {0: 0.0}
        for e in design.edges:
            self.assertFalse(e.blocked)
            self.assertAlmostEqual(e.length, routes[e.child]["length"], places=9)
            self.assertEqual(e.path, routes[e.child]["draw"] or [])
            path = e.path or [nodes[e.parent], nodes[e.child]]
            for p, q in zip(path[:-1], path[1:]):
                self.assertGreaterEqual(min_clearance([p, q], trimmed), M - 1e-6,
                                        f"edge {e.parent}->{e.child} too close")
            # 水力：管长即布线长度，hf 沿树累加
            hf[e.child] = hf[e.parent] + e.h_loss
            self.assertAlmostEqual(e.h_loss, hw_loss(e.length, e.flow, e.d_mm, C), places=9)
        for k, h in enumerate(design.hf):
            self.assertAlmostEqual(hf[k + 1], h, places=9)
        self.assertTrue(design.feasible)

    def test_avoid_false_keeps_straight_lines(self):
        res = self.res
        straight = design_mainline(res, optimal=True, avoid=False)
        self.assertTrue(all(e.path is None and not e.blocked for e in straight.edges))
        nodes = self._nodes()
        for e in straight.edges:             # 直线口径：长度 = 距离 × 绕行系数
            d = math.hypot(nodes[e.child][0] - nodes[e.parent][0],
                           nodes[e.child][1] - nodes[e.parent][1])
            self.assertAlmostEqual(e.length, d * self.cfg.main_route_factor, places=9)
        routed = design_mainline(res, optimal=True, avoid=True)
        self.assertGreater(routed.length, straight.length)


if __name__ == "__main__":
    unittest.main()
