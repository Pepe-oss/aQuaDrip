# aQuaDrip

**中文 | [English](README_EN.md)**

基于 QGIS + WNTR 的智能滴灌设计与水肥一体化分析平台。

An intelligent drip irrigation design & fertigation analysis platform built on QGIS + WNTR.

aQuaDrip 在 QGIS 里完成管网数字化与农艺驱动的设计,水力计算交给独立的核心库
[wdrip-core](wdrip-core/)(封装 WNTR / EPANET,针对滴灌建模:逐滴头出流规律、压力补偿与
非补偿滴头混用、阀门控制的轮灌、均匀度指标)。核心库不依赖 QGIS,可以单独使用。

## 功能概览 / Features

- **项目管理**:标准 GeoPackage 项目(田块 / 管道 / 水泵 / 阀门 / 节点 / 分区 / 观测点 7 个
  图层);「项目另存为」把数据、模拟历史和 QGIS 工程文件一步带到新位置。
- **农艺驱动设计**:选中田块,填写耕作模式、垄距、滴灌带间距、滴头间距等参数即可生成
  毛管;断续的田块可以逐段手动放置毛管,复现实建布置。
- **几何拓扑**:管道按几何相交连接,有层级规则(干管 → 支管 → 毛管);生成交叉节点、
  切割管道、方向修正都是内置工具。
- **水力模拟**:三档引擎自动选择与回退(EPANET toolkit → WNTR 模拟器 → 自研定点迭代
  求解器);压力驱动需水(PDD);滴头出流 q = k·P^x(逐节点指数);关闭的阀门严格断流;
  支持 DEM 高程。
- **灌溉质量指标**:克里斯琴森均匀度 CU、分布均匀度 DU、低压四分位流量比 LPQ(按压力
  排序的代理指标,平均流量为 0 时无定义);CU / DU 按 ASAE EP405.1。
- **模型校准**:以观测点的实测—模拟偏差为目标,按 hf² 加权调整管道糙率,可同时校准
  水源水头。
