# -*- coding: utf-8 -*-
"""按分区生成毛管测试：方向 / 间距 / 范围 / 属性、竖引水管让位、重复生成不叠加、
不碰其他分区的毛管、经纬度项目"""
import math
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _bootstrap import init_qgis, IF, LOGS  # noqa: E402
import _planner_fixture as fx  # noqa: E402

app, canvas = init_qgis(fx.CRS)

from qgis.PyQt.QtWidgets import QMessageBox  # noqa: E402
from qgis.core import (QgsFeature, QgsGeometry, QgsPointXY, QgsProject,  # noqa: E402
                       QgsVectorLayer)
from tools.lateral_generator import LateralGenerator  # noqa: E402
from tools.metric_crs import geom_ref_point, metric_frame  # noqa: E402

QMessageBox.critical = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)

ok = True


def check(name, cond, detail=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        ok = False


def add_feat(layer, geom, attrs):
    layer.startEditing()
    f = QgsFeature(layer.fields())
    f.setGeometry(geom)
    for k, v in attrs.items():
        assert layer.fields().lookupField(k) >= 0, k
        f.setAttribute(k, v)
    assert layer.addFeature(f)
    assert layer.commitChanges(), layer.commitErrors()
    return f


def first_vertex(geom):
    return QgsPointXY(next(geom.vertices()).x(), next(geom.vertices()).y())


def line_angle(geom):
    pts = [QgsPointXY(p.x(), p.y()) for p in geom.vertices()]
    return math.degrees(math.atan2(pts[-1].y() - pts[0].y(), pts[-1].x() - pts[0].x()))


def ang_diff(a, b):
    d = abs((a - b) % 180.0)
    return min(d, 180.0 - d)


def zone_polygon(cx, cy, theta_deg, width, height):
    """分区矩形：沿 u（θ 方向）宽 width、沿 v（θ+90°）高 height（毛管沿 v）"""
    th = math.radians(theta_deg)
    u = (math.cos(th), math.sin(th))
    v = (-math.sin(th), math.cos(th))
    pts = [QgsPointXY(cx + su * width / 2 * u[0] + sv * height / 2 * v[0],
                      cy + su * width / 2 * u[1] + sv * height / 2 * v[1])
           for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1))]
    return QgsGeometry.fromPolygonXY([pts])


def normal(row_dir):
    th = math.radians(row_dir)
    return (-math.sin(th), math.cos(th))


def lateral_positions(feats, row_dir):
    """毛管首点在垂直毛管方向上的坐标（排序去重）"""
    nx, ny = normal(row_dir)
    return sorted({round(first_vertex(f.geometry()).x() * nx + first_vertex(f.geometry()).y() * ny, 4)
                   for f in feats})


def zone_span(geom, row_dir):
    nx, ny = normal(row_dir)
    t = [p.x() * nx + p.y() * ny for p in (QgsPointXY(v.x(), v.y()) for v in geom.vertices())]
    return min(t), max(t)


