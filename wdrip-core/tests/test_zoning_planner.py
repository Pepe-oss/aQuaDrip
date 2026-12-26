"""wdrip.zoning 规划器测试——论文 field2 案例复现、默认模式、原点无关性、
取消与进度钩子、引擎选择、配置校验、树状主管。

夹具 tests/data/zoning/field2_*.npz 由论文案例栅格（785.5 亩，7.9 m 分辨率）
转存；期望值取自 LateralML code/results/exact_ablation 的存档摘要。

设置环境变量 WDRIP_SLOW_TESTS=1 时额外跑全量精确复核（约 2 分钟/案例）。
"""

import copy
import dataclasses
import math
import os
import sys
import time
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from wdrip.zoning import (DEFAULT_CLEARANCE_M as CLEARANCE, MU, NODE_APPROACH_M,
                          NODE_CLEARANCE_FACTOR, PriorityGrid, PlannerConfig, ZoneSpec,
                          ZoningCancelled, design_mainline, plan, seg_seg_distance,
                          trimmed_obstacles, verify)
from wdrip.zoning import planner as zp
from wdrip.zoning import surrogate as zs
from wdrip.zoning.planner import required_head, resolve_engine, zone_costs

FIX_DIR = os.path.join(os.path.dirname(__file__), "data", "zoning")
SLOW = os.environ.get("WDRIP_SLOW_TESTS") == "1"

PAPER = {
    "kmeans": dict(n_domains=9, n_zones=116, imp_frac=0.0199, h_req=14.6,
                   infeasible=0, cost=449816, coverage=0.9966, n_queries=425,
                   n_cands=3151, thetas=[165, 0, 45, 0, 15, 15, 165, 165, 90]),
    "ossmz": dict(n_domains=5, n_zones=98, imp_frac=0.0, h_req=14.31,
                  infeasible=0, cost=420621, coverage=0.9992,
                  thetas=[0, 165, 0, 15, 135]),
}


def load_case(name):
    with np.load(os.path.join(FIX_DIR, f"field2_{name}.npz")) as d:
        grid = PriorityGrid(d["mask"], d["prio"], float(d["scale"]))
        src = tuple(float(v) for v in d["src_xy"])
    return grid, src


def paper_config(**kwargs):
    """论文案例设置：四个条件全开、面积帽 9.1 亩、水源水头 15 m、支管 Φ110。"""
    return PlannerConfig.from_string("1111", zone_cap_area_m2=9.1 * MU,
                                     source_head_m=15.0,
                                     spec=ZoneSpec(submain_d_mm=110.0), **kwargs)