- **分区与轮灌**:单阀分区或多阀分区(手动标签或按流量自动编组);轮灌按阀组逐轮次模拟。
- **分区规划(v0.3)**:按优先度栅格 / 多边形(或全区均匀)自动规划轮灌分区——分域、行向
  搜索、动态规划切带、逐区选进水口、树状主管绕开各分区的支管与阀门布线;结果(分区
  多边形、行向、进水口、开关阀、支管 / 竖引水管、主管)写入项目图层,再按分区生成
  毛管。见[下文](#分区规划--zone-planning)。
- **分区水力评估(v0.3)**:对选中的多边形做只读的精确求解(平地、Hazen-Williams),给出
  每个进水口候选的最小进口水头、流量帽、CU 以及是否满足水源水头;可导出 CSV。
- **结果与导出**:任意一次历史模拟的可视化图层;节点结果(压力 + 滴头流量)导出为
  GPKG / GeoJSON / Shapefile;管道承压检查;导出 EPANET INP。
- **双语界面**:简体中文与 English 在同一个安装包里,默认跟随 QGIS 语言。

## 快速上手 / Quick start

工具都在顶部 aQuaDrip 工具栏,右侧面板有「日志 / 校准 / 轮灌」三个页签。典型流程:

| 步骤 | 工具 | 做什么 |
|---|---|---|
| 1 | 生成图层 | 新建项目:填项目名称与保存位置(可选正射影像、DEM),得到标准 GeoPackage 图层与 `.qgz` 工程;已有项目用「打开项目」 |
| 2 | 编辑属性 | 在 QGIS 里绘制田块(`aqd_fields`)、水源节点(`aqd_nodes`)、管道(`aqd_pipes`)、阀门 / 水泵,选中后修改参数 |
| 3 | 毛管生成 | 选中田块 → 填耕作模式、垄中心距、每垄滴灌带数、滴头间距 →「保存并生成毛管」;不规则田块用「手动放置毛管」 |
| 4 | 生成交叉节点 | 选中一条管道,为它与不同类型管道的交叉点生成连接节点 |
| 5 | 运行模拟 | 选精度(快速 / 标准 / 高精度 / 自定义)→ 同步图层、构建管网、WNTR 模拟、结果回写;「可视化」查看压力与流量分布 |
| 6 | 开始校准 | 面板「校准」页签对照观测点的实测与模拟值,按偏差调整糙率(可同时校准水源水头),再应用结果 |
| 7 | 分区划分 / 分区规划 | 已有阀门:按阀门位置划分或按流量编组;从零开始:按优先度自动规划(见下节) |
| 8 | 轮灌管理 | 给各分区填灌溉量、排轮灌顺序 → 逐轮次模拟,得到每个分区的 CU、DU、均压、最大压力与所需时长 |
| — | 切割管道 / 管道承压 / 导出 INP | 按需使用 |

> 「运行模拟」「轮灌管理」需要 wntr;未安装时插件仍能加载,这两个功能会提示缺依赖。

## 分区规划 / Zone planning

输入是一片田块和一张"哪里优先"的图,输出是一套可以直接落图的轮灌分区:每个分区的
边界、毛管行向、进水口位置、支管、分区阀门,以及把它们连起来的树状主管。计算内核
移植自论文工具 LateralML,流程是:优先度连通块分域 → 逐域选毛管行向 → 动态规划切带 →
等面积切段 → 对每个分区的每个进水口候选求最小进口水头 → 按"不可行区数、不纯度、
区数、造价、所需水头"评分取最优。

### 步骤

1. **准备优先度图层**:栅格(作物 / 土壤 / 灌溉优先级的分类图)或多边形图层 + 整数字段;
   没有就选「无」,全区按一个类处理。
2. **打开「分区规划」**:选田块、优先度图层与分析分辨率(默认 2 m;用栅格时建议设成
   栅格的原分辨率)、水源;核对水源水头与设计流量。
3. **滴灌规格**:毛管间距、滴头间距、滴头系数 k 与流态指数 x、毛管内径、糙率 C、
   支管内径、最不利滴头的最低压力。
4. **规划条件**:四个开关(按优先度连通块分域、碎片吸收入最近域、逐域独立选行向、
   区数最少)、面积帽(可按设计流量自动算)、行向步长、求解方式(见下)、是否规划后
   逐区精确复核、主管方式(树状主管最低造价 / 贪心选径 / 不设计主管)。
5. **「开始规划」**:后台运行,可取消。摘要给出域数、分区数、覆盖率、所需水源水头、
   造价与主管布线情况(绕行条数、绕不开需手动接管的条数);表格逐区列出进水口、
   最小进口水头、CU 与流量。
6. **「写入项目图层」**:写入分区多边形(`aqd_zones`)、进水口节点、分区开关阀(GATE)、
   支管 / 竖引水管、树状主管。默认替换上一次的规划结果,也可以追加编号。
7. **生成毛管**:在结果表里选中分区 →「为选中分区生成毛管」,之后走「生成交叉节点 →
   运行模拟 / 轮灌管理」的常规流程。拓扑上水只能经分区阀门进入分区,关阀即隔离。

### 求解方式

规划时要对每个分区的每个进水口候选求"最不利滴头达到最低压力所需的最小进口水头",
有三种算法:

| 选项 | 怎么算 | 适用 |
|---|---|---|
| 混合(默认) | 落在代理模型适用范围内的分区用代理模型,其余用小区求解器 | 绝大多数情况 |
| 代理模型 | 全部用代理模型 | 与论文口径对齐;规划后建议逐区复核 |
| 小区求解器 | 全部用小区求解器精确求解 | 不依赖代理模型;最慢,但最通用 |

- **代理模型**:39 维的形状 / 规格特征直接预测最小进口水头,很快,但只在训练范围内可信。
  规格须满足:毛管间距 = 滴头间距 ∈ {0.25, 0.30, 0.40} m、滴头 1.4–3.2 L/h、流态指数
  0.5 或 0.15、毛管 Φ16 / 20、支管 Φ63–110、糙率 C 120–150、平地;分区面积须在
  0.13–0.80 ha 之间。规格超出时整份规划改用小区求解器,对话框会提示。
- **小区求解器**:对分区的支管和全部毛管做逐段水力计算(平地、Hazen-Williams),
  与模拟引擎在同一布管下一致,任何规格都能算。
- **规划后逐区精确复核**:对代理模型算的分区用小区求解器重新求最小进口水头,并计算
  各区的 CU 与流量。默认开启。

耗时参考(QGIS 自带 Python,论文田块 52 ha、116 个分区):混合模式规划约 15 s、复核约
17 s;全部代理模型约 8 s;全部小区求解器约 3.5 分钟。耗时与分区数成正比。

### 适用范围与限制

- 分区规划与分区水力评估都按平地计算,不考虑高程;需要高程的管网走「运行模拟」。
- 小田块在默认的带高(40–84 m)与分区宽度(50–170 m)下可能切不出可行的分区,覆盖率
  偏低——调小面积帽或行向步长。
- 优先度图(克里格 / 聚类)需要在外部做好,作为栅格或多边形输入。
- 阀门上游点被相邻分区的支管围死的分区接不出主管,摘要里给出条数,需手动接管。
- 全田毛管要按分区逐个生成(拓扑构建是两两求交,全田一次写入会很慢)。

## 分区水力评估 / Zone hydraulic evaluation

在地图上选中若干多边形(田块、分区或任意多边形图层),打开「分区水力评估」,规格会
从所选田块预填,点「开始评估」。结果表每个多边形一行:面积、滴头数、覆盖率、最优
进水口、最小进口水头、流量帽水头、流量、CU、是否满足水源水头;下方是选中多边形的
逐进水口明细。只读,不改项目数据;可以保存 CSV、在地图上显示。

## 安装 / Installation

### 前置要求 / Requirements

| 依赖 | 说明 |
|---|---|
| QGIS ≥ 3.28 | LTR 或更新版本 / LTR or newer |
| Python 依赖 `wntr` | 水力模拟引擎 / hydraulic engine(QGIS 自带 numpy/pandas,只需补装 wntr) |

「分区规划」「分区水力评估」只用到 QGIS 自带的 numpy / scipy,不需要额外依赖。随包带一个 0.5 MB 的代理模型(默认“混合”模式:规格与分区面积都在它的适用范围内时才用它,其余分区用内置的小区求解器精确求解)。
/ Zone Planning and Zone Hydraulic Evaluation only need the numpy / scipy bundled with QGIS. A 0.5 MB surrogate model ships with the plugin and, in the default hybrid mode, is used only where it is reliable (in-range specifications and zone areas); every other zone is solved by the built-in exact zone solver.

### 方式一:ZIP 安装(推荐普通用户)/ Install from ZIP

1. **下载**:从 GitHub `Releases` 页面下载最新的 `aquadrip-<版本>.zip`
   (ZIP 内已包含核心库 wdrip 与中英翻译文件,无需额外下载)
2. **安装**:QGIS 菜单 `插件 → 管理并安装插件 → 从 ZIP 安装`,
   选择下载的 zip → `安装插件`
3. **补装模拟依赖**:在 QGIS 自带的 Python 环境中安装 wntr——

   | 平台 | 命令 |
   |---|---|
   | macOS | `/Applications/QGIS.app/Contents/MacOS/bin/python3 -m pip install wntr` |
   | Windows(OSGeo4W Shell) | `python-o4w -m pip install wntr` |
   | Linux | `python3 -m pip install wntr --user`(用 QGIS 使用的解释器) |

4. **启用**:插件管理器中勾选 `aQuaDrip`,顶部工具栏出现 aQuaDrip 按钮即安装成功

> 未安装 wntr 时插件仍可加载,但「运行模拟」等功能会提示缺依赖。

### 方式二:源码部署(推荐开发者)/ From source

```bash
git clone https://github.com/Pepe-oss/aQuaDrip.git
```

将仓库中的 `aquadrip-plugin` 目录**软链接**到 QGIS 插件目录
(插件会自动识别同仓库的 `wdrip-core`,且代码改动重启 QGIS 即生效):

| 平台 | QGIS 插件目录(默认 profile) |
|---|---|
| macOS | `~/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins` |
| Windows | `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins` |
| Linux | `~/.local/share/QGIS/QGIS3/profiles/default/python/plugins` |

```bash
# macOS 示例
ln -s "$(pwd)/aquadrip-plugin" \
  "$HOME/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins/aquadrip"
```

wntr 依赖同样按方式一第 3 步安装。

### 打包新版本 ZIP / Build a release ZIP

维护者从仓库根目录执行(输出到 `dist/`):

```bash
python scripts/make_zip.py
```

## 界面语言 / UI Language

插件内置**简体中文**与 **English** 双语界面(单一安装包):

- 默认跟随 QGIS 界面语言 / Follows the QGIS UI language by default
- 手动切换:QGIS 菜单 `插件 → aQuaDrip → 语言 Language`,选择后**重启 QGIS** 生效
- Switch manually via `Plugins → aQuaDrip → 语言 Language`, then restart QGIS

翻译源文件位于 `aquadrip-plugin/i18n/`(`.ts` 为源,`.qm` 为编译产物,二者均随插件分发)。更新翻译流程:

```bash
# 1. 找出缺译的字符串(QGIS 自带的 pylupdate 只认字面量 QApplication.translate("Ctx", "…"),
#    各模块经 _tr("…") 包装的字符串它看不到;这个脚本两种都收,--insert 按现有排版补进 .ts)
python scripts/i18n_check.py --insert
# 2. 填写 .ts 里的 <translation>,去掉 type="unfinished"
# 3. 编译 .qm:有 Qt 工具链用 lrelease;没有就用仓库里的纯 Python 编译器(输出格式相同,--check 逐条回读自检)
python scripts/compile_qm.py aquadrip-plugin/i18n/aquadrip_en_US.ts --check
```

## 项目结构

```
aQuaDrip/
├── wdrip-core/          # 核心 Python 库（可独立于 QGIS 使用）
│   ├── wdrip/
│   │   ├── network/     # 数据模型
│   │   ├── topology/    # 拓扑引擎
│   │   ├── builder/     # 管网构建器
│   │   ├── equipment/   # 设备系统
│   │   ├── simulation/  # WNTR 模拟封装
│   │   ├── analysis/    # 结果分析
│   │   ├── io/          # 数据导入导出
│   │   ├── emitter_db/  # 滴头参数库
│   │   ├── optimizer/   # 优化器（V3+）
│   │   ├── settings/    # 配置管理
│   │   └── zoning/      # 分区规划内核（求解器、代理模型、规划器、树状主管、避让布线）
│   └── setup.py
├── aquadrip-plugin/     # QGIS 插件
├── docs/                # 文档
├── scripts/             # 打包 / 翻译维护脚本
└── examples/            # 示例数据
```

## 开发与测试 / Development

```bash
# 核心库单元测试(在 wdrip-core 下,任意装了 numpy / scipy 的 Python)
cd wdrip-core
python -m pytest tests -q
WDRIP_SLOW_TESTS=1 python -m pytest tests -q              # 连同论文田块两个案例的全量精确复核

# 插件 headless 测试(不启动 QGIS 界面;自动使用 QGIS 自带的 Python)
bash aquadrip-plugin/tests/run_all.sh
WDRIP_SLOW_TESTS=1 bash aquadrip-plugin/tests/run_all.sh  # 连同论文田块 116 区全流程
```

模拟类的测试需要装有 WNTR 的解释器;QGIS 自带的 Python 没有 WNTR 时,插件测试会自动在
PATH 上找,找不到则跳过。各测试覆盖的内容见 [`aquadrip-plugin/tests/README.md`](aquadrip-plugin/tests/README.md)。

### Agent skill

仓库自带一个 ZCode skill [`aquadrip-design`](.agents/skills/aquadrip-design/SKILL.md)：让 AI 助手指导滴灌设计流程，并在 QGIS 外直接调用 `wdrip.zoning` 做分区规划试算与分区水力评估（不依赖 QGIS，只需 numpy / scipy / shapely）。安装到用户级 skill 目录，任意工作区可用：

```bash
bash .agents/skills/aquadrip-design/scripts/install.sh      # 默认软链到 ~/.agents/skills/
.agents/skills/aquadrip-design/scripts/aqd selftest          # 复现论文基准（9 域 / 116 区）即环境正常
```

## 开发状态

- 版本：0.3.0 — 核心工作流（设计 → 模拟 → 校准 → 轮灌）已可用；新增**分区规划**（按优先度栅格自动规划轮灌分区，落图分区多边形 / 行向 / 进水口 / 分区阀门 / 支管 / 树状主管）与**分区水力评估**，详见 [v0.3.0 发布说明](docs/RELEASE_NOTES_v0.3.0.md)
- 详细规划见：`DEVELOPMENT_PLAN.md`

## 许可 / License

本项目基于 [MIT License](LICENSE) 开源。
