"""wdrip.zoning 分区求解器测试——与 DripSimulation 同拓扑对照、Hlo 二分、
CU 口径、单区评估。求解器移植自 LateralML planner/zone_irregular.py。"""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from wdrip.zoning.geometry import (col_span, convex_hull, is_convex,
                                   poly_area, random_convex, row_span)
from wdrip.zoning.solver import (ZoneSolver, ZoneSpec, ZoningCancelled,
                                 build_zone, christiansen_cu, coverage_ratio,
                                 evaluate_zone, hw_loss, inlet_candidates)


def _poly(area_m2=400.0, seed=42, n_v=6):
    return random_convex(np.random.default_rng(seed), n_v=n_v, area_m2=area_m2)


def _mid(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return 0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys))


def _aqd_network(geom, h_in):
    """与 build_zone 同拓扑的 aQuaDrip 管网。

    支管链落在毛管间距网格上，逐列毛管按滴头数整数化，每列毛管的首滴头
    合并在支管节点上（k 取 1 或 2 倍），平地、Hazen-Williams。
    """
    from wdrip.network import (DripNetwork, EmitterNode, Junction, Pipe,
                               SourceNode)
    s = geom.spec
    k_lph = s.emit_k * 3.6e6                       # m³/s·m⁻ˣ → L/h·m⁻ˣ
    net = DripNetwork(name="zone")
    xj = float(geom.x_nodes[geom.j_idx])
    if geom.main_len > 1e-6:
        y_src = geom.y_man - geom.main_len if geom.inlet_mode == "mid_bottom" \
            else geom.y_man + geom.main_len
        main_len = geom.main_len
    else:
        y_src = geom.y_man
        main_len = 0.1
    net.add_node(SourceNode("SRC", xj, y_src, elevation=0.0, head=h_in))
    has_lat = {int(i): (int(u), int(d))
               for i, u, d in zip(geom.col_idx, geom.n_up, geom.n_dn)}
    for i, x in enumerate(geom.x_nodes):
        n_up, n_dn = has_lat.get(i, (0, 0))
        k_first = (n_up >= 1) + (n_dn >= 1)
        if k_first:
            node = EmitterNode(f"M{i}", float(x), geom.y_man, elevation=0.0,
                               emitter_k=k_first * k_lph, emitter_x=s.emitter_x)
        else:
            node = Junction(f"M{i}", float(x), geom.y_man, elevation=0.0)
        net.add_node(node)
        if i > 0:
            net.add_link(Pipe(f"MP{i}", f"M{i - 1}", f"M{i}", pipe_type="submain",
                              diameter=s.submain_d_mm, length=s.lateral_spacing,
                              roughness=s.roughness))
    net.add_link(Pipe("MAIN", "SRC", f"M{geom.j_idx}", pipe_type="mainline",
                      diameter=s.main_d_mm, length=main_len, roughness=s.roughness))
    for i, (n_up, n_dn) in has_lat.items():
        x = float(geom.x_nodes[i])
        for nseg, tag, sgn in ((n_up, "U", 1.0), (n_dn, "D", -1.0)):
            prev = f"M{i}"
            for t in range(1, nseg + 1):
                eid = f"{tag}{i}_{t}"
                net.add_node(EmitterNode(eid, x, geom.y_man + sgn * t * s.emitter_spacing,
                                         elevation=0.0, emitter_k=k_lph,
                                         emitter_x=s.emitter_x))
                net.add_link(Pipe(f"{tag}{i}p{t}", prev, eid, pipe_type="lateral",
                                  diameter=s.lateral_d_mm, length=s.emitter_spacing,
                                  roughness=s.roughness))
                prev = eid
    return net


class TestZoneSpec(unittest.TestCase):
    def test_from_aquadrip(self):
        """aQuaDrip 的 k（L/h·m⁻ˣ）换算成额定流量"""
        spec = ZoneSpec.from_aquadrip(0.506, 0.5, 0.3, 0.3)
        self.assertAlmostEqual(spec.emitter_q_lph, 0.506 * 10.0 ** 0.5, places=9)
        self.assertAlmostEqual(spec.emitter_k_lph, 0.506, places=12)
        self.assertAlmostEqual(spec.emit_k, 0.506 / 3.6e6, places=16)
        self.assertEqual(spec.submain_d_mm, 110.0)
        self.assertEqual(spec.roughness, 130.0)

    def test_from_aquadrip_pc_emitter(self):
        spec = ZoneSpec.from_aquadrip(2.0, 0.05, 0.3, 0.3)
        self.assertAlmostEqual(spec.emitter_q_lph, 2.0 * 10.0 ** 0.05, places=12)
        self.assertEqual(spec.emitter_x, 0.05)

    def test_validate(self):
        self.assertEqual(ZoneSpec().validate(), [])
        self.assertTrue(ZoneSpec(lateral_spacing=0).validate())
        self.assertTrue(ZoneSpec(emitter_x=0).validate())
        self.assertTrue(ZoneSpec(submain_d_mm=float("nan")).validate())

    def test_digest_excludes_diameters_that_do_not_affect_lateral(self):
        a = ZoneSpec(submain_d_mm=63.0, main_d_mm=110.0)
        b = ZoneSpec(submain_d_mm=110.0, main_d_mm=200.0)
        self.assertEqual(a.digest(), b.digest())
        self.assertNotEqual(a.digest(), ZoneSpec(roughness=130.0).digest())