def synthetic_grid(w_m=200.0, h_m=160.0, cell=2.0, origin=(0.0, 0.0)):
    """合成田块：左右两半各一个优先度类（各 100 × 160 m = 24 亩）。"""
    nx, ny = int(round(w_m / cell)), int(round(h_m / cell))
    mask = np.ones((ny, nx), bool)
    prio = (np.where(np.arange(nx)[None, :] < nx // 2, 2, 1).astype(np.int16)
            * mask)
    return PriorityGrid(mask, prio, cell, origin_x=origin[0], origin_y=origin[1])


class TestPaperField2(unittest.TestCase):
    """论文 field2 田块两个优先度案例（纯代理口径 = 论文配置）"""

    @classmethod
    def setUpClass(cls):
        cls.results = {}
        for name in PAPER:
            grid, src = load_case(name)
            cls.results[name] = plan(grid, paper_config(trust_min_area_m2=0.0),
                                     source_xy=src, tag=name)

    def _check(self, name):
        res = self.results[name]
        ref = PAPER[name]
        self.assertEqual(res.n_domains, ref["n_domains"])
        self.assertEqual(res.n_zones, ref["n_zones"])
        self.assertAlmostEqual(res.imp_frac, ref["imp_frac"], places=4)
        self.assertAlmostEqual(res.h_req, ref["h_req"], places=2)
        self.assertEqual(res.infeasible, ref["infeasible"])
        self.assertEqual(int(res.cost), ref["cost"])
        self.assertAlmostEqual(res.coverage, ref["coverage"], places=4)
        self.assertEqual([int(t) for t in res.thetas], ref["thetas"])
        self.assertEqual(res.uncovered_domains, [])
        self.assertEqual(res.engine, "surrogate")
        self.assertEqual(res.notes, [])

    def test_kmeans_matches_paper(self):
        self._check("kmeans")
        res = self.results["kmeans"]
        self.assertEqual(res.n_queries, 425)
        self.assertEqual(res.n_cands, 3151)

    def test_ossmz_matches_paper(self):
        self._check("ossmz")

    def test_fixture_matches_paper_field(self):
        grid, _src = load_case("kmeans")
        self.assertEqual(grid.mask.shape, (142, 83))
        self.assertAlmostEqual(grid.cell_m, 7.8992, places=4)
        self.assertAlmostEqual(grid.area_m2 / MU, 785.5, places=1)

    def test_zone_records_complete(self):
        res = self.results["kmeans"]
        labels = set()
        for z in res.zones:
            self.assertGreater(len(z.polygon_uv), 3)
            self.assertEqual(len(z.polygon_xy), len(z.polygon_uv))
            self.assertGreater(z.area_m2, 0)
            self.assertEqual(z.method, "surrogate")
            self.assertIsNotNone(z.submain_x0)
            self.assertIsNotNone(z.submain_x1)
            self.assertGreaterEqual(z.n_emitters, 1)
            self.assertGreaterEqual(z.eta, 0.9)
            self.assertGreater(z.h_lo, 0)
            labels.add(z.label)
            self.assertEqual(z.theta, res.domain_summaries[z.dom].theta)
        # 四个优先度类都有分区
        self.assertTrue(labels <= {1, 2, 3, 4})
        self.assertEqual(len(labels), 4)

    def test_aggregates_consistent_with_zones(self):
        res = self.results["kmeans"]
        imp = (sum(z.imp * z.area_mu for z in res.zones)
               / sum(z.area_mu for z in res.zones))
        self.assertAlmostEqual(res.imp_frac, round(imp, 4), places=6)
        self.assertEqual(res.h_req, max(z.h_eff_need for z in res.zones))
        self.assertAlmostEqual(required_head(res, exact=False), res.h_req, delta=0.01)
        costs = zone_costs(res)
        self.assertAlmostEqual(costs["total"], sum(
            z.cost_man + z.cost_lat + z.cost_valve + z.cost_main for z in res.zones),
            delta=1e-6)

    def test_verify_subset(self):
        """抽 1/8 的区做精确复核：可行性不翻转，误差与论文全量口径同量级"""
        full = self.results["kmeans"]
        sub = copy.copy(full)
        sub.zones = full.zones[::8]
        rep = verify(sub)
        self.assertEqual(rep.n, len(sub.zones))
        self.assertEqual((rep.n_skipped, rep.flips), (0, 0))
        self.assertTrue(0.2 <= rep.mae <= 0.7, msg=f"MAE={rep.mae:.3f}")
        self.assertLessEqual(rep.max, 6.5)
        for z in sub.zones:
            self.assertIsNotNone(z.h_lo_exact)
            self.assertTrue(0 < z.cu <= 100)
            self.assertTrue(z.feasible_exact)
        self.assertTrue(sub.verified)

    @unittest.skipUnless(SLOW, "全量精确复核约 2 分钟/案例，设置 WDRIP_SLOW_TESTS=1 运行")
    def test_verify_full_matches_paper(self):
        for name, mae, p95, mx in (("kmeans", 0.403, 1.415, 5.938),
                                   ("ossmz", 0.364, 0.933, 5.458)):
            rep = verify(self.results[name])
            self.assertEqual(rep.n, PAPER[name]["n_zones"])
            self.assertAlmostEqual(rep.mae, mae, delta=0.02, msg=name)
            self.assertAlmostEqual(rep.p95, p95, delta=0.05, msg=name)
            self.assertAlmostEqual(rep.max, mx, delta=0.05, msg=name)
            self.assertEqual(rep.flips, 0)


class TestDefaultMode(unittest.TestCase):
    """默认模式下小于 0.13 ha 的区改精确求解：区数与行向不变，所需水头不升"""

    @classmethod
    def setUpClass(cls):
        grid, src = load_case("kmeans")
        cls.res = plan(grid, paper_config(), source_xy=src, tag="kmeans_default")

    def test_zone_layout_unchanged_and_small_zones_exact(self):
        res = self.res
        ref = PAPER["kmeans"]
        self.assertEqual(res.n_zones, ref["n_zones"])
        self.assertEqual([int(t) for t in res.thetas], ref["thetas"])
        self.assertAlmostEqual(res.coverage, ref["coverage"], places=4)
        small = [z for z in res.zones if z.area_m2 < res.config.trust_min_area_m2]
        self.assertTrue(small)
        self.assertTrue(all(z.method == "exact" for z in small))
        self.assertTrue(all(z.method == "surrogate" for z in res.zones
                            if z.area_m2 >= res.config.trust_min_area_m2))
        self.assertLessEqual(res.h_req, ref["h_req"])

    def test_mainline_tree(self):
        res = self.res
        spec = res.config.spec
        t0 = time.perf_counter()
        design = design_mainline(res, optimal=True)
        seconds = time.perf_counter() - t0
        self.assertIs(res.mainline, design)
        # 阀门上游点重合的分区共用一个树节点
        n_unique = len({tuple(np.round(z.valve_points_xy(spec)[0], 6)) for z in res.zones})
        self.assertLessEqual(n_unique, res.n_zones)
        self.assertEqual(len(design.edges), n_unique)
        self.assertEqual(len(design.hf), n_unique)
        self.assertTrue(design.feasible)
        self.assertLessEqual(float(design.hf.max()),
                             res.config.main_loss_cap_m + 1e-9)
        self.assertAlmostEqual(design.cost, sum(e.cost for e in design.edges))
        self.assertAlmostEqual(design.length, sum(e.length for e in design.edges))
        self.assertTrue(all(e.flow > 0 for e in design.edges))
        self.assertEqual(len(design.zone_cost), n_unique)
        self.assertAlmostEqual(float(design.zone_cost.sum()), design.cost)
        # 树状主管不比逐区专用管（星形估算）更长
        self.assertLessEqual(design.length,
                             sum(z.d_main_m for z in res.zones) + 1e-6)
        self.assertTrue(all(z.hf_main_mst is not None for z in res.zones))
        # 避让布线：论文田块的树边全部接通，折线的落点都在子节点的阀门上游点上。
        # 端部进水的分区成排相邻时，阀门上游点落在两个分区支管端头之间、与对面端头
        # 只隔一个间距，按完整间距只剩一条垂直的引出方向——所以节点进出的短程
        #（≤ NODE_APPROACH_M 个间距）按 NODE_CLEARANCE_FACTOR 倍间距校验，其余线段
        # 一律按完整间距
        nodes = [tuple(res.source_xy)] + [res.zones[m[0]].valve_points_xy(spec)[0]
                                          for m in res.mainline_members]
        trimmed = trimmed_obstacles([s for z in res.zones for s in z.hardware_xy(spec)],
                                    nodes, CLEARANCE).reshape(-1, 4)
        self.assertEqual(design.n_blocked, 0)
        self.assertGreater(design.n_detour, 0)
        # 共用干管段归流量大的子边所有：按 BFS 顺序布线时，Φ315 的树边 84→80 要从
        # Φ160 的干管上接出（40.9 m），大流量分区多损失约 0.8 m
        self.assertEqual(design.n_trunk_undersized, 0)
        worst = {"node": np.inf, "full": np.inf}

        def clearance(p, q, o):
            return float(seg_seg_distance(np.array(p), np.array(q), np.array(o[:2]), np.array(o[2:])))

        for e in design.edges:
            self.assertFalse(e.blocked)
            path = e.path or [nodes[e.parent], nodes[e.child]]
            self.assertEqual(tuple(np.round(path[-1], 6)), tuple(np.round(nodes[e.child], 6)))
            for i, (p, q) in enumerate(zip(path[:-1], path[1:])):
                d = min(clearance(p, q, o) for o in trimmed)
                short = math.hypot(q[0] - p[0], q[1] - p[1]) <= NODE_APPROACH_M * CLEARANCE * (1 + 1e-9)
                kind = "node" if short and i in (0, len(path) - 2) else "full"
                worst[kind] = min(worst[kind], d)
        self.assertGreaterEqual(worst["full"], CLEARANCE - 1e-6, "非节点短程的线段没有保持完整间距")
        self.assertGreaterEqual(worst["node"], NODE_CLEARANCE_FACTOR * CLEARANCE - 1e-6,
                                "节点进出短程低于放宽后的间距")
        # 放宽确有必要：论文田块上有节点短程落在完整间距之内（不放宽就有 4 条边接不出）
        self.assertLess(worst["node"], CLEARANCE - 1e-3)
        # 造价汇总取的是 res.mainline（此时就是布线后的设计）
        costs = zone_costs(res)
        self.assertAlmostEqual(costs["mainline"], design.cost)
        self.assertGreater(costs["total"], 0)
        # 对照：直线口径（不避让）的长度与造价都不超过布线后的
        straight = design_mainline(res, optimal=True, avoid=False)
        self.assertTrue(all(e.path is None and not e.blocked for e in straight.edges))
        self.assertGreater(design.length, straight.length)
        self.assertGreater(design.cost, straight.cost)
        self.assertAlmostEqual(zone_costs(res)["mainline"], straight.cost)
        print(f"\n  论文田块主管避让布线：{len(design.edges)} 条边，{design.n_detour} 条绕行，"
              f"{design.n_blocked} 条绕不开，{design.n_trunk_undersized} 条干管偏小，"
              f"{straight.length:.0f} → {design.length:.0f} m，"
              f"{straight.cost:,.0f} → {design.cost:,.0f} 元，{seconds:.2f}s；"
              f"间距：节点短程 ≥ {worst['node']:.3f} m，其余 ≥ {worst['full']:.3f} m")
        self.assertFalse(res.verified)


class TestSyntheticField(unittest.TestCase):
    """合成田块上的快速检查：默认流程、原点无关性、钩子、引擎选择"""

    @classmethod
    def setUpClass(cls):
        cls.base = plan(synthetic_grid(), tag="syn")

    def test_basic_plan(self):
        res = self.base
        self.assertEqual(res.n_domains, 2)
        self.assertGreaterEqual(res.n_zones, 2)
        self.assertEqual(res.engine, "surrogate")
        self.assertGreater(res.coverage, 0.95)
        self.assertEqual(res.cell_m, 2.0)
        self.assertGreater(res.h_req, res.config.h_min_req_m)
        self.assertEqual(res.origin_xy, (0.0, 0.0))
        for z in res.zones:
            self.assertIn(int(z.theta), res.config.thetas)
            self.assertIn(z.inlet_mode, ("end_left", "end_right", "mid_bottom"))
            self.assertIsNotNone(z.inlet_xy)
            # 局部系几何落在田块包络内（行号向下增大 → y ≤ 0）
            for x, y in z.polygon_xy:
                self.assertTrue(-2 <= x <= 202 and -162 <= y <= 2, msg=f"{x},{y}")
        self.assertEqual([int(t) for t in res.thetas], [0, 0])

    def test_origin_invariance(self):
        """网格原点平移后分区布局不变；地图坐标 = 局部坐标 + 原点"""
        origin = (500000.0, 3300000.0)
        res = plan(synthetic_grid(origin=origin), tag="syn_shift")
        self.assertEqual(res.n_zones, self.base.n_zones)
        self.assertEqual(res.thetas, self.base.thetas)
        self.assertAlmostEqual(res.h_req, self.base.h_req, places=6)
        self.assertAlmostEqual(res.cost, self.base.cost, places=6)
        # 局部坐标系下的几何逐点相同；地图坐标 = 局部坐标 + 原点
        res_cell = synthetic_grid(origin=origin)
        for a, b in zip(self.base.zones, res.zones):
            self.assertEqual(a.polygon_uv, b.polygon_uv)
            self.assertEqual(a.inlet_uv, b.inlet_uv)
            self.assertEqual(a.polygon_xy, b.polygon_xy)
            self.assertEqual(a.inlet_xy, b.inlet_xy)
            for x, y in b.polygon_xy:
                mx, my = res_cell.to_map(x, y)
                self.assertAlmostEqual(mx, x + origin[0], places=6)
                self.assertAlmostEqual(my, y + origin[1], places=6)
        self.assertEqual(res.origin_xy, origin)

    def test_progress_and_cancel(self):
        seen = []

        def progress(frac, msg):
            seen.append((frac, msg))

        res = plan(synthetic_grid(), progress=progress, tag="prog")
        self.assertGreater(len(seen), 10)
        fr = [f for f, _ in seen]
        self.assertEqual(fr, sorted(fr))
        self.assertEqual((fr[0], fr[-1]), (0.0, 1.0))
        self.assertEqual(res.n_zones, self.base.n_zones)

        calls = {"n": 0}

        def cancel():
            calls["n"] += 1
            return calls["n"] > 3

        with self.assertRaises(ZoningCancelled):
            plan(synthetic_grid(), cancel=cancel, tag="cancel")
        sub = copy.copy(self.base)
        sub.zones = self.base.zones[:3]
        with self.assertRaises(ZoningCancelled):
            verify(sub, cancel=lambda: True)

    def test_no_priority_rejected(self):
        """田块内没有任何带类标签的格元 → 明确报错，而不是在切带处崩掉"""
        g = synthetic_grid()
        g.priority = np.zeros_like(g.priority)
        for grouping in (True, False):
            with self.assertRaisesRegex(ValueError, "优先度"):
                plan(g, PlannerConfig(priority_grouping=grouping), tag="empty")
        # 部分格元未分类（0）仍可规划：未分类部分作为碎片处理
        g = synthetic_grid()
        g.priority[:, 5:15] = 0
        res = plan(g, tag="partial")
        self.assertEqual(res.n_domains, 2)
        self.assertGreater(res.n_zones, 0)

    def test_resolve_engine_keeps_config(self):
        cfg = PlannerConfig()
        eff, surr, notes = resolve_engine(cfg)
        self.assertEqual((eff.engine, notes), ("surrogate", []))
        self.assertIsNotNone(surr)                    # 包内模型可用
        self.assertIsNot(eff, cfg)
        self.assertEqual(cfg.engine, "surrogate")

    def test_resolve_engine_out_of_domain(self):
        ood = PlannerConfig(spec=ZoneSpec(submain_d_mm=110.0, lateral_d_mm=12.0))
        eff, surr, notes = resolve_engine(ood)
        self.assertEqual(eff.engine, "exact")
        self.assertIsNone(surr)
        self.assertTrue(notes and "毛管" in notes[0])
        self.assertEqual(ood.engine, "surrogate")

    def test_resolve_engine_missing_model(self):
        old = zs.MODEL_PATH
        zs.MODEL_PATH = "/nonexistent/zone_surrogate.npz"
        try:
            eff, surr, notes = resolve_engine(PlannerConfig())
        finally:
            zs.MODEL_PATH = old
        self.assertEqual(eff.engine, "exact")
        self.assertIsNone(surr)
        self.assertTrue(notes and "不可用" in notes[0])
        self.assertEqual(resolve_engine(PlannerConfig(engine="hybrid"))[0].engine,
                         "hybrid")
        self.assertEqual(resolve_engine(PlannerConfig(engine="exact"))[2], [])

    def test_invalid_config_raises(self):
        grid = synthetic_grid()
        with self.assertRaises(ValueError):
            plan(grid, PlannerConfig(engine="magic"))
        with self.assertRaises(ValueError):
            plan(grid, PlannerConfig(spec=ZoneSpec(emitter_q_lph=-1.0)))
        with self.assertRaises(ValueError):
            plan(grid, PlannerConfig(thetas=()))
        with self.assertRaises(ValueError):
            PlannerConfig.from_string("11")
        with self.assertRaises(ValueError):
            PriorityGrid(np.zeros((4, 4), bool), np.zeros((4, 4)), 2.0)
        with self.assertRaises(ValueError):
            PriorityGrid(np.ones((4, 4), bool), np.zeros((3, 4)), 2.0)

    def test_priority_grouping_off(self):
        """条件①=0：整块田一个域"""
        res = plan(synthetic_grid(), PlannerConfig.from_string("0011"), tag="nogroup")
        self.assertEqual(res.n_domains, 1)
        self.assertGreaterEqual(res.n_zones, 1)

    def test_design_mainline_needs_zones(self):
        with self.assertRaises(ValueError):
            design_mainline(dataclasses.replace(self.base, zones=[]))
        with self.assertRaises(ValueError):
            design_mainline(dataclasses.replace(self.base, zones=[
                dataclasses.replace(self.base.zones[0], inlet_point_xy=None)]))

    def test_inlet_point(self):
        """H_lo 所在点：端部进水 = 支管端节点；底边进水 = 引水管与边界交点"""
        from wdrip.zoning import build_zone
        spec = self.base.config.spec
        seen_mid = seen_end = False
        for z in self.base.zones:
            geom = build_zone(z.polygon_uv, z.y_man, z.inlet_mode,
                              inlet_x=z.inlet_x, spec=spec)
            u, v = z.inlet_point_uv
            if z.inlet_mode == "mid_bottom":
                self.assertAlmostEqual((u, v), (geom.inlet_x,
                                                geom.y_man - geom.main_len))
                self.assertAlmostEqual(v, min(p[1] for p in z.polygon_uv), delta=1.0)
                seen_mid = True
            else:
                self.assertEqual((u, v), z.submain_end_uv)
                seen_end = True
        self.assertTrue(seen_end or seen_mid)


class TestConfig(unittest.TestCase):
    def test_tag_desc_price(self):
        cfg = PlannerConfig.from_string("1010")
        self.assertEqual(cfg.tag(), "1010")
        for part in ("优先度硬分域", "碎片独立", "逐域行向", "不限区数"):
            self.assertIn(part, cfg.desc())
        self.assertEqual(cfg.price(16.0), 0.06)
        self.assertEqual(cfg.price(110.0), 1.45)
        self.assertEqual(cfg.price(111.0), 1.45)         # 无精确档位取最近档
        self.assertAlmostEqual(cfg.zone_flow(4500.0), 4500.0 / 0.09 * 2.0 / 3.6e6)
        self.assertEqual(PlannerConfig().engine, "surrogate")
        self.assertEqual(PlannerConfig().spec.submain_d_mm, 110.0)
        self.assertEqual(PlannerConfig.from_string("1111").tag(), "1111")

    def test_grid_helpers(self):
        grid = synthetic_grid()
        self.assertAlmostEqual(grid.area_m2, 32000.0)
        self.assertEqual(grid.to_map(1.0, 2.0), (1.0, 2.0))
        sx, sy = grid.default_source()
        self.assertAlmostEqual(sx, 99.0)              # (99 + 0) / 2 × 2 m
        self.assertAlmostEqual(sy, -(79 + 5) * 2.0)   # 下缘外 5 个格元
        self.assertEqual(zp.UNREACHABLE_H_REQ, 99.0)
        self.assertIn("surrogate", zp.ENGINES)


if __name__ == "__main__":
    unittest.main()
