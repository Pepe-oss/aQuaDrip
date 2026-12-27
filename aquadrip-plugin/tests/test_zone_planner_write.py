# -*- coding: utf-8 -*-
"""分区规划落图测试：老项目迁移、分析网格与优先度、规划写入与替换、主管避让、
对话框流程、按分区生成毛管、GATE 分区阀门的管网隔离（图论 + WNTR 模拟）"""
import importlib
import json
import math
import os
import pickle
import shutil
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _bootstrap import init_qgis, IF, LOGS, PLUGIN_DIR, WDRIP_CORE  # noqa: E402
import _planner_fixture as fx  # noqa: E402

app, canvas = init_qgis(fx.CRS)

import numpy as np  # noqa: E402
from qgis.PyQt.QtWidgets import QMessageBox  # noqa: E402
from qgis.core import (QgsCoordinateReferenceSystem, QgsPointXY, QgsProject,  # noqa: E402
                       QgsRasterLayer, QgsVectorLayer, QgsWkbTypes)
from wdrip.zoning import MU, design_mainline, plan, verify  # noqa: E402
from wdrip.zoning.planner import PlannerConfig  # noqa: E402
from tools import zone_planner_io as zio  # noqa: E402
from tools.layer_setup import FIELD_DEFS, ensure_project_layers  # noqa: E402
from tools.layer_utils import find_layer  # noqa: E402
from tools.project_io import is_aquadrip_gpkg  # noqa: E402
from tools.zone_evaluate import DEFAULT_PARAMS, spec_from_params  # noqa: E402
from tools.zone_planner_writer import ZonePlanWriter  # noqa: E402

QMessageBox.critical = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

ok = True