class TestGeometry(unittest.TestCase):
    def test_column_integral_matches_area(self):
        """列积分面积 ≈ 鞋带面积（随机凸多边形，偏差 < 2%）"""
        for k in range(3):
            poly = _poly(area_m2=1200.0, seed=100 + k, n_v=5 + 2 * k)
            xs = np.arange(np.ceil(min(x for x, _ in poly) / 0.3),
                           np.floor(max(x for x, _ in poly) / 0.3) + 1) * 0.3
            area_cols = 0.0
            for x in xs:
                sp = col_span(poly, float(x))
                if sp:
                    area_cols += (sp[1] - sp[0]) * 0.3
            self.assertLess(abs(area_cols - poly_area(poly)) / poly_area(poly), 0.02)

    def test_spans_on_rectangle(self):
        rect = [(0.0, 0.0), (30.0, 0.0), (30.0, 40.0), (0.0, 40.0)]
        self.assertEqual(col_span(rect, 12.0), (0.0, 40.0))
        self.assertEqual(row_span(rect, 15.0), (0.0, 30.0))
        self.assertIsNone(col_span(rect, 50.0))
        self.assertAlmostEqual(poly_area(rect), 1200.0)

    def test_hull_is_convex_and_contains_points(self):
        rng = np.random.default_rng(3)
        pts = rng.uniform(-50, 50, size=(40, 2))
        hull = convex_hull(pts)
        self.assertTrue(is_convex(hull))
        self.assertGreaterEqual(poly_area(hull), 0.9 * 100.0 * 100.0 * 0.5)
        self.assertTrue(all(is_convex(_poly(area_m2=900.0, seed=s)) for s in range(4)))

    def test_random_convex_area(self):
        poly = _poly(area_m2=2667.0)
        self.assertAlmostEqual(poly_area(poly) / 2667.0, 1.0, places=12)


class TestBuildZone(unittest.TestCase):
    def setUp(self):
        self.poly = _poly()
        self.spec = ZoneSpec(submain_d_mm=110.0)
        self.cx, self.cy = _mid(self.poly)

    def test_mid_inlet(self):
        geom = build_zone(self.poly, self.cy, "mid_bottom", inlet_x=self.cx,
                          spec=self.spec)
        self.assertGreater(geom.main_len, 0.0)
        self.assertGreater(geom.n_cols, 0)
        self.assertEqual(geom.inlet_mode, "mid_bottom")
        # 汇合点吸附到毛管间距网格
        k = geom.inlet_x / self.spec.lateral_spacing
        self.assertAlmostEqual(k, round(k), places=9)
        self.assertAlmostEqual(float(geom.x_nodes[geom.j_idx]), geom.inlet_x)
        self.assertAlmostEqual(geom.area_m2,
                               geom.n_emitters * self.spec.lateral_spacing
                               * self.spec.emitter_spacing)
        self.assertAlmostEqual(coverage_ratio(geom),
                               geom.area_m2 / max(geom.area_poly, 1e-9))

    def test_end_inlet_has_no_main(self):
        for mode, idx in (("end_left", 0), ("end_right", -1)):
            geom = build_zone(self.poly, self.cy, mode, spec=self.spec)
            self.assertEqual(geom.main_len, 0.0)
            self.assertAlmostEqual(geom.inlet_x, float(geom.x_nodes[idx]))

    def test_invalid_inputs_raise(self):
        ys = [p[1] for p in self.poly]
        with self.assertRaises(ValueError):
            build_zone(self.poly, max(ys) + 5.0, "mid_bottom", inlet_x=self.cx)
        with self.assertRaises(ValueError):
            build_zone(self.poly, self.cy, "mid_bottom")
        with self.assertRaises(ValueError):
            build_zone(self.poly, self.cy, "side_left", inlet_x=self.cx)
        with self.assertRaises(ValueError):
            build_zone(self.poly, self.cy, "mid_bottom", inlet_x=max(
                p[0] for p in self.poly) + 5.0)

    def test_inlet_candidates(self):
        cands = inlet_candidates(self.poly, full=True)
        ids = [c[0] for c in cands]
        self.assertEqual(ids[:5], ["endL", "endR", "mid25", "mid50", "mid75"])
        self.assertTrue(all(c[1] in ("end_left", "end_right", "mid_bottom") for c in cands))
        self.assertTrue(5 <= len(cands) <= 8)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(inlet_candidates(self.poly)), 5)


