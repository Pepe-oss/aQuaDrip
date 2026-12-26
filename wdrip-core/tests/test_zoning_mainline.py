"""wdrip.zoning 树状主管测试——边流量取下游最大分区流量、损失不超上限、
动态规划不比贪心贵、田块边界约束、缺单价报错。"""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from wdrip.zoning.mainline import (DEFAULT_DIAMETERS, DEFAULT_PRICE,
                                   design_tree, design_tree_optimal,
                                   hw_loss, mst_parents, star_design)

INLETS = [(100.0, 0.0), (200.0, 0.0), (300.0, 0.0), (300.0, 100.0)]
FLOWS = [0.004, 0.002, 0.005, 0.001]          # m³/s


def by_child(design, child):
    return next(e for e in design.edges if e.child == child)


class TestDesignTree(unittest.TestCase):
    def test_mst_is_the_straight_chain(self):
        parent = mst_parents(np.vstack([[0.0, 0.0], INLETS]))
        self.assertEqual([int(p) for p in parent], [-1, 0, 1, 2, 3])

    def test_edge_flow_is_downstream_max(self):
        """轮灌一次只开一个区：边流量 = 下游分区设计流量的最大值，不是总和"""
        d = design_tree(INLETS, FLOWS, (0.0, 0.0))
        by_child = {e.child: e for e in d.edges}
        self.assertEqual(sorted(by_child), [1, 2, 3, 4])
        for child in (1, 2, 3):               # 0-1-2-3 链上的下游都含 0.005 的区
            self.assertAlmostEqual(by_child[child].flow, 0.005)
        self.assertAlmostEqual(by_child[4].flow, 0.001)
        # 轮灌口径：没有一条边按下游分区流量之和设计
        self.assertLess(by_child[1].flow, sum(FLOWS))
        self.assertAlmostEqual(max(e.flow for e in d.edges), max(FLOWS))

    def test_head_loss_within_cap_and_consistent(self):
        d = design_tree(INLETS, FLOWS, (0.0, 0.0))
        self.assertTrue(d.feasible)
        self.assertEqual(d.n_over_cap, 0)
        self.assertTrue(np.all(d.hf <= 1.5 + 1e-9))
        self.assertTrue(np.all(d.hf > 0))
        # 贪心：每条边取使上游累计损失仍不超上限的最小档
        for e in d.edges:
            h_up = 0.0 if e.parent == 0 else float(d.hf[e.parent - 1])
            k = DEFAULT_DIAMETERS.index(e.d_mm)
            self.assertLessEqual(h_up + hw_loss(e.length, e.flow, e.d_mm, 140.0),
                                 1.5 + 1e-9)
            if k > 0:                       # 再小一档就会超预算
                self.assertGreater(h_up + hw_loss(
                    e.length, e.flow, DEFAULT_DIAMETERS[k - 1], 140.0), 1.5)
            self.assertAlmostEqual(e.h_loss, hw_loss(e.length, e.flow, e.d_mm, 140.0))
            self.assertAlmostEqual(e.length, 100.0 * 1.2)
            self.assertAlmostEqual(e.cost, e.length * DEFAULT_PRICE[e.d_mm])
        self.assertAlmostEqual(d.hf[2], d.hf[1] + by_child(d, 3).h_loss)

    def test_dp_not_costlier_than_greedy(self):
        g = design_tree(INLETS, FLOWS, (0.0, 0.0))
        o = design_tree_optimal(INLETS, FLOWS, (0.0, 0.0))
        self.assertEqual(o.method, "dp")
        self.assertFalse(o.fallback)
        self.assertTrue(o.feasible)
        self.assertLessEqual(o.cost, g.cost + 1e-6)
        self.assertTrue(np.all(o.hf <= 1.5 + 1e-9))
        self.assertEqual(len(o.edges), len(g.edges))

    def test_zone_cost_allocates_every_edge(self):
        for d in (design_tree(INLETS, FLOWS, (0.0, 0.0)),
                  design_tree_optimal(INLETS, FLOWS, (0.0, 0.0))):
            self.assertAlmostEqual(float(d.zone_cost.sum()), d.cost)
            self.assertTrue(np.all(d.zone_cost > 0))

    def test_single_inlet_equals_star_formula(self):
        xy, q = [(150.0, 20.0)], [0.003]
        L = float(np.hypot(150.0, 20.0)) * 1.2
        expect_d = next(dd for dd in DEFAULT_DIAMETERS
                        if hw_loss(L, q[0], dd, 140.0) <= 1.5)
        d = design_tree(xy, q, (0.0, 0.0))
        self.assertEqual(len(d.edges), 1)
        self.assertEqual(d.edges[0].d_mm, expect_d)
        self.assertAlmostEqual(d.hf[0], hw_loss(L, q[0], expect_d, 140.0))
        s = star_design(xy, q, (0.0, 0.0))
        self.assertAlmostEqual(float(s["hf"][0]), float(d.hf[0]))
        self.assertEqual(float(s["d_mm"][0]), expect_d)

    def test_roughness_and_cap_parameters(self):
        d130 = design_tree(INLETS, FLOWS, (0.0, 0.0), roughness=130.0)
        d140 = design_tree(INLETS, FLOWS, (0.0, 0.0))
        self.assertTrue(np.all(d130.hf >= d140.hf - 1e-12))
        # 流量大到最大管径也压不住：各边取最末档并标记超限
        huge = [f * 200 for f in FLOWS]
        tight = design_tree(INLETS, huge, (0.0, 0.0), hf_cap=0.01)
        self.assertFalse(tight.feasible)
        self.assertEqual(tight.n_over_cap, 4)
        self.assertTrue(all(e.d_mm == DEFAULT_DIAMETERS[-1] for e in tight.edges))
        self.assertTrue(np.all(tight.hf > 0.01))

    def test_missing_price_or_empty_diameters_raise(self):
        with self.assertRaises(ValueError):
            design_tree(INLETS, FLOWS, (0.0, 0.0), diameters=(90.0, 75.0))
        with self.assertRaises(ValueError):
            design_tree(INLETS, FLOWS, (0.0, 0.0), diameters=())
        with self.assertRaises(ValueError):
            design_tree_optimal(INLETS, FLOWS, (0.0, 0.0), price={90.0: 1.0})


try:
    from shapely.geometry import box
    HAS_SHAPELY = True
except ImportError:                          # shapely 为可选依赖（QGIS 自带）
    HAS_SHAPELY = False


@unittest.skipUnless(HAS_SHAPELY, "未安装 shapely")
class TestTraversableBoundary(unittest.TestCase):
    def test_edges_stay_inside_field(self):
        field = box(-10.0, -10.0, 400.0, 200.0)
        d = design_tree(INLETS, FLOWS, (0.0, 0.0), traversable=field)
        self.assertEqual(len(d.edges), 4)
        self.assertTrue(d.feasible)

    def test_inlet_outside_field_is_disconnected(self):
        field = box(-10.0, -10.0, 250.0, 200.0)      # (300, 0) 与 (300, 100) 在界外
        parent = mst_parents(np.vstack([[0.0, 0.0], INLETS]), traversable=field)
        self.assertEqual(list(parent[:3]), [-1, 0, 1])
        self.assertEqual(list(parent[3:]), [-1, -1])
        d = design_tree(INLETS, FLOWS, (0.0, 0.0), traversable=field)
        self.assertEqual(len(d.edges), 2)
        self.assertTrue(np.all(d.hf[2:] == 0.0))


if __name__ == "__main__":
    unittest.main()