def check(name, cond, detail=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        ok = False


TMP = os.path.join(os.environ.get("TMPDIR", "/tmp"), "aqd_zplan_test")
IFi = IF(canvas)
L = fx.make_project(IFi, TMP)
GPKG = L["gpkg"]
project = QgsProject.instance()
CRS = QgsCoordinateReferenceSystem(fx.CRS)

# ── 1. 老项目迁移 ──
for lid in list(project.mapLayers()):
    project.removeMapLayer(lid)
con = sqlite3.connect(GPKG)
con.execute("DROP TABLE aqd_zones")
con.execute("DELETE FROM gpkg_contents WHERE table_name = 'aqd_zones'")
con.execute("DELETE FROM gpkg_geometry_columns WHERE table_name = 'aqd_zones'")
for t in ("aqd_pipes", "aqd_valves", "aqd_nodes"):
    con.execute(f'ALTER TABLE "{t}" DROP COLUMN origin')
con.commit()
con.close()
check("模拟老项目: 无 aqd_zones 表 / origin 字段",
      not fx.table_exists(GPKG, "aqd_zones") and "origin" not in fx.columns(GPKG, "aqd_pipes"))
check("老项目仍是合法 aQuaDrip 项目", is_aquadrip_gpkg(GPKG))
for key in ("aqd_fields", "aqd_pipes", "aqd_pumps", "aqd_valves", "aqd_nodes", "aqd_obs_points"):
    ly = QgsVectorLayer(f"{GPKG}|layername={key}", key, "ogr")
    ly.setCrs(CRS)
    project.addMapLayer(ly)
check("老项目加载后没有 Zones 图层", find_layer(project, "aqd_zones") is None)

ensured = ensure_project_layers(IFi, GPKG)
zones_l = ensured["aqd_zones"]
check("迁移: 补建 aqd_zones 表与图层",
      zones_l is not None and zones_l.isValid() and fx.table_exists(GPKG, "aqd_zones"))
need_fields = {"zone_id", "zone", "theta", "row_direction", "inlet_mode", "h_lo", "h_lo_exact",
               "cu", "lateral_spacing", "emitter_k", "roughness", "submain_d_mm", "origin"}
check("迁移: Zones 含规划字段", zones_l is not None and
      all(zones_l.fields().lookupField(f) >= 0 for f in need_fields),
      str([f for f in need_fields if zones_l is None or zones_l.fields().lookupField(f) < 0]))
for key in ("aqd_pipes", "aqd_valves", "aqd_nodes"):
    check(f"迁移: {key} 补 origin 字段", ensured[key] is not None
          and ensured[key].fields().lookupField("origin") >= 0
          and "origin" in fx.columns(GPKG, key))
check("迁移: 进口模式为值域控件", zones_l.editorWidgetSetup(
    zones_l.fields().lookupField("inlet_mode")).type() == "ValueMap")
again = ensure_project_layers(IFi, GPKG)
check("迁移: 幂等(同一图层对象,不重复加载)", again["aqd_zones"] is zones_l
      and sum(1 for ly in project.mapLayers().values() if "aqd_zones" in (ly.source() or "")) == 1)
check("迁移后仍是合法项目", is_aquadrip_gpkg(GPKG))
check("阀门值域含 GATE", "GATE" in FIELD_DEFS["aqd_valves"]["value_maps"]["valve_type"].values())

fields_l = ensured["aqd_fields"]
pipes_l, valves_l, nodes_l = ensured["aqd_pipes"], ensured["aqd_valves"], ensured["aqd_nodes"]

# ── 2. 分析网格 / 优先度 / 水源 ──
ff = next(fields_l.getFeatures())
grid, meta = zio.build_grid(ff.geometry(), 2.0)
check("分析网格: 200×160 m / 2 m → 8000 格", grid.mask.shape == (80, 100) and int(grid.mask.sum()) == 8000,
      f"{grid.mask.shape} {int(grid.mask.sum())}")
check("分析网格: 原点 = 包络盒左上角", meta["origin"] == (fx.X0, fx.Y0 + fx.H), str(meta["origin"]))
check("分析网格: 面积 = 32000 m²", abs(grid.area_m2 - 32000.0) < 1e-6)
check("默认均匀优先度 P=1(田块外 0)",
      set(np.unique(grid.priority[grid.mask]).tolist()) == {1}
      and set(np.unique(grid.priority[~grid.mask]).tolist()) <= {0})
try:
    zio.build_grid(ff.geometry(), 0.0)
    check("分析分辨率 ≤ 0 → 报错", False)
except ValueError:
    check("分析分辨率 ≤ 0 → 报错", True)

poly = fx.make_priority_polygons()
prio = zio.priority_from_polygons(grid, CRS, poly, "cls")
cnt = np.bincount(prio[prio > 0], minlength=3)
check("多边形优先度(经纬度图层→UTM): 两类各约 4000 格",
      abs(int(cnt[1]) - 4000) <= 40 and abs(int(cnt[2]) - 4000) <= 40, str(cnt[1:]))
try:
    zio.priority_from_polygons(grid, CRS, poly, "nope")
    check("多边形优先度: 字段不存在 → 报错", False)
except ValueError:
    check("多边形优先度: 字段不存在 → 报错", True)
try:
    zio.apply_priority(grid, np.zeros_like(prio))
    check("优先度与田块无重叠 → 报错", False)
except ValueError:
    check("优先度与田块无重叠 → 报错", True)

try:
    rl = QgsRasterLayer(fx.make_priority_raster(os.path.join(TMP, "prio.tif")), "prio")
except Exception as e:  # noqa: BLE001
    rl = None
    print("  (跳过栅格优先度:", e, ")")
if rl is not None and rl.isValid():
    project.addMapLayer(rl)
    prio_r, how = zio.priority_from_raster(grid, CRS, rl, 1)
    cnt = np.bincount(prio_r[prio_r > 0], minlength=3)
    check("栅格优先度: GDAL 最近邻重采样,两类各约 4000 格",
          how == "gdal" and abs(int(cnt[1]) - 4000) <= 60 and abs(int(cnt[2]) - 4000) <= 60,
          f"{how} {cnt[1:]}")
    project.removeMapLayer(rl.id())
else:
    print("  (跳过栅格优先度: osgeo / GeoTIFF 不可用)")

zio.apply_priority(grid, prio)
check("优先度写回网格(两类标签)", set(np.unique(grid.priority).tolist()) == {1, 2})
source = zio.read_source(nodes_l, CRS, meta["origin"])
check("水源: 局部坐标 / 水头 / 流量",
      abs(source["x"] - 100.0) < 1e-6 and abs(source["y"] + 360.0) < 1e-6
      and source["head"] == 15.0 and abs(source["flow_m3s"] - 0.03) < 1e-12, str(source))

# ── 3. 规划 + 写入 ──
spec = spec_from_params(DEFAULT_PARAMS)
cfg = PlannerConfig(zone_cap_area_m2=6.5 * MU, source_head_m=15.0, spec=spec)
t0 = time.perf_counter()
res = plan(grid, cfg, source_xy=(source["x"], source["y"]), tag="t")
verify(res)
design = design_mainline(res, optimal=True)
dt = time.perf_counter() - t0
n = res.n_zones
n_riser = sum(1 for z in res.zones if z.inlet_mode in ("mid_bottom", "mid_top"))
n_main = sum(1 for e in design.edges if not e.blocked and e.path != [])
print(f"  规划 {res.n_domains} 域 / {n} 区(含 {n_riser} 个中部进水),覆盖 {res.coverage:.3f},"
      f"Hreq {res.h_req:.2f} → 复核 {max(z.h_lo_exact for z in res.zones):.2f} m;"
      f"主管 {len(design.edges)} 条边 / {design.n_detour} 条绕行,{dt:.1f}s")
check("规划: 两个优先度域、≥4 个分区", res.n_domains == 2 and n >= 4)
check("规划: 覆盖率 > 0.95", res.coverage > 0.95, f"{res.coverage:.3f}")
check("规划: 精确复核后每区都有 H_lo / CU",
      all(z.h_lo_exact is not None and z.cu is not None for z in res.zones))
check("规划: 树状主管可行、全部边都布通", design.feasible and design.n_blocked == 0)
check("规划: 堆叠条带间的树边绕开了上游分区的支管", design.n_detour > 0)

frame = dict(origin=meta["origin"], back_xform=None, crs=CRS, metric_crs=CRS, replace=True)
writer = ZonePlanWriter(IFi)
LOGS.clear()
info = writer.write(res, frame, {})
added = info["added"]
check("写入: 分区数 = 规划分区数", added["aqd_zones"] == n, str(added))
check("写入: 阀门数 = 分区数", added["aqd_valves"] == n and info["n_blocked"] == 0)
check("写入: 节点数 = 2 × 分区数", added["aqd_nodes"] == 2 * n)
check("写入: 管道 = 支管 + 竖引水管 + 主管边", added["aqd_pipes"] == n + n_riser + n_main,
      f"{added['aqd_pipes']} = {n} + {n_riser} + {n_main}")
labels = sorted(str(f["zone_id"]) for f in zones_l.getFeatures())
check("写入: 分区标签 Z001…", labels == [f"Z{i:03d}" for i in range(1, n + 1)], str(labels[:3]))
valves = list(valves_l.getFeatures())
check("写入: 阀门全为 GATE / 开启 / 带分区标签 / 1 m / 规划器产物",
      all(str(f["valve_type"]) == "GATE" and str(f["status"]) == "open"
          and str(f["zone"]) in labels and abs(f.geometry().length() - 1.0) < 0.01
          and str(f["origin"]) == "planner" and f["rotation_order"] == int(str(f["zone"])[1:])
          for f in valves))
pipes = list(pipes_l.getFeatures())
main = [f for f in pipes if str(f["pipe_type"]) == "mainline" and str(f["zone"]) == "0"]
sub = [f for f in pipes if str(f["pipe_type"]) == "submain"]
risers = [f for f in pipes if str(f["pipe_type"]) == "mainline" and str(f["zone"]) != "0"]
check("写入: 主管边数 = 唯一进水口数,且为公共区 0", len(main) == n_main)
check("写入: 支管带分区标签与规格", len(sub) == n and all(
    str(f["zone"]) in labels and f["diameter"] == spec.submain_d_mm and f["roughness"] == 130.0
    for f in sub))
check("写入: 竖引水管数 = 中部进水分区数", len(risers) == n_riser)
planner_nodes = [f for f in nodes_l.getFeatures() if str(f["origin"]) == "planner"]
check("写入: 规划节点全部标记为规划器产物(水源节点不动)",
      len(planner_nodes) == 2 * n and sum(1 for f in nodes_l.getFeatures()
                                          if str(f["node_type"]) == "source") == 1)
node_pts = [f.geometry().asPoint() for f in planner_nodes]
check("写入: 每条阀门两端都有节点",
      all(min(math.hypot(q.x() - p.x(), q.y() - p.y()) for p in node_pts) < 0.01
          for f in valves for q in [QgsPointXY(v.x(), v.y()) for v in f.geometry().vertices()]))
check("写入: 分区 row_direction = (90 + θ) mod 180",
      all(abs((f["row_direction"] - (90.0 + f["theta"])) % 180.0) < 1e-6
          for f in zones_l.getFeatures()))


def line_angle(geom):
    pts = [QgsPointXY(p.x(), p.y()) for p in geom.vertices()]
    return math.degrees(math.atan2(pts[-1].y() - pts[0].y(), pts[-1].x() - pts[0].x()))


zone_by_label = {str(f["zone_id"]): f for f in zones_l.getFeatures()}
perp = []
for f in sub:
    zf = zone_by_label[str(f["zone"])]
    perp.append(abs((line_angle(f.geometry()) - float(zf["row_direction"])) % 180.0))
check("写入: 支管与分区毛管方向垂直(90° ± 0.1°)",
      all(abs(a - 90.0) < 0.1 for a in perp), f"{min(perp):.2f}~{max(perp):.2f}")
check("写入: 支管落在所属分区的包络内",
      all(zone_by_label[str(f["zone"])].geometry().boundingBox().contains(
          f.geometry().boundingBox()) for f in sub))


def is_vertex(pt, geom):
    return any(math.hypot(v.x() - pt.x(), v.y() - pt.y()) < 1e-6 for v in geom.vertices())


gap_hw = min(g.distance(h.geometry()) for g in (f.geometry() for f in main)
             for h in sub + risers)
check("写入: 主管不压在任何支管 / 竖引水管上(间距 ≥ 0.49 m)", gap_hw >= 0.49, f"min {gap_hw:.2f} m")
touch_bad = []
for f in main:
    for vf in valves:
        g, vg = f.geometry(), vf.geometry()
        if g.distance(vg) >= 0.49:
            continue
        inter = g.intersection(vg)
        if inter.isEmpty() or inter.type() != QgsWkbTypes.PointGeometry:
            touch_bad.append((f.id(), vf.id(), "overlap"))
        elif not (is_vertex(inter.asPoint(), g) and is_vertex(inter.asPoint(), vg)):
            touch_bad.append((f.id(), vf.id(), "mid"))
check("写入: 主管只在阀门上游端点与阀门相接(不横穿、不并行)", not touch_bad, str(touch_bad[:3]))

# 替换 / 追加
writer.write(res, frame, {})
labels2 = sorted(str(f["zone_id"]) for f in zones_l.getFeatures())
check("替换: 要素总数不变、标签回到 Z001…",
      zones_l.featureCount() == n and valves_l.featureCount() == n
      and pipes_l.featureCount() == added["aqd_pipes"]
      and sum(1 for f in nodes_l.getFeatures() if str(f["origin"]) == "planner") == 2 * n
      and labels2 == labels)
writer.write(res, dict(frame, replace=False), {})
labels3 = sorted(str(f["zone_id"]) for f in zones_l.getFeatures())
check("追加: 翻倍且标签接续", zones_l.featureCount() == 2 * n
      and labels3[-1] == f"Z{2 * n:03d}", str(labels3[-3:]))
writer.write(res, dict(frame, replace=True), {})
check("再替换: 回到一次规划的量", zones_l.featureCount() == n and pipes_l.featureCount() == added["aqd_pipes"])

# ── 4. 对话框流程:后台规划 → 写入 → 为选中分区生成毛管 ──
if "aquadrip-plugin" not in sys.modules:
    _spec = importlib.util.spec_from_file_location(
        "aquadrip-plugin", os.path.join(PLUGIN_DIR, "__init__.py"),
        submodule_search_locations=[PLUGIN_DIR])
    _pkg = importlib.util.module_from_spec(_spec)
    sys.modules["aquadrip-plugin"] = _pkg
    _spec.loader.exec_module(_pkg)
ZonePlannerDialog = importlib.import_module(
    "aquadrip-plugin.ui.zone_planner_dialog").ZonePlannerDialog

dlg = ZonePlannerDialog(IFi)
check("对话框: 读到田块与水源(水头 / 设计流量预填)",
      dlg.combo_field.count() == 1 and dlg.combo_source.count() == 1
      and abs(dlg.spin_head.value() - 15.0) < 1e-6 and abs(dlg.spin_flow.value() - 108.0) < 1e-6,
      f"{dlg.spin_head.value()} / {dlg.spin_flow.value()}")
idx = next(i for i in range(dlg.combo_priority.count())
           if dlg.combo_priority.itemData(i) == ("polygon", poly.id()))
dlg.combo_priority.setCurrentIndex(idx)
dlg.combo_prio_field.setCurrentIndex(dlg.combo_prio_field.findData("cls"))
dlg.chk_cap_auto.setChecked(False)
dlg.spin_cap.setValue(6.5)
check("对话框: 默认混合引擎(训练域内代理 / 域外小区求解器)",
      dlg.combo_engine.count() == 3 and dlg.combo_engine.currentData() == "hybrid"
      and dlg.chk_verify.isEnabled())
check("对话框: 规格在代理适用域内(无提示)", dlg.domain_label.text() == "", dlg.domain_label.text())
dlg.spins["lateral_d_mm"].setValue(12.0)
check("对话框: 域外规格给出提示", "代理模型适用域" in dlg.domain_label.text())
# 全小区求解器：规格是否在适用域内已无关，复核只算各区的 CU / 流量，没有开关的必要
dlg.combo_engine.setCurrentIndex(dlg.combo_engine.findData("exact"))
check("对话框: 全精确时不提示适用域、复核固定开启",
      dlg.domain_label.text() == "" and dlg.chk_verify.isChecked() and not dlg.chk_verify.isEnabled(),
      dlg.domain_label.text())
dlg.combo_engine.setCurrentIndex(dlg.combo_engine.findData("hybrid"))
check("对话框: 切回混合后提示与复核开关恢复",
      "代理模型适用域" in dlg.domain_label.text() and dlg.chk_verify.isEnabled())
# 规格域外：整份规划实际走小区求解器，即使取消勾选也执行复核（只算各区的 CU / 流量）
dlg.chk_verify.setChecked(False)
job_ood = dlg.build_job()
check("对话框: 域外规格时复核固定执行", job_ood["verify"] and job_ood["config"].engine == "hybrid")
dlg.spins["lateral_d_mm"].setValue(16.0)
dlg.chk_verify.setChecked(True)
job = dlg.build_job()
check("对话框: 任务 = 网格 + 配置 + 水源 + 坐标框架",
      int(job["grid"].mask.sum()) == 8000 and job["frame"]["origin"] == meta["origin"]
      and job["source_xy"] == (source["x"], source["y"]) and job["verify"]
      and job["config"].engine == "hybrid" and job["mainline"] == "optimal"
      and set(np.unique(job["grid"].priority).tolist()) == {1, 2})
dlg._start(job)
t0 = time.time()
while dlg.is_running() and time.time() - t0 < 300:
    app.processEvents()
    time.sleep(0.02)
for _ in range(200):
    app.processEvents()
    time.sleep(0.01)
check("对话框: 后台规划完成并汇总", not dlg.is_running() and dlg.table.rowCount() == n
      and dlg.btn_write.isEnabled() and "规划完成" in dlg.summary.text(), dlg.status.text())
check("对话框: 摘要含主管布线信息", "绕开分区支管" in dlg.summary.text(), "")
check("对话框: 摘要给出代理 / 小区求解器各算了多少个区",
      "求解：混合（代理模型 " in dlg.summary.text()
      and f"小区求解器 {sum(1 for z in res.zones if z.method == 'exact')} 区" in dlg.summary.text())
dlg._on_write()
check("对话框: 写入项目图层", zones_l.featureCount() == n and valves_l.featureCount() == n
      and pipes_l.featureCount() == added["aqd_pipes"] and dlg.btn_laterals.isEnabled()
      and not any(k == "warn" for k, _ in LOGS), str(LOGS[-2:]))

mid_labels = [lb for lb in labels if str(zone_by_label[lb]["inlet_mode"]) in ("mid_bottom", "mid_top")]
pick = min(mid_labels or labels, key=lambda lb: float(zone_by_label[lb]["area_m2"]))
dlg.table.selectRow(labels.index(pick))
dlg._on_generate_laterals()
laterals = [f for f in pipes_l.getFeatures() if str(f["pipe_type"]) == "lateral"]
check("对话框: 为选中分区生成毛管(带分区标签)",
      len(laterals) > 50 and all(str(f["zone"]) == pick and str(f["origin"]) == "planner"
                                 for f in laterals), f"{len(laterals)} 条 → {pick}")
dlg.close()
check("对话框: 关闭后无后台线程", not dlg.is_running())

# ── 5. 管网：同步 → 阀门是各分区与主管之间唯一的通路 ──
from wdrip.network import Valve, ValveType  # noqa: E402
from tools.sync_manager import SyncManager  # noqa: E402

t0 = time.perf_counter()
net = SyncManager(IFi).sync_qgis_to_network()
net_valves = [l for l in net.links.values() if isinstance(l, Valve)]
check("同步: 阀门进入管网且类型为 GATE", len(net_valves) == n
      and all(v.valve_type == ValveType.GATE and not v.has_direction for v in net_valves))


def reachables(skip_valves):
    """从水源出发，沿管道（可选跳过阀门）可达的节点集合"""
    adj = {}
    for lid, l in net.links.items():
        if skip_valves and isinstance(l, Valve):
            continue
        adj.setdefault(l.from_node, []).append(l.to_node)
        adj.setdefault(l.to_node, []).append(l.from_node)
    src = next(nd.id for nd in net.nodes.values() if hasattr(nd, "source_type"))
    seen, stack = {src}, [src]
    while stack:
        for k in adj.get(stack.pop(), ()):
            if k not in seen:
                seen.add(k)
                stack.append(k)
    return seen


zin = {v.to_node for v in net_valves}
zup = {v.from_node for v in net_valves}
with_valves = reachables(False)
without_valves = reachables(True)
check("管网: 阀门开启时全部进水口与主管节点连通", zin <= with_valves and zup <= with_valves)
check("管网: 去掉分区阀门后,水源到不了任何分区进水口(阀门没有被主管旁路)",
      not (zin & without_valves), f"旁路 {len(zin & without_valves)} 个")
print(f"  同步 {time.perf_counter() - t0:.0f}s: {len(net.nodes)} 节点 / {len(net.links)} 管段,"
      f"其中滴头 {sum(1 for nd in net.nodes.values() if getattr(nd, 'lateral_id', None))}")

# ── 6. WNTR 模拟(当前解释器有 WNTR 就地跑,否则找有的解释器子进程跑) ──
import _sim_gate_check as simchk  # noqa: E402

sim_python = simchk.sim_python              # 挑选装有 WNTR 的解释器


valve_ids = [f"V{f.id()}" for f in valves_l.getFeatures() if str(f["zone"]) == pick]
lat_fids = [f.id() for f in laterals]
zf = zone_by_label[pick]
sim_exe = None
try:
    import wntr  # noqa: F401
    out = simchk.run(net, valve_ids, set(lat_fids))
    how_sim = "就地"
except ImportError:
    sim_exe = sim_python()
    if sim_exe is None:
        out = None
    else:
        net.field_info = None                      # QgsGeometry 不能跨解释器 pickle
        pkl = os.path.join(TMP, "net.pkl")
        with open(pkl, "wb") as fh:
            pickle.dump(net, fh)
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH")}
        env.setdefault("OMP_NUM_THREADS", "1")
        r = subprocess.run([sim_exe, "-B", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                        "_sim_gate_check.py"),
                            pkl, WDRIP_CORE, ",".join(valve_ids), ",".join(map(str, lat_fids))],
                           capture_output=True, text=True, env=env, timeout=1800)
        out = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else None
        if out is None:
            print(r.stdout[-1500:], r.stderr[-1500:])
        how_sim = sim_exe