class TestSolver(unittest.TestCase):
    def setUp(self):
        self.solver = ZoneSolver()
        self.poly = _poly()
        self.spec = ZoneSpec(submain_d_mm=110.0)
        self.cx, self.cy = _mid(self.poly)
        self.geom = build_zone(self.poly, self.cy, "mid_bottom",
                               inlet_x=self.cx, spec=self.spec)

    def test_response_monotone_in_inlet_head(self):
        sols = [self.solver.solve(self.geom, h) for h in (8.0, 10.0, 12.0, 14.0)]
        hmins = [s.h_min for s in sols]
        qs = [s.q_m3s for s in sols]
        self.assertTrue(all(a < b for a, b in zip(hmins, hmins[1:])), msg=str(hmins))
        self.assertTrue(all(a < b for a, b in zip(qs, qs[1:])), msg=str(qs))
        self.assertTrue(all(0 < s.cu <= 100 for s in sols))
        # 曲线口径与精确口径的区流量相差 ~0.2%
        for s in sols:
            self.assertAlmostEqual(s.q_curve_m3s / s.q_m3s, 1.0, delta=0.01)

    def test_hlo_bisection_precision(self):
        h_lo, censored = self.solver.min_inlet_head(self.geom)
        self.assertFalse(censored)
        self.assertTrue(4.0 < h_lo < 18.0)
        # 真实交点落在 (h_lo − 0.06, h_lo + 0.06) 内
        self.assertLess(self.solver.solve(self.geom, h_lo - 0.06).h_min, 8.0)
        self.assertGreaterEqual(self.solver.solve(self.geom, h_lo + 0.06).h_min, 8.0)

    def test_hlo_censored_when_unreachable(self):
        # 阈值高于 18 m 进口下能达到的最小压力 → 截尾（真值不可知）
        h18 = self.solver.solve(self.geom, 18.0).h_min
        self.assertLess(h18, 18.0)
        h_lo, censored = self.solver.min_inlet_head(self.geom, h_min_req=h18 + 0.5)
        self.assertTrue(censored)
        self.assertEqual(h_lo, 18.0)
        # 阈值恰为 18 m 进口下的最小压力时不再截尾
        self.assertFalse(self.solver.min_inlet_head(self.geom, h_min_req=h18 - 1e-9)[1])

    def test_hlo_bracket_edges(self):
        # 阈值取 0：下界处即满足
        h_lo, censored = self.solver.min_inlet_head(self.geom, h_min_req=0.0)
        self.assertEqual((h_lo, censored), (4.0, False))

    def test_main_end_is_closed_form_hazen_williams(self):
        """竖直主管：汇合节点压力 = 进口水头 − Hazen-Williams 损失"""
        h_in = 12.0
        sol = self.solver.solve(self.geom, h_in)
        hf = hw_loss(self.geom.main_len, sol.q_curve_m3s,
                     self.spec.main_d_mm, self.spec.roughness)
        self.assertAlmostEqual(sol.p_junction, h_in - hf, delta=2e-3)
        self.assertGreater(hf, 0.0)

    def test_flow_cap_head(self):
        q10 = self.solver.manifold_solve(self.geom, 10.0)[1]
        h_cap, status = self.solver.max_inlet_head(self.geom, q10 * 1.05)
        self.assertEqual(status, "ok")
        self.assertTrue(10.0 < h_cap < 18.0)
        self.assertAlmostEqual(self.solver.manifold_solve(self.geom, h_cap)[1] / q10,
                               1.05, delta=0.03)
        self.assertEqual(self.solver.max_inlet_head(self.geom, q10 * 0.5)[:2],
                         (4.0, "below"))
        h_hi, st = self.solver.max_inlet_head(self.geom, q10 * 50)
        self.assertEqual((h_hi, st), (18.0, "unreached"))

    def test_lateral_response_cache(self):
        a = self.solver.lateral_response(self.spec, 12)
        b = self.solver.lateral_response(self.spec, 12)
        self.assertIs(a, b)
        self.assertIsNot(a, self.solver.lateral_response(self.spec, 13))
        self.solver.clear_cache()
        self.assertIsNot(a, self.solver.lateral_response(self.spec, 12))

    def test_cu_formula_matches_uniformity_analyzer(self):
        from wdrip.analysis import UniformityAnalyzer
        rng = np.random.default_rng(5)
        for _ in range(3):
            q = rng.uniform(0.5, 3.0, size=200)
            self.assertAlmostEqual(christiansen_cu(q),
                                   UniformityAnalyzer.cu(q), places=12)


