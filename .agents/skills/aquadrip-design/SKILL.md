---
name: aquadrip-design
description: aQuaDrip 滴灌设计工作流——按优先度自动规划轮灌分区、分区水力评估、滴灌规格可行性判断，并能在 QGIS 外直接运行 wdrip.zoning 内核试算比选（GeoJSON / GeoPackage 进，分区 / 支管 / 阀门 / 主管 GeoJSON 出）。只在对话涉及灌溉（滴灌 / 微灌 / 喷灌的管网与轮灌）时使用，例如 轮灌分区 / 分区规划 / 这块地怎么分区、毛管 / 支管 / 主管 / 滴灌带、进口水头 / 水头够不够、均匀度 CU、分区水力评估、给田块边界让做灌溉设计、aQuaDrip 或 aqd_zones 图层，或 drip irrigation design / zone planning / rotation zones——即使没有明说「分区规划」。不涉及灌溉的「分区」「田块」「水头」「空间场」话题（如农田空间结构分解、水文分区）不要用。
---

# aQuaDrip 滴灌设计工作流

带着用户走完「按优先度分区 → 水力评估 → 回到 QGIS 落图」。规划内核 `wdrip.zoning` 不依赖 QGIS，可以用本目录的 `scripts/aqd` 直接跑：**headless 做试算 / 比选 / 解释，插件做落图**。下文 `aqd` 指本 skill 目录下的 `scripts/aqd`。

## 第 1 步：收集输入

一次把缺项列全，不要逐条追问。单位：长度 m、面积 亩（1 亩 = 666.67 m²，1 公顷 = 15 亩）、流量 L/h（1 m³/h = 1000 L/h）、水头 m。

| 项 | 必要性 | 从哪来 |
|---|---|---|
| 田块多边形 | 必需 | 项目 GeoPackage 的 `aqd_fields` 图层；或 GeoJSON。只有尺寸没文件 → 用 Python 生成一个矩形 GeoJSON（任意米制 CRS，如 EPSG:32650，原点任选；试算只看形状） |
| 优先度图 | 可选 | 栅格或多边形 + 正整数字段（值大 = 优先）；没有就 `"uniform"` 全区一类 |
| 水源 | 必需 | 位置 xy、水头 m、可供流量；在项目里就是 `aqd_nodes` 的 source 要素。不给位置 = 田块下缘中点外 5 格 |
| 滴灌规格 | 必需 | 毛管间距、滴头间距、滴头系数 k（L/h·m⁻ˣ）与流态指数 x、毛管内径、糙率 C、支管内径。用户不给就用插件默认：0.3 / 0.3 / k 0.506 / x 0.5 / Φ16 / C 130 / 支管 Φ110（= 额定 1.6 L/h 非压力补偿滴头） |
| 最不利滴头最低压力 | 可选 | 默认 8 m |

坐标必须是米制 CRS。用户只有经纬度数据时，让其在 QGIS 里「右键图层 → 导出 → 要素另存为 GeoJSON，CRS 选项目的米制坐标系」。

## 第 2 步：预检 `aqd check`

```bash
aqd check --job 作业.json
```

看四件事：① **坐标系**被拒 → 回第 1 步让用户导出；② **引擎**——规格超出代理适用域会整份走小区求解器，几十公顷要几分钟，先告诉用户；③ **面积帽**（`"auto"` 按流量算，夹在 2–10 亩）；④ ⚠ 提示，尤其"网格太粗 → 可能 0 区"和"水源水头低于最低压力 / 高于 18 m → 截尾"。

## 第 3 步：运行 `aqd plan`

作业文件是 JSON，相对路径相对于作业文件所在目录；`assets/plan-job.example.json` 是完整样例：

```json
{
  "field": {"file": "proj.gpkg", "layer": "aqd_fields"},
  "priority": {"file": "prio.geojson", "field": "priority"},
  "source": {"file": "proj.gpkg", "layer": "aqd_nodes"},
  "cell_m": 2.0,
  "spec": {"lateral_spacing": 0.3, "emitter_spacing": 0.3, "emitter_k": 0.506,
           "emitter_x": 0.5, "lateral_d_mm": 16, "submain_d_mm": 110, "roughness": 130},
  "conditions": "1111", "zone_cap_mu": 6.5, "theta_step_deg": 15,
  "h_min_req_m": 8.0, "engine": "hybrid", "verify": true, "mainline": "optimal"
}
```

```bash
aqd plan --job 作业.json --out 输出目录            # stdout 是 markdown 摘要，进度在 stderr
aqd plan --job 作业.json --out 输出目录 --set zone_cap_mu=auto --set spec.roughness=140
```

默认与插件一致（混合引擎、规划后逐区精确复核、树状主管最低造价）。耗时：52 ha / 116 区混合 ≈ 15 s + 复核 17 s，全精确 ≈ 3.5 分钟，与分区数成正比。输出目录固定五个文件：

| 文件 | 内容 |
|---|---|
| `summary.json` | 全部指标 + 逐区数组 + `inputs`（实际生效的参数） |
| `zones.geojson` / `zones.csv` | 分区多边形，属性名同插件的 `aqd_zones`（`h_lo / h_lo_exact / eta / cu / q_lph / feasible / h_eff_need / inlet / theta …`） |
| `pipes.geojson` | 支管、竖引水管、树状主管各边 |
| `valves.geojson` / `nodes.geojson` | 分区开关阀；进水口、阀门上游点、水源 |

## 第 4 步：读结果

把 stdout 的摘要表原样给用户，再用下面的话解释（细则见 `references/zoning-planner.md` §6）：

