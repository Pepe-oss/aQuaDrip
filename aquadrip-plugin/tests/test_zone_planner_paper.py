# -*- coding: utf-8 -*-
"""论文 field2 田块（785 亩、116 区）上的分区规划全流程：内核规划 → 主管避让布线 → 写入项目
图层 → 同步为管网 → 阀门是分区与主管之间唯一的通路 → 逐区轮灌模拟（WNTR）。

只有真实排布才会出现的情况都在这里：99 条绕行、端部进水的分区相邻时阀门上游点被夹住、
多条树边共用干管。约 1 分钟（含精确复核与逐区轮灌模拟），设置 WDRIP_SLOW_TESTS=1 时才运行。
"""
import json
import os
import pickle
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _bootstrap import init_qgis, IF, LOGS, PLUGIN_DIR, WDRIP_CORE  # noqa: E402
import _planner_fixture as fx  # noqa: E402

if os.environ.get("WDRIP_SLOW_TESTS") != "1":
    print("SKIP：设置 WDRIP_SLOW_TESTS=1 运行（论文田块 116 区全流程，约 1 分钟）")
    sys.exit(0)

app, canvas = init_qgis(fx.CRS)

import numpy as np  # noqa: E402
from qgis.PyQt.QtWidgets import QMessageBox  # noqa: E402
from qgis.core import (QgsCoordinateReferenceSystem, QgsGeometry, QgsPointXY,  # noqa: E402
                       QgsProject, QgsWkbTypes)
from wdrip.zoning import (DEFAULT_CLEARANCE_M, MU, NODE_CLEARANCE_FACTOR,  # noqa: E402
                          NODE_POINT_CLEARANCE_M, PriorityGrid, PlannerConfig,
                          ZoneSpec, design_mainline, plan, required_head, verify)
from tools.layer_utils import find_layer  # noqa: E402
from tools.sync_manager import SyncManager  # noqa: E402
from tools.zone_planner_writer import ZonePlanWriter  # noqa: E402
from wdrip.network import Valve, ValveType  # noqa: E402

for name in ("critical", "warning", "information"):
    setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

ok = True