class TestAgainstDripSimulation(unittest.TestCase):
    """同一布管约定下，解析求解器与 aQuaDrip 的 DripSimulation 对照"""

    def _compare(self, spec, mode="mid_bottom"):
        try:
            import wntr  # noqa: F401
        except ImportError:
            self.skipTest("未安装 wntr")
        from wdrip.analysis import UniformityAnalyzer
        from wdrip.simulation import DripSimulation
        poly = _poly()
        cx, cy = _mid(poly)
        geom = build_zone(poly, cy, mode, inlet_x=None if mode.startswith("end") else cx,
                          spec=spec)
        h_in = 10.0
        ref = ZoneSolver().solve(geom, h_in)
        net = _aqd_network(geom, h_in)
        res = DripSimulation(net, precision="high").run(duration=0)
        self.assertTrue(res.success, msg=res.message)
        emitters = [n for n in net.nodes.values() if getattr(n, "emitter_k", 0) > 0]
        k_lph = spec.emit_k * 3.6e6
        p = np.array([float(res.node_pressure[n.id][0]) for n in emitters])
        # 每列毛管的首滴头合并在支管节点上（k 为 1 或 2 倍）：拆回单个滴头
        q = np.concatenate([
            np.full(int(round(n.emitter_k / k_lph)),
                    float(res.emitter_flow[n.id][0]) / round(n.emitter_k / k_lph))
            for n in emitters])
        self.assertEqual(len(q), ref.n_emitters)
        self.assertLessEqual(abs(float(p.min()) - ref.h_min), 0.02,
                             msg=f"h_min 解析 {ref.h_min:.4f} vs 模拟 {p.min():.4f}")
        ratio = float(q.sum()) / (ref.q_m3s * 3.6e6)
        self.assertTrue(0.99 <= ratio <= 1.01, msg=f"流量比 {ratio:.4f}")
        self.assertLessEqual(abs(ref.cu - UniformityAnalyzer.cu(q)), 0.1,
                             msg=f"CU 解析 {ref.cu:.3f} vs 模拟 {UniformityAnalyzer.cu(q):.3f}")
        return ref

    def test_non_pressure_compensating_x05(self):
        ref = self._compare(ZoneSpec(submain_d_mm=110.0))
        self.assertGreater(ref.h_min, 0.0)

    def test_compensating_x015(self):
        self._compare(ZoneSpec(emitter_x=0.15, submain_d_mm=63.0))

    def test_end_inlet_x05(self):
        self._compare(ZoneSpec(submain_d_mm=110.0), mode="end_right")