def check_zone(tag, zone_feat, laterals, spacing, gap_point=None, planner=True):
    """毛管是否按分区属性布置：数量、方向、间距、范围、（中部进水时）让位、属性"""
    geom = zone_feat.geometry()
    row_dir = float(zone_feat["row_direction"])
    label = str(zone_feat["zone_id"])
    lo, hi = zone_span(geom, row_dir)
    expect = int((hi - lo) / spacing)
    check(f"{tag}: 毛管数量 ≈ 宽度 / 间距", abs(len(laterals) - expect) <= 1,
          f"{len(laterals)} 条,期望约 {expect}")
    check(f"{tag}: 带分区标签 / 分区号" + (" / 规划器来源" if planner else ""),
          all(str(f["zone"]) == label and f["zone_id"] == int(label[1:]) for f in laterals)
          and (not planner or all(str(f["origin"]) == "planner" for f in laterals)))
    check(f"{tag}: 毛管方向 = 分区行向(± 0.1°)",
          all(ang_diff(line_angle(f.geometry()), row_dir) < 0.1 for f in laterals),
          f"{[round(line_angle(f.geometry()) % 180, 2) for f in laterals[:2]]} vs {row_dir}")
    check(f"{tag}: 毛管全部落在分区内", all(geom.buffer(0.02, 8).contains(f.geometry()) for f in laterals))
    pos = lateral_positions(laterals, row_dir)
    diffs = [b - a for a, b in zip(pos[:-1], pos[1:])]
    check(f"{tag}: 间距 = {spacing} m(误差 < 1 mm)",
          diffs and all(abs(d - spacing) < 1e-3 for d in diffs),
          f"{min(diffs):.4f}~{max(diffs):.4f}" if diffs else "")
    check(f"{tag}: 铺满分区宽度", -1e-3 <= pos[0] - lo <= spacing + 1e-3
          and -1e-3 <= hi - pos[-1] <= spacing + 1e-3,
          f"两侧 {pos[0] - lo:.3f} / {hi - pos[-1]:.3f} m")
    lengths = [f.geometry().length() for f in laterals]
    check(f"{tag}: 毛管等长(矩形分区)", max(lengths) - min(lengths) < 0.01, f"{min(lengths):.2f} m")
    if gap_point is not None:
        nx, ny = normal(row_dir)
        t_p = gap_point.x() * nx + gap_point.y() * ny
        nearest = min(abs(t - t_p) for t in pos)
        check(f"{tag}: 竖引水管落在两条毛管正中(最近的毛管离它 {spacing / 2:.2f} m)",
              abs(nearest - spacing / 2) < 0.02, f"{nearest:.3f} m")
    check(f"{tag}: 滴头 / 毛管属性取自分区的规格",
          all(abs(float(f["emitter_spacing"]) - float(zone_feat["emitter_spacing"])) < 1e-9
              and abs(float(f["emitter_k"]) - float(zone_feat["emitter_k"])) < 1e-9
              and abs(float(f["emitter_x"]) - float(zone_feat["emitter_x"])) < 1e-9
              and f["diameter"] == zone_feat["lateral_d_mm"]
              and f["roughness"] == zone_feat["roughness"] for f in laterals))


TMP = os.path.join(os.environ.get("TMPDIR", "/tmp"), "aqd_zlat_test")
iface = IF(canvas)

# ── 1. _ridge_layout 的让位相位：任意行向下引水管都落在两条毛管正中 ──
gen = LateralGenerator(iface)
for deg in (0, 37, 90, 127, 165):
    cx, cy = fx.X0 + 300.0, fx.Y0 + 300.0
    geom = zone_polygon(cx, cy, deg - 90.0, 60.0, 40.0)     # 毛管沿 deg 方向、长 40 m
    P = QgsPointXY(cx + 7.3, cy + 11.1)
    lines = gen._ridge_layout(geom, 0.3, 1, 0.3, math.radians(deg), gap_at=P)
    nx, ny = normal(deg)
    pos = sorted({round(next(ln.vertices()).x() * nx + next(ln.vertices()).y() * ny, 4) for ln in lines})
    nearest = min(abs(t - (P.x() * nx + P.y() * ny)) for t in pos)
    check(f"让位({deg}°): {len(lines)} 条毛管,间距 0.3 m,离引水管 0.15 m",
          abs(len(lines) - 200) <= 1 and all(abs(b - a - 0.3) < 1e-3 for a, b in zip(pos[:-1], pos[1:]))
          and abs(nearest - 0.15) < 0.01, f"{len(lines)} 条,最近 {nearest:.3f} m")

# ── 2. 按分区生成（米制项目）──
L = fx.make_project(iface, TMP)
zones_l, valves_l, pipes_l = L["aqd_zones"], L["aqd_valves"], L["aqd_pipes"]
common = dict(emitter_spacing=0.3, emitter_k=0.506, emitter_x=0.5, lateral_d_mm=16.0,
              roughness=130.0, origin="planner", theta=0.0)
ZA = dict(common, zone_id="Z001", zone="Z001", row_direction=90.0, lateral_spacing=0.3,
          inlet_mode="mid_bottom", emitter_k=0.6)
