# -*- coding: utf-8 -*-
"""分区水力评估测试:米制 CRS、几何取点、规格预填、精确评估、后台 worker、
CSV 导出、对话框(含真实 QThread 后台运行与取消)"""
import csv
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _bootstrap import init_qgis, IF, LOGS

app, canvas = init_qgis("EPSG:32650")

from qgis.PyQt.QtCore import QMetaType, QVariant
from qgis.PyQt.QtWidgets import QMessageBox
from qgis.core import (QgsCoordinateReferenceSystem, QgsFeature, QgsField,
                       QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer)
from tools import zone_evaluate as ze
from tools.metric_crs import is_metric, metric_crs_for

# headless 下禁掉模态框(否则出错时测试挂死)
QMessageBox.critical = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)

ok = True


def check(name, cond, detail=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        ok = False


def crs(code):
    return QgsCoordinateReferenceSystem(code)


# ── 1. 米制 CRS ──
check("米制判定: UTM 为米制", is_metric(crs("EPSG:32650")))
check("米制判定: WGS84 非米制", not is_metric(crs("EPSG:4326")))
check("米制判定: 无效 CRS 非米制", not is_metric(QgsCoordinateReferenceSystem()))
check("米制 CRS 原样返回", metric_crs_for(crs("EPSG:32650"), QgsPointXY(1, 2)).authid() == "EPSG:32650")
check("地理 CRS → UTM 49 带(111°E)", metric_crs_for(crs("EPSG:4326"), QgsPointXY(111.0, 41.0)).authid() == "EPSG:32649")
check("地理 CRS → UTM 45 带", metric_crs_for(crs("EPSG:4326"), QgsPointXY(87.0, 41.0)).authid() == "EPSG:32645")
check("南半球 → UTM 32719", metric_crs_for(crs("EPSG:4326"), QgsPointXY(-70.0, -33.0)).authid() == "EPSG:32719")
ft = crs("EPSG:2263")          # 美制英尺投影
if ft.isValid():
    check("英尺投影 → 所在 UTM 带",
          metric_crs_for(ft, QgsPointXY(1e6, 2e5)).authid() == "EPSG:32618",
          metric_crs_for(ft, QgsPointXY(1e6, 2e5)).authid())
try:
    metric_crs_for(crs("EPSG:4326"), None)
    check("地理 CRS 缺参考点 → 报错", False)
except ValueError:
    check("地理 CRS 缺参考点 → 报错", True)


# ── 2. 几何取点 ──
rect = QgsGeometry.fromPolygonXY([[QgsPointXY(0, 0), QgsPointXY(30, 0),
                                   QgsPointXY(30, 40), QgsPointXY(0, 40),
                                   QgsPointXY(0, 0)]])
pts = ze.polygon_points(rect)
check("外环取点(含闭合点)", len(pts) == 5 and pts[0] == pts[-1] == (0.0, 0.0), str(pts[:2]))
multi = QgsGeometry.fromMultiPolygonXY([[list(rect.asPolygon()[0])], [[QgsPointXY(50, 50), QgsPointXY(60, 50), QgsPointXY(60, 60), QgsPointXY(50, 60), QgsPointXY(50, 50)]]])
check("多部件取全部外环", len(ze.polygon_points(multi)) == 10)
check("线几何 → 空", ze.polygon_points(QgsGeometry.fromPolylineXY([QgsPointXY(0, 0), QgsPointXY(1, 1)])) == [])


# ── 3. 规格预填 ──
def make_layer(crs_code, name, double_fields=(), text_fields=(), geom="Polygon"):
    lyr = QgsVectorLayer(f"{geom}?crs={crs_code}", name, "memory")
    dp = lyr.dataProvider()
    flds = [QgsField(n, QMetaType.Type.Double) for n in double_fields]
    flds += [QgsField(n, QMetaType.Type.QString) for n in text_fields]
    if flds:
        dp.addAttributes(flds)
        lyr.updateFields()
    QgsProject.instance().addMapLayer(lyr)
    return lyr


def add_feat(lyr, geom, attrs=None):
    f = QgsFeature(lyr.fields())
    f.setGeometry(geom)
    for k, v in (attrs or {}).items():
        f.setAttribute(k, v)
    lyr.dataProvider().addFeature(f)
    return f


fields_lyr = make_layer("EPSG:32650", "aqd_fields",
                        ("row_spacing", "tapes_per_ridge", "tape_spacing",
                         "emitter_spacing", "emitter_k", "emitter_x"))
f1 = add_feat(fields_lyr, QgsGeometry(rect), {"row_spacing": 1.2, "tapes_per_ridge": 2,
                                              "emitter_spacing": 0.4, "emitter_k": 0.7,
                                              "emitter_x": 0.5})
f2 = add_feat(fields_lyr, QgsGeometry(rect), {"row_spacing": 0.9, "tapes_per_ridge": 1})
p = ze.params_from_features([f1])
check("田块预填: 多带模式毛管间距 = 垄距/带数", abs(p["lateral_spacing"] - 0.6) < 1e-9, str(p["lateral_spacing"]))
check("田块预填: 滴头规格", (p["emitter_spacing"], p["emitter_k"], p["emitter_x"]) == (0.4, 0.7, 0.5))
p = ze.params_from_features([f2])
check("田块预填: 单带模式毛管间距 = 垄距", abs(p["lateral_spacing"] - 0.9) < 1e-9)
p = ze.params_from_features([])
check("无要素 → 默认参数", p == dict(ze.DEFAULT_PARAMS))

nodes = make_layer("EPSG:32650", "aqd_nodes",
                   ("head", "available_flow"), ("node_type",), geom="Point")
add_feat(nodes, QgsGeometry.fromPointXY(QgsPointXY(500000, 4200000)),
         {"head": 18.0, "available_flow": 0.02, "node_type": "source"})
p = ze.params_from_features([f2])
check("水源预填: 水头与流量帽(m³/s → L/h)",
      abs(p["source_head_m"] - 18.0) < 1e-9 and abs(p["flow_cap_lph"] - 72000.0) < 0.1,
      f"{p['source_head_m']} / {p['flow_cap_lph']}")

spec = ze.spec_from_params(dict(ze.DEFAULT_PARAMS, emitter_k=0.506, emitter_x=0.5))
check("参数 → ZoneSpec 换算", abs(spec.emitter_k_lph - 0.506) < 1e-9 and spec.roughness == 130.0
      and spec.submain_d_mm == 110.0 and spec.main_d_mm == 110.0)
try:
    ze.spec_from_params(dict(ze.DEFAULT_PARAMS, lateral_spacing=0))
    check("非法参数 → 报错", False)
except ValueError:
    check("非法参数 → 报错", True)


# ── 4. 精确评估 ──
def square(x0, y0, side):
    return [(x0, y0), (x0 + side, y0), (x0 + side, y0 + side), (x0, y0 + side)]


def wide(x0, y0):
    """180 m × 30 m:宽而扁(区高 < 多口系数 × 区宽),中部进水的竖引水管很短"""
    return [(x0, y0), (x0 + 180, y0), (x0 + 180, y0 + 30), (x0, y0 + 30)]


mu = 2000.0 / 3.0                       # 1 亩 = 666.67 m² → 边长 25.82 m
job = dict(items=[dict(fid=1, name="一亩方", polygon=square(500000, 4200000, math.sqrt(mu)), geom=None)],
           spec=spec, h_min_req=8.0, q_cap_m3s=100.0 / 3.6, source_head_m=12.0)
progress_log = []
t0 = time.perf_counter()
res = ze.evaluate_job(job, progress=lambda f, m: progress_log.append((round(f, 3), m)))
dt = time.perf_counter() - t0
check("评估返回 1 条结果且无错误", len(res) == 1 and res[0]["error"] is None, str(res[0]["error"]))
ev = res[0]["evaluation"]
check("一亩矩形 η = 1", ev.best is not None and ev.best.eta >= 0.99, f"eta={getattr(ev.best, 'eta', None)}")
check("形状: 凸、面积 666.67 m²", ev.convex and abs(ev.area_m2 - mu) < 1e-2, f"{ev.area_m2:.6f}")
check("H_lo 落在二分区间", 4.0 <= ev.best.h_lo <= 18.0, f"h_lo={ev.best.h_lo:.3f}")
check("流量帽 → H_cap 已计算", ev.best.h_cap is not None and ev.best.cap_status in ("below", "ok", "unreached"),
      f"h_cap={ev.best.h_cap} ({ev.best.cap_status})")
check("水源判定: 12 m 够用", ev.meets_source is True)
check("全部进口候选都有 H_lo", all(r.h_lo is not None for r in ev.inlets), str([r.cid for r in ev.inlets if r.h_lo is None]))
check("进度单调递增到 1", progress_log and progress_log[-1][0] == 1.0
      and all(a[0] <= b[0] for a, b in zip(progress_log, progress_log[1:])), f"{len(progress_log)} 条,{dt:.1f}s")

wide_spec = ze.spec_from_params(dict(ze.DEFAULT_PARAMS, emitter_k=1.4 / math.sqrt(10.0),
                                     submain_d_mm=160.0))
base = ze.evaluate_job(dict(items=[dict(fid=2, name="宽扁区", polygon=wide(500000, 4200000), geom=None)],
                            spec=wide_spec, h_min_req=8.0, q_cap_m3s=None, source_head_m=None))[0]["evaluation"]
check("宽而扁的区: 最优进口在中部", base.best.mode == "mid_bottom", base.best.cid if base.best else None)
check("支管跨满全区", abs(base.best.submain_x1 - base.best.submain_x0 - 180.0) < 0.61,
      f"{base.best.submain_x1 - base.best.submain_x0:.2f} m")
hi = ze.evaluate_job(dict(items=[dict(fid=3, name="宽扁区大流量", polygon=wide(500000, 4200000), geom=None)],
                          spec=ze.spec_from_params(dict(ze.DEFAULT_PARAMS, emitter_k=2.2 / math.sqrt(10.0),
                                                        submain_d_mm=160.0)),
                          h_min_req=8.0, q_cap_m3s=None, source_head_m=None))[0]["evaluation"]
check("H_lo 随滴头流量单调不降", hi.best.h_lo > base.best.h_lo, f"{base.best.h_lo:.2f} → {hi.best.h_lo:.2f}")

try:
    ze.evaluate_job(job, cancel=lambda: True)
    check("取消 → 抛 ZoningCancelled", False)
except Exception as e:
    check("取消 → 抛 ZoningCancelled", type(e).__name__ == "ZoningCancelled", type(e).__name__)


# ── 5. ZoneEvaluator.prepare_job(含地理 CRS 投影) ──
class IFActive(IF):
    def __init__(self, layer):
        super().__init__()
        self._layer = layer

    def activeLayer(self):
        return self._layer


geo = make_layer("EPSG:4326", "任意分区")
M = 1.0 / (111320.0 * math.cos(math.radians(41.0)))   # 经度:每米对应的度
MY = 1.0 / 111320.0                                   # 纬度:每米对应的度
gf = add_feat(geo, QgsGeometry.fromPolygonXY([[
    QgsPointXY(111.0, 41.0), QgsPointXY(111.0 + 100 * M, 41.0),
    QgsPointXY(111.0 + 100 * M, 41.0 + 100 * MY), QgsPointXY(111.0, 41.0 + 100 * MY),
    QgsPointXY(111.0, 41.0)]]))
# 一个没有面的要素 → 被跳过
bad = add_feat(geo, QgsGeometry.fromPointXY(QgsPointXY(112.0, 42.0)))
LOGS.clear()
evalr = ze.ZoneEvaluator(IFActive(geo))
job2 = evalr.prepare_job(geo, [gf, bad], dict(ze.DEFAULT_PARAMS))
check("跳过无面要素并提示", len(job2["items"]) == 1 and any("跳过" in str(m) for m in LOGS), str(LOGS))
check("投影到 UTM 米制", abs(job2["items"][0]["polygon"][1][0] - job2["items"][0]["polygon"][0][0] - 100.0) < 0.3,
      f"{job2['items'][0]['polygon'][1][0] - job2['items'][0]['polygon'][0][0]:.2f} m")
try:
    evalr.prepare_job(geo, [bad], dict(ze.DEFAULT_PARAMS))
    check("全是无面要素 → 报错", False)
except ValueError:
    check("全是无面要素 → 报错", True)
layer_none, feats_none = evalr.selected_polygons()
check("未选中要素 → (None, None) 并提示", layer_none is None and feats_none is None
      and any(m[0] == "warn" for m in LOGS))


# ── 6. Worker(同步调用 run) ──
worker = ze.ZoneEvaluateWorker(job2)
got, errs, prog = [], [], []
worker.finished.connect(lambda r: got.append(r))
worker.error_occurred.connect(lambda m: errs.append(m))
worker.progress_changed.connect(lambda p, m: prog.append(p))
worker.run()
check("Worker 完成: 结果 + 进度信号", len(got) == 1 and not errs and prog and prog[-1] == 100,
      f"errs={errs} prog={prog[-3:]}")
check("Worker 结果: 100×100 m 投影后 ≈ 10000 m²", abs(got[0][0]["evaluation"].area_m2 - 10000.0) < 60,
      f"{got[0][0]['evaluation'].area_m2:.0f} m²")
got = got[0]                      # finished 载荷 = 结果列表
w2 = ze.ZoneEvaluateWorker(job)
err2 = []
w2.error_occurred.connect(lambda m: err2.append(m))
w2.cancel()
w2.run()
check("Worker 取消: error_occurred 且不产出结果", len(err2) == 1 and "取消" in err2[0], str(err2))


# ── 7. CSV ──
csv_path = os.path.join(os.environ.get("TMPDIR", "/tmp"), "aqd_zone_eval_test.csv")
n_rows = ze.write_csv(csv_path, got)
with open(csv_path, encoding="utf-8-sig") as fh:
    rows = list(csv.reader(fh))
n_inlets = len(got[0]["evaluation"].inlets)
check("CSV: 表头 + 逐进口明细行", len(rows) == 1 + n_rows == 1 + n_inlets and len(rows[0]) == 14,
      f"{len(rows)} 行")
best_rows = [r for r in rows[1:] if r[1] == "√"]
check("CSV: 最优进口恰 1 行", len(best_rows) == 1 and best_rows[0][3] == got[0]["evaluation"].best.cid)
os.remove(csv_path)


# ── 8. 临时图层 ──
map_layer = evalr.show_on_map(got, job2.get("crs"))
check("地图图层: 要素数 = 分区数", map_layer is not None and map_layer.featureCount() == 1)
feat_m = next(map_layer.getFeatures())
check("地图图层: 属性含名称/进口/状态", feat_m["name"] == "多边形 1" and feat_m["status"] in ("ok", "fail", "none"),
      f"{feat_m['name']} / {feat_m['status']}")
check("地图图层: 几何回到图层 CRS(度)", abs(feat_m.geometry().centroid().asPoint().x() - 111.00045) < 1e-3)
QgsProject.instance().removeMapLayer(map_layer.id())


# ── 9. 对话框(含真实 QThread) ──
# 对话框用包内相对导入(与其它对话框一致);目录名带连字符,须按路径注册为包后再导入
import importlib
from _bootstrap import PLUGIN_DIR

if "aquadrip-plugin" not in sys.modules:
    _spec = importlib.util.spec_from_file_location(
        "aquadrip-plugin", os.path.join(PLUGIN_DIR, "__init__.py"),
        submodule_search_locations=[PLUGIN_DIR])
    _pkg = importlib.util.module_from_spec(_spec)
    sys.modules["aquadrip-plugin"] = _pkg
    _spec.loader.exec_module(_pkg)
ZoneEvaluateDialog = importlib.import_module(
    "aquadrip-plugin.ui.zone_evaluate_dialog").ZoneEvaluateDialog

geo.selectAll()
dlg = ZoneEvaluateDialog(IFActive(geo))
check("对话框: 读到选中要素", "1 个多边形" in dlg.input_label.text() and dlg.btn_run.isEnabled(),
      dlg.input_label.text())
dlg.fill_results(got)
check("对话框: 汇总表行数", dlg.table.rowCount() == 1 and dlg.table.columnCount() == 11)
dlg.table.selectRow(0)
dlg._fill_detail()
check("对话框: 明细表行数 = 进口候选数", dlg.detail.rowCount() == n_inlets, f"{dlg.detail.rowCount()}")
check("对话框: 关闭时无后台线程", dlg.cancel_and_wait() is True and not dlg.is_running())

dlg._on_run()
t0 = time.time()
while dlg.is_running() and time.time() - t0 < 180:
    app.processEvents()
    time.sleep(0.02)
for _ in range(50):
    app.processEvents()
    time.sleep(0.01)
check("对话框: 后台评估完成并回填", not dlg.is_running() and dlg.table.rowCount() == 1
      and dlg.btn_csv.isEnabled() and dlg.btn_map.isEnabled() and dlg.btn_run.isEnabled(),
      dlg.status.text())
dlg._on_run()
dlg._on_cancel()
t0 = time.time()
while dlg.is_running() and time.time() - t0 < 60:
    app.processEvents()
    time.sleep(0.02)
for _ in range(50):
    app.processEvents()
    time.sleep(0.01)
check("对话框: 取消后台评估后恢复按钮", not dlg.is_running() and dlg.btn_run.isEnabled()
      and not dlg.btn_cancel.isEnabled(), dlg.status.text())
dlg.close()

print()
print("ALL OK" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