class TestEvaluateZone(unittest.TestCase):
    RECT = [(0.0, 0.0), (30.0, 0.0), (30.0, 40.0), (0.0, 40.0)]     # 1200 m² = 1.8 亩
    # 宽而扁的区 + 更粗的竖引水管：中部进水才划算（区高 < 多口系数 × 区宽）
    WIDE = [(0.0, 0.0), (90.0, 0.0), (90.0, 40.0), (0.0, 40.0)]
    WIDE_SPEC = ZoneSpec(emitter_q_lph=1.4, submain_d_mm=110.0, main_d_mm=160.0)

    def test_compact_rectangle_best_inlet_is_end(self):
        """支管与竖引水管同径时，紧凑的区以端部进水水头最低（无需满流量主管）"""
        ev = evaluate_zone(self.RECT, ZoneSpec(submain_d_mm=110.0),
                           source_head_m=12.0)
        self.assertTrue(ev.convex)
        self.assertAlmostEqual(ev.hull_ratio, 1.0)
        self.assertAlmostEqual(ev.area_m2, 1200.0)
        self.assertIsNotNone(ev.best)
        self.assertIn(ev.best.cid, ("endL", "endR"))
        self.assertGreaterEqual(ev.best.eta, 0.99)
        self.assertTrue(ev.meets_source)
        self.assertEqual(ev.best.main_len, 0.0)
        self.assertAlmostEqual(ev.best.submain_x0, 0.0)
        self.assertAlmostEqual(ev.best.submain_x1, 30.0)
        self.assertEqual(len(ev.inlets), len(inlet_candidates(self.RECT, full=True)))
        self.assertLessEqual(ev.best.h_lo, min(r.h_lo for r in ev.inlets
                                               if r.error is None))
        for r in ev.inlets:
            if r.error is None:
                self.assertTrue(4.0 <= r.h_lo <= 18.0)
                self.assertTrue(0 < r.cu <= 100)
                self.assertGreater(r.q_lph, 0)
                self.assertGreaterEqual(r.eta, 0.99)

    def test_wide_flat_zone_best_inlet_is_mid(self):
        ev = evaluate_zone(self.WIDE, self.WIDE_SPEC)
        self.assertIsNotNone(ev.best)
        self.assertTrue(ev.best.cid.startswith("mid"), msg=ev.best.cid)
        self.assertGreater(ev.best.main_len, 0.0)
        self.assertAlmostEqual(ev.best.submain_x1 - ev.best.submain_x0, 90.0)
        self.assertIsNone(ev.meets_source)          # 未给水源水头

    def test_spec_monotone(self):
        """固定进口水头下：流量大 / 糙率低 / 毛管细 → 最不利滴头压力更低；H_lo 不降"""
        rect = self.WIDE
        solver = ZoneSolver()

        def h_min(spec):
            geom = build_zone(rect, 20.0, "mid_bottom", inlet_x=45.0, spec=spec)
            return solver.solve(geom, 12.0).h_min

        def h_lo(spec):
            geom = build_zone(rect, 20.0, "mid_bottom", inlet_x=45.0, spec=spec)
            return solver.min_inlet_head(geom)[0]

        base = ZoneSpec(emitter_q_lph=1.4, submain_d_mm=110.0, main_d_mm=160.0)
        for worse in (ZoneSpec(emitter_q_lph=2.0, submain_d_mm=110.0, main_d_mm=160.0),
                      ZoneSpec(emitter_q_lph=1.4, submain_d_mm=110.0, main_d_mm=160.0,
                               roughness=130.0),
                      ZoneSpec(emitter_q_lph=1.4, submain_d_mm=110.0, main_d_mm=160.0,
                               lateral_d_mm=12.0)):
            self.assertLess(h_min(worse), h_min(base))
            self.assertLessEqual(h_lo(base), h_lo(worse))

    def test_flow_cap_head(self):
        ev = evaluate_zone(self.RECT, ZoneSpec(submain_d_mm=110.0),
                           q_cap_m3s=10.0 / 3600.0)
        for r in ev.inlets:
            if r.error is None:
                self.assertIn(r.cap_status, ("below", "ok", "unreached"))
                self.assertIsNotNone(r.h_cap)
                self.assertEqual(r.cap_status, "below")     # 10 m³/h 低于 4 m 进口时的区流量
                self.assertEqual(r.h_cap, 4.0)
        big = evaluate_zone(self.RECT, ZoneSpec(submain_d_mm=110.0),
                            q_cap_m3s=500.0 / 3600.0)
        self.assertTrue(all(r.cap_status == "unreached" and r.h_cap == 18.0
                            for r in big.inlets if r.error is None))

    def test_non_convex_input_uses_hull(self):
        l_shape = [(0.0, 0.0), (40.0, 0.0), (40.0, 20.0), (20.0, 20.0),
                   (20.0, 40.0), (0.0, 40.0)]                 # L 形 1200 m²
        ev = evaluate_zone(l_shape, ZoneSpec(submain_d_mm=110.0))
        self.assertFalse(ev.convex)
        self.assertLess(ev.hull_ratio, 0.9)
        self.assertTrue(is_convex(ev.polygon))
        self.assertAlmostEqual(poly_area(ev.polygon), 1400.0)   # 凸包 = 矩形 + 梯形
        self.assertAlmostEqual(ev.area_m2, 1200.0)
        self.assertAlmostEqual(ev.hull_ratio, 1200.0 / 1400.0)

    def test_cancel_and_bad_inputs(self):
        with self.assertRaises(ZoningCancelled):
            evaluate_zone(self.RECT, cancel=lambda: True)
        with self.assertRaises(ValueError):
            evaluate_zone([(0.0, 0.0), (10.0, 0.0), (5.0, 0.0)])
        with self.assertRaises(ValueError):
            evaluate_zone(self.RECT, ZoneSpec(lateral_spacing=-1.0))


if __name__ == "__main__":
    unittest.main()