- **覆盖率** < 90% 或 **0 个区**：有地没分进任何区。规划器对小田块、窄条（25 m）、指状 / L 形 / 带洞田块都 ≥ 98%（实测），所以先查两件事：`inputs.grid` 格数是否太少（如 6×8 → 0 区，调小 `cell_m`）、`zone_cap_mu` 是否 < 1 亩（调大）。多域时再看 `uncovered_domains`。
- **所需水源水头 vs 水源水头**：前者高 → 水头不足的分区要查；`n_short` 是个数。
- **逐区 `q_lph` 是水源水头下的流量**，要和流量帽比；超了 → 该区需在评估给出的 H_cap 以下运行，或调小面积帽（见第 6 步）。
- **`n_blocked` > 0**：这么多分区的主管接不进去，落图后要手动接管。
- **`verify.flips` > 0**：复核推翻了代理的可行性判断，以复核为准。
- **`notes`** 原文转述（例如回退到小区求解器的原因）。

所有数字必须来自脚本输出或 `summary.json`，不要估算或补全。

## 第 5 步：比选调参

一次只动一个变量，用 `--set` 覆盖后重跑，对比两份 `summary.json`。对照表在 `references/zoning-planner.md` §7，最常用的三条：

| 用户说 | 调 |
|---|---|
| 覆盖率低 / 0 个区 / 边角没分到 | 先看 `inputs.grid`：格数太少（短边 < 12 格）→ 调小 `cell_m`；面积帽 < 1 亩 → 调大；行向步长与小田块都不是原因（实测无影响） |
| 水头不够 | 先看是个别远区还是普遍；普遍 → 加大 `spec.submain_d_mm`、降 `h_min_req_m`，或核对水源水头 |
| 区太多 / 轮灌太碎 | `zone_cap_mu` 加大（`"auto"` 按流量帽算） |

## 第 6 步：评估已有分区 `aqd evaluate`

用户已经有分区（插件落的图、手画的、上次规划的结果）想知道"水头够不够 / 哪个进水口好 / 会不会超流量"时用。只读精确解，不改数据：

```json
{"polygons": {"file": "proj.gpkg", "layer": "aqd_zones"},
 "spec": {"lateral_spacing": 0.3, "emitter_spacing": 0.3, "emitter_k": 0.506, "emitter_x": 0.5,
          "lateral_d_mm": 16, "submain_d_mm": 110, "roughness": 130},
 "h_min_req_m": 8.0, "source_head_m": 15, "flow_cap_lph": 80000}
```

```bash
aqd evaluate --job 评估.json --out 输出目录      # evaluation.csv 逐进口明细 / evaluation_summary.csv / evaluation.geojson
```

结论四类：满足水源水头 / 水头不足 / 无可行进水口 / 评估失败。评估用精确解、规划用代理，所以两者的"最优进水口"可能不同而 H_lo 相同——这不是错误（`references/zone-evaluation.md` §5）。

## 第 7 步：回到 QGIS 落图

1. 在插件里打开「分区规划」，**按作业文件同参数填写**（对照表见 `references/qgis-plugin-workflow.md` §5），开始规划 →「写入项目图层」。引擎确定性，结果与 headless 一致。
2. 想先看图：把输出的四个 GeoJSON 拖进 QGIS，属性名与项目图层一致。
3. 之后走常规流程：为选中分区生成毛管 → 生成交叉节点 → 运行模拟 / 轮灌管理（需 wntr）。

## 边界

- 规划与评估都是**平地**解析解（Hazen-Williams），不含高程、流速、管网压力分布；这些要走插件的「运行模拟」。
- 优先度图（克里格 / 聚类）由外部准备；skill 不生成。
- headless 不写项目 GeoPackage；未经要求不改 `wdrip-core` / `aquadrip-plugin` 代码。
- 结果用于试算比选；最终落图以插件同参数重跑为准。

## 环境与排错

`aqd` 自动定位仓库（脚本真实路径向上找 `wdrip-core/wdrip`）并选解释器（`WDRIP_PYTHON` → `<repo>/.venv/bin/python` → `python3`）。

| 现象 | 处理 |
|---|---|
| `找不到 aQuaDrip 的 wdrip-core` | 设 `WDRIP_REPO=/path/to/aQuaDrip`；用 `--copy` 安装的检查 `~/.config/aquadrip-skill/repo_root` |
| `缺少依赖 numpy / scipy / shapely` | 指到装了这三样的解释器：`WDRIP_PYTHON=... aqd …`（仓库 `.venv` 已有） |
| `读取栅格优先度需要 rasterio` | `pip install rasterio`，或改用多边形优先度 |
| `unable to open database file` | 已不应出现（脚本用普通连接）；若出现，检查项目文件路径与权限 |
| 坐标系被拒 | 见第 1 步的导出提示 |
| 安装 / 自检 | `scripts/install.sh`（默认软链到 `~/.agents/skills/`；`--copy` 复制）；`aqd selftest` 复现论文基准 9 域 / 116 区即环境正常 |

## 参考文件

- `references/zoning-planner.md`：作业字段全集、规格、算法流程与常量、三种引擎、结果指标、症状 → 调参、已知限制
- `references/zone-evaluation.md`：评估输入输出、8 个进水口候选、判读规则、与规划的差异、流量帽与 H_cap
- `references/qgis-plugin-workflow.md`：插件 15 个工具、8 步流程、对话框顺序、落图写哪些图层与字段、参数对照表
- `references/domain-glossary.md`：术语表（中 ↔ 英 ↔ 含义 ↔ 代码位置）
- `references/headless-engine.md`：`wdrip.zoning` API、脚本架构、与插件的语义差异、GeoPackage 读取细节、测试命令