ZB = dict(common, zone_id="Z002", zone="Z002", row_direction=127.0, theta=37.0,
          lateral_spacing=0.5, inlet_mode="end_right", roughness=140.0)
ZC = dict(common, zone_id="Z003", zone="Z003", row_direction=0.0, theta=90.0,
          lateral_spacing=1.0, inlet_mode="mid_top", lateral_d_mm=20.0, emitter_spacing=0.4)

ca, cb, cc = (fx.X0 + 100.0, fx.Y0 + 100.0), (fx.X0 + 400.0, fx.Y0 + 100.0), (fx.X0 + 700.0, fx.Y0 + 100.0)
fa = add_feat(zones_l, zone_polygon(*ca, 0.0, 60.0, 40.0), ZA)                  # 毛管 N–S，长 40 m
fb = add_feat(zones_l, zone_polygon(*cb, 37.0, 50.0, 30.0), ZB)
fc = add_feat(zones_l, zone_polygon(*cc, 90.0, 30.0, 50.0), ZC)                 # 毛管 E–W，长 50 m
# 中部进水分区的阀门：下游端落在分区边界上（A 在南边；C 的 +v 边 = 西边）
zin_a = QgsPointXY(ca[0] + 5.0, ca[1] - 20.0)
add_feat(valves_l, QgsGeometry.fromPolylineXY([QgsPointXY(zin_a.x(), zin_a.y() - 1.0), zin_a]),
         dict(valve_type="GATE", status="open", zone="Z001", rotation_order=1))
zin_c = QgsPointXY(cc[0] - 25.0, cc[1])
add_feat(valves_l, QgsGeometry.fromPolylineXY([QgsPointXY(zin_c.x() - 1.0, zin_c.y()), zin_c]),
         dict(valve_type="GATE", status="open", zone="Z003", rotation_order=3))

LOGS.clear()
n = LateralGenerator(iface).generate_for_zones([fa, fb, fc], zones_l)
laterals = [f for f in pipes_l.getFeatures() if str(f["pipe_type"]) == "lateral"]
check("三个分区共生成约 330 条毛管", abs(n - 330) <= 2 and len(laterals) == n, f"{n} 条")
by_zone = {lb: [f for f in laterals if str(f["zone"]) == lb] for lb in ("Z001", "Z002", "Z003")}
check_zone("Z001(θ=0, 0.3 m, 底边进水)", fa, by_zone["Z001"], 0.3, gap_point=zin_a)
check_zone("Z002(θ=37, 0.5 m, 端部进水)", fb, by_zone["Z002"], 0.5)
check_zone("Z003(θ=90, 1.0 m, 顶边进水)", fc, by_zone["Z003"], 1.0, gap_point=zin_c)
check("提示：已为 3 个分区生成毛管", any("3 个分区" in m and f"{n} 条" in m for _, m in LOGS), str(LOGS))

# 重复生成不叠加；只动指定分区；分区内已有的（手动）毛管先清除
add_feat(pipes_l, QgsGeometry.fromPolylineXY(
    [QgsPointXY(cb[0] - 5, cb[1] - 5), QgsPointXY(cb[0] + 5, cb[1] + 5)]),
    dict(pipe_type="lateral", status="open", diameter=16.0, origin="manual"))
add_feat(pipes_l, QgsGeometry.fromPolylineXY(
    [QgsPointXY(ca[0], ca[1] - 10), QgsPointXY(ca[0], ca[1] + 10)]),
    dict(pipe_type="lateral", status="open", diameter=16.0, origin="manual"))
n2 = LateralGenerator(iface).generate_for_zones([fa], zones_l)
n_a = sum(1 for f in pipes_l.getFeatures() if str(f["zone"]) == "Z001")
manual_left = [f for f in pipes_l.getFeatures()
               if str(f["pipe_type"]) == "lateral" and str(f["origin"]) == "manual"]
