# headless 引擎：`wdrip.zoning` API 与脚本架构

给需要改脚本或深挖结果的情况看。日常使用只需 SKILL.md。

## 1. 内核 API（`wdrip-core/wdrip/zoning`，纯 numpy / scipy，Python ≥ 3.9）

```python
from wdrip.zoning import (MU, PriorityGrid, PlannerConfig, ZoneSpec, in_domain,
                          plan, verify, design_mainline, evaluate_zone,
                          zone_head_demand, zone_costs)

grid = PriorityGrid(mask, priority, cell_m, origin_x=0.0, origin_y=0.0)
#   mask bool (ny, nx)，priority int16 类标签（0 = 田块外）
#   局部坐标：格元 (r, c) 中心 x = (c+0.5)·cell，y = −(r+0.5)·cell（行号向下）；地图 = 局部 + origin
cfg = PlannerConfig.from_string("1111", thetas=range(0, 180, 15), zone_cap_area_m2=6.5 * MU,
                                source_head_m=15.0, h_min_req_m=8.0, engine="hybrid",
                                spec=ZoneSpec.from_aquadrip(emitter_k=0.506, emitter_x=0.5,
                                                             lateral_spacing=0.3, emitter_spacing=0.3,
                                                             lateral_d_mm=16, submain_d_mm=110,
                                                             main_d_mm=110, roughness=130))
result = plan(grid, cfg, source_xy=(x_local, y_local), tag="demo", progress=cb)   # PlanResult
vres = verify(result, progress=cb)                   # 逐区精确复核，写回 zones[].h_lo_exact / cu / q_lph
design = design_mainline(result, optimal=True)       # 树状主管 + 避让布线；写回 result.mainline
h_req, n_short = zone_head_demand(result)            # 全场所需水头、水头不足的区数
costs = zone_costs(result)                           # dict(submain, lateral, valve, mainline, total)
ok, reasons = in_domain(cfg.spec)                    # 规格是否在代理训练域
ev = evaluate_zone(polygon_xy, spec, h_min_req=8.0, q_cap_m3s=None, eta_min=0.9, source_head_m=None)
```

`PlanResult`：`tag, engine, notes, n_domains, n_zones, imp_frac, h_req, infeasible, cost, coverage, seconds, thetas, zones, domain_summaries, uncovered_domains, source_xy, cell_m, origin_xy, mainline, mainline_members`；`summary()` 给摘要 dict。
`PlannedZone`（局部坐标几何由 `plan()` 末尾 `to_local()` 填好）：`polygon_xy`、`inlet_xy`、`inlet_point_xy`、`h_lo / h_lo_exact / cu / q_lph / h_min_exact`、`hf_main / hf_main_mst`、`method`（surrogate | exact）、`ood`、`feasible`；`hardware_xy(spec)` → `[支管, 阀门短管, (竖引水管)]` 各 `(x0, y0, x1, y1)`；`valve_points_xy(spec)` → `(上游点, 进水口)`。
`MainlineDesign`：`edges[MainlineEdge: parent, child, length, flow, d_mm, h_loss, cost, path, blocked]`、`cost, length, feasible, method, n_over_cap, n_detour, n_blocked, n_trunk_undersized`。
`ZoneEvaluation`：`inlets[InletResult]`、`best`、`meets_source`、`convex`、`hull_ratio`、`area_m2`。

编排顺序与插件 `tools/zone_planner_worker.py: run()` 完全一致：`plan → verify → design_mainline`。

## 2. 脚本架构

```
scripts/aqd            bash 包装器：定位仓库 → 选解释器 → 设 PYTHONPATH → exec aqd_zoning.py
scripts/aqd_zoning.py  CLI：check / plan / evaluate / selftest；作业 JSON → 内核对象 → 内核 → 文件
scripts/geodata.py     GeoJSON / GeoPackage（sqlite3 + WKB）/ 栅格（rasterio 可选）读取，CRS 判定，GeoJSON 写出
scripts/install.sh     装到 ~/.agents/skills（默认软链；--copy 复制并记录仓库路径）
assets/                示例作业 + 200×160 m 演示田块与优先度
```

仓库定位顺序：脚本真实路径向上找 `wdrip-core/wdrip`（软链安装也适用）→ `WDRIP_REPO` → `~/.config/aquadrip-skill/repo_root`（`install.sh --copy` 写入）。解释器：`WDRIP_PYTHON` → `<repo>/.venv/bin/python` → `python3`。需要 numpy、scipy、shapely ≥ 2.0；栅格优先度另需 rasterio。

退出码：0 成功；1 运行错误；2 输入被拒（CRS / 几何 / 配置）；3 缺依赖 / 找不到内核。

## 3. 复用了什么、重写了什么