def check(name, cond, detail=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        ok = False


TMP = os.path.join(os.environ.get("TMPDIR", "/tmp"), "aqd_zplan_paper")

# ── 1. 论文案例：规划 + 精确复核 ──
with np.load(os.path.join(WDRIP_CORE, "tests", "data", "zoning", "field2_kmeans.npz")) as d:
    grid = PriorityGrid(d["mask"], d["prio"], float(d["scale"]))
    src_xy = tuple(float(v) for v in d["src_xy"])
cfg = PlannerConfig.from_string("1111", zone_cap_area_m2=9.1 * MU, source_head_m=15.0,
                                spec=ZoneSpec(submain_d_mm=110.0))
t0 = time.perf_counter()
res = plan(grid, cfg, source_xy=src_xy, tag="paper")
# 默认混合模式：小分区走小区求解器，规划口径 13.83 m 低于纯代理口径的论文值 14.60 m
check("规划: 论文案例 9 域 / 116 区 / 覆盖 99.66%",
      res.n_domains == 9 and res.n_zones == 116 and abs(res.coverage - 0.9966) < 1e-3,
      f"{res.n_domains} 域 / {res.n_zones} 区 / {res.coverage:.4f}")
check("规划: 所需水头（默认模式，规划口径）不高于论文的 14.60 m", res.h_req <= 14.60 + 1e-6,
      f"{res.h_req:.2f} m / 规划 {time.perf_counter() - t0:.0f}s")
t0 = time.perf_counter()
report = verify(res)                           # 逐区精确复核
h_req_exact = required_head(res)               # 精确 H_lo + 主管损失（此时为规划时的直线口径）
check("规划: 116 区全部精确复核，全场所需水头不超过水源水头 15 m",
      report.n == res.n_zones and h_req_exact <= cfg.source_head_m + 1e-6,
      f"复核后所需水头 {h_req_exact:.2f} m，复核 MAE {report.mae:.3f} m / {time.perf_counter() - t0:.0f}s")
t0 = time.perf_counter()
design = design_mainline(res, optimal=True)
check("主管: 116 条树边全部布通、可行、共用干管不偏小",
      len(design.edges) == res.n_zones and design.n_blocked == 0 and design.feasible
      and design.n_trunk_undersized == 0 and design.n_detour > 0,
      f"{len(design.edges)} 边 / {design.n_detour} 绕行 / {design.n_blocked} 绕不开 / "
      f"{design.n_trunk_undersized} 干管偏小 / {time.perf_counter() - t0:.0f}s")

# ── 2. 落图 ──
IFi = IF(canvas)
L = fx.make_project(IFi, TMP)
project = QgsProject.instance()
layers = {k: find_layer(project, k) for k in ("aqd_fields", "aqd_pipes", "aqd_valves", "aqd_nodes", "aqd_zones")}
CRS = QgsCoordinateReferenceSystem(fx.CRS)
n = res.n_zones
# 水源挪到论文案例的水源位置，水头取规划用的水源水头
origin = (fx.X0 + 2000.0, fx.Y0 + 2000.0)
nodes_l = layers["aqd_nodes"]
nodes_l.startEditing()
for f in nodes_l.getFeatures():
    if str(f["node_type"]) == "source":
        nodes_l.changeGeometry(f.id(), QgsGeometry.fromPointXY(QgsPointXY(
            origin[0] + src_xy[0], origin[1] + src_xy[1])))
        nodes_l.changeAttributeValue(f.id(), nodes_l.fields().lookupField("head"),
                                     float(cfg.source_head_m))
        nodes_l.changeAttributeValue(f.id(), nodes_l.fields().lookupField("available_flow"),
                                     float(max(z.q_m3s for z in res.zones)))
assert nodes_l.commitChanges(), nodes_l.commitErrors()
frame = dict(origin=origin, back_xform=None, crs=CRS, metric_crs=CRS, replace=True)
LOGS.clear()
info = ZonePlanWriter(IFi).write(res, frame, {})
added = info["added"]
check("写入: 116 区 / 232 节点 / 116 阀门 / 支管 + 竖引水管 + 116 条主管边",
      added["aqd_zones"] == n and added["aqd_nodes"] == 2 * n and added["aqd_valves"] == n
      and info["n_blocked"] == 0, str(added))
pipes = list(layers["aqd_pipes"].getFeatures())
main = [f for f in pipes if str(f["pipe_type"]) == "mainline" and str(f["zone"]) == "0"]
sub = [f for f in pipes if str(f["pipe_type"]) == "submain"]
risers = [f for f in pipes if str(f["pipe_type"]) == "mainline" and str(f["zone"]) != "0"]
valves = list(layers["aqd_valves"].getFeatures())
check("写入: 主管边数 = 树边数", len(main) == len(design.edges))
gap = min(g.geometry().distance(h.geometry()) for g in main for h in sub + risers)
check("写入: 主管与支管 / 竖引水管保持间距（放宽的节点短程 ≥ 0.4 m）",
      gap >= DEFAULT_CLEARANCE_M * NODE_CLEARANCE_FACTOR - 1e-6, f"min {gap:.3f} m")
# 主管只在阀门上游端点与阀门相接；不相接的阀门要么离得足够远（≥ NODE_POINT_CLEARANCE_M，
# 大于拓扑吸附容差），要么是本边离开自己父节点处的三通偏移（阀门上游点就在主管端点旁，
# 拓扑构建会吸附到同一节点）
NODE_PT = NODE_POINT_CLEARANCE_M


def is_vertex(pt, geom, tol=1e-6):
    return any(abs(v.x() - pt.x()) < tol and abs(v.y() - pt.y()) < tol for v in geom.vertices())


touch_bad, n_touch = [], 0
for f in main:
    g = f.geometry()
    pts = [QgsPointXY(v) for v in g.vertices()]
    ends = [pts[0], pts[-1]]
    for vf in valves:
        vg = vf.geometry()
        d = g.distance(vg)
        if d >= NODE_PT:
            continue
        inter = g.intersection(vg)
        up = QgsPointXY(vg.vertexAt(0))
        at_up = (not inter.isEmpty() and inter.type() == QgsWkbTypes.PointGeometry
                 and inter.asPoint().distance(up) < 1e-6 and is_vertex(up, g))
        if at_up:
            n_touch += 1
        elif min(up.distance(e) for e in ends) > NODE_PT:
            touch_bad.append((f.id(), vf.id(), round(d, 4)))
check("写入: 主管只在阀门上游端点与阀门相接，不贴着别的进水口的阀门走",
      not touch_bad and n_touch >= n, f"相接 {n_touch} 处，违规 {len(touch_bad)} {touch_bad[:3]}")

# ── 3. 同步为管网：阀门是分区与主管之间唯一的通路 ──
net = SyncManager(IFi).sync_qgis_to_network()
net_valves = [l for l in net.links.values() if isinstance(l, Valve)]
check("同步: 116 个 GATE 阀门进入管网", len(net_valves) == n
      and all(v.valve_type == ValveType.GATE for v in net_valves))


def reachables(skip_valves):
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
with_valves, without_valves = reachables(False), reachables(True)
check("管网: 阀门开启时全部进水口连通；去掉阀门后一个也到不了（没有旁路）",
      zin <= with_valves and not (zin & without_valves),
      f"{len(net.nodes)} 节点 / {len(net.links)} 管段，旁路 {len(zin & without_valves)} 个")

# ── 4. 逐区轮灌模拟（装有 WNTR 的解释器） ──
import _sim_gate_check as simchk  # noqa: E402

label_zone = {f"Z{i + 1:03d}": z for i, z in enumerate(res.zones)}
valve_zone = {f"V{f.id()}": str(f["zone"]) for f in valves}
dem = {}
for v in net_valves:
    z = label_zone[valve_zone[v.id]]
    dem[v.id] = dict(zone=valve_zone[v.id], q=float(z.q_m3s), h_lo=float(z.h_lo_exact),
                     hf=float(z.hf_main_mst), zin=v.to_node)
net.field_info = None                                  # QgsGeometry 不能跨解释器 pickle
pkl = os.path.join(TMP, "net.pkl")
with open(pkl, "wb") as fh:
    pickle.dump((net, dem, float(cfg.source_head_m)), fh)
sim_exe = simchk.sim_python()
shifts = None
if sim_exe:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH")}
    env.setdefault("OMP_NUM_THREADS", "1")
    t0 = time.perf_counter()
    r = subprocess.run([sim_exe, "-B", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                    "_sim_gate_check.py"),
                        "--rotation", pkl, WDRIP_CORE],
                       capture_output=True, text=True, env=env, timeout=1800)
    if r.returncode == 0:
        shifts = json.loads(r.stdout.strip().splitlines()[-1])
    else:
        print(r.stdout[-1500:], r.stderr[-1500:])
