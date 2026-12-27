# 插件 headless 测试

不启动 QGIS GUI 的自动化测试,覆盖近期修复过的关键回归:

| 测试 | 覆盖 |
|---|---|
| `test_sim_history.py` | 历史记录 v2 分片存储:add/summaries/latest/容量裁剪/v1 流式迁移/损坏容错/索引自愈/追加合并/大记录性能(纯 stdlib,任意 python3) |
| `test_trim_units.py` | 切割工具米制换算:度/米混用、650m 长管比例阈值回归、折线各向异性、端部点击、cut=0 仅分割 |
| `test_manual_lateral.py` | 手动放置毛管:无效几何 makeValid、断续行多段返回与按点击选段、min_len 单位换算 |
| `test_zone_group.py` | 分区:单阀细分/手动标签/多阀合并/按流量编组/轮灌分组联动/反向画线回归 |
| `test_save_as.py` | 项目另存为:WAL 安全复制、历史随迁、图层重指(含重复图层)、同路径与无项目边界 |
| `test_export_nodes.py` | 节点矢量导出:三格式字段值、NULL 语义与 is_emitter、CRS 兜底 |
| `test_zone_evaluate.py` | 分区水力评估:1 亩矩形 η=1、H_lo 随规格单调、最优进水口、规格预填、后台线程运行 / 取消、CSV |
| `test_zone_planner_write.py` | 分区规划落图:老项目补建 `aqd_zones` 与 `origin` 字段、分析网格 / 栅格与多边形优先度、写入分区 / 节点 / GATE 阀门 / 支管 / 竖引水管 / 主管、替换与追加编号、主管不压支管(避让布线)、对话框全流程(默认混合引擎、全精确时复核固定开启、域外规格提示并强制复核、摘要给出代理 / 小区求解器的分区数)、按分区生成毛管、管网里阀门是分区与主管之间唯一的通路、WNTR 模拟开关阀门 |
| `test_zone_laterals.py` | 按分区生成毛管:方向 = 行向、间距、铺满分区、属性取分区规格、竖引水管落在两条毛管正中、重复生成不叠加、经纬度项目 |
| `test_zone_planner_paper.py` | 论文 field2 田块(785 亩、116 区)全流程:规划数字与内核测试一致(默认混合模式:小分区走小区求解器)、116 条树边全部布通且共用干管不偏小、落图、主管只在阀门上游端点与阀门相接、管网里阀门是分区与主管之间唯一的通路、逐区轮灌模拟(设计流量全部经过自己的阀门、主管损失不超过设计值、进水口水头 ≥ 精确复核的 H_lo)。约 1 分钟,`WDRIP_SLOW_TESTS=1` 时才运行,否则打印 SKIP |

共用夹具:`_planner_fixture.py`(临时 GPKG + 200 × 160 m 合成田块 + 优先度栅格 / 多边形),
`_sim_gate_check.py`(在有 WNTR 的解释器里跑管网:开关阀门对比 / 逐区轮灌)。
`test_zone_planner_write.py` / `test_zone_planner_paper.py` 的 WNTR 模拟需要装了 WNTR 的解释器:
QGIS 自带 Python 通常没有,测试会自动在 PATH 上找(`import wntr` 成功的 `python3`)并以子进程运行,
找不到则打印 SKIP;可用环境变量 `WDRIP_SIM_PYTHON` 指定解释器。管网层面的"阀门没有被主管旁路"
检查不依赖 WNTR。

## 运行

```bash
bash run_all.sh
WDRIP_SLOW_TESTS=1 bash run_all.sh     # 连同论文田块全流程(整套约 2 分钟)
```

- **macOS**:自动使用 QGIS.app 自带 Python(含 PYTHONHOME 覆盖层处理);
- **Linux**:`qgis` 需可被系统 python3 导入(如 `export PYTHONPATH=/usr/share/qgis/python`);
- **Windows**:在 OSGeo4W Shell 中逐个运行 `python test_xxx.py`(qgis 已在路径中);
- 可用 `QGIS_PYTHON`/`QGIS_PREFIX_PATH` 环境变量覆盖探测。

核心库(wdrip-core)的 pytest 单元测试见 `wdrip-core/tests/`,
引擎基准(论文引用数字的复现脚本)见 `wdrip-core/benchmarks/`。