| 环节 | 来源 |
|---|---|
| 全部计算（分域、行向、切带、求解、复核、主管、评估） | 直接调用 `wdrip.zoning`，不复制算法 |
| 作业 → `ZoneSpec` | 同 `zone_evaluate.spec_from_params`（`ZoneSpec.from_aquadrip`），默认值同插件 |
| 作业 → `PlannerConfig` | 同 `zone_planner_dialog._config`；自动面积帽同 `zone_planner_io.suggest_zone_cap_m2` |
| 田块 → 网格 | 重写 `zone_planner_io.build_grid` 的约定（原点、格数、行号向下、400 万格上限），用 `shapely.intersects_xy` 做格元中心落多边形 |
| 优先度多边形 → 网格 | 重写 `priority_from_polygons`：格元中心落多边形、取整数字段、> 0、夹到 32000；多边形重叠时**按要素顺序先到先得**（插件按空间索引顺序） |
| 优先度栅格 → 网格 | rasterio 最近邻采样（插件用 GDAL 最近邻 warp；边界格元可能有细微差异） |
| 水源 | 同 `read_source`：第一个 `node_type = source`，`head` m、`available_flow` m³/s → L/h |
| 结果 → 文件 | 属性名镜像 `zone_planner_writer.write` / `_fill_pipe`；`zones.geojson ↔ aqd_zones`、`pipes ↔ aqd_pipes`、`valves ↔ aqd_valves`、`nodes ↔ aqd_nodes` |

## 4. 与插件的语义差异（都要在结果里说清）

- **不做投影**：插件把经纬度项目自动投到 UTM；脚本直接拒绝经纬度输入并提示在 QGIS 导出米制 GeoJSON（见 geodata.METRIC_HINT）。
- **分区编号**：headless 从 `Z001` 起；插件接在图层现有最大编号之后。
- **`rotation_duration_min` / `origin`**：headless 按常量写（60 / `planner`），插件落图时同样；但 headless 不写 `aqd_pipes` 的其他默认列。
- **栅格优先度**的边界格元重采样方式不同，可能让少量格元的类标签不同。
- **落图仍以插件为准**：同参数在插件里重跑结果一致；headless 用于试算、比选、解释。

## 5. GeoPackage 读取的几件事

- 用 stdlib `sqlite3` 读表，自行解析 GPKG 几何 BLOB（`"GP"` 魔数 + 版本 + 标志 + srs_id + 包络 + WKB → `shapely.wkb.loads`）；不需要 fiona / pyogrio。
- **用普通连接而不是 `mode=ro`**：QGIS 项目是 WAL 日志模式，只读连接要求 `-wal/-shm` 已存在，项目关闭后它们被清掉，只读连接会报 `unable to open database file`。只读查询不改数据，还能正确读到 QGIS 正在写的 WAL 内容。读取后目录里可能留下 0 字节的 `-wal` 和 32 KB 的 `-shm`（macOS 自带 SQLite 的行为，QGIS 自己也会），可忽略。
- `gpkg_spatial_ref_sys` **没有 `srs_name` 列**（GDAL / QGIS 建的表），只查 `organization / organization_coordsys_id / definition`。
- CRS 判定三管齐下：常见地理 EPSG（4326 / 4490 / …）、WKT 以 `GEOGCS` / `GEOGCRS` 开头、坐标范围像经纬度（±180 / ±90 内且跨度 < 1°）。

## 6. 测试与自检

```bash
# skill 自检：论文田块 K-means 案例应复现 9 域 / 116 区 / 14.6 m / 449816 元（约 8 s）
.agents/skills/aquadrip-design/scripts/aqd selftest

# 核心库单测（含分区规划 / 求解器 / 代理 / 主管 / 布线）
cd wdrip-core && .venv/bin/python -m pytest tests -q
WDRIP_SLOW_TESTS=1 .venv/bin/python -m pytest tests -q          # 连同论文田块全量精确复核

# 插件 headless 测试（QGIS 自带 Python；WDRIP_SLOW_TESTS=1 含论文田块 116 区全流程）
bash aquadrip-plugin/tests/run_all.sh
```

## 7. 要改脚本时先看

- 参数含义 / 范围：`wdrip-core/wdrip/zoning/planner.py: PlannerConfig`、`solver.py: ZoneSpec`
- 插件侧输入语义：`aquadrip-plugin/tools/zone_planner_io.py`
- 落图字段：`aquadrip-plugin/tools/zone_planner_writer.py: write`、`aquadrip-plugin/tools/layer_setup.py`（`aqd_zones` 字段）
- 评估表头 / CSV：`aquadrip-plugin/ui/zone_evaluate_dialog.py: SUMMARY_HEADERS / DETAIL_HEADERS`、`tools/zone_evaluate.py: write_csv`