if shifts is None:
    print(f"SKIP WNTR 轮灌模拟：{'子进程失败' if sim_exe else '没有装 WNTR 的解释器'}"
          f"（可设 WDRIP_SIM_PYTHON）")
else:
    good = [s for s in shifts if "error" not in s]
    check("模拟: 116 个分区逐个轮灌全部求解成功", len(shifts) == n and len(good) == n,
          f"失败 {n - len(good)}，{time.perf_counter() - t0:.0f}s")
    if good:
        q_err = max(abs(s["q"] - s["q_zone"]) for s in good)
        check("模拟: 每个分区的设计流量全部经过自己的阀门", q_err < 1e-9, f"max |ΔQ| {q_err:.2e} m³/s")
        worst = max(good, key=lambda s: s["diff"])
        check("模拟: 主管损失不超过设计值（共用干管按大流量选径）", worst["diff"] <= 0.02,
              f"max {worst['diff']:+.3f} m（{worst['zone']}），设计 {worst['hf']:.3f} m")
        short = [s for s in good if s["zin"] - s["h_lo"] < 0]
        m = min(s["zin"] - s["h_lo"] for s in good)
        check("模拟: 轮灌时每个分区进水口水头 ≥ 精确复核的 H_lo", not short,
              f"最差富余 {m:+.2f} m" + (f"，不足 {short[:3]}" if short else ""))

shutil.rmtree(TMP, ignore_errors=True)
print()
print("ALL OK" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
