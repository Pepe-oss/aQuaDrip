"""wdrip.zoning 分区代理测试——特征列与权重维度、适用域判定、糙度修正、
与精确解的一致性。"""

import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from wdrip.zoning import surrogate as zs
from wdrip.zoning.geometry import col_span, random_convex
from wdrip.zoning.solver import (ZoneSolver, ZoneSpec, build_zone,
                                 coverage_ratio, inlet_candidates)


def _poly(area_m2, seed=11, n_v=7):
    poly = random_convex(np.random.default_rng(seed), n_v=n_v, area_m2=area_m2)
    ys = [p[1] for p in poly]
    span = max(ys) - min(ys)
    if span > 84.0:                      # 压回训练形状域（高度 ≤ 84 m）
        poly = [(x, y * 84.0 / span) for x, y in poly]
    return poly


class TestSurrogateModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sur = zs.load_surrogate()
        cls.poly = _poly(6 * zs.MU)      # 6 亩，训练面积轴下端

    def test_model_loads_with_expected_shapes(self):
        self.assertIsNotNone(self.sur)
        self.assertEqual(zs.N_FEATURES, 39)
        self.assertEqual(zs.N_SHAPE_FEAT + zs.N_SPEC_FEAT + zs.N_INLET_FEAT, 39)
        self.assertEqual(self.sur.mu.shape, (39,))
        self.assertEqual(self.sur.sd.shape, (39,))
        self.assertEqual([w.shape for w in self.sur.W],
                         [(256, 39), (256, 256), (256, 256), (4, 256)])
        self.assertEqual([b.shape for b in self.sur.b],
                         [(256,), (256,), (256,), (4,)])
        self.assertTrue(np.all(self.sur.sd > 0))

    def test_missing_model(self):
        self.assertIsNone(zs.load_surrogate("/nonexistent/zone_surrogate.npz"))
        with self.assertRaises(FileNotFoundError):
            zs.NumpySurrogate("/nonexistent/zone_surrogate.npz")
        self.assertTrue(os.path.exists(zs.MODEL_PATH))

    def test_feature_rows(self):
        spec = ZoneSpec(submain_d_mm=110.0)
        rows, metas = zs.feature_rows(self.poly, spec)
        cands = inlet_candidates(self.poly, full=True)
        self.assertEqual(len(rows), len(cands))
        self.assertEqual(metas, cands)
        for row, meta in zip(rows, metas):
            self.assertEqual(len(row), 39)
            self.assertTrue(all(np.isfinite(row)))
            self.assertEqual(row[-1], 0.0 if meta[0].startswith("end") else 1.0)
        # 进口编码：端部 0/1，mid 按比例
        self.assertEqual([zs.inlet_xfrac(c[0]) for c in cands[:5]],
                         [0.0, 1.0, 0.25, 0.5, 0.75])
        # 规格特征：log s, x, log q, log D_lat, log D_man, log 面积（亩）
        a_mu = zs.poly_area(self.poly) / zs.MU
        s = spec
        self.assertEqual(rows[0][30:36], zs.spec_features(
            s.lateral_spacing, s.emitter_x, s.emitter_q_lph, s.lateral_d_mm,
            s.submain_d_mm, a_mu))
        # 规划器已经算过候选表时直接传入，结果相同
        self.assertEqual(zs.feature_rows(self.poly, spec, cands), (rows, metas))

    def test_shape_features_match_scalar_reference(self):
        """列毛管长的向量化计算与"逐列调用 col_span"的原实现逐位一致"""
        def reference(poly, y_frac):
            ys = [p[1] for p in poly]
            y_lo, y_hi = min(ys), max(ys)
            H = y_hi - y_lo
            y_man = y_lo + y_frac * H
            widths = []
            for q in zs._Y_QUANT:
                rs = zs.row_span(poly, y_lo + q * H)
                widths.append(0.0 if rs is None else rs[1] - rs[0])
            sp = zs.row_span(poly, y_man)
            w_man = 0.0 if sp is None else sp[1] - sp[0]
            ups, dns, spans = [], [], []
            if sp is not None:
                for k in range(math.ceil(sp[0] / 0.3), math.floor(sp[1] / 0.3) + 1):
                    cs = col_span(poly, k * 0.3)
                    if cs is None:
                        continue
                    a, b = cs
                    if b - y_man >= 0.3:
                        ups.append(b - y_man)
                    if y_man - a >= 0.3:
                        dns.append(y_man - a)
                    spans.append(b - a)

            def q_of(arr):
                if not arr:
                    return [0.0] * len(zs._L_QUANT)
                return [float(np.quantile(arr, q)) for q in zs._L_QUANT]

            covered = sum(spans) * 0.3
            area = zs.poly_area(poly)
            xs = [p[0] for p in poly]
            bbox_w = max(xs) - min(xs)
            return (widths + [w_man] + q_of(ups) + q_of(dns) + q_of(spans)
                    + [len(spans), area / 1e4, H, bbox_w,
                       area / max(bbox_w * H, 1e-9), len(poly),
                       covered / max(area, 1e-9)])

        for poly in (self.poly, _poly(2600.0, seed=3, n_v=5), _poly(900.0, seed=8, n_v=11)):
            for yf in (0.2, 0.5, 0.73):
                self.assertEqual(zs.shape_features(poly, yf), reference(poly, yf))

    def test_predictions_finite_and_plausible(self):
        spec = ZoneSpec(submain_d_mm=110.0)
        rows, _metas = zs.feature_rows(self.poly, spec)
        h = self.sur.predict_hlo(rows)
        self.assertEqual(h.shape, (len(rows),))
        self.assertTrue(np.all(np.isfinite(h)))
        self.assertTrue(np.all((h > 3.0) & (h < 25.0)), msg=str(h))
        raw = self.sur.predict(rows)
        self.assertEqual(raw.shape, (len(rows), 4))
        np.testing.assert_allclose(raw[:, 0].astype(np.float64), h)

    def test_in_domain(self):
        ok, reasons = zs.in_domain(ZoneSpec(submain_d_mm=110.0))
        self.assertTrue(ok, msg=str(reasons))
        for spec in (ZoneSpec(lateral_spacing=0.6, emitter_spacing=0.3,
                              submain_d_mm=110.0),
                     ZoneSpec(lateral_d_mm=12.0, submain_d_mm=110.0),
                     ZoneSpec(emitter_x=0.05, submain_d_mm=110.0),
                     ZoneSpec(emitter_q_lph=4.0, submain_d_mm=110.0),
                     ZoneSpec(submain_d_mm=160.0),
                     ZoneSpec(submain_d_mm=110.0, roughness=110.0)):
            ok, reasons = zs.in_domain(spec)
            self.assertFalse(ok, msg=str(spec))
            self.assertTrue(reasons)
        # 训练网格内各轴端点
        for spec in (ZoneSpec(lateral_spacing=0.25, emitter_spacing=0.25,
                              submain_d_mm=63.0),
                     ZoneSpec(lateral_spacing=0.4, emitter_spacing=0.4,
                              lateral_d_mm=20.0, submain_d_mm=75.0,
                              emitter_x=0.15, emitter_q_lph=1.4),
                     ZoneSpec(submain_d_mm=90.0, roughness=130.0)):
            self.assertTrue(zs.in_domain(spec)[0], msg=str(spec))

    def test_roughness_correction(self):
        h = 11.0
        self.assertEqual(zs.correct_roughness(h, 140.0), h)
        c130 = zs.correct_roughness(h, 130.0)
        c150 = zs.correct_roughness(h, 150.0)
        self.assertGreater(c130, h)
        self.assertLess(c150, h)
        self.assertAlmostEqual(c130, 8.0 + 3.0 * (140.0 / 130.0) ** 1.852)
        # 阈值本身不变
        self.assertAlmostEqual(zs.correct_roughness(8.0, 130.0), 8.0)
        self.assertAlmostEqual(zs.roughness_factor(140.0), 1.0)

    def test_prediction_close_to_exact(self):
        """域内规格：代理预测与精确二分的偏差在论文口径（MAE ≈ 0.4 m）量级内"""
        spec = ZoneSpec(submain_d_mm=110.0)
        rows, metas = zs.feature_rows(self.poly, spec)
        pred = self.sur.predict_hlo(rows)
        solver = ZoneSolver()
        errs = []
        for (cid, mode, ix, y), p in zip(metas, pred):
            geom = build_zone(self.poly, y, mode, inlet_x=ix, spec=spec)
            if coverage_ratio(geom) < 0.9:
                continue
            exact, censored = solver.min_inlet_head(geom, iters=4)
            self.assertFalse(censored, msg=cid)
            errs.append(abs(p - exact))
        self.assertGreaterEqual(len(errs), 3)
        mae = float(np.mean(errs))
        self.assertLess(mae, 1.0, msg=f"MAE={mae:.3f}")


if __name__ == "__main__":
    unittest.main()
