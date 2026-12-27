# 术语表（中文 ↔ 英文 ↔ 含义 ↔ 代码位置）

代码、界面与文档都是中文优先；英文来自 `aquadrip-plugin/i18n/aquadrip_en_US.ts`。和用户交流时用中文术语，写代码时用英文标识符。

## 田块与分区

| 中文 | 英文 / 标识符 | 含义 | 单位 | 位置 |
|---|---|---|---|---|
| 田块 | field, `aqd_fields` | 项目里的耕作地块多边形 | — | 图层 `aqd_fields` |
| 优先度 | priority | "哪里先灌"的整数类标签，数值越大越优先；来自外部的作物 / 土壤 / 灌溉优先级图 | — | `PriorityGrid.priority` |
| 域 | domain | 同一优先度类的连通块（≥ 3 亩成域） | — | `segment_domains` |
| 轮灌分区 / 分区 / 小区 | rotation zone / subunit, `aqd_zones` | 一个水力轮灌单元：多边形 + 毛管 + 支管 + 进水口 + 分区阀门 | — | `PlannedZone` |
| 轮灌 | rotation | 阀门分批开，一次只开一个区（或一组） | — | 轮灌管理 / `rotation_*` |
| 行向 θ | row direction | 毛管方向角（规划器内部坐标，0–180°）；写入 `row_direction` = (90+θ) mod 180 | ° | `PlannedZone.theta` |
| 进水口 | inlet | 水进入分区的点；候选 `endL / endR / mid25 / mid50 / mid75 / mid50y40 / mid50y60 / ywide` | — | `inlet_candidates` |
| 进水口候选 | inlet candidate | 规划 / 评估枚举的 8 个进水位置 + 支管高度组合 | — | `solver.inlet_candidates` |
| 竖引水管 | riser | 底 / 顶边进水时从进水口到支管的短管 | m | `PlannedZone.hardware_xy` |
| 覆盖率 η | coverage ratio | 水力一致口径面积 / 多边形面积（≤ 1）；下限 0.90 | — | `coverage_ratio` |
| 不纯度 | impurity | 区 / 带里混入的低优先度面积占比 | — | `make_score` |
| 回退带 | fallback band | DP 切不出可行带的域退回单带，区形状可能在代理训练箱外（`ood`） | — | `evaluate_domain` |
| 落图 | write to project layers | 把规划结果写进 `aqd_zones / aqd_nodes / aqd_valves / aqd_pipes` | — | `ZonePlanWriter.write` |
| 亩 | mu | 1 亩 = 666.67 m² | — | `geometry.MU` |

## 管道与设备

| 中文 | 英文 / 标识符 | 含义 | 单位 | 位置 |
|---|---|---|---|---|
| 毛管 / 滴灌带 | lateral / drip tape | 带滴管的管，沿行向铺设 | — | 毛管生成 |
| 毛管间距 | lateral spacing | 相邻毛管的列距 | m | `ZoneSpec.lateral_spacing` |
| 支管 | submain | 向一个分区的毛管供水的管，沿行向垂直方向 | — | `pipe_type = submain` |
| 干管 / 主管 | mainline | 连接水源与各分区阀门的树状管网 | — | `mainline.py` |
| 树状主管 | tree mainline | 以最小生成树连接各进水口的主管，带避让布线 | — | `design_mainline` |
| 垄 | ridge | 耕作垄；`row_spacing` 垄中心距、`tapes_per_ridge` 每垄带数 → 毛管间距 = row_spacing / tapes_per_ridge | m | 田块属性 |
| 滴头 / 灌水器 | emitter | q = k·H^x；`emitter_k`（L/h·m⁻ˣ）、`emitter_x` 流态指数、额定水头 10 m | — | `ZoneSpec` |
| 压力补偿滴头 | PC emitter | x ≈ 0.05–0.15；代理只学过 x ∈ {0.5, 0.15} | — | `in_domain` |
| 阀门 | valve | `aqd_valves`；**GATE** = 分区开关阀（1 m 短管，开 = 畅通、关 = 隔离）；PRV 减压阀 / FCV 流量控制阀 / PSV 持压阀 | — | `valve_type` |
| 阀门上游点 | valve upstream point | 主管接驳点，阀门的外侧端 | — | `valve_points_xy` |
| 糙率 C | Hazen-Williams roughness | 120–150 常用；代理按 140 训练 | — | `ZoneSpec.roughness` |

## 水力量

| 中文 | 英文 / 标识符 | 含义 | 单位 | 位置 |
|---|---|---|---|---|
| 水头 | head | 压力水头 | m | — |
| 水源水头 | source head | 水源可提供的压力水头 | m | `PlannerConfig.source_head_m` |
| 最小进口水头 H_lo | minimum inlet head | 让最不利滴头达到最低压力所需的最低进水口水头；在 [4, 18] m 二分 | m | `min_inlet_head` |
| 流量帽 / H_cap | flow cap | 水源可供流量 → 单区流量上限；H_cap = 区流量达到帽时的进口水头 | L/h / m | `max_inlet_head` |
| 所需水头 h_eff_need | required head | 分区 H_lo + 主管损失；全场所需 = 各区最大值 | m | `zone_head_demand` |
| 最不利滴头最低压力 | h_min_req | 设计约束，默认 8 m | m | `h_min_req_m` |
| 主管损失 | mainline loss | 水源到进水口的水头损失；单区预算 1.5 m | m | `hf_main` / `hf_main_mst` |
| 均匀度 CU / DU / LPQ | Christiansen / distribution / low-quarter uniformity | CU、DU 按 ASAE EP405.1；LPQ 低压四分位流量比 | % | `analysis/uniformity.py` |
| 设计流量 | design flow | 分区按额定出流的流量；`available_flow` 水源可供流量（m³/s，界面显示 m³/h） | L/h, m³/s | `zone_flow` |
| 截尾 | censored | 18 m 处仍达不到阈值，真值不可知 | — | `InletResult.censored` |

## 求解

| 中文 | 英文 / 标识符 | 含义 | 位置 |
|---|---|---|---|
| 代理模型 | surrogate model | 39 → 256 → 256 → 256 → 4 的 MLP（纯 numpy 推理），从形状 / 规格特征预测 H_lo；只在训练域内可信 | `surrogate.py` |
| 小区求解器 | zone solver | 对分区的支管和全部毛管做逐段精确水力计算 | `ZoneSolver` |
| 混合 | hybrid | 域内用代理、域外用小区求解器 | `resolve_engine` |
| 精确复核 | verify | 对代理算过的区用小区求解器重算 H_lo，并算 CU / 流量 | `verify` |
| 动态规划切带 | DP band cutting | 沿行向垂直方向把域切成 40–84 m 高的带 | `dp_cuts_cfg` |
| 避让布线 | avoidance routing | 主管绕开各分区支管 / 竖引水管 / 阀门（0.5 m 间距） | `routing.py` |
| 运行模拟 | run simulation | WNTR / EPANET 全管网水力模拟（含高程），需 wntr | `simulation/` |