check("重复生成 Z001: 数量不变、分区内旧毛管(含手动的)被清掉",
      n2 == len(by_zone["Z001"]) == n_a and len(manual_left) == 1
      and fb.geometry().contains(manual_left[0].geometry().centroid()), f"{n2} 条")
check("其他分区的毛管不受影响",
      sum(1 for f in pipes_l.getFeatures() if str(f["zone"]) == "Z002") == len(by_zone["Z002"])
      and sum(1 for f in pipes_l.getFeatures() if str(f["zone"]) == "Z003") == len(by_zone["Z003"]))

# 端部进水分区没有阀门也照常生成；规格缺失时用默认值
fd = add_feat(zones_l, zone_polygon(fx.X0 + 100.0, fx.Y0 + 400.0, 0.0, 20.0, 10.0),
              dict(zone_id="Z004", zone="Z004", row_direction=90.0, lateral_spacing=1.0, inlet_mode="end_left"))
n4 = LateralGenerator(iface).generate_for_zones([fd], zones_l)
lat4 = [f for f in pipes_l.getFeatures() if str(f["zone"]) == "Z004"]
check("无规格属性的分区: 按默认滴头规格生成",
      n4 == 20 and all(f["emitter_spacing"] == 0.3 and f["diameter"] == 16.0 and f["emitter_k"] == 0.506
                       for f in lat4), f"{n4} 条")

# ── 3. 经纬度项目：布局在 UTM 里做，结果回投到图层 CRS ──
QgsProject.instance().removeAllMapLayers()
L2 = fx.make_project(iface, os.path.join(TMP, "geo"), crs="EPSG:4326")
to_layer = L2["to_layer_xy"]                       # UTM 50N (米) → EPSG:4326
zones2, valves2, pipes2 = L2["aqd_zones"], L2["aqd_valves"], L2["aqd_pipes"]
check("经纬度项目: 图层 CRS 为 EPSG:4326", zones2.crs().authid() == "EPSG:4326")
gx, gy = fx.X0 + 100.0, fx.Y0 + 100.0
fa2 = add_feat(zones2, QgsGeometry.fromPolygonXY([[
    to_layer(gx - 30, gy - 20), to_layer(gx + 30, gy - 20), to_layer(gx + 30, gy + 20),
    to_layer(gx - 30, gy + 20), to_layer(gx - 30, gy - 20)]]), dict(ZA, emitter_k=0.506))
add_feat(valves2, QgsGeometry.fromPolylineXY([to_layer(gx + 5.0, gy - 21.0), to_layer(gx + 5.0, gy - 20.0)]),
         dict(valve_type="GATE", status="open", zone="Z001", rotation_order=1))
n5 = LateralGenerator(iface).generate_for_zones([fa2], zones2)
lat5 = [f for f in pipes2.getFeatures() if str(f["pipe_type"]) == "lateral"]
check("经纬度项目: 生成了毛管", abs(n5 - 200) <= 1 and len(lat5) == n5, f"{n5} 条")
# 回到米制（生成器布局所用的 UTM 带）检查方向 / 间距 / 让位
metric_crs, fwd, back = metric_frame(zones2.crs(), geom_ref_point(fa2.geometry()))
check("经纬度项目: 布局用田块所在 UTM 带", metric_crs.authid() == fx.CRS, metric_crs.authid())
metric_lat = []
for f in lat5:
    g = QgsGeometry(f.geometry())
    g.transform(fwd)
    m = QgsFeature(f)
    m.setGeometry(g)
    metric_lat.append(m)
mz = QgsFeature(fa2)
zg = QgsGeometry(fa2.geometry())
zg.transform(fwd)
mz.setGeometry(zg)
check_zone("经纬度 Z001(回到 UTM 检查)", mz, metric_lat, 0.3, gap_point=QgsPointXY(gx + 5.0, gy - 20.0))
# 回投后的毛管在图层 CRS 里仍落在分区内
check("经纬度项目: 回投后毛管仍落在分区内",
      all(fa2.geometry().buffer(1e-6, 8).contains(f.geometry()) for f in lat5))

shutil.rmtree(TMP, ignore_errors=True)
print()
print("ALL OK" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