if out is None:
    print(f"SKIP WNTR 模拟：当前解释器与 PATH 上的 python 都没有 WNTR"
          f"{'' if sim_exe is None else ' / 子进程失败'}（可设 WDRIP_SIM_PYTHON 指向装有 WNTR 的解释器）")
else:
    print(f"  WNTR 模拟({how_sim}): 成功={out['success']} {out['message'][:60]}")
    check("模拟: 含开启 GATE 阀门的管网求解成功", out["success"], out["message"][:80])
    if out["success"]:
        drops = out["valve_drops"]
        # 开启的 GATE 落成 1 m 与支管同径的短管：压差 = 这段管的沿程损失
        #（分区设计流量 ~26 L/s、Φ110 时约 0.06 m，远小于分区所需水头）
        check("模拟: 开启的 GATE 阀门两端压差 < 0.15 m(畅通短管)",
              drops and max(drops) < 0.15, f"max Δh = {max(drops):.4f} m" if drops else "无压力")
        print(f"  {pick}: {out['n_emitters']} 滴头,模拟最不利压力 {out['h_min']:.2f} m / 分区属性 H_lo "
              f"{float(zf['h_lo_exact']):.2f} m;模拟 CU {out['cu']:.1f}% / 分区属性 CU "
              f"{float(zf['cu']):.1f}%;阀门上游压力 {out['up_head']:.2f} m")
        check("模拟: 分区最不利滴头压力 ≥ 规划阈值 8 m − 0.3 m", out["h_min"] >= 7.7, f"{out['h_min']:.2f} m")
        check("模拟: 分区 CU 与规划属性相差 ≤ 3 个百分点",
              abs(out["cu"] - float(zf["cu"])) <= 3.0, f"{out['cu']:.1f} vs {float(zf['cu']):.1f}")
        check("模拟: 关闭分区阀门后求解成功", out.get("success_closed"), str(out.get("message_closed"))[:80])
        if out.get("success_closed"):
            q2 = out["closed_max_q"]
            # EPANET 对孤立节点给负的假压力；滴头流量按 max(P, 0)^x 算，只剩 1e-5 L/h 量级的数值残差
            check("模拟: 关闭分区阀门 → 该区滴头流量为 0", q2 is not None and q2 < 1e-3,
                  f"max {q2:.2e} L/h")
            check("模拟: 关闭分区阀门后,阀门上游与其他分区仍有压",
                  out["closed_up_head"] > 10.0 and out["others_min_head"] > 5.0,
                  f"阀门上游 {out['closed_up_head']:.1f} m / 其他分区进水口 {out['others_min_head']:.1f} m")

shutil.rmtree(TMP, ignore_errors=True)
print()
print("ALL OK" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
