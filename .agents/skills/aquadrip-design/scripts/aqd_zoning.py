#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""aqd_zoning — aQuaDrip 分区规划 / 分区水力评估的 headless 入口（不依赖 QGIS）。

子命令：
  check      预检作业文件：依赖、CRS、网格规模、规格、代理适用域、面积帽、风险提示
  plan       规划（plan → verify → design_mainline），输出 GeoJSON / CSV / JSON
  evaluate   对多边形逐进口候选精确求解（只读），输出 CSV / GeoJSON
  selftest   用论文田块夹具核对内核与论文基准（9 域 / 116 区）

作业文件是 JSON，相对路径相对于作业文件所在目录；--set a.b=v 可临时覆盖任一字段。
输入 / 输出字段语义对齐插件：aquadrip-plugin/tools/zone_planner_io.py、
zone_planner_writer.py、zone_evaluate.py。headless 结果用于试算比选；落图以插件
同参数重跑为准。
"""

import argparse
import csv
import json
import math
import os
import sys
import time
import traceback
from typing import Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

EXIT_REJECTED = 2      # 输入被拒（CRS / 几何 / 配置）
EXIT_DEPS = 3          # 缺依赖


def _err(msg: str) -> None:
    print(f"错误：{msg}", file=sys.stderr)


def _import_core() -> None:
    try:
        import numpy   # noqa: F401
        import scipy   # noqa: F401
        import shapely  # noqa: F401
    except ImportError as e:
        _err(f"缺少依赖 {getattr(e, 'name', e)}。请用装有 numpy / scipy / shapely 的解释器运行，"
             f"例如：WDRIP_PYTHON=<aQuaDrip>/.venv/bin/python {sys.argv[0]} …")
        sys.exit(EXIT_DEPS)
    try:
        import wdrip.zoning  # noqa: F401
    except ImportError as e:
        _err(f"找不到核心库 wdrip（{e}）。请设置 WDRIP_REPO 指向 aQuaDrip 仓库根目录。")
        sys.exit(EXIT_DEPS)


_import_core()

import numpy as np  # noqa: E402
import scipy  # noqa: E402
import shapely  # noqa: E402
from shapely.geometry import LineString, Point, Polygon  # noqa: E402

import geodata  # noqa: E402
from wdrip.zoning import (MU, PriorityGrid, PlannerConfig, ZoneSpec,  # noqa: E402
                          design_mainline, evaluate_zone, in_domain, plan,
                          verify, zone_costs, zone_head_demand)
from wdrip.zoning import surrogate as _zs  # noqa: E402

# 规格默认值 = 插件「分区规划」「分区水力评估」的默认（zone_evaluate.DEFAULT_PARAMS）
SPEC_DEFAULTS = dict(lateral_spacing=0.3, emitter_spacing=0.3, emitter_k=0.506,
                     emitter_x=0.5, lateral_d_mm=16.0, submain_d_mm=110.0, roughness=130.0)
ZONE_COLUMNS = ["zone_id", "zone", "domain", "priority", "theta", "row_direction",
                "inlet", "inlet_mode", "h_lo", "h_lo_exact", "h_cap", "eta", "q_lph",
                "cu", "area_m2", "area_mu", "impurity", "feasible", "h_eff_need",
                "hf_main", "n_emitters", "lateral_spacing", "emitter_spacing",
                "emitter_k", "emitter_x", "lateral_d_mm", "roughness",
                "submain_d_mm", "cost", "method", "ood", "plan_tag", "origin"]
# 进口候选 id → 显示名（同 zone_evaluate.INLET_NAMES）
INLET_NAMES = {"endL": "端部·西", "endR": "端部·东", "mid25": "中部·1/4",
               "mid50": "中部·1/2", "mid75": "中部·3/4", "mid50y40": "中部·低支管",
               "mid50y60": "中部·高支管", "ywide": "覆盖导向"}
ROTATION_MIN = 60.0   # 同 zone_planner_writer.ROTATION_MIN


# ---------------------------------------------------------------- #
# 作业文件
# ---------------------------------------------------------------- #
def _override(job: dict, spec: str) -> None:
    """--set a.b=v：按点号路径写入；值按 JSON 解析（失败则当字符串）。"""
    if "=" not in spec:
        raise ValueError(f"--set 需要 key=value 形式，收到 {spec!r}")
    key, raw = spec.split("=", 1)
    parts = key.strip().split(".")
    node = job
    for k in parts[:-1]:
        if not isinstance(node.get(k), dict):
            node[k] = {}
        node = node[k]
    try:
        node[parts[-1]] = json.loads(raw)
    except json.JSONDecodeError:
        node[parts[-1]] = raw


def load_job(path: str, overrides: List[str]) -> dict:
    p = os.path.abspath(os.path.expanduser(path))
    try:
        with open(p, "r", encoding="utf-8") as fh:
            job = json.load(fh)
    except OSError as e:
        raise ValueError(f"读不到作业文件 {p}：{e}")
    except json.JSONDecodeError as e:
        raise ValueError(f"作业文件不是合法 JSON（{p}）：{e}")
    if not isinstance(job, dict):
        raise ValueError("作业文件顶层必须是 JSON 对象")
    for ov in overrides or []:
        _override(job, ov)
    job["_dir"] = os.path.dirname(p)
    return job


def _path(job: dict, s) -> str:
    s = os.path.expanduser(str(s))
    return s if os.path.isabs(s) else os.path.normpath(os.path.join(job["_dir"], s))


def _src(entry, job: dict) -> Tuple[Optional[str], Optional[str]]:
    """field / polygons / source 条目 → (文件路径, 图层名)。"""
    if entry is None:
        return None, None
    if isinstance(entry, str):
        return _path(job, entry), None
    d = dict(entry)
    return (_path(job, d["file"]) if d.get("file") else None), d.get("layer")


def _pick_feature(feats: List[geodata.Feat], d: dict) -> geodata.Feat:
    want = d.get("feature") if isinstance(d, dict) else None
    if want is None:
        if len(feats) == 1:
            return feats[0]
        names = ", ".join(f.name for f in feats[:20])
        raise ValueError(f"图层里有 {len(feats)} 个要素，请在作业文件里用 feature 指定"
                         f"（name / zone_id 或序号）：{names}")
    if isinstance(want, int):
        if 0 <= want < len(feats):
            return feats[want]
        raise ValueError(f"feature 序号 {want} 超出范围（共 {len(feats)} 个要素）")
    for f in feats:
        if f.name == str(want):
            return f
    raise ValueError(f"找不到要素「{want}」")


# ---------------------------------------------------------------- #
# 规格 / 配置
# ---------------------------------------------------------------- #
def build_spec(job: dict) -> ZoneSpec:
    """aQuaDrip 规格参数 → ZoneSpec（同 zone_evaluate.spec_from_params）。"""
    d = dict(SPEC_DEFAULTS)
    d.update({k: v for k, v in (job.get("spec") or {}).items() if v is not None})
    for k in SPEC_DEFAULTS:
        if float(d[k]) <= 0:
            raise ValueError(f"规格参数 {k}={d[k]!r} 必须大于 0")
    if not (0 < float(d["emitter_x"]) <= 1.5):
        raise ValueError(f"流态指数 emitter_x={d['emitter_x']!r} 应在 (0, 1.5] 内")
    spec = ZoneSpec.from_aquadrip(
        emitter_k=float(d["emitter_k"]), emitter_x=float(d["emitter_x"]),
        lateral_spacing=float(d["lateral_spacing"]),
        emitter_spacing=float(d["emitter_spacing"]),
        lateral_d_mm=float(d["lateral_d_mm"]),
        submain_d_mm=float(d["submain_d_mm"]),
        main_d_mm=float(d["submain_d_mm"]),
        roughness=float(d["roughness"]),
        emitter_ref_m=float(d.get("emitter_ref_m") or 10.0))
    bad = spec.validate()
    if bad:
        raise ValueError("规格非法：" + "；".join(bad))
    return spec


def build_config(job: dict, spec: ZoneSpec, source: dict) -> Tuple[PlannerConfig, float]:
    """作业 → PlannerConfig（同 zone_planner_dialog._config）；返回 (配置, 面积帽 亩)。"""
    cond = str(job.get("conditions") or "1111")
    cap = job.get("zone_cap_mu", 6.5)
    if isinstance(cap, str):
        if cap.lower() != "auto":
            raise ValueError('zone_cap_mu 须为数字（亩）或 "auto"')
        # 同 zone_planner_io.suggest_zone_cap_m2：按流量帽与规格估算，夹在 2–10 亩
        flow = source["flow_lph"]
        if flow and flow > 0:
            area = flow * spec.lateral_spacing * spec.emitter_spacing / spec.emitter_q_lph
            cap = min(max(area, 2.0 * MU), 10.0 * MU) / MU
        else:
            cap = 6.5
    step = int(job.get("theta_step_deg") or 15)
    if not (5 <= step <= 180):
        raise ValueError("theta_step_deg 应为 5–180 的整数（插件范围 5–90）")
    cfg = PlannerConfig.from_string(
        cond, thetas=tuple(range(0, 180, step)),
        zone_cap_area_m2=float(cap) * MU,
        source_head_m=float(source["head_m"]),
        h_min_req_m=float(job.get("h_min_req_m") or 8.0),
        engine=str(job.get("engine") or "hybrid"), spec=spec)
    errs = cfg.validate()
    if errs:
        raise ValueError("规划配置非法：" + "；".join(errs))
    return cfg, float(cap)


# ---------------------------------------------------------------- #
# 网格 / 优先度 / 水源
# ---------------------------------------------------------------- #
def grid_from_npz(path: str) -> Tuple[PriorityGrid, Optional[Tuple[float, float]]]:
    """论文夹具（tests/data/zoning/*.npz：mask / prio / scale / src_xy）→ 网格。"""
    with np.load(path) as d:
        grid = PriorityGrid(d["mask"], d["prio"], float(d["scale"]))
        src = tuple(float(v) for v in d["src_xy"]) if "src_xy" in d.files else None
    return grid, src


def build_grid(geom, cell_m: float) -> Tuple[PriorityGrid, dict]:
    """田块多边形（米制）→ 分析网格。约定同 zone_planner_io.build_grid：
    原点取包络盒左上角，行号向下增大，格元中心 x = x0 + (c+0.5)·cell，y = y_top − (r+0.5)·cell。"""
    if not (0 < cell_m <= 100):
        raise ValueError("分析分辨率 cell_m 须在 (0, 100] m 内")
    minx, miny, maxx, maxy = geom.bounds
    nx = max(1, int(math.ceil((maxx - minx) / cell_m - 1e-9)))
    ny = max(1, int(math.ceil((maxy - miny) / cell_m - 1e-9)))
    if nx * ny > 4_000_000:
        raise ValueError(f"分析网格过大（{ny} × {nx} 格），请调大分析分辨率 cell_m")
    xs = minx + (np.arange(nx) + 0.5) * cell_m
    ys = maxy - (np.arange(ny) + 0.5) * cell_m
    X, Y = np.meshgrid(xs, ys)
    mask = shapely.intersects_xy(geom, X.ravel(), Y.ravel()).reshape(ny, nx)
    if not mask.any():
        raise ValueError("田块太小，分析分辨率下没有任何格元")
    prio = np.where(mask, 1, 0).astype(np.int16)
    grid = PriorityGrid(mask, prio, float(cell_m), origin_x=minx, origin_y=maxy)
    return grid, dict(nx=nx, ny=ny, origin=(minx, maxy), bounds=geom.bounds,
                      area_m2=float(mask.sum()) * cell_m * cell_m)


def priority_from_polygons(grid: PriorityGrid, feats: List[geodata.Feat], field_name: str) -> np.ndarray:
    """多边形 + 整数字段 → 格元中心所在多边形的类标签（同 zone_planner_io.priority_from_polygons）。"""
    if not any(field_name in f.properties for f in feats):
        raise ValueError(f"优先度图层没有字段「{field_name}」")
    rows, cols = np.nonzero(grid.mask)
    x = grid.origin_x + (cols + 0.5) * grid.cell_m
    y = grid.origin_y - (rows + 0.5) * grid.cell_m
    prio = np.zeros(grid.mask.shape, np.int16)
    done = np.zeros(len(rows), bool)
    for f in feats:
        if f.geometry.geom_type not in ("Polygon", "MultiPolygon"):
            continue
        hit = shapely.intersects_xy(f.geometry, x, y) & ~done
        if not hit.any():
            continue
        try:
            label = int(round(float(f.properties[field_name])))
        except (TypeError, ValueError):
            label = 0
        prio[rows[hit], cols[hit]] = label
        done |= hit
    return np.where((prio > 0) & grid.mask, prio, 0).astype(np.int16)


def apply_priority(grid: PriorityGrid, prio: np.ndarray) -> None:
    """优先度写回网格（田块外一律 0，夹到 32000）；没有任何类标签时报错（同 apply_priority）。"""
    p = np.asarray(prio)
    if p.shape != grid.mask.shape:
        raise ValueError("优先度数组形状与分析网格不一致")
    grid.priority = np.where(grid.mask, np.clip(p, 0, 32000), 0).astype(np.int16)
    if not (grid.priority > 0).any():
        raise ValueError("优先度图层与田块没有重叠：没有任何格元取到类标签（> 0）")


def prepare_grid(job: dict) -> dict:
    """field → (网格, 元信息, CRS)。.npz 夹具直接给网格（无 CRS）。"""
    f = job.get("field")
    if f is None:
        raise ValueError("作业文件缺少 field（田块多边形：GeoJSON / GeoPackage，或 .npz 夹具）")
    if isinstance(f, str) and f.lower().endswith(".npz"):
        grid, src = grid_from_npz(_path(job, f))
        return dict(grid=grid, npz=True, src=src, crs=geodata.CRS(), label=os.path.basename(f),
                    meta=dict(nx=grid.mask.shape[1], ny=grid.mask.shape[0], origin=(grid.origin_x, grid.origin_y),
                              bounds=None, area_m2=grid.area_m2))
    path, layer = _src(f, job)
    if path is None:
        raise ValueError("field 需要文件路径（GeoJSON / GeoPackage）")
    feats, crs = geodata.read_vectors(path, layer, kind="polygon")
    if not feats:
        raise ValueError(f"{path} 里没有多边形要素")
    crs = geodata.check_metric(feats, crs)
    pick = _pick_feature(feats, f if isinstance(f, dict) else {})
    geom = geodata.valid_polygon(pick.geometry)
    grid, meta = build_grid(geom, float(job.get("cell_m") or 2.0))
    return dict(grid=grid, npz=False, src=None, crs=crs, label=f"{os.path.basename(path)}#{pick.name}",
                meta=meta)


def apply_priority_job(job: dict, ctx: dict) -> str:
    """按作业的 priority 写回网格；返回模式描述。"""
    if ctx["npz"]:
        return "npz"
    p = job.get("priority")
    if p in (None, "uniform", "none", "无"):
        return "uniform"
    if isinstance(p, str):
        p = {"file": p}
    path, layer = _src(p, job)
    if path is None:
        raise ValueError("priority 需要文件路径（多边形矢量 / 栅格），或 \"uniform\"")
    grid = ctx["grid"]
    if geodata.is_raster(path):
        rows, cols = np.nonzero(grid.mask)
        x = grid.origin_x + (cols + 0.5) * grid.cell_m
        y = grid.origin_y - (rows + 0.5) * grid.cell_m
        v = geodata.sample_raster(path, x, y, int(p.get("band") or 1))
        full = np.zeros(grid.mask.shape, np.int16)
        full[rows, cols] = np.where(np.isfinite(v) & (v > 0), np.rint(v), 0)
        apply_priority(grid, full)
        return f"raster:{os.path.basename(path)}"
    feats, crs = geodata.read_vectors(path, layer, kind="polygon")
    if not feats:
        raise ValueError(f"优先度图层里没有多边形：{path}")
    geodata.check_metric(feats, crs)
    fname = p.get("field")
    if not fname:
        raise ValueError("多边形优先度需要 field（整数字段名）")
    apply_priority(grid, priority_from_polygons(grid, feats, str(fname)))
    return f"polygons:{os.path.basename(path)}:{fname}"


def load_source(job: dict, ctx: dict) -> dict:
    """水源位置 / 水头 / 可供流量 → 局部坐标（同 zone_planner_io.read_source）。
    source = {"xy": [x, y], "head_m": 15, "flow_lph": 30000} 或 {"file": ..., "layer": "aqd_nodes"}。"""
    s = dict(job.get("source") or {})
    grid = ctx["grid"]
    xy, head, flow = s.get("xy"), s.get("head_m"), s.get("flow_lph")
    label = "作业文件 source.xy"
    if job.get("source") and (s.get("file") or isinstance(job.get("source"), str)):
        path, layer = _src(job.get("source"), job)
        feats, crs = geodata.read_vectors(path, layer, kind="point")
        if not feats:
            raise ValueError(f"{path} 里没有点要素")
        geodata.check_metric(feats, crs)
        srcs = [f for f in feats if str(f.properties.get("node_type") or "") == "source"]
        if not srcs:
            raise ValueError(f"{path} 里没有 node_type = source 的水源节点")
        g = srcs[0].geometry
        xy = (g.x, g.y) if g.geom_type == "Point" else (g.centroid.x, g.centroid.y)
        label = f"{os.path.basename(path)}#{srcs[0].name}"
        if head is None:
            head = geodata.num(srcs[0].properties.get("head"))
        if flow is None:
            f = geodata.num(srcs[0].properties.get("available_flow"))     # m³/s
            flow = f * 3.6e6 if f else None
    default = xy is None and ctx.get("src") is None
    if xy is not None:
        local = (float(xy[0]) - grid.origin_x, float(xy[1]) - grid.origin_y)
    elif ctx.get("src") is not None:
        local = ctx["src"]
        xy = (grid.origin_x + local[0], grid.origin_y + local[1])
    else:
        local = grid.default_source()
        xy = (grid.origin_x + local[0], grid.origin_y + local[1])
    head = float(job.get("source_head_m", head if head is not None else 15.0))
    if head <= 0:
        raise ValueError("水源水头无效（须 > 0）")
    return dict(xy=[float(xy[0]), float(xy[1])], local=local, head_m=head,
                flow_lph=None if flow is None else float(flow),
                default=default, label=label)


# ---------------------------------------------------------------- #
# plan
# ---------------------------------------------------------------- #
class _Progress:
    """进度回调：每 ≥5% 打一行到 stderr，stdout 留给结果。"""

    def __init__(self) -> None:
        self._last = -100

    def __call__(self, frac: float, msg: str) -> None:
        pct = int(round(frac * 100))
        if pct >= self._last + 5 or pct >= 100:
            self._last = pct
            print(f"[{pct:3d}%] {msg}", file=sys.stderr, flush=True)


def _f(v) -> Optional[float]:
    """JSON / CSV 安全的 float（None / NaN → None）"""
    if v is None:
        return None
    v = float(v)
    return v if v == v else None


def _jsonable(v):
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, np.ndarray):
        return [_jsonable(x) for x in v.tolist()]
    if isinstance(v, np.generic):
        v = v.item()
    if isinstance(v, float) and v != v:
        return None
    return v


def zone_props(z, i: int, spec: ZoneSpec, src_head: float, tag: str) -> dict:
    """PlannedZone → aqd_zones 属性（同 zone_planner_writer.write 的字段与取值）。"""
    h_lo = z.h_lo_exact if z.h_lo_exact is not None else z.h_lo
    loss = z.hf_main_mst if z.hf_main_mst is not None else z.hf_main
    label = f"Z{i + 1:03d}"
    return dict(
        zone_id=label, zone=label, domain=int(z.dom) + 1, priority=int(z.label),
        theta=_f(z.theta), row_direction=(90.0 + float(z.theta)) % 180.0,
        inlet=z.inlet, inlet_mode=z.inlet_mode,
        h_lo=_f(z.h_lo), h_lo_exact=_f(z.h_lo_exact), h_cap=None, eta=_f(z.eta),
        q_lph=_f(z.q_lph) if z.q_lph is not None else _f(z.q_m3s * 3.6e6),
        cu=_f(z.cu), area_m2=_f(z.area_m2), area_mu=_f(z.area_mu), impurity=_f(z.imp),
        feasible=1 if h_lo + loss <= src_head + 1e-9 else 0,
        h_eff_need=_f(h_lo + loss), hf_main=_f(loss),
        n_emitters=int(z.n_emitters or 0),
        lateral_spacing=float(spec.lateral_spacing), emitter_spacing=float(spec.emitter_spacing),
        emitter_k=float(spec.emitter_k_lph), emitter_x=float(spec.emitter_x),
        lateral_d_mm=float(spec.lateral_d_mm), roughness=float(spec.roughness),
        submain_d_mm=float(spec.submain_d_mm), cost=_f(z.cost),
        method=z.method, ood=bool(z.ood), plan_tag=tag, origin="planner")


def run_plan(job: dict, out_dir: str) -> dict:
    t_all = time.perf_counter()
    ctx = prepare_grid(job)
    priority_mode = apply_priority_job(job, ctx)
    spec = build_spec(job)
    source = load_source(job, ctx)
    cfg, cap_mu = build_config(job, spec, source)
    grid = ctx["grid"]
    tag = str(job.get("tag") or f"{cfg.tag()}-{grid.cell_m:g}m")
    prog = _Progress()
    print(f"规划中：{grid.area_m2 / MU:.1f} 亩，网格 {grid.mask.shape[0]} × {grid.mask.shape[1]}，"
          f"引擎 {cfg.engine}，面积帽 {cap_mu:.2f} 亩 …", file=sys.stderr)
    result = plan(grid, cfg, source_xy=source["local"], tag=tag, progress=prog)
    ok_domain, _reasons = in_domain(spec)
    vres = None
    if job.get("verify", True) or not ok_domain:
        vres = verify(result, progress=prog)
    ml_opt = job.get("mainline", "optimal")
    if ml_opt not in (None, "none", False):
        print("[ 98%] 设计树状主管…", file=sys.stderr)
        design_mainline(result, optimal=(ml_opt != "greedy"))
    h_req, n_short = zone_head_demand(result)
    summary = build_summary(result, job, ctx, spec, source, cfg, cap_mu, priority_mode,
                            vres, h_req, n_short, time.perf_counter() - t_all)
    write_plan_outputs(out_dir, result, summary, spec, source, ctx)
    return summary


def build_summary(result, job, ctx, spec, source, cfg, cap_mu, priority_mode, vres,
                  h_req, n_short, total_s) -> dict:
    zones = [zone_props(z, i, spec, cfg.source_head_m, result.tag)
             for i, z in enumerate(result.zones)]
    n_sur = sum(1 for z in result.zones if z.method == "surrogate")
    main = result.mainline
    meta, grid = ctx["meta"], ctx["grid"]
    costs = zone_costs(result)        # 主管设计后的造价（树状主管优先）；插件摘要用的就是这个口径
    return _jsonable(dict(
        tag=result.tag, engine=result.engine, engine_requested=cfg.engine,
        notes=list(result.notes),
        n_domains=result.n_domains, n_zones=result.n_zones,
        coverage=result.coverage, imp_frac=result.imp_frac,
        infeasible=int(result.infeasible),
        cost=costs["total"], cost_plan_phase=result.cost,
        h_req_plan=result.h_req,
        head_demand=dict(h_req_m=h_req, n_short=int(n_short), source_head_m=cfg.source_head_m),
        zones_by_engine=dict(surrogate=n_sur, exact=len(result.zones) - n_sur),
        thetas=list(result.thetas),
        domains=[dict(domain=i + 1, label=int(d.label), theta=d.theta, n_zones=int(d.n_zones),
                      imp_frac=d.imp_frac, h_req=d.h_req, fallback=bool(d.fallback),
                      area_mu=d.area_m2 / MU) for i, d in enumerate(result.domain_summaries)],
        uncovered_domains=list(result.uncovered_domains),
        costs=costs,
        mainline=None if main is None else dict(
            n_edges=len(main.edges), cost=main.cost, length=main.length,
            feasible=bool(main.feasible), method=main.method,
            n_over_cap=int(main.n_over_cap), n_detour=int(main.n_detour),
            n_blocked=int(main.n_blocked), n_trunk_undersized=int(main.n_trunk_undersized)),
        verify=None if vres is None else dict(
            n=int(vres.n), n_skipped=int(vres.n_skipped), mae=vres.mae, p95=vres.p95,
            max=vres.max, bias=vres.bias, flips=int(vres.flips), seconds=vres.seconds),
        seconds=dict(plan=result.seconds, verify=result.seconds_verify, total=total_s),
        inputs=dict(
            field=ctx["label"], cell_m=grid.cell_m, grid=f"{grid.mask.shape[0]} × {grid.mask.shape[1]}",
            field_area_mu=grid.area_m2 / MU, bounds=meta.get("bounds"),
            priority=priority_mode, crs=dict(epsg=ctx["crs"].epsg, name=ctx["crs"].name,
                                              note=ctx["crs"].why),
            source=dict(xy=source["xy"], head_m=source["head_m"], flow_lph=source["flow_lph"],
                        default=source["default"], label=source["label"]),
            spec=spec.describe(), spec_in_domain=in_domain(spec)[0],
            conditions=cfg.tag(), zone_cap_mu=cap_mu, theta_step_deg=cfg.thetas[1] if len(cfg.thetas) > 1 else 180,
            h_min_req_m=cfg.h_min_req_m, engine=cfg.engine,
            verify=job.get("verify", True), mainline=job.get("mainline", "optimal")),
        zones=zones))


def write_plan_outputs(out_dir: str, result, summary: dict, spec: ZoneSpec,
                       source: dict, ctx: dict) -> None:
    """zones / pipes / valves / nodes 四个 GeoJSON（对应 aqd_zones / aqd_pipes / aqd_valves / aqd_nodes）
    + zones.csv + summary.json。坐标 = 局部坐标 + 网格原点。"""
    os.makedirs(out_dir, exist_ok=True)
    ox, oy = result.origin_xy
    epsg = ctx["crs"].epsg
    zones, pipes, valves, nodes = [], [], [], []
    ups: List[Tuple[float, float]] = []               # 各分区阀门上游点（局部坐标，主管树节点）
    for i, z in enumerate(result.zones):
        p = summary["zones"][i]
        base = dict(zone=p["zone_id"], zone_id=i + 1, origin="planner")
        zones.append(geodata.feat_dict(
            Polygon([(ox + x, oy + y) for x, y in z.polygon_xy]), p))
        hw = z.hardware_xy(spec)                       # [支管, 阀门短管, (竖引水管)]
        (sx0, sy0, sx1, sy1), (vx0, vy0, vx1, vy1) = hw[0], hw[1]
        up, down = (ox + vx0, oy + vy0), (ox + vx1, oy + vy1)
        ups.append((vx0, vy0))
        riser = hw[2] if len(hw) > 2 else None
        pipes.append(geodata.feat_dict(
            LineString([(ox + sx0, oy + sy0), (ox + sx1, oy + sy1)]),
            dict(base, kind="submain", pipe_type="submain", status="open",
                 diameter=float(spec.submain_d_mm), roughness=float(spec.roughness),
                 material="PE", lateral_spacing=float(spec.lateral_spacing))))
        valves.append(geodata.feat_dict(
            LineString([up, down]),
            dict(base, kind="valve", valve_type="GATE", status="open",
                 diameter=float(spec.submain_d_mm), setting=0.0,
                 rotation_order=i + 1, rotation_duration_min=ROTATION_MIN)))
        if riser:
            pipes.append(geodata.feat_dict(
                LineString([(ox + riser[0], oy + riser[1]), (ox + riser[2], oy + riser[3])]),
                dict(base, kind="riser", pipe_type="mainline", status="open",
                     diameter=float(spec.main_d_mm), roughness=float(spec.roughness), material="PE")))
        nodes.append(geodata.feat_dict(Point(down), dict(base, kind="inlet", node_type="sub_junction")))
        nodes.append(geodata.feat_dict(
            Point(up), dict(base, kind="valve_up",
                            node_type="main_junction" if riser else "sub_junction")))
    members = result.mainline_members or []
    if result.mainline is not None and members:
        def node_xy(k: int):
            return result.source_xy if k == 0 else ups[members[k - 1][0]]
        for e in result.mainline.edges:
            if e.blocked:
                continue
            if e.path:
                pts = [(ox + x, oy + y) for x, y in e.path]
            elif e.path is None:
                pts = [(ox + x, oy + y) for x, y in (node_xy(e.parent), node_xy(e.child))]
            else:
                continue                              # 整条边已在其他树边上（三通接出）
            pipes.append(geodata.feat_dict(
                LineString(pts), dict(kind="mainline", pipe_type="mainline", status="open",
                                      diameter=float(e.d_mm), roughness=float(spec.roughness),
                                      material="PE", zone="0", zone_id=0, parent=int(e.parent),
                                      child=int(e.child), length_m=_f(e.length), h_loss_m=_f(e.h_loss),
                                      cost=_f(e.cost), flow_lph=_f(e.flow * 3.6e6), origin="planner")))
    sx, sy = result.source_xy
    nodes.append(geodata.feat_dict(
        Point(ox + sx, oy + sy), dict(kind="source", node_type="source",
                                      head=float(result.config.source_head_m),
                                      available_flow=None if source["flow_lph"] is None else source["flow_lph"] / 3.6e6,
                                      origin="job")))
    geodata.write_geojson(os.path.join(out_dir, "zones.geojson"), zones, epsg, "aqd_zones")
    geodata.write_geojson(os.path.join(out_dir, "pipes.geojson"), pipes, epsg, "aqd_pipes")
    geodata.write_geojson(os.path.join(out_dir, "valves.geojson"), valves, epsg, "aqd_valves")
    geodata.write_geojson(os.path.join(out_dir, "nodes.geojson"), nodes, epsg, "aqd_nodes")
    with open(os.path.join(out_dir, "zones.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=ZONE_COLUMNS, extrasaction="ignore")
        w.writeheader()
        for p in summary["zones"]:
            w.writerow({k: ("" if p.get(k) is None else p.get(k)) for k in ZONE_COLUMNS})
    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)


def print_report(s: dict, out_dir: str) -> None:
    hd, c, ml, v, sec = s["head_demand"], s["costs"], s["mainline"], s["verify"], s["seconds"]
    print(f"## 分区规划结果 — {s['tag']}\n")
    print("| 指标 | 值 |\n|---|---|")
    print(f"| 优先度域 / 分区 | {s['n_domains']} / {s['n_zones']} |")
    print(f"| 覆盖率 | {s['coverage'] * 100:.1f} % |")
    print(f"| 所需水源水头 | {hd['h_req_m']:.2f} m（水源 {hd['source_head_m']:g} m，"
          f"水头不足的分区 {hd['n_short']}） |")
    print(f"| 不可行分区 | {s['infeasible']} |")
    print(f"| 不纯度 | {s['imp_frac']:.4f} |")
    print(f"| 造价 | ¥{c['total']:,.0f}（支管 {c['submain']:,.0f} / 毛管 {c['lateral']:,.0f} / "
          f"阀门 {c['valve']:,.0f} / 主管 {c['mainline']:,.0f}） |")
    eng = f"{s['engine']}（代理 {s['zones_by_engine']['surrogate']} 区 / 精确 {s['zones_by_engine']['exact']} 区）"
    if v and v.get("mae") is not None:
        eng += f"；复核 MAE {v['mae']:.2f} m，可行性翻转 {v['flips']}"
    print(f"| 求解引擎 | {eng} |")
    if ml:
        print(f"| 树状主管 | {ml['n_edges']} 条边，绕行 {ml['n_detour']}，"
              f"绕不开需手动接管 {ml['n_blocked']}，方法 {ml['method']} |")
    print(f"| 耗时 | 规划 {sec['plan']:.1f} s / 复核 {sec['verify'] or 0:.1f} s |")
    for n in s["notes"]:
        print(f"| 提示 | {n} |")
    print(f"\n输出目录：{out_dir}")
    print("  zones.geojson / zones.csv（分区，字段同 aqd_zones）；pipes.geojson（支管 / 竖引水管 / 主管）；"
          "valves.geojson（分区开关阀）；nodes.geojson（进水口 / 阀门上游点 / 水源）；summary.json")
    if s["domains"]:
        print("\n| 域 | 优先度类 | 行向 θ | 分区数 | 不纯度 | 所需水头 m | 面积 亩 | 回退带 |\n"
              "|---|---|---|---|---|---|---|---|")
        for d in s["domains"]:
            print(f"| {d['domain']} | {d['label']} | {d['theta']:g} | {d['n_zones']} | {d['imp_frac']:.4f} | "
                  f"{d['h_req']:.2f} | {d['area_mu']:.1f} | {'是' if d['fallback'] else ''} |")
    print("\n| 分区 | 域 | 优先度 | θ | 进水口 | η | H_lo m | 复核 H_lo | CU % | 流量 L/h | 亩 | 可行 |\n"
          "|---|---|---|---|---|---|---|---|---|---|---|---|")
    for z in s["zones"][:30]:
        h = "—" if z["h_lo_exact"] is None else f"{z['h_lo_exact']:.2f}"
        cu = "—" if z["cu"] is None else f"{z['cu']:.1f}"
        print(f"| {z['zone_id']} | {z['domain']} | {z['priority']} | {z['theta']:g} | "
              f"{INLET_NAMES.get(z['inlet'], z['inlet'])} | {z['eta']:.3f} | {z['h_lo']:.2f} | {h} | {cu} | "
              f"{z['q_lph']:,.0f} | {z['area_mu']:.1f} | {'✓' if z['feasible'] else '✗'} |")
    if len(s["zones"]) > 30:
        print(f"| … | 共 {len(s['zones'])} 区，全部见 zones.csv / summary.json |")


# ---------------------------------------------------------------- #
# evaluate
# ---------------------------------------------------------------- #
SUMMARY_HEADERS = ("名称", "形状", "面积(m²)", "滴头数", "覆盖率η", "最优进水口",
                   "H_lo(m)", "H_cap(m)", "流量(L/h)", "CU(%)", "结论")
DETAIL_HEADERS = ("名称", "最优", "进水口", "进口候选id", "覆盖率", "H_lo(m)", "H_cap(m)",
                  "流量(L/h)", "CU(%)", "最不利压力(m)", "滴头数", "面积(m²)", "截尾", "错误")
STATUS_LABEL = {"ok": "满足水源水头", "fail": "水头不足", "none": "无可行进口", "error": "评估失败"}


def _fmt(v, nd=1) -> str:
    if v is None or v != v:
        return ""
    return f"{v:.{nd}f}"


def run_evaluate(job: dict, out_dir: str) -> int:
    spec = build_spec(job)
    h_min = float(job.get("h_min_req_m") or 8.0)
    eta_min = float(job.get("eta_min") or 0.9)
    cap = float(job.get("flow_cap_lph") or 0)
    src_head = job.get("source_head_m")
    if job.get("source") and (cap <= 0 or src_head is None):
        # 同插件预填：source 条目里的水头 / 流量，或 aqd_nodes 第一个水源
        s = dict(job.get("source") or {})
        path, layer = _src(job.get("source"), job)
        if path:
            feats, _ = geodata.read_vectors(path, layer, kind="point")
            srcs = [f for f in feats if str(f.properties.get("node_type") or "") == "source"]
            if srcs:
                f_m3s = geodata.num(srcs[0].properties.get("available_flow"))
                s.setdefault("head_m", geodata.num(srcs[0].properties.get("head")))
                s.setdefault("flow_lph", f_m3s * 3.6e6 if f_m3s else None)
        if src_head is None and s.get("head_m") is not None:
            src_head = float(s["head_m"])
        if cap <= 0 and s.get("flow_lph"):
            cap = float(s["flow_lph"])
    polys = job.get("polygons")
    path, layer = _src(polys, job)
    if path is None:
        raise ValueError("作业文件缺少 polygons（要评估的多边形：GeoJSON / GeoPackage 图层）")
    feats, crs = geodata.read_vectors(path, layer, kind="polygon")
    if not feats:
        raise ValueError(f"{path} 里没有多边形要素")
    crs = geodata.check_metric(feats, crs)
    q_cap = cap / 3.6e6 if cap > 0 else None
    results = []
    for i, f in enumerate(feats):
        print(f"评估 {i + 1}/{len(feats)}：{f.name} …", file=sys.stderr, flush=True)
        try:
            geom = geodata.valid_polygon(f.geometry)
            ev = evaluate_zone(geodata.exterior_points(geom), spec, h_min_req=h_min,
                               q_cap_m3s=q_cap, eta_min=eta_min, source_head_m=src_head)
        except Exception as e:  # noqa: BLE001  单个多边形失败不中断整体
            results.append(dict(name=f.name, ev=None, error=f"{type(e).__name__}: {e}", geom=f.geometry))
            continue
        results.append(dict(name=f.name, ev=ev, error=None, geom=f.geometry))
    write_evaluate_outputs(out_dir, results, crs.epsg, spec, h_min, cap, src_head)
    print(f"## 分区水力评估 — {len(feats)} 个多边形\n")
    print(f"规格：{spec.describe()}；最不利滴头最低压力 {h_min:g} m；"
          f"水源水头 {'—' if src_head is None else f'{src_head:g} m'}；流量帽 {'—' if cap <= 0 else f'{cap:,.0f} L/h'}\n")
    print("| 名称 | 面积 m² | 覆盖率η | 最优进水口 | H_lo m | H_cap m | 流量 L/h | CU % | 结论 |\n"
          "|---|---|---|---|---|---|---|---|---|")
    for r in results:
        ev = r["ev"]
        if ev is None:
            print(f"| {r['name']} | | | | | | | | 评估失败：{r['error']} |")
            continue
        b = ev.best
        status = "none" if b is None else ("ok" if (src_head is None or b.h_lo <= src_head) else "fail")
        if b is None:
            print(f"| {r['name']} | {ev.area_m2:,.0f} | {ev.hull_ratio:.3f} | — | | | | | {STATUS_LABEL[status]} |")
            continue
        print(f"| {r['name']} | {ev.area_m2:,.0f} | {b.eta:.3f} | {INLET_NAMES.get(b.cid, b.cid)} | "
              f"{b.h_lo:.2f} | {_fmt(b.h_cap, 2) or '—'} | {b.q_lph:,.0f} | {b.cu:.1f} | "
              f"{STATUS_LABEL[status]}{'（截尾）' if b.censored else ''} |")
    print(f"\n输出目录：{out_dir}（evaluation.csv 逐进口明细 / evaluation_summary.csv / evaluation.geojson）")
    return 0


def write_evaluate_outputs(out_dir, results, epsg, spec, h_min, cap, src_head) -> None:
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "evaluation.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(DETAIL_HEADERS)
        for r in results:
            ev = r["ev"]
            if ev is None:
                w.writerow([r["name"]] + [""] * 11 + ["", r["error"] or ""])
                continue
            best_cid = ev.best.cid if ev.best is not None else None
            for res in ev.inlets:
                w.writerow([r["name"], "√" if res.cid == best_cid else "",
                            INLET_NAMES.get(res.cid, res.cid), res.cid,
                            _fmt(res.eta, 3), _fmt(res.h_lo, 2), _fmt(res.h_cap, 2),
                            _fmt(res.q_lph, 1), _fmt(res.cu, 1), _fmt(res.h_min, 2),
                            "" if res.n_emitters is None else res.n_emitters,
                            _fmt(ev.area_m2, 1), "√" if res.censored else "", res.error or ""])
    with open(os.path.join(out_dir, "evaluation_summary.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(SUMMARY_HEADERS)
        for r in results:
            ev = r["ev"]
            if ev is None:
                w.writerow([r["name"]] + [""] * 9 + ["评估失败"])
                continue
            b = ev.best
            status = "none" if b is None else ("ok" if (src_head is None or b.h_lo <= src_head) else "fail")
            w.writerow([r["name"], "凸" if ev.convex else f"非凸(凸包 {ev.hull_ratio:.2f})",
                        _fmt(ev.area_m2, 1), "" if b is None or b.n_emitters is None else b.n_emitters,
                        "" if b is None else _fmt(b.eta, 3), "" if b is None else INLET_NAMES.get(b.cid, b.cid),
                        "" if b is None else _fmt(b.h_lo, 2), "" if b is None else _fmt(b.h_cap, 2),
                        "" if b is None else _fmt(b.q_lph, 1), "" if b is None else _fmt(b.cu, 1),
                        STATUS_LABEL[status]])
    fc = []
    for r in results:
        ev = r["ev"]
        b = ev.best if ev is not None else None
        status = "error" if ev is None else ("none" if b is None else ("ok" if (src_head is None or b.h_lo <= src_head) else "fail"))
        fc.append(geodata.feat_dict(r["geom"], dict(
            name=r["name"], area_m2=None if ev is None else _f(ev.area_m2),
            inlet="" if b is None else INLET_NAMES.get(b.cid, b.cid),
            inlet_id="" if b is None else b.cid, h_lo=None if b is None else _f(b.h_lo),
            h_cap=None if b is None else _f(b.h_cap), cu=None if b is None else _f(b.cu),
            q_lph=None if b is None else _f(b.q_lph), censored=None if b is None else bool(b.censored),
            status=status, status_label="评估失败" if ev is None else STATUS_LABEL[status])))
    geodata.write_geojson(os.path.join(out_dir, "evaluation.geojson"), fc, epsg, "zone_evaluation")


# ---------------------------------------------------------------- #
# check
# ---------------------------------------------------------------- #
def run_check(job: dict) -> int:
    warns: List[str] = []
    print(f"解释器：{sys.executable}（Python {sys.version.split()[0]}）")
    print(f"依赖：numpy {np.__version__} / scipy {scipy.__version__} / shapely {shapely.__version__}")
    try:
        import rasterio  # noqa: F401
        print(f"      rasterio {rasterio.__version__}（栅格优先度可用）")
    except ImportError:
        print("      rasterio 未安装（栅格优先度不可用；多边形 / 全区均匀可用）")
    model_ok = os.path.exists(_zs.MODEL_PATH)
    print(f"内核：wdrip.zoning @ {os.path.dirname(_zs.__file__)}；代理模型 {'在' if model_ok else '缺失'}")
    if not model_ok:
        warns.append("代理模型文件缺失：规划将全部改用小区求解器（较慢）")

    try:
        ctx = prepare_grid(job)
        priority_mode = apply_priority_job(job, ctx)
        spec = build_spec(job)
        source = load_source(job, ctx)
        cfg, cap_mu = build_config(job, spec, source)
    except geodata.CrsRejected as e:
        print(f"\n✗ 坐标系：{e}")
        return EXIT_REJECTED
    except (ValueError, OSError) as e:
        print(f"\n✗ 输入：{e}")
        return EXIT_REJECTED

    grid, meta = ctx["grid"], ctx["meta"]
    ny, nx = grid.mask.shape
    area_mu = grid.area_m2 / MU
    print(f"\n田块：{ctx['label']}；{area_mu:.1f} 亩")
    if ctx["npz"]:
        print("      （.npz 夹具直接给网格，不做 CRS 检查）")
    else:
        bx0, by0, bx1, by1 = meta["bounds"]
        print(f"      包络 {bx1 - bx0:.0f} × {by1 - by0:.0f} m；CRS {('EPSG:' + str(ctx['crs'].epsg)) if ctx['crs'].epsg else '未声明'}"
              f"{'（' + ctx['crs'].why + '）' if ctx['crs'].why else ''}")
    print(f"网格：{ny} × {nx} @ {grid.cell_m:g} m（{nx * ny:,} 格，上限 400 万）")
    labels, counts = np.unique(grid.priority[grid.mask], return_counts=True)
    share = "，".join(f"类 {int(l)} {c * grid.cell_m ** 2 / MU:.1f} 亩" for l, c in zip(labels, counts))
    print(f"优先度：{priority_mode}；{share}")
    print(f"规格：{spec.describe()}")
    ok, reasons = in_domain(spec)
    eff = cfg.engine
    if cfg.engine != "exact" and (not ok or not model_ok):
        eff = "exact"
    print(f"引擎：请求 {cfg.engine} → 实际 {eff}")
    if not ok:
        for r in reasons:
            warns.append(f"规格超出代理适用域：{r}")
        warns.append("整份规划改用小区求解器，耗时与分区数成正比（论文田块 116 区约 3.5 分钟）")
    print(f"面积帽：{cap_mu:.2f} 亩{'（按流量自动）' if str(job.get('zone_cap_mu', 6.5)).lower() == 'auto' else ''}"
          f"；行向步长 {cfg.thetas[1] if len(cfg.thetas) > 1 else 180}°；条件 {cfg.tag()}")
    flow = source["flow_lph"]
    flow_txt = "未给" if flow is None else f"{flow:,.0f} L/h"
    print(f"水源：{source['label']}；水头 {source['head_m']:g} m；流量 {flow_txt}")
    if source["default"]:
        warns.append("未给水源位置：用缺省位置（田块下缘中点外 5 格）")
    if str(job.get("zone_cap_mu", 6.5)).lower() == "auto" and not source["flow_lph"]:
        warns.append('zone_cap_mu=auto 但没有流量，面积帽回退 6.5 亩')
    if cfg.source_head_m > cfg.h_lo_bracket[1]:
        warns.append(f"水源水头 {cfg.source_head_m:g} m 高于进口水头搜索上限 {cfg.h_lo_bracket[1]:g} m："
                     "需要更多的分区会被截为上限值（真值更高），不能据此判定水头充裕")
    if min(nx, ny) < 12 or nx * ny < 200:
        warns.append(f"网格太粗（{ny} × {nx} 格）：可能一个分区都切不出（实测 120 × 160 m 田块 cell_m = 20 → 0 区、"
                     "覆盖率 0）。调小 cell_m（建议不超过田块短边的 1/10）")
    if cap_mu < 1.0:
        warns.append(f"面积帽 {cap_mu:.2f} 亩 < 1 亩，接近最小带面积 300 m²（0.45 亩），覆盖率会下降"
                     "（实测 0.5 亩 → 93%，1 亩 → 99%）")
    if area_mu * MU < cfg.min_domain_area_m2:
        warns.append(f"田块 {area_mu:.1f} 亩 < 成域最小面积 {cfg.min_domain_area_m2 / MU:g} 亩：优先度连通块不会分域")
    est = area_mu / cap_mu
    if eff == "exact":
        warns.append(f"预计约 {est:.0f} 个区走精确求解，耗时可能以分钟计（52 ha / 116 区 ≈ 3.5 分钟）")
    for w in warns:
        print(f"⚠ {w}")
    if cfg.h_min_req_m >= cfg.source_head_m:
        print(f"✗ 最不利滴头最低压力 {cfg.h_min_req_m:g} m ≥ 水源水头 {cfg.source_head_m:g} m，任何分区都不可行")
        return EXIT_REJECTED
    if eff != "exact":
        print(f"耗时参考：混合模式 52 ha / 116 区 ≈ 15 s + 复核 17 s；本田块约 {est:.0f} 区")
    print("\n✓ 可以运行：aqd plan --job <作业文件> --out <输出目录>")
    return 0


# ---------------------------------------------------------------- #
# selftest
# ---------------------------------------------------------------- #
PAPER = dict(n_domains=9, n_zones=116, imp_frac=0.0199, h_req=14.6, cost=449816,
             coverage=0.9966)


def selftest() -> int:
    """论文 field2 K-means 案例（纯代理口径）应复现 9 域 / 116 区（test_zoning_planner.PAPER）。"""
    core = os.path.dirname(os.path.dirname(os.path.dirname(_zs.__file__)))
    fixture = os.path.join(core, "tests", "data", "zoning", "field2_kmeans.npz")
    if not os.path.exists(fixture):
        _err(f"找不到论文夹具 {fixture}")
        return EXIT_DEPS
    print(f"解释器：{sys.executable}（Python {sys.version.split()[0]}）")
    print(f"依赖：numpy {np.__version__} / scipy {scipy.__version__} / shapely {shapely.__version__}")
    print(f"内核：{os.path.dirname(_zs.__file__)}；代理模型 {'在' if os.path.exists(_zs.MODEL_PATH) else '缺失'}")
    grid, src = grid_from_npz(fixture)
    cfg = PlannerConfig.from_string("1111", zone_cap_area_m2=9.1 * MU, source_head_m=15.0,
                                    spec=ZoneSpec(submain_d_mm=110.0), engine="surrogate")
    t0 = time.perf_counter()
    res = plan(grid, cfg, source_xy=src, tag="kmeans")
    dt = time.perf_counter() - t0
    checks = [("优先度域", res.n_domains, PAPER["n_domains"], 0),
              ("分区数", res.n_zones, PAPER["n_zones"], 0),
              ("不纯度", res.imp_frac, PAPER["imp_frac"], 4),
              ("所需水头 m", res.h_req, PAPER["h_req"], 2),
              ("造价 元", int(res.cost), PAPER["cost"], 0),
              ("覆盖率", res.coverage, PAPER["coverage"], 4)]
    failed = 0
    for name, got, want, places in checks:
        good = abs(float(got) - float(want)) < (10 ** -places if places else 0.5)
        failed += not good
        print(f"  {'✓' if good else '✗'} {name}: {got}（基准 {want}）")
    print(f"耗时：规划 {dt:.1f} s（引擎 {res.engine}，行向 {[int(t) for t in res.thetas]}）")
    print("selftest " + ("PASS" if not failed else f"FAIL（{failed} 项不符）"))
    return 0 if not failed else 1


# ---------------------------------------------------------------- #
# 入口
# ---------------------------------------------------------------- #
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aqd", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, help_ in (("check", "预检作业文件"), ("plan", "运行分区规划"),
                        ("evaluate", "分区水力评估（只读）")):
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("--job", required=True, help="作业 JSON 文件")
        if name != "check":
            sp.add_argument("--out", default="aqd_out", help="输出目录（默认 ./aqd_out）")
        sp.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                        help="临时覆盖作业字段，如 --set zone_cap_mu=5 --set spec.roughness=140")
    sub.add_parser("selftest", help="用论文田块夹具核对内核")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "selftest":
            return selftest()
        job = load_job(a.job, a.set)
        if a.cmd == "check":
            return run_check(job)
        if a.cmd == "plan":
            summary = run_plan(job, a.out)
            print_report(summary, os.path.abspath(a.out))
            return 0
        return run_evaluate(job, a.out)
    except geodata.CrsRejected as e:
        _err(str(e))
        return EXIT_REJECTED
    except geodata.MissingDep as e:
        _err(str(e))
        return EXIT_DEPS
    except (ValueError, OSError) as e:
        _err(str(e))
        return EXIT_REJECTED
    except KeyboardInterrupt:
        _err("已中断")
        return 130
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        _err(f"{type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
