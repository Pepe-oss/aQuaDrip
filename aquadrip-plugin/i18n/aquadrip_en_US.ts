<?xml version='1.0' encoding='utf-8'?>
<TS version="2.1" language="en_US">
    <context>
    <name>ZoneGroupDialog</name>
        <message>
            <source>aQuaDrip 分区划分</source>
            <translation>aQuaDrip Zone Division</translation>
        </message>
        <message>
            <source>分区模式:</source>
            <translation>Zone mode:</translation>
        </message>
        <message>
            <source>单阀细分（每阀一个分区）</source>
            <translation>Single-valve zones (one zone per valve)</translation>
        </message>
        <message>
            <source>按流量自动编组（多阀一区）</source>
            <translation>Auto grouping by flow (multi-valve zones)</translation>
        </message>
        <message>
            <source>合并选中的阀门为同一分区</source>
            <translation>Merge selected valves into one zone</translation>
        </message>
        <message>
            <source>目标组流量:</source>
            <translation>Target group flow:</translation>
        </message>
        <message>
            <source>▶ 应用</source>
            <translation>▶ Apply</translation>
        </message>
        <message>
            <source>每个阀门独立成一个分区（层级编号）。可反复重跑重置手动合并/编组结果。</source>
            <translation>Each valve becomes its own zone (hierarchical labels). Re-run anytime to reset manual merges/groupings.</translation>
        </message>
        <message>
            <source>按阀门需求流量（最新模拟优先，否则按毛管几何估算）沿干管顺序装箱，每组流量之和不超过目标值；同组阀门轮灌时同开。</source>
            <translation>Pack valves by demand flow (latest simulation preferred, otherwise geometric estimate) along the mainline order; each group stays within the target. Valves in the same group open together during rotation.</translation>
        </message>
        <message>
            <source>先在地图上选中 ≥2 个阀门（按住 Shift 多选），再点应用——它们及其下游管道统一为同一分区，轮灌时同开。</source>
            <translation>First select ≥2 valves on the map (Shift for multi-select), then apply — they and their downstream pipes become one zone, opened together during rotation.</translation>
        </message>
        <message>
            <source>分区标签:</source>
            <translation>Zone label:</translation>
        </message>
        <message>
            <source>留空自动编号 G1/G2…</source>
            <translation>Leave empty for auto numbering G1/G2…</translation>
        </message>
        <message>
            <source>先在地图上选中 ≥1 个阀门（按住 Shift 多选），输入分区标签（如 一区/2/north），再点应用——选中阀门及其控制的所有下游管道统一为该分区，轮灌时同开。</source>
            <translation>First select ≥1 valve on the map (Shift for multi-select), enter a zone label (e.g. Zone1/2/north), then apply — the selected valves and all their downstream pipes become that zone, opened together during rotation.</translation>
        </message>
        <message>
            <location filename="../ui/zone_group_dialog.py" line="81" />
            <source>关闭</source>
            <translation>Close</translation>
        </message>
    </context>

<context>
        <name>AQuaDripPlugin</name>
        <message>
            <location filename="../tools/i18n.py" line="103" />
            <source>语言设置已保存,重启 QGIS 后生效。</source>
            <translation>Language saved. Restart QGIS to apply.</translation>
        </message>
    </context>
    <context>
        <name>AquadripPlugin</name>
        <message>
            <location filename="../aquadrip_plugin.py" line="40" />
            <source>wdrip-core 加载失败: {0}</source>
            <translation>wdrip-core failed to load: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="56" />
            <source>aQuaDrip 已加载</source>
            <translation>aQuaDrip loaded</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="72" />
            <source>生成图层</source>
            <translation>Create Layers</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="72" />
            <source>创建 aQuaDrip 标准 GeoPackage 图层</source>
            <translation>Create standard aQuaDrip GeoPackage layers</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="74" />
            <source>打开项目</source>
            <translation>Open Project</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="74" />
            <source>打开已有的 aQuaDrip GeoPackage 项目</source>
            <translation>Open an existing aQuaDrip GeoPackage project</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="76" />
            <source>毛管生成</source>
            <translation>Generate Laterals</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="76" />
            <source>选中农田地块后，设置农艺参数并生成毛管</source>
            <translation>Select a field, set agronomy parameters and generate laterals</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="78" />
            <source>切割管道</source>
            <translation>Trim Pipe</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="78" />
            <source>点击管道在任意位置将其分割为两段</source>
            <translation>Click a pipe to split it in two at any position</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="80" />
            <source>生成交叉节点</source>
            <translation>Generate Crossing Nodes</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="80" />
            <source>选中一条管道后，为其与所有不同类型管道的交叉点生成连接节点</source>
            <translation>Select a pipe, then create junction nodes at its crossings with all other pipe types</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="82" />
            <source>编辑属性</source>
            <translation>Edit Properties</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="82" />
            <source>选中地块/管道/节点后，修改其内部参数</source>
            <translation>Select a field/pipe/node to edit its parameters</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="84" />
            <source>运行模拟</source>
            <translation>Run Simulation</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="84" />
            <source>同步图层→构建管网→WNTR 水力模拟→结果回写</source>
            <translation>Sync layers → build network → WNTR simulation → write back results</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="86" />
            <source>可视化</source>
            <translation>Visualize</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="86" />
            <source>查看历史模拟记录，生成结果可视化图层</source>
            <translation>Browse simulation history and create result layers</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="88" />
            <source>分区划分</source>
            <translation>Zone Division</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="88" />
            <source>根据阀门位置自动划分管网分区</source>
            <translation>Divide the network into zones from valve positions</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="90" />
            <source>轮灌管理</source>
            <translation>Rotation Management</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="90" />
            <source>配置轮灌调度方案并逐轮次运行水力模拟</source>
            <translation>Configure rotation schedules and simulate shift by shift</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="92" />
            <source>管道承压</source>
            <translation>Pressure Check</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="92" />
            <source>根据模拟结果检测管道超压泄漏风险</source>
            <translation>Detect over-pressure leak risk from simulation results</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="173" />
            <source>语言 Language</source>
            <translation>语言 Language</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="177" />
            <source>自动(跟随 QGIS) Auto (follow QGIS)</source>
            <translation>自动(跟随 QGIS) Auto (follow QGIS)</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="178" />
            <source>简体中文</source>
            <translation>简体中文</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="283" />
            <source>正在创建图层...</source>
            <translation>Creating layers...</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="293" />
            <source>图层创建失败，请查看 Python 日志</source>
            <translation>Layer creation failed; check the Python log</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="301" />
            <source>图层已创建: {0} (CRS: {1})</source>
            <translation>Layers created: {0} (CRS: {1})</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="307" />
            <source>创建失败: {0}</source>
            <translation>Creation failed: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="327" />
            <source>项目已保存: {0}</source>
            <translation>Project saved: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="331" />
            <source>保存 QGZ 失败: {0}</source>
            <translation>Failed to save QGZ: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="346" />
            <source>项目创建完成

{0}

已加载图层:
</source>
            <translation>Project created

{0}

Layers loaded:
</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="346" />
            <source>

下次可直接用 QGIS 打开 .qgz 文件，
或通过「打开项目」加载 .gpkg。</source>
            <translation>

Next time you can open the .qgz file directly in QGIS,
or load a .gpkg via Open Project.</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="369" />
            <source>无法加载栅格图层: {0}</source>
            <translation>Cannot load raster layer: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="407" />
            <source>请先在图层面板选中 aqd_pipes 图层</source>
            <translation>Select the aqd_pipes layer in the panel first</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="416" />
            <source>当前活动图层不是 aqd_pipes / aqd_pumps / aqd_valves</source>
            <translation>Active layer is not aqd_pipes / aqd_pumps / aqd_valves</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="423" />
            <source>请恰好选中 1 条管道</source>
            <translation>Select exactly 1 pipe</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="430" />
            <source>选中要素的 pipe_type 为空，请先设置管道类型</source>
            <translation>pipe_type of the selected feature is empty; set the pipe type first</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="440" />
            <source>生成连接节点失败: {0}</source>
            <translation>Failed to generate junction nodes: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="529" />
            <source>请先在图层面板选中相应图层和要素</source>
            <translation>Select the layer and features in the panel first</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="542" />
            <source>当前图层不是 aQuaDrip 图层（地块/管道/节点）</source>
            <translation>Current layer is not an aQuaDrip layer (field/pipe/node)</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="494" />
            <source>请至少选中 1 个要素</source>
            <translation>Select at least 1 feature</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="502" />
            <source>选中的要素包含多种管道类型（{0}），请仅选择同一类型</source>
            <translation>Selection contains multiple pipe types ({0}); select a single type</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="509" />
            <source>选中的要素包含多种节点类型（{0}），请仅选择同一类型</source>
            <translation>Selection contains multiple node types ({0}); select a single type</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="536" />
            <source>当前活动图层不是 {0}</source>
            <translation>Active layer is not {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="548" />
            <source>请恰好选中 1 个要素</source>
            <translation>Select exactly 1 feature</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="566" />
            <source>管网中没有水源节点。

请先用「添加水源」在地图上放置水源。</source>
            <translation>No source node in the network.

Place a water source on the map first.</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="572" />
            <source>管网中没有管道。</source>
            <translation>No pipes in the network.</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="580" />
            <source>⚠️ 校验: {0}</source>
            <translation>⚠️ Validation: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="607" />
            <source>正在模拟...</source>
            <translation>Simulating...</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="631" />
            <source>模拟启动失败: {0}</source>
            <translation>Failed to start simulation: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="639" />
            <source>模拟失败：
{0}</source>
            <translation>Simulation failed:
{0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="664" />
            <source>节点 {0} / 管道 {1} / 滴头 {2}</source>
            <translation>Nodes {0} / pipes {1} / emitters {2}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="667" />
            <source>滴头流量 {0:.2f}~{1:.2f} L/h</source>
            <translation>Emitter flow {0:.2f}~{1:.2f} L/h</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="670" />
            <source>结果已保存，可点击「可视化」工具查看</source>
            <translation>Result saved; use the Visualize tool to view it</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="675" />
            <source>aQuaDrip 模拟完成</source>
            <translation>aQuaDrip Simulation Finished</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="685" />
            <source>❌ 模拟运行失败: {0}</source>
            <translation>❌ Simulation failed: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="686" />
            <source>模拟失败: {0}</source>
            <translation>Simulation failed: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="742" />
            <source>⚠️ 模拟历史保存失败: {0}</source>
            <translation>⚠️ Failed to save simulation history: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="769" />
            <source>分区划分失败: {0}</source>
            <translation>Zone division failed: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="780" />
            <source>承压分析失败: {0}</source>
            <translation>Pressure check failed: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="796" />
            <source>未找到农田地块 (aqd_fields) 图层</source>
            <translation>Fields layer (aqd_fields) not found</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="828" />
            <source>未配置有效的轮灌分区</source>
            <translation>No valid rotation zones configured</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="839" />
            <source>错误: {0}
{1}</source>
            <translation>Error: {0}
{1}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="843" />
            <source>管网为空，无法轮灌模拟</source>
            <translation>Network is empty; cannot run rotation simulation</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="856" />
            <source>错误: {0}</source>
            <translation>Error: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="904" />
            <source>正在重新模拟...</source>
            <translation>Re-simulating...</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="922" />
            <source>⚠️ 模拟失败: {0}</source>
            <translation>⚠️ Simulation failed: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="932" />
            <source>✅ 模拟完成，观测值已更新</source>
            <translation>✅ Simulation finished; observations updated</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="938" />
            <source>❌ 校准模拟失败: {0}</source>
            <translation>❌ Calibration simulation failed: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="985" />
            <source>未找到项目 GPKG</source>
            <translation>Project GPKG not found</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="969" />
            <source>✅ 已加载最新模拟结果 ({0})，未重新模拟</source>
            <translation>✅ Latest simulation result loaded ({0}); no re-simulation</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="977" />
            <source>请先在「校准」tab 中输入实测压力值</source>
            <translation>Enter measured pressures in the Calibration tab first</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="992" />
            <source>请先运行模拟</source>
            <translation>Run a simulation first</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="1061" />
            <source>校准模拟中...</source>
            <translation>Calibration simulation running...</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="94" />
            <source>导出 INP</source>
            <translation>Export INP</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="94" />
            <source>导出当前管网为 EPANET INP 文件</source>
            <translation>Export the network to an EPANET INP file</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="1086" />
            <source>校准重模拟失败: {0}</source>
            <translation>Calibration re-simulation failed: {0}</translation>
        </message>
        <message>
            <source>项目另存为</source>
            <translation>Save Project As</translation>
        </message>
        <message>
            <source>复制当前项目（数据+模拟历史+工程文件）到新路径</source>
            <translation>Copy the current project (data + simulation history + project file) to a new path</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="92" />
            <source>分区水力评估</source>
            <translation>Zone Hydraulic Evaluation</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="814" />
            <source>分区水力评估打开失败: {0}</source>
            <translation>Failed to open Zone Hydraulic Evaluation: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="94" />
            <source>分区规划</source>
            <translation>Zone Planning</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="798" />
            <source>分区规划打开失败: {0}</source>
            <translation>Failed to open Zone Planning: {0}</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="93" />
            <source>对选中的分区多边形做只读水力评估：最小进口水头、流量帽、CU</source>
            <translation>Read-only hydraulic evaluation of the selected zone polygons: minimum inlet head, flow cap, CU</translation>
        </message>
        <message>
            <location filename="../aquadrip_plugin.py" line="95" />
            <source>按优先度自动规划轮灌分区：分区多边形、行向、进水口、分区阀门与树状主管</source>
            <translation>Plan rotation zones automatically from a priority map: zone polygons, row directions, inlets, zone valves and the tree mainline</translation>
        </message>
    </context>
    <context>
        <name>CalibrationDialog</name>
        <message>
            <location filename="../ui/calibration_dialog.py" line="28" />
            <source>aQuaDrip 校准</source>
            <translation>aQuaDrip Calibration</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="39" />
            <source>校准算法:</source>
            <translation>Calibration algorithm:</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="51" />
            <source>最大迭代次数:</source>
            <translation>Max iterations:</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="56" />
            <source>学习率:</source>
            <translation>Learning rate:</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="71" />
            <source>C 限值 (Hazen-Williams)</source>
            <translation>C limits (Hazen-Williams)</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="75" />
            <source>主/干管</source>
            <translation>Mainline</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="227" />
            <source>支管</source>
            <translation>Submain</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="228" />
            <source>毛管</source>
            <translation>Lateral</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="92" />
            <source>校准结果:</source>
            <translation>Calibration result:</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="95" />
            <source>点击「开始校准」后显示迭代结果...</source>
            <translation>Iteration results appear after Start Calibration...</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="105" />
            <source>▶ 开始校准</source>
            <translation>▶ Start Calibration</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="109" />
            <source>⏹ 停止</source>
            <translation>⏹ Stop</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="113" />
            <source>✅ 应用校准结果</source>
            <translation>✅ Apply Calibration Result</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="118" />
            <source>关闭</source>
            <translation>Closed</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="173" />
            <source>
── 校准{0}，共 {1} 次迭代 ──</source>
            <translation>
── Calibration {0}, {1} iterations in total ──</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="199" />
            <source>
── 迭代 {0}  RMSE = {1:.2f} m  ({2} 条管道)  [{3}]</source>
            <translation>
── Iteration {0}  RMSE = {1:.2f} m  ({2} pipes)  [{3}]</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="227" />
            <source>干管</source>
            <translation>Mainline</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="236" />
            <source>{0} {1}条(hf²={2:.0f}% {3}{4:.1f})</source>
            <translation>{0} {1} pipes (hf²={2:.0f}% {3}{4:.1f})</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="239" />
            <source>  📊 分型: </source>
            <translation>  📊 By type: </translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="246" />
            <source>  ✓ 已收敛 (参数无变化)</source>
            <translation>  ✓ Converged (no parameter change)</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="250" />
            <source>  ✓ 达到最大迭代次数</source>
            <translation>  ✓ Reached max iterations</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="254" />
            <source>
❌ 迭代 {0} 失败: {1}
{2}</source>
            <translation>
❌ Iteration {0} failed: {1}
{2}</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="152" />
            <source>提示: 每轮显示的 RMSE 为该轮校准前(上一次模拟)的误差; 校准前请确认高程/水源水头/滴头参数正确——C 值校准只应吸收管路损失部分的误差。</source>
            <translation>Note: the RMSE shown each round is the error before that round's calibration (from the previous simulation). Verify elevations / source head / emitter parameters before calibrating — C calibration should only absorb pipe-loss errors.</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="211" />
            <source>  ⚠️ 观测点 {0} 距管网 {1} 超过匹配半径，已跳过</source>
            <translation>  ⚠️ Observation point {0} is {1} from the network (beyond match radius); skipped</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="180" />
            <source>
✅ 校准的 C 值已写入管道图层，正在用校准后参数重新模拟...</source>
            <translation>
✅ Calibrated C values are already written to the pipe layer; re-simulating with calibrated parameters...</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="60" />
            <source>🔧 同时校准水源水头（推荐）</source>
            <translation>🔧 Calibrate source head too (recommended)</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="63" />
            <source>模拟压力整体偏高/偏低时,按误差均值同步调整水源水头。供给受限的管网中管道糙率几乎不影响压力,需校准水头边界。</source>
            <translation>When simulated pressures are systematically high/low, adjust the source head by the mean error. In supply-limited networks pipe roughness barely affects pressure; calibrate the head boundary instead.</translation>
        </message>
        <message>
            <location filename="../ui/calibration_dialog.py" line="203" />
            <source>  🔧 水源水头: {0:.2f} → {1:.2f} m</source>
            <translation>  🔧 Source head: {0:.2f} → {1:.2f} m</translation>
        </message>
    </context>
    <context>
        <name>CrossingNodeTool</name>
        <message>
            <location filename="../tools/crossing_node_tool.py" line="52" />
            <source>选中管道的几何为空</source>
            <translation>Selected pipe has empty geometry</translation>
        </message>
        <message>
            <location filename="../tools/crossing_node_tool.py" line="56" />
            <source>未找到 aqd_nodes 图层，请先初始化图层</source>
            <translation>aqd_nodes layer not found; initialize layers first</translation>
        </message>
        <message>
            <location filename="../tools/crossing_node_tool.py" line="60" />
            <source>未找到 aqd_pipes/aqd_pumps/aqd_valves 图层，请先初始化图层</source>
            <translation>aqd_pipes/aqd_pumps/aqd_valves layers not found; initialize layers first</translation>
        </message>
        <message>
            <location filename="../tools/crossing_node_tool.py" line="105" />
            <source>未检测到 {0} 与其他类型管道的交叉点</source>
            <translation>No crossings detected between the {0} and other pipes</translation>
        </message>
        <message>
            <location filename="../tools/crossing_node_tool.py" line="123" />
            <source>连接节点均已存在，未生成新节点</source>
            <translation>All junction nodes already exist; nothing created</translation>
        </message>
        <message>
            <location filename="../tools/crossing_node_tool.py" line="131" />
            <source>已生成 {0} 个连接节点</source>
            <translation>{0} junction nodes created</translation>
        </message>
        <message>
            <location filename="../tools/crossing_node_tool.py" line="260" />
            <source>添加连接节点失败</source>
            <translation>Failed to add junction node</translation>
        </message>
        <message>
            <location filename="../tools/crossing_node_tool.py" line="266" />
            <source>连接节点图层提交失败</source>
            <translation>Junction layer commit failed</translation>
        </message>
    </context>
    <context>
        <name>DirectionFixer</name>
        <message>
            <location filename="../tools/direction_fixer.py" line="48" />
            <source>未找到水源节点，无法矫正方向</source>
            <translation>No source node found; cannot fix directions</translation>
        </message>
        <message>
            <location filename="../tools/direction_fixer.py" line="105" />
            <source>{0} 个阀门方向已矫正</source>
            <translation>{0} valve directions corrected</translation>
        </message>
        <message>
            <location filename="../tools/direction_fixer.py" line="107" />
            <source>{0} 个水泵方向已矫正</source>
            <translation>{0} pump directions corrected</translation>
        </message>
        <message>
            <location filename="../tools/direction_fixer.py" line="109" />
            <source>所有方向正确，无需矫正</source>
            <translation>All directions correct; nothing to fix</translation>
        </message>
    </context>
    <context>
        <name>Dockwidget</name>
        <message>
            <location filename="../ui/dockwidget.py" line="37" />
            <source>功能入口在顶部 aQuaDrip 工具栏</source>
            <translation>Tools are on the aQuaDrip toolbar at the top</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="43" />
            <source>操作日志...</source>
            <translation>Operation log...</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="49" />
            <source>日志</source>
            <translation>Log</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="62" />
            <source>观测点</source>
            <translation>Obs. point</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="62" />
            <source>实测P(m)</source>
            <translation>Meas. P (m)</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="62" />
            <source>模拟P(m)</source>
            <translation>Sim. P (m)</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="62" />
            <source>实测Q(L/h)</source>
            <translation>Meas. Q (L/h)</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="62" />
            <source>模拟Q(L/h)</source>
            <translation>Sim. Q (L/h)</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="380" />
            <source>点击「刷新模拟值」获取模拟压力...</source>
            <translation>Click Refresh Sim Values to load simulated pressures...</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="87" />
            <source>🔄 刷新模拟值</source>
            <translation>🔄 Refresh Sim Values</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="88" />
            <source>读取最新模拟历史并回填到观测点（不重新模拟）</source>
            <translation>Load the latest simulation history into observations (no re-simulation)</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="91" />
            <source>▶ 重新模拟</source>
            <translation>▶ Re-run Simulation</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="92" />
            <source>运行完整水力模拟并更新模拟值</source>
            <translation>Run a full hydraulic simulation and update simulated values</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="95" />
            <source>🎯 开始校准</source>
            <translation>🎯 Start Calibration</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="96" />
            <source>根据实测-模拟误差调整管道粗糙系数</source>
            <translation>Adjust pipe roughness from measured-vs-simulated errors</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="101" />
            <source>校准</source>
            <translation>Calibration</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="115" />
            <source>分区</source>
            <translation>Zone</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="115" />
            <source>阀门</source>
            <translation>Valve</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="115" />
            <source>灌溉量</source>
            <translation>Irrigation depth</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="115" />
            <source>均P(m)</source>
            <translation>Avg P (m)</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="115" />
            <source>最大P(m)</source>
            <translation>Max P (m)</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="115" />
            <source>时长(min)</source>
            <translation>Duration (min)</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="568" />
            <source>点击「轮灌管理」工具栏按钮配置并运行轮灌</source>
            <translation>Use the Rotation Management toolbar button to configure and run rotations</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="130" />
            <source>📊 可视化轮次</source>
            <translation>📊 Visualize Shift</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="135" />
            <source>轮灌</source>
            <translation>Rotation</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="215" />
            <source>校准已重置</source>
            <translation>Calibration reset</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="227" />
            <source>校准迭代 {0} 次  RMSE = {1:.2f} m</source>
            <translation>Calibration: {0} iterations  RMSE = {1:.2f} m</translation>
        </message>
        <message>
            <location filename="../ui/dockwidget.py" line="560" />
            <source>轮灌 {0}  共 {1} 分区  成功 {2} 个</source>
            <translation>Rotation {0}  {1} zones  {2} succeeded</translation>
        </message>
    </context>
    <context>
        <name>EdgeSelectTool</name>
        <message>
            <location filename="../tools/edge_select_tool.py" line="27" />
            <source>点击田块的一条边确定滴灌带方向</source>
            <translation>Click a field edge to set the tape direction</translation>
        </message>
        <message>
            <location filename="../tools/edge_select_tool.py" line="41" />
            <source>方向已选择: {0:.1f}°</source>
            <translation>Direction selected: {0:.1f}°</translation>
        </message>
        <message>
            <location filename="../tools/edge_select_tool.py" line="44" />
            <source>未选中有效边，请点击田块边界附近</source>
            <translation>No valid edge selected; click near the field boundary</translation>
        </message>
        <message>
            <location filename="../tools/edge_select_tool.py" line="97" />
            <source>已取消边选择</source>
            <translation>Edge selection cancelled</translation>
        </message>
    </context>
    <context>
        <name>ElevationExtractor</name>
        <message>
            <location filename="../tools/elevation_extractor.py" line="35" />
            <source>未找到 DEM 图层。请先在「新建项目」中导入 DEM 栅格文件。</source>
            <translation>No DEM layer found. Import a DEM raster in New Project first.</translation>
        </message>
        <message>
            <location filename="../tools/elevation_extractor.py" line="42" />
            <source>无法读取 DEM 数据</source>
            <translation>Cannot read DEM data</translation>
        </message>
        <message>
            <location filename="../tools/elevation_extractor.py" line="49" />
            <source>未找到 aqd_nodes 图层</source>
            <translation>aqd_nodes layer not found</translation>
        </message>
        <message>
            <location filename="../tools/elevation_extractor.py" line="64" />
            <source>aqd_nodes 图层中没有节点</source>
            <translation>No nodes in the aqd_nodes layer</translation>
        </message>
        <message>
            <location filename="../tools/elevation_extractor.py" line="71" />
            <source>正在提取 {0} 个节点的高程...</source>
            <translation>Extracting elevations for {0} nodes...</translation>
        </message>
        <message>
            <location filename="../tools/elevation_extractor.py" line="141" />
            <source>高程提取完成: {0}/{1} 个节点已更新 （范围 {2:.1f}~{3:.1f} m，均值 {4:.1f} m）</source>
            <translation>Elevation done: {0}/{1} nodes updated (range {2:.1f}~{3:.1f} m, mean {4:.1f} m)</translation>
        </message>
        <message>
            <location filename="../tools/elevation_extractor.py" line="144" />
            <source>  🔧 水源水头已自动修正</source>
            <translation>  🔧 Source head auto-corrected</translation>
        </message>
        <message>
            <location filename="../tools/elevation_extractor.py" line="177" />
            <source>水源总水头 {0:.1f}m 低于最高节点 {1:.1f}m,高处可能欠压</source>
            <translation>Source total head {0:.1f} m is below the highest node {1:.1f} m; uphill areas may be under-pressured</translation>
        </message>
    </context>
    <context>
        <name>LateralGenerator</name>
        <message>
            <location filename="../tools/lateral_generator.py" line="94" />
            <source>农田几何为空</source>
            <translation>Field geometry is empty</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="115" />
            <source>滴灌带间距必须大于 0（当前 {0}）</source>
            <translation>Tape spacing must be &gt; 0 (got {0})</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="117" />
            <source>每垄滴灌带数必须 ≥ 1（当前 {0}）</source>
            <translation>Tapes per ridge must be ≥ 1 (got {0})</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="121" />
            <source>垄间距必须大于 0（当前 {0}）</source>
            <translation>Row spacing must be &gt; 0 (got {0})</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="123" />
            <source>按垄数模式必须指定垄数 &gt; 0（当前 {0}）</source>
            <translation>Ridge-count mode requires ridge count &gt; 0 (got {0})</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="125" />
            <source>滴头间距必须大于 0（当前 {0}）</source>
            <translation>Emitter spacing must be &gt; 0 (got {0})</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="127" />
            <source>农艺参数非法：
</source>
            <translation>Invalid agronomy parameters:
</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="132" />
            <source>图层为地理坐标系（{0}），已临时投影到 UTM（米制）进行布局计算，结果转回原 CRS</source>
            <translation>Layer uses a geographic CRS ({0}); reprojected to UTM (metric) for layout, results converted back to the original CRS</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="153" />
            <source>布局计算: pattern={0} tpr={1} rs={2} ts={3} rc={4} → {5} 条毛管</source>
            <translation>Layout: pattern={0} tpr={1} rs={2} ts={3} rc={4} → {5} laterals</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="159" />
            <source>未生成任何毛管：地块可能太小，或间距参数过大</source>
            <translation>No laterals generated: field too small or spacing too large</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="166" />
            <source>注意：地块为凹形，{0} 个毛管分段被省略（每行仅保留最长段）</source>
            <translation>Note: the field is concave; {0} lateral parts were dropped (only the longest part per row kept)</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="358" />
            <source>aqd_pipes 图层未找到，请先初始化图层</source>
            <translation>aqd_pipes layer not found; initialize layers first</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="382" />
            <source>写入毛管要素失败</source>
            <translation>Failed to write lateral features</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="386" />
            <source>提交失败: {0}</source>
            <translation>Commit failed: {0}</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="394" />
            <source>已生成 {0} 条毛管</source>
            <translation>{0} laterals generated</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="396" />
            <source>（已清除 {0} 条旧毛管）</source>
            <translation>({0} old laterals removed)</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="223" />
            <source>分区 {0} 的毛管间距必须大于 0</source>
            <translation>Lateral spacing of zone {0} must be greater than 0</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="245" />
            <source>已为 {0} 个分区生成 {1} 条毛管</source>
            <translation>Generated {1} laterals for {0} zones</translation>
        </message>
        <message>
            <location filename="../tools/lateral_generator.py" line="250" />
            <source>注意：分区为凹形，{0} 个毛管分段被省略（每行仅保留最长段）</source>
            <translation>Note: the zone is concave; {0} lateral segments were omitted (only the longest segment per row is kept)</translation>
        </message>
    </context>
    <context>
        <name>LayerSetup</name>
        <message>
            <location filename="../tools/layer_setup.py" line="307" />
            <source>  已删除旧 GPKG</source>
            <translation>  Old GPKG deleted</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="309" />
            <source>  ⚠️ 无法删除: {0}</source>
            <translation>  ⚠️ Cannot delete: {0}</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="311" />
            <source>创建 GeoPackage: {0}</source>
            <translation>Creating GeoPackage: {0}</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="333" />
            <source>  目标 CRS: {0} (srs_id={1})</source>
            <translation>  Target CRS: {0} (srs_id={1})</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="346" />
            <source>  ❌ {0} 打开失败</source>
            <translation>  ❌ Failed to open {0}</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="355" />
            <source>  ❌ {0} 失败: {1}</source>
            <translation>  ❌ {0} failed: {1}</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="361" />
            <source>完成: {0}/{1} 个图层</source>
            <translation>Done: {0}/{1} layers</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="475" />
            <source>  捕捉配置跳过: {0}</source>
            <translation>  Snapping config skipped: {0}</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="72" />
            <source>垄模式</source>
            <translation>Ridge</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="72" />
            <source>按垄数</source>
            <translation>By ridge count</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="73" />
            <source>与田块长边平行</source>
            <translation>Parallel to long edge</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="73" />
            <source>与田块短边平行</source>
            <translation>Parallel to short edge</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="73" />
            <source>自定义角度</source>
            <translation>Custom angle</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="74" />
            <source>玉米</source>
            <translation>Corn</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="74" />
            <source>小麦</source>
            <translation>Wheat</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="74" />
            <source>水稻</source>
            <translation>Rice</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="74" />
            <source>蔬菜</source>
            <translation>Vegetable</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="74" />
            <source>果树</source>
            <translation>Orchard</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="74" />
            <source>其他</source>
            <translation>Other</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="109" />
            <source>干管</source>
            <translation>Mainline</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="109" />
            <source>支管</source>
            <translation>Submain</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="109" />
            <source>毛管</source>
            <translation>Lateral</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="178" />
            <source>开启</source>
            <translation>Open</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="178" />
            <source>关闭</source>
            <translation>Closed</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="111" />
            <source>不锈钢</source>
            <translation>Stainless steel</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="111" />
            <source>镀锌钢</source>
            <translation>Galvanized steel</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="142" />
            <source>离心泵</source>
            <translation>Centrifugal</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="142" />
            <source>潜水泵</source>
            <translation>Submersible</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="177" />
            <source>减压阀 PRV</source>
            <translation>Pressure-reducing (PRV)</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="177" />
            <source>流量控制阀 FCV</source>
            <translation>Flow-control (FCV)</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="177" />
            <source>持压阀 PSV</source>
            <translation>Pressure-sustaining (PSV)</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="225" />
            <source>水源</source>
            <translation>Source</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="201" />
            <source>施肥罐</source>
            <translation>Fertilizer tank</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="201" />
            <source>主管节点</source>
            <translation>Mainline junction</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="201" />
            <source>支管节点</source>
            <translation>Submain junction</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="201" />
            <source>毛管节点</source>
            <translation>Lateral junction</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="201" />
            <source>连接点</source>
            <translation>Junction</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="202" />
            <source>机井</source>
            <translation>Well</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="202" />
            <source>蓄水池</source>
            <translation>Reservoir</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="202" />
            <source>河渠</source>
            <translation>Canal</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="202" />
            <source>出水口</source>
            <translation>Outlet</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="225" />
            <source>滴头</source>
            <translation>Emitter</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="225" />
            <source>管道节点</source>
            <translation>Pipe junction</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="493" />
            <source>  {0} 补字段: {1}</source>
            <translation>  {0}: added field {1}</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="269" />
            <source>分区规划器</source>
            <translation>Zone planner</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="265" />
            <source>底边进水</source>
            <translation>Bottom-edge inlet</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="191" />
            <source>开关阀 GATE</source>
            <translation>Gate valve (GATE)</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="269" />
            <source>手动</source>
            <translation>Manual</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="268" />
            <source>水头不足</source>
            <translation>Short of head</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="268" />
            <source>满足</source>
            <translation>Meets</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="264" />
            <source>端部进水（东）</source>
            <translation>End inlet (east)</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="263" />
            <source>端部进水（西）</source>
            <translation>End inlet (west)</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="468" />
            <source>补建图层 {0}（srs_id={1}）</source>
            <translation>Created missing layer {0} (srs_id={1})</translation>
        </message>
        <message>
            <location filename="../tools/layer_setup.py" line="266" />
            <source>顶边进水</source>
            <translation>Top-edge inlet</translation>
        </message>
    </context>
    <context>
        <name>ManualLateralTool</name>
        <message>
            <location filename="../tools/manual_lateral_tool.py" line="54" />
            <source>点击田块内位置放置毛管(方向沿田块行向,自动延伸到边界);右键或 Esc 退出</source>
            <translation>Click inside the field to place a lateral (along the field row direction, auto-extended to the boundary); right-click or Esc to exit</translation>
        </message>
        <message>
            <location filename="../tools/manual_lateral_tool.py" line="132" />
            <source>点击位置不在田块内,未放置</source>
            <translation>Click position is outside the field; nothing placed</translation>
        </message>
        <message>
            <location filename="../tools/manual_lateral_tool.py" line="145" />
            <source>放置失败: {0}</source>
            <translation>Placement failed: {0}</translation>
        </message>
        <message>
            <location filename="../tools/manual_lateral_tool.py" line="99" />
            <source>田块几何不规则(自相交等),已自动修正用于毛管放置</source>
            <translation>Field geometry is irregular (self-intersection etc.); auto-corrected for lateral placement</translation>
        </message>
    </context>
    <context>
        <name>NewProjectDialog</name>
        <message>
            <location filename="../ui/new_project_dialog.py" line="37" />
            <source>aQuaDrip 新建项目</source>
            <translation>aQuaDrip New Project</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="53" />
            <source>项目名称:</source>
            <translation>Project name:</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="55" />
            <source>输入项目名称</source>
            <translation>Project name</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="61" />
            <source>保存位置:</source>
            <translation>Save location:</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="173" />
            <source>选择保存目录</source>
            <translation>Choose a save directory</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="94" />
            <source>浏览...</source>
            <translation>Browse...</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="72" />
            <source>可选栅格数据</source>
            <translation>Optional raster data</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="77" />
            <source>正射影像:</source>
            <translation>Orthophoto:</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="79" />
            <source>选择 GeoTIFF / 影像文件（可选）</source>
            <translation>Choose a GeoTIFF / image file (optional)</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="89" />
            <source>DEM 高程:</source>
            <translation>DEM elevation:</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="91" />
            <source>选择 DEM GeoTIFF 文件（可选）</source>
            <translation>Choose a DEM GeoTIFF file (optional)</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="109" />
            <source>取消</source>
            <translation>Cancel</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="112" />
            <source>确定</source>
            <translation>OK</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="161" />
            <source>将创建:
  📁 {0}
  📁 {1}</source>
            <translation>Will create:
  📁 {0}
  📁 {1}</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="165" />
            <source>请选择保存位置</source>
            <translation>Choose a save location</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="167" />
            <source>请输入项目名称并选择保存位置</source>
            <translation>Enter a project name and choose a save location</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="180" />
            <source>选择正射影像</source>
            <translation>Choose an orthophoto</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="180" />
            <source>影像文件 (*.tif *.tiff *.img *.png *.jpg);;所有文件 (*)</source>
            <translation>Image files (*.tif *.tiff *.img *.png *.jpg);;All files (*)</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="188" />
            <source>选择 DEM 高程文件</source>
            <translation>Choose a DEM elevation file</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="188" />
            <source>GeoTIFF (*.tif *.tiff);;所有文件 (*)</source>
            <translation>GeoTIFF (*.tif *.tiff);;All files (*)</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="201" />
            <source>请输入项目名称</source>
            <translation>Enter a project name</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="207" />
            <source>请选择保存目录</source>
            <translation>Choose a save directory</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="210" />
            <source>保存目录不存在:
{0}</source>
            <translation>Save directory does not exist:
{0}</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="218" />
            <source>项目名称不能包含以下字符: \ / : * ? " &lt; &gt; |</source>
            <translation>Project name must not contain: \ / : * ? " &lt; &gt; |</translation>
        </message>
        <message>
            <location filename="../ui/new_project_dialog.py" line="227" />
            <source>项目文件已存在:
{0}

是否覆盖？</source>
            <translation>Project file already exists:
{0}

Overwrite?</translation>
        </message>
    </context>
    <context>
        <name>PipePressureCheck</name>
        <message>
            <location filename="../tools/pipe_pressure_check.py" line="46" />
            <source>未找到 aqd_pipes 图层</source>
            <translation>aqd_pipes layer not found</translation>
        </message>
        <message>
            <location filename="../tools/pipe_pressure_check.py" line="52" />
            <source>未找到模拟结果，请先运行水力模拟并保存历史记录</source>
            <translation>No simulation results found; run a hydraulic simulation and save history first</translation>
        </message>
        <message>
            <location filename="../tools/pipe_pressure_check.py" line="60" />
            <source>最新记录是轮灌分区 {0} 的结果，仅含该分区压力。建议先运行完整模拟（非轮灌）再做承压分析</source>
            <translation>The latest record is for rotation zone {0} and only contains that zone's pressures. Run a full (non-rotation) simulation before the pressure check</translation>
        </message>
        <message>
            <location filename="../tools/pipe_pressure_check.py" line="107" />
            <source>管道图层中没有有效管道</source>
            <translation>No valid pipes in the pipe layer</translation>
        </message>
        <message>
            <location filename="../tools/pipe_pressure_check.py" line="115" />
            <source>承压分析: {0}红/{1}黄/{2}绿/{3}蓝(压力未知)/{4}灰（共{5}条）</source>
            <translation>Pressure check: {0} red/{1} yellow/{2} green/{3} blue (unknown)/{4} gray ({5} total)</translation>
        </message>
        <message>
            <location filename="../tools/pipe_pressure_check.py" line="163" />
            <source>超压泄漏风险</source>
            <translation>Over-pressure leak risk</translation>
        </message>
        <message>
            <location filename="../tools/pipe_pressure_check.py" line="164" />
            <source>接近承压极限</source>
            <translation>Near pressure limit</translation>
        </message>
        <message>
            <location filename="../tools/pipe_pressure_check.py" line="165" />
            <source>安全</source>
            <translation>Safe</translation>
        </message>
        <message>
            <location filename="../tools/pipe_pressure_check.py" line="166" />
            <source>压力未知(未回写端点)</source>
            <translation>Unknown (endpoints not written back)</translation>
        </message>
        <message>
            <location filename="../tools/pipe_pressure_check.py" line="167" />
            <source>未设置承压</source>
            <translation>No pressure rating set</translation>
        </message>
    </context>
    <context>
        <name>ProjectIo</name>
        <message>
            <location filename="../tools/project_io.py" line="67" />
            <source>打开 aQuaDrip 项目</source>
            <translation>Open aQuaDrip Project</translation>
        </message>
        <message>
            <location filename="../tools/project_io.py" line="77" />
            <source>该文件不是 aQuaDrip 项目 GPKG：
{0}

aQuaDrip 项目必须包含 {1} 图层。</source>
            <translation>This file is not an aQuaDrip project GPKG:
{0}

An aQuaDrip project must contain the {1} layer.</translation>
        </message>
        <message>
            <location filename="../tools/project_io.py" line="107" />
            <source>项目 CRS 已设为 {0}（来自 GPKG）</source>
            <translation>Project CRS set to {0} (from GPKG)</translation>
        </message>
        <message>
            <location filename="../tools/project_io.py" line="112" />
            <source>已加载 {0} 个图层（{1}）</source>
            <translation>{0} layers loaded ({1})</translation>
        </message>
        <message>
            <location filename="../tools/project_io.py" line="205" />
            <source>aQuaDrip INP 导出</source>
            <translation>aQuaDrip INP Export</translation>
        </message>
        <message>
            <location filename="../tools/project_io.py" line="160" />
            <source>同步管网失败:
{0}</source>
            <translation>Failed to sync network:
{0}</translation>
        </message>
        <message>
            <location filename="../tools/project_io.py" line="166" />
            <source>管网为空，无法导出。请先绘制管道和节点。</source>
            <translation>Network is empty; cannot export. Draw pipes and nodes first.</translation>
        </message>
        <message>
            <location filename="../tools/project_io.py" line="172" />
            <source>导出 EPANET INP 文件</source>
            <translation>Export EPANET INP file</translation>
        </message>
        <message>
            <location filename="../tools/project_io.py" line="186" />
            <source>构建 WNTR 模型失败:
{0}</source>
            <translation>Failed to build WNTR model:
{0}</translation>
        </message>
        <message>
            <location filename="../tools/project_io.py" line="205" />
            <source>写入 INP 文件失败:
{0}</source>
            <translation>Failed to write INP file:
{0}</translation>
        </message>
        <message>
            <location filename="../tools/project_io.py" line="210" />
            <source>INP 已导出: {0}（节点 {1}，管道 {2}）</source>
            <translation>INP exported: {0} ({1} nodes, {2} pipes)</translation>
        </message>
        <message>
            <source>未找到当前项目 GPKG，请先打开或新建项目</source>
            <translation>No project GPKG found; please open or create a project first</translation>
        </message>
        <message>
            <source>有 {0} 个图层处于编辑状态且可能包含未提交的更改。
另存为只会复制已提交到 GPKG 的数据。

提交更改并继续？</source>
            <translation>{0} layer(s) are in edit mode and may contain uncommitted changes.
Save As only copies data already committed to the GPKG.

Commit changes and continue?</translation>
        </message>
        <message>
            <source>图层 {0} 提交失败: {1}</source>
            <translation>Failed to commit layer {0}: {1}</translation>
        </message>
        <message>
            <source>项目另存为</source>
            <translation>Save Project As</translation>
        </message>
        <message>
            <source>目标路径与当前项目相同，已取消</source>
            <translation>Target path is the same as the current project; cancelled</translation>
        </message>
        <message>
            <source>目标已存在，覆盖？
{0}</source>
            <translation>Target already exists. Overwrite?
{0}</translation>
        </message>
        <message>
            <source>复制后的 GPKG 完整性校验失败</source>
            <translation>Integrity check of the copied GPKG failed</translation>
        </message>
        <message>
            <source>写入工程文件失败: {0}</source>
            <translation>Failed to write project file: {0}</translation>
        </message>
        <message>
            <source>另存为失败: {0}</source>
            <translation>Save As failed: {0}</translation>
        </message>
        <message>
            <source>项目已另存为: {0}（图层 {1} 个，模拟历史 {2} 条）</source>
            <translation>Project saved as: {0} ({1} layers, {2} history records)</translation>
        </message>
        <message>
            <location filename="../tools/project_io.py" line="120" />
            <source>图层迁移失败（不影响已加载图层）：{0}</source>
            <translation>Layer migration failed (loaded layers are unaffected): {0}</translation>
        </message>
        <message>
            <location filename="../tools/project_io.py" line="115" />
            <source>已为老项目补建 / 更新图层：{0}</source>
            <translation>Layers created / updated for the older project: {0}</translation>
        </message>
    </context>
    <context>
        <name>PropertyDialog</name>
        <message>
            <location filename="../ui/property_dialog.py" line="132" />
            <source>不支持的图层: {0}</source>
            <translation>Unsupported layer: {0}</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="142" />
            <source>管道批量设置</source>
            <translation>Pipe Batch Settings</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="146" />
            <source>（{0} 个要素）</source>
            <translation>({0} features)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="184" />
            <source>在地图上选择边…</source>
            <translation>Select an edge on the map…</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="194" />
            <source>🌱 保存并生成毛管</source>
            <translation>🌱 Save &amp; Generate Laterals</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="209" />
            <source>保存</source>
            <translation>Save</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="217" />
            <source>关闭</source>
            <translation>Closed</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="225" />
            <source>自定义</source>
            <translation>Custom</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="245" />
            <source>选择边…</source>
            <translation>Select an edge…</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="320" />
            <source>{0} 个要素属性已保存</source>
            <translation>Attributes saved for {0} features</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="320" />
            <source>属性已保存</source>
            <translation>Attributes saved</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="324" />
            <source>保存失败: {0}</source>
            <translation>Failed to save: {0}</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="525" />
            <source>农田几何为空，请重新绘制地块</source>
            <translation>Field geometry is empty; redraw the field</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="494" />
            <source>间距参数无效: row_spacing={0}, tape_spacing={1}</source>
            <translation>Invalid spacing: row_spacing={0}, tape_spacing={1}</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="498" />
            <source>已生成 {0} 条毛管</source>
            <translation>{0} laterals generated</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="502" />
            <source>生成失败:
{0}</source>
            <translation>Generation failed:
{0}</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="556" />
            <source>📋 管道批量设置</source>
            <translation>📋 Pipe Batch Settings</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="567" />
            <source>管道类型:</source>
            <translation>Pipe type:</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="581" />
            <source>滴头型号</source>
            <translation>Emitter model</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="597" />
            <source>📋 应用到田块内所有毛管</source>
            <translation>📋 Apply to all laterals in the field</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="732" />
            <source>管道</source>
            <translation>Pipe</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="623" />
            <source>📋 应用到田块内所有{0}</source>
            <translation>📋 Apply to all {0} in the field</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="735" />
            <source>田块内未找到{0}，请先生成或绘制{1}</source>
            <translation>No {0} found in the field; generate or draw {1} first</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="806" />
            <source>管道图层提交失败</source>
            <translation>Pipe layer commit failed</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="814" />
            <source>已更新田块内 {0} 条{1}的参数</source>
            <translation>Updated parameters of {0} {1} in the field</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="201" />
            <source>✏️ 手动放置毛管</source>
            <translation>✏️ Place Laterals Manually</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="535" />
            <source>进入手动放置失败:
{0}</source>
            <translation>Failed to enter manual placement:
{0}</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="540" />
            <source>手动放置完成,共 {0} 根毛管</source>
            <translation>Manual placement done: {0} laterals placed</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="761" />
            <source>未修改任何参数,未应用批量设置</source>
            <translation>No parameters modified; batch settings not applied</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="26" />
            <source>名称</source>
            <translation>Name</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="26" />
            <source>作物类型</source>
            <translation>Crop type</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="26" />
            <source>耕作模式</source>
            <translation>Planting pattern</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="27" />
            <source>滴灌带方向</source>
            <translation>Tape direction</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="27" />
            <source>垄中心距 (m)</source>
            <translation>Row spacing (m)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="28" />
            <source>每垄滴灌带数</source>
            <translation>Tapes per ridge</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="28" />
            <source>滴灌带间距 (m)</source>
            <translation>Tape spacing (m)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="29" />
            <source>垄数</source>
            <translation>Ridge count</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="29" />
            <source>自定义角度 (°)</source>
            <translation>Custom angle (°)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="30" />
            <source>滴头间距 (m)</source>
            <translation>Emitter spacing (m)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="32" />
            <source>管道类型</source>
            <translation>Pipe type</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="32" />
            <source>状态</source>
            <translation>Status</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="32" />
            <source>管径 (mm)</source>
            <translation>Diameter (mm)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="33" />
            <source>材质</source>
            <translation>Material</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="33" />
            <source>糙率 C</source>
            <translation>Roughness C</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="33" />
            <source>局部损失系数</source>
            <translation>Minor-loss coefficient</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="44" />
            <source>分区号</source>
            <translation>Zone ID</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="36" />
            <source>水泵类型</source>
            <translation>Pump type</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="36" />
            <source>额定扬程 (m)</source>
            <translation>Rated head (m)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="37" />
            <source>额定流量 (m³/h)</source>
            <translation>Rated flow (m³/h)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="37" />
            <source>额定功率 (kW)</source>
            <translation>Rated power (kW)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="39" />
            <source>阀门类型</source>
            <translation>Valve type</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="39" />
            <source>设定值</source>
            <translation>Setting</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="40" />
            <source>分区</source>
            <translation>Zone</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="42" />
            <source>起点节点</source>
            <translation>From node</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="42" />
            <source>终点节点</source>
            <translation>To node</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="43" />
            <source>流量 (模拟)</source>
            <translation>Flow (sim.)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="43" />
            <source>流速 (模拟)</source>
            <translation>Velocity (sim.)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="44" />
            <source>毛管间距 (m)</source>
            <translation>Lateral spacing (m)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="45" />
            <source>最大承压 (m)</source>
            <translation>Max pressure (m)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="47" />
            <source>节点类型</source>
            <translation>Node type</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="47" />
            <source>水源类型</source>
            <translation>Source type</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="47" />
            <source>水头 (m)</source>
            <translation>Head (m)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="48" />
            <source>可用流量 (m³/s)</source>
            <translation>Available flow (m³/s)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="48" />
            <source>施肥罐容积 (L)</source>
            <translation>Fertilizer tank (L)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="49" />
            <source>肥液浓度 (%)</source>
            <translation>Fertilizer concentration (%)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="49" />
            <source>高程 (m)</source>
            <translation>Elevation (m)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="50" />
            <source>压力 (模拟)</source>
            <translation>Pressure (sim.)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="72" />
            <source>农田参数</source>
            <translation>Field Parameters</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="73" />
            <source>管道属性</source>
            <translation>Pipe Properties</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="74" />
            <source>水泵属性</source>
            <translation>Pump Properties</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="75" />
            <source>阀门属性</source>
            <translation>Valve Properties</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="76" />
            <source>节点属性</source>
            <translation>Node Properties</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="104" />
            <source>干管</source>
            <translation>Mainline</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="104" />
            <source>支管</source>
            <translation>Submain</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="104" />
            <source>毛管</source>
            <translation>Lateral</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="52" />
            <source>优先度类</source>
            <translation>Priority class</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="88" />
            <source>分区属性</source>
            <translation>Zone Properties</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="55" />
            <source>支管内径 (mm)</source>
            <translation>Submain inner diameter (mm)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="56" />
            <source>来源</source>
            <translation>Origin</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="54" />
            <source>毛管内径 (mm)</source>
            <translation>Lateral inner diameter (mm)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="55" />
            <source>水源满足</source>
            <translation>Meets source head</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="53" />
            <source>行向角θ (°)</source>
            <translation>Row direction θ (°)</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="53" />
            <source>进水口</source>
            <translation>Inlet</translation>
        </message>
        <message>
            <location filename="../ui/property_dialog.py" line="54" />
            <source>进水口模式</source>
            <translation>Inlet mode</translation>
        </message>
    </context>
    <context>
        <name>RotationDialog</name>
        <message>
            <location filename="../ui/rotation_dialog.py" line="26" />
            <source>aQuaDrip 轮灌管理</source>
            <translation>aQuaDrip Rotation Management</translation>
        </message>
        <message>
            <location filename="../ui/rotation_dialog.py" line="37" />
            <source>田块:</source>
            <translation>Field:</translation>
        </message>
        <message>
            <location filename="../ui/rotation_dialog.py" line="46" />
            <source>分区灌溉量配置（双击灌溉量编辑）:</source>
            <translation>Zone irrigation depths (double-click to edit):</translation>
        </message>
        <message>
            <location filename="../ui/rotation_dialog.py" line="51" />
            <source>分区</source>
            <translation>Zone</translation>
        </message>
        <message>
            <location filename="../ui/rotation_dialog.py" line="51" />
            <source>阀门</source>
            <translation>Valve</translation>
        </message>
        <message>
            <location filename="../ui/rotation_dialog.py" line="51" />
            <source>灌溉量(mm)</source>
            <translation>Depth (mm)</translation>
        </message>
        <message>
            <location filename="../ui/rotation_dialog.py" line="51" />
            <source>顺序</source>
            <translation>Order</translation>
        </message>
        <message>
            <location filename="../ui/rotation_dialog.py" line="69" />
            <source>上移</source>
            <translation>Move Up</translation>
        </message>
        <message>
            <location filename="../ui/rotation_dialog.py" line="75" />
            <source>下移</source>
            <translation>Move Down</translation>
        </message>
        <message>
            <location filename="../ui/rotation_dialog.py" line="87" />
            <source>运行结果将显示在此...</source>
            <translation>Results will appear here...</translation>
        </message>
        <message>
            <location filename="../ui/rotation_dialog.py" line="97" />
            <source>▶ 运行轮灌模拟</source>
            <translation>▶ Run Rotation Simulation</translation>
        </message>
        <message>
            <location filename="../ui/rotation_dialog.py" line="103" />
            <source>⏹ 停止</source>
            <translation>⏹ Stop</translation>
        </message>
        <message>
            <location filename="../ui/rotation_dialog.py" line="109" />
            <source>关闭</source>
            <translation>Closed</translation>
        </message>
        <message>
            <location filename="../ui/rotation_dialog.py" line="126" />
            <source>田块_{0}</source>
            <translation>Field_{0}</translation>
        </message>
        <message>
            <location filename="../ui/rotation_dialog.py" line="279" />
            <source>❌ 分区 {0}: {1}</source>
            <translation>❌ Zone {0}: {1}</translation>
        </message>
        <message>
            <location filename="../ui/rotation_dialog.py" line="281" />
            <source>✅ 分区 {0}  灌{1:.0f}mm  CU={2:.1f}% DU={3:.1f}%  均压{4:.2f}m  最大{5:.2f}m  需{6:.0f}min</source>
            <translation>✅ Zone {0}  {1:.0f}mm  CU={2:.1f}% DU={3:.1f}%  avg P {4:.2f}m  max {5:.2f}m  {6:.0f}min</translation>
        </message>
        <message>
            <location filename="../ui/rotation_dialog.py" line="285" />
            <source>完成 ({0}/{1} 分区)</source>
            <translation>Done ({0}/{1} zones)</translation>
        </message>
    </context>
    <context>
        <name>RotationScheduler</name>
        <message>
            <location filename="../tools/rotation_scheduler.py" line="150" />
            <source>分区 {0} ({1}/{2})</source>
            <translation>Zone {0} ({1}/{2})</translation>
        </message>
        <message>
            <location filename="../tools/rotation_scheduler.py" line="226" />
            <source>完成 ({0} 分区)</source>
            <translation>Done ({0} zones)</translation>
        </message>
        <message>
            <location filename="../tools/rotation_scheduler.py" line="325" />
            <source>轮灌 R{0} 分区{1}</source>
            <translation>Rotation R{0} zone {1}</translation>
        </message>
    </context>
    <context>
        <name>SimHistory</name>
        <message>
            <location filename="../tools/sim_history.py" line="186" />
            <source>{0}  [轮灌 {1} 轮次{2}]  CU={3:.1f}%  DU={4:.1f}%  滴头={5}</source>
            <translation>{0}  [rotation {1} shift {2}]  CU={3:.1f}%  DU={4:.1f}%  emitters={5}</translation>
        </message>
        <message>
            <location filename="../tools/sim_history.py" line="187" />
            <source>{0}  CU={1:.1f}%  DU={2:.1f}%  滴头={3}</source>
            <translation>{0}  CU={1:.1f}%  DU={2:.1f}%  emitters={3}</translation>
        </message>
    </context>
    <context>
        <name>SimulationDialog</name>
        <message>
            <location filename="../ui/simulation_dialog.py" line="34" />
            <source>aQuaDrip 模拟设置</source>
            <translation>aQuaDrip Simulation Settings</translation>
        </message>
        <message>
            <location filename="../ui/simulation_dialog.py" line="43" />
            <source>选择模拟精度：</source>
            <translation>Simulation precision:</translation>
        </message>
        <message>
            <location filename="../ui/simulation_dialog.py" line="62" />
            <source>模拟完成后自动保存历史记录</source>
            <translation>Save history automatically after simulation</translation>
        </message>
        <message>
            <location filename="../ui/simulation_dialog.py" line="68" />
            <source>取消</source>
            <translation>Cancel</translation>
        </message>
        <message>
            <location filename="../ui/simulation_dialog.py" line="71" />
            <source>开始模拟</source>
            <translation>Start Simulation</translation>
        </message>
        <message>
            <location filename="../ui/simulation_dialog.py" line="16" />
            <source>快速（推荐）</source>
            <translation>Fast (recommended)</translation>
        </message>
        <message>
            <location filename="../ui/simulation_dialog.py" line="17" />
            <source>最多 15 次迭代，适合日常设计</source>
            <translation>Up to 15 iterations, for everyday design</translation>
        </message>
        <message>
            <location filename="../ui/simulation_dialog.py" line="19" />
            <source>标准</source>
            <translation>Standard</translation>
        </message>
        <message>
            <location filename="../ui/simulation_dialog.py" line="20" />
            <source>最多 20 次迭代，平衡精度与速度</source>
            <translation>Up to 20 iterations, balance of accuracy and speed</translation>
        </message>
        <message>
            <location filename="../ui/simulation_dialog.py" line="22" />
            <source>高精度</source>
            <translation>High accuracy</translation>
        </message>
        <message>
            <location filename="../ui/simulation_dialog.py" line="23" />
            <source>最多 25 次迭代，用于校准分析</source>
            <translation>Up to 25 iterations, for calibration analysis</translation>
        </message>
        <message>
            <location filename="../ui/simulation_dialog.py" line="65" />
            <source>自定义（指定最大迭代次数）</source>
            <translation>Custom (set max iterations)</translation>
        </message>
        <message>
            <location filename="../ui/simulation_dialog.py" line="67" />
            <source>迭代求解器的最大迭代轮数；收敛（总流量缺口 &lt; 0.5%）即提前停止，此值只是安全上限</source>
            <translation>Maximum iterations for the iterative solver; stops early on convergence (total-flow gap &lt; 0.5%), this value is only a safety cap</translation>
        </message>
        <message>
            <location filename="../ui/simulation_dialog.py" line="72" />
            <source> 次</source>
            <translation> rounds</translation>
        </message>
        <message>
            <location filename="../ui/simulation_dialog.py" line="51" />
            <source>{0}（{1} 次迭代）</source>
            <translation>{0} ({1} iterations)</translation>
        </message>
    </context>
    <context>
        <name>SimulationWorker</name>
        <message>
            <location filename="../tools/simulation_worker.py" line="32" />
            <source>构建 WNTR 模型...</source>
            <translation>Building WNTR model...</translation>
        </message>
    </context>
    <context>
        <name>SyncManager</name>
        <message>
            <location filename="../tools/sync_manager.py" line="80" />
            <source>aQuaDrip 项目</source>
            <translation>aQuaDrip Project</translation>
        </message>
        <message>
            <location filename="../tools/sync_manager.py" line="86" />
            <source>⚠️ 图层为经纬度坐标，长度/面积按度计算，建议投影到米制坐标系</source>
            <translation>⚠️ Layers use geographic coordinates; lengths/areas are in degrees. Reproject to a metric CRS</translation>
        </message>
        <message>
            <location filename="../tools/sync_manager.py" line="101" />
            <source>⚠️ 检测到 {0} 个田块，FieldInfo 仅支持单一农艺参数：面积已累加({1:.1f})，其余参数取第一个田块</source>
            <translation>⚠️ {0} fields detected; FieldInfo supports a single set of agronomy parameters: areas were summed ({1:.1f}), other parameters taken from the first field</translation>
        </message>
        <message>
            <location filename="../tools/sync_manager.py" line="176" />
            <source>拓扑构建: {0} 段（毛管 {1}） 节点 {2}</source>
            <translation>Topology: {0} segments ({1} laterals), {2} nodes</translation>
        </message>
        <message>
            <location filename="../tools/sync_manager.py" line="526" />
            <source>⚠️ 图层 {0} 提交失败</source>
            <translation>⚠️ Failed to commit layer {0}</translation>
        </message>
        <message>
            <location filename="../tools/sync_manager.py" line="311" />
            <source>⚠️ 毛管 {0} 展开失败: {1}</source>
            <translation>⚠️ Failed to expand lateral {0}: {1}</translation>
        </message>
        <message>
            <location filename="../tools/sync_manager.py" line="395" />
            <source>🌐 DEM 高程已应用于 {0}/{1} 个节点</source>
            <translation>🌐 DEM elevations applied to {0}/{1} nodes</translation>
        </message>
        <message>
            <location filename="../tools/sync_manager.py" line="420" />
            <source>高程</source>
            <translation>Elevation</translation>
        </message>
        <message>
            <location filename="../tools/sync_manager.py" line="388" />
            <source>⚠️ 水源总水头 {0:.1f}m 低于管网最高点 {1:.1f}m,高处田块可能欠压——请增大水头或检查高程</source>
            <translation>⚠️ Source total head {0:.1f} m is below the highest network point {1:.1f} m; uphill areas may be under-pressured — increase head or check elevations</translation>
        </message>
        <message>
            <location filename="../tools/sync_manager.py" line="297" />
            <source>⚠️ 水源 {0} 未连接任何管道——模拟结果将全为 0！水源距最近的管道端点约 {1:.1f} m,请把主管延伸画到水源点(或把水源节点移到主管端点)</source>
            <translation>⚠️ Source {0} is not connected to any pipe — simulation results will be all zeros! The source is about {1:.1f} m from the nearest pipe endpoint. Please extend the mainline to the source point (or move the source node onto the mainline endpoint)</translation>
        </message>
    </context>
    <context>
        <name>TrimDialog</name>
        <message>
            <location filename="../ui/trim_dialog.py" line="19" />
            <source>管道切割</source>
            <translation>Trim Pipes</translation>
        </message>
        <message>
            <location filename="../ui/trim_dialog.py" line="28" />
            <source>📐 管道切割参数</source>
            <translation>📐 Pipe Trim Parameters</translation>
        </message>
        <message>
            <location filename="../ui/trim_dialog.py" line="33" />
            <source>切割模式</source>
            <translation>Trim mode</translation>
        </message>
        <message>
            <location filename="../ui/trim_dialog.py" line="36" />
            <source>点选切割（逐根点击）</source>
            <translation>Click trim (one by one)</translation>
        </message>
        <message>
            <location filename="../ui/trim_dialog.py" line="37" />
            <source>画线切割（批量交叉）</source>
            <translation>Line trim (batch crossings)</translation>
        </message>
        <message>
            <location filename="../ui/trim_dialog.py" line="45" />
            <source>管道类型:</source>
            <translation>Pipe type:</translation>
        </message>
        <message>
            <location filename="../ui/trim_dialog.py" line="46" />
            <source>毛管 (lateral)</source>
            <translation>Lateral</translation>
        </message>
        <message>
            <location filename="../ui/trim_dialog.py" line="48" />
            <source>支管 (submain)</source>
            <translation>Submain</translation>
        </message>
        <message>
            <location filename="../ui/trim_dialog.py" line="49" />
            <source>干管 (mainline)</source>
            <translation>Mainline</translation>
        </message>
        <message>
            <location filename="../ui/trim_dialog.py" line="54" />
            <source>切割长度 (m):</source>
            <translation>Trim length (m):</translation>
        </message>
        <message>
            <location filename="../ui/trim_dialog.py" line="62" />
            <source>0 = 仅分割
&gt;0 = 切除指定长度</source>
            <translation>0 = split only
&gt;0 = remove given length</translation>
        </message>
        <message>
            <location filename="../ui/trim_dialog.py" line="66" />
            <source>✂️ 开始切割</source>
            <translation>✂️ Start trimming</translation>
        </message>
    </context>
    <context>
        <name>TrimTool</name>
        <message>
            <location filename="../tools/trim_tool.py" line="41" />
            <source>干管</source>
            <translation>Mainline</translation>
        </message>
        <message>
            <location filename="../tools/trim_tool.py" line="41" />
            <source>支管</source>
            <translation>Submain</translation>
        </message>
        <message>
            <location filename="../tools/trim_tool.py" line="41" />
            <source>毛管</source>
            <translation>Lateral</translation>
        </message>
        <message>
            <location filename="../tools/trim_tool.py" line="45" />
            <source>按住拖动画线，批量切割相交{0}</source>
            <translation>Press-drag to draw a line and batch-trim intersecting {0}</translation>
        </message>
        <message>
            <location filename="../tools/trim_tool.py" line="47" />
            <source>点击{0}进行切割</source>
            <translation>Click a {0} to trim</translation>
        </message>
        <message>
            <location filename="../tools/trim_tool.py" line="49" />
            <source>（切除{0:.2f}m）</source>
            <translation>(remove {0:.2f}m)</translation>
        </message>
        <message>
            <location filename="../tools/trim_tool.py" line="172" />
            <source>aqd_pipes 未找到</source>
            <translation>aqd_pipes not found</translation>
        </message>
        <message>
            <location filename="../tools/trim_tool.py" line="147" />
            <source>未选中有效管道</source>
            <translation>No valid pipe selected</translation>
        </message>
        <message>
            <location filename="../tools/trim_tool.py" line="213" />
            <source>提交失败: {0}</source>
            <translation>Commit failed: {0}</translation>
        </message>
        <message>
            <location filename="../tools/trim_tool.py" line="160" />
            <source>切割失败: {0}</source>
            <translation>Trim failed: {0}</translation>
        </message>
        <message>
            <location filename="../tools/trim_tool.py" line="163" />
            <source>管道已切割</source>
            <translation>Pipe trimmed</translation>
        </message>
        <message>
            <location filename="../tools/trim_tool.py" line="186" />
            <source>画线与选中管道无交点</source>
            <translation>The drawn line does not intersect the selected pipes</translation>
        </message>
        <message>
            <location filename="../tools/trim_tool.py" line="217" />
            <source>批量切割失败: {0}</source>
            <translation>Batch trim failed: {0}</translation>
        </message>
        <message>
            <location filename="../tools/trim_tool.py" line="221" />
            <source>已切割 {0} 根管道</source>
            <translation>{0} pipes trimmed</translation>
        </message>
        <message>
            <location filename="../tools/trim_tool.py" line="302" />
            <source>添加切割段失败</source>
            <translation>Failed to add trim segment</translation>
        </message>
        <message>
            <source>已切除 {0:.1f} m</source>
            <translation>Removed {0:.1f} m</translation>
        </message>
        <message>
            <source>管道已分割</source>
            <translation>Pipe split</translation>
        </message>
        <message>
            <source>已切割 {0} 根管道，共切除 {1:.1f} m</source>
            <translation>Cut {0} pipes, removed {1:.1f} m in total</translation>
        </message>
    </context>
    <context>
        <name>Visualize</name>
        <message>
            <location filename="../tools/visualize.py" line="57" />
            <source>可视化: {0}  CU={1:.1f}%  DU={2:.1f}%</source>
            <translation>Visualize: {0}  CU={1:.1f}%  DU={2:.1f}%</translation>
        </message>
        <message>
            <location filename="../tools/visualize.py" line="87" />
            <source>记录中没有可导出的节点数据</source>
            <translation>The record contains no node data to export</translation>
        </message>
    </context>
    <context>
        <name>VisualizeDialog</name>
        <message>
            <location filename="../ui/visualize_dialog.py" line="28" />
            <source>aQuaDrip 模拟历史</source>
            <translation>aQuaDrip Simulation History</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="40" />
            <source>选择一条记录进行可视化（结果保存为临时图层）</source>
            <translation>Select a record to visualize (results as temporary layers)</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="56" />
            <source>节点着色:</source>
            <translation>Node coloring:</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="58" />
            <source>压力（蓝→红）</source>
            <translation>Pressure (blue→red)</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="59" />
            <source>滴头流量（蓝→红）</source>
            <translation>Emitter flow (blue→red)</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="64" />
            <source>轮次:</source>
            <translation>Shift:</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="75" />
            <source>📊 可视化</source>
            <translation>📊 Visualize</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="80" />
            <source>🗑 删除</source>
            <translation>🗑 Delete</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="89" />
            <source>关闭</source>
            <translation>Closed</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="95" />
            <source>暂无模拟记录

请先运行模拟</source>
            <translation>No simulation records yet

Run a simulation first</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="110" />
            <source>未找到 aQuaDrip 项目
请先加载或创建项目</source>
            <translation>No aQuaDrip project found
Load or create a project first</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="138" />
            <source>全部记录</source>
            <translation>All records</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="140" />
            <source>轮灌 {0}</source>
            <translation>Rotation {0}</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="184" />
            <source>请先选择一条记录</source>
            <translation>Select a record first</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="190" />
            <source>记录文件缺失，无法可视化</source>
            <translation>Record file is missing, cannot visualize</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="187" />
            <source>确定删除该记录？</source>
            <translation>Delete this record?</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="195" />
            <source>记录已删除</source>
            <translation>Record deleted</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="84" />
            <source>🗑 清空全部</source>
            <translation>🗑 Purge All</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="146" />
            <source>共 {0} 条记录（上限 {1}）</source>
            <translation>{0} records (max {1})</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="201" />
            <source>没有可删除的记录</source>
            <translation>No records to delete</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="206" />
            <source>确定清空全部 {0} 条历史记录？
此操作不可撤销！</source>
            <translation>Purge all {0} history records?
This cannot be undone!</translation>
        </message>
        <message>
            <location filename="../ui/visualize_dialog.py" line="217" />
            <source>已清空 {0} 条记录</source>
            <translation>{0} records purged</translation>
        </message>
        <message>
            <source>💾 导出节点</source>
            <translation>💾 Export Nodes</translation>
        </message>
        <message>
            <source>导出选中记录的节点矢量文件（压力 + 滴头流量）</source>
            <translation>Export nodes of the selected record to a vector file (pressure + emitter flow)</translation>
        </message>
        <message>
            <source>导出节点矢量文件</source>
            <translation>Export Node Vector File</translation>
        </message>
        <message>
            <source>已导出 {0} 个节点（压力+滴头流量）→ {1}</source>
            <translation>Exported {0} nodes (pressure + emitter flow) → {1}</translation>
        </message>
        <message>
            <source>导出失败: {0}</source>
            <translation>Export failed: {0}</translation>
        </message>
    </context>
    <context>
        <name>ZoneDivider</name>
        <message>
            <location filename="../tools/zone_divider.py" line="41" />
            <source>管网中没有管道</source>
            <translation>No pipes in the network</translation>
        </message>
        <message>
            <location filename="../tools/zone_divider.py" line="77" />
            <source>管网中没有水源节点</source>
            <translation>No source node in the network</translation>
        </message>
        <message>
            <location filename="../tools/zone_divider.py" line="92" />
            <source>未检测到阀门，全部管道为公共区</source>
            <translation>No valves detected; all pipes belong to the common zone</translation>
        </message>
        <message>
            <location filename="../tools/zone_divider.py" line="99" />
            <source>分区完成: {0} 个阀门 → {1} 个分区, {2} 条管道已标记</source>
            <translation>Zoning done: {0} valves → {1} zones, {2} pipes tagged</translation>
        </message>
        <message>
            <location filename="../tools/zone_divider.py" line="267" />
            <source>公共区</source>
            <translation>Common</translation>
        </message>
        <message>
            <location filename="../tools/zone_divider.py" line="273" />
            <source>分区 {0}</source>
            <translation>Zone {0}</translation>
        </message>
        <message>
            <location filename="../tools/zone_divider.py" line="280" />
            <source>分区着色失败: {0}</source>
            <translation>Zone coloring failed: {0}</translation>
        </message>
        <message>
            <source>未找到 aqd_valves 图层</source>
            <translation>aqd_valves layer not found</translation>
        </message>
        <message>
            <source>请先在地图上选中至少 2 个阀门再合并（当前 {0} 个）</source>
            <translation>Select at least 2 valves on the map before merging ({0} selected)</translation>
        </message>
        <message>
            <source>管网构建失败或无水源</source>
            <translation>Network build failed or no water source</translation>
        </message>
        <message>
            <source>已将 {0} 个阀门合并为分区 {1}（{2} 条管道重标记，轮灌时同开）</source>
            <translation>Merged {0} valves into zone {1} ({2} pipes relabeled, opened together during rotation)</translation>
        </message>
        <message>
            <source>目标组流量必须大于 0</source>
            <translation>Target group flow must be greater than 0</translation>
        </message>
        <message>
            <source>管网构建失败、无水源或无阀门</source>
            <translation>Network build failed, no source or no valves</translation>
        </message>
        <message>
            <source>未发现可编组的阀门</source>
            <translation>No valves found for grouping</translation>
        </message>
        <message>
            <source>按流量编组完成: {0} 组（目标 {1:.0f} L/h, 总需求 {2:.0f} L/h） {3}</source>
            <translation>Flow-based grouping done: {0} groups (target {1:.0f} L/h, total demand {2:.0f} L/h) {3}</translation>
        </message>
        <message>
            <source>请先在地图上选中阀门（按住 Shift 可多选）</source>
            <translation>Select valves on the map first (Shift for multi-select)</translation>
        </message>
        <message>
            <source>标签 0 为公共区保留，请换一个标签</source>
            <translation>Label 0 is reserved for the common zone; use another label</translation>
        </message>
        <message>
            <source>分区 {0}: {1} 个阀门（{2} 条管道，轮灌时同开）</source>
            <translation>Zone {0}: {1} valves ({2} pipes, opened together during rotation)</translation>
        </message>
    </context>
    <context>
        <name>ZoneEvaluateDialog</name>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="113" />
            <source>0 = 不算</source>
            <translation>0 = skip</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="65" />
            <source>aQuaDrip 分区水力评估</source>
            <translation>aQuaDrip Zone Hydraulic Evaluation</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="75" />
            <source>↻ 重新读取选中要素</source>
            <translation>↻ Reload selected features</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="125" />
            <source>▶ 开始评估</source>
            <translation>▶ Run Evaluation</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="129" />
            <source>✕ 取消</source>
            <translation>✕ Cancel</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="106" />
            <source>与水源水头比较</source>
            <translation>Compare with source head</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="161" />
            <source>保存 CSV</source>
            <translation>Save CSV</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="379" />
            <source>保存失败：{0}</source>
            <translation>Failed to save: {0}</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="371" />
            <source>保存评估结果</source>
            <translation>Save evaluation results</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="170" />
            <source>关闭</source>
            <translation>Close</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="315" />
            <source>凸</source>
            <translation>Convex</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="315" />
            <source>凸包</source>
            <translation>Convex hull</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="112" />
            <source>分区流量帽 (L/h)</source>
            <translation>Zone flow cap (L/h)</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="200" />
            <source>图层「{0}」：已选中 {1} 个多边形</source>
            <translation>Layer "{0}": {1} polygons selected</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="165" />
            <source>在地图上显示</source>
            <translation>Show on map</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="304" />
            <source>失败：{0}</source>
            <translation>Failed: {0}</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="250" />
            <source>完成：{0} 个分区，{1} 个水头不足</source>
            <translation>Done: {0} zones, {1} short of head</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="382" />
            <source>已保存 {0} 行到 {1}</source>
            <translation>Saved {0} rows to {1}</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="257" />
            <source>已停止</source>
            <translation>Stopped</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="349" />
            <source>截尾：二分上界处仍达不到最低压力</source>
            <translation>Censored: minimum pressure not reached at the bisection upper bound</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="101" />
            <source>支管内径 (mm)</source>
            <translation>Submain inner diameter (mm)</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="306" />
            <source>无可行进口（覆盖率不足或水头不够）</source>
            <translation>No feasible inlet (coverage too low or head insufficient)</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="390" />
            <source>显示失败：{0}</source>
            <translation>Failed to show: {0}</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="353" />
            <source>最优</source>
            <translation>Best</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="102" />
            <source>最低滴头压力 (m)</source>
            <translation>Minimum emitter pressure (m)</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="308" />
            <source>未与水源比较</source>
            <translation>Not compared with source</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="274" />
            <source>正在取消…</source>
            <translation>Cancelling…</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="289" />
            <source>正在取消…请稍候</source>
            <translation>Cancelling… please wait</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="99" />
            <source>毛管内径 (mm)</source>
            <translation>Lateral inner diameter (mm)</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="95" />
            <source>毛管间距 (m)</source>
            <translation>Lateral spacing (m)</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="312" />
            <source>水头不足（需 {0} m）</source>
            <translation>Head short (needs {0} m)</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="111" />
            <source>水源水头 (m)</source>
            <translation>Source head (m)</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="98" />
            <source>流态指数 x</source>
            <translation>Flow exponent x</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="310" />
            <source>满足</source>
            <translation>Meets</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="97" />
            <source>滴头系数 k (L/h·m⁻ˣ)</source>
            <translation>Emitter coefficient k (L/h·m⁻ˣ)</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="96" />
            <source>滴头间距 (m)</source>
            <translation>Emitter spacing (m)</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="80" />
            <source>滴灌规格与评估条件</source>
            <translation>Drip specifications and evaluation conditions</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="100" />
            <source>糙率 C</source>
            <translation>Roughness C</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="351" />
            <source>覆盖率低于 {0}</source>
            <translation>Coverage below {0}</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="225" />
            <source>评估中…</source>
            <translation>Evaluating…</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="258" />
            <source>评估已取消</source>
            <translation>Evaluation cancelled</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="195" />
            <source>请先在图层面板选中多边形图层和要素（可多选）</source>
            <translation>Select a polygon layer and features in the Layers panel first (multi-select allowed)</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="72" />
            <source>请先在地图上选中要评估的多边形</source>
            <translation>Select the polygons to evaluate on the map first</translation>
        </message>
        <message>
            <location filename="../ui/zone_evaluate_dialog.py" line="117" />
            <source>逐进口候选精确求解（平地、Hazen-Williams）。非凸多边形按凸包评估；毛管按南北向、支管按东西向理解。本工具不修改项目数据。</source>
            <translation>Exact solution for every inlet candidate (level field, Hazen-Williams). Non-convex polygons are evaluated by their convex hull; laterals are taken as north–south and the submain as east–west. This tool does not modify project data.</translation>
        </message>
    </context>
    <context>
        <name>ZoneEvaluator</name>
        <message>
            <location filename="../tools/zone_evaluate.py" line="294" />
            <source>分区水力评估</source>
            <translation>Zone Hydraulic Evaluation</translation>
        </message>
        <message>
            <location filename="../tools/zone_evaluate.py" line="179" />
            <source>多边形 {0}</source>
            <translation>Polygon {0}</translation>
        </message>
        <message>
            <location filename="../tools/zone_evaluate.py" line="274" />
            <source>已跳过 {0} 个无有效面的要素：{1}</source>
            <translation>Skipped {0} features without a valid area: {1}</translation>
        </message>
        <message>
            <location filename="../tools/zone_evaluate.py" line="236" />
            <source>当前活动图层不是多边形图层（请选中田块 / 分区 / 任意多边形层）</source>
            <translation>The active layer is not a polygon layer (select the field / zones / any polygon layer)</translation>
        </message>
        <message>
            <location filename="../tools/zone_evaluate.py" line="332" />
            <source>无可行进口</source>
            <translation>No feasible inlet</translation>
        </message>
        <message>
            <location filename="../tools/zone_evaluate.py" line="331" />
            <source>水头不足</source>
            <translation>Short of head</translation>
        </message>
        <message>
            <location filename="../tools/zone_evaluate.py" line="330" />
            <source>满足水源水头</source>
            <translation>Meets source head</translation>
        </message>
        <message>
            <location filename="../tools/zone_evaluate.py" line="79" />
            <source>评估参数非法：</source>
            <translation>Invalid evaluation parameters: </translation>
        </message>
        <message>
            <location filename="../tools/zone_evaluate.py" line="333" />
            <source>评估失败</source>
            <translation>Evaluation failed</translation>
        </message>
        <message>
            <location filename="../tools/zone_evaluate.py" line="393" />
            <source>评估已取消</source>
            <translation>Evaluation cancelled</translation>
        </message>
        <message>
            <location filename="../tools/zone_evaluate.py" line="232" />
            <source>请先在图层面板选中多边形图层和要素</source>
            <translation>Select a polygon layer and features in the Layers panel first</translation>
        </message>
        <message>
            <location filename="../tools/zone_evaluate.py" line="241" />
            <source>请先在地图上选中要评估的多边形（可多选）</source>
            <translation>Select the polygons to evaluate on the map first (multi-select allowed)</translation>
        </message>
        <message>
            <location filename="../tools/zone_evaluate.py" line="278" />
            <source>选中的要素中没有可评估的多边形</source>
            <translation>None of the selected features has an evaluable polygon</translation>
        </message>
    </context>
    <context>
        <name>ZonePlanWriter</name>
        <message>
            <location filename="../tools/zone_planner_writer.py" line="245" />
            <source>写入 {0} 失败</source>
            <translation>Failed to write {0}</translation>
        </message>
        <message>
            <location filename="../tools/zone_planner_writer.py" line="67" />
            <source>未找到图层 {0}，请先初始化 / 打开 aQuaDrip 项目</source>
            <translation>Layer {0} not found; initialize / open an aQuaDrip project first</translation>
        </message>
    </context>
    <context>
        <name>ZonePlannerDialog</name>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="621" />
            <source>&lt;span style='color:#c62828'&gt;⚠ {0} 条主管边绕不开相邻分区的支管 / 阀门，落图时会跳过——这些进水口需要手动接主管&lt;/span&gt;</source>
            <translation>&lt;span style='color:#c62828'&gt;⚠ {0} mainline edges cannot get past neighbouring zone submains / valves and will be skipped when writing — connect these inlets to the mainline manually&lt;/span&gt;</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="629" />
            <source>&lt;span style='color:#c62828'&gt;⚠ 覆盖率偏低（{0:.1%}）：{1} 个域没有可行的切分，试试更小的面积帽或不同的行向步长&lt;/span&gt;</source>
            <translation>&lt;span style='color:#c62828'&gt;⚠ Low coverage ({0:.1%}): {1} domains have no feasible split; try a smaller area cap or a different row direction step&lt;/span&gt;</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="71" />
            <source>aQuaDrip 分区规划</source>
            <translation>aQuaDrip Zone Planning</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="600" />
            <source>{0} 个域，{1} 个分区，覆盖率 {2:.1%}</source>
            <translation>{0} domains, {1} zones, coverage {2:.1%}</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="709" />
            <source>{0} 条主管边绕不开相邻分区的支管 / 阀门，未写入；请手动把这些进水口接到主管上</source>
            <translation>{0} mainline edges could not get past neighbouring zone submains / valves and were not written; connect these inlets to the mainline manually</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="142" />
            <source>↻ 重新读取</source>
            <translation>↻ Reload</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="84" />
            <source>▶ 开始规划</source>
            <translation>▶ Run Planning</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="117" />
            <source>✎ 写入项目图层</source>
            <translation>✎ Write to Project Layers</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="88" />
            <source>✕ 取消</source>
            <translation>✕ Cancel</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="596" />
            <source>　精确复核 {0} 区：MAE {1:.2f} m，最大 {2:.2f} m</source>
            <translation>　Exact verification of {0} zones: MAE {1:.2f} m, max {2:.2f} m</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="261" />
            <source>不设计主管（仅分区）</source>
            <translation>No mainline (zones only)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="664" />
            <source>不足</source>
            <translation>Short</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="122" />
            <source>为选中分区生成毛管</source>
            <translation>Generate Laterals for Selected Zones</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="147" />
            <source>优先度:</source>
            <translation>Priority:</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="464" />
            <source>优先度多边形图层 / 字段无效</source>
            <translation>Invalid priority polygon layer / field</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="459" />
            <source>优先度栅格图层已不存在</source>
            <translation>The priority raster layer no longer exists</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="128" />
            <source>关闭</source>
            <translation>Close</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="694" />
            <source>写入失败：{0}</source>
            <translation>Write failed: {0}</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="273" />
            <source>写入选项</source>
            <translation>Write options</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="276" />
            <source>分区图层 aqd_zones</source>
            <translation>Zone layer aqd_zones</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="702" />
            <source>分区规划已写入图层（{0} 个分区）。下一步：为分区生成毛管 → 生成交叉节点 → 运行模拟 / 轮灌。</source>
            <translation>The zone plan has been written to the layers ({0} zones). Next: generate laterals for the zones → generate junction nodes → run a simulation / rotation.</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="159" />
            <source>分析分辨率:</source>
            <translation>Analysis resolution:</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="226" />
            <source>区数最少</source>
            <translation>Minimize zone count</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="150" />
            <source>多边形图层用作优先度时，取整数字段作类标签</source>
            <translation>When a polygon layer is used as priority, an integer field provides the class labels</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="319" />
            <source>多边形：{0}</source>
            <translation>Polygon: {0}</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="635" />
            <source>完成：{0} 个分区，所需水头 {1:.2f} m</source>
            <translation>Done: {0} zones, required head {1:.2f} m</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="102" />
            <source>尚未规划。选择输入后点「开始规划」。</source>
            <translation>No plan yet. Choose the inputs and click "Run Planning".</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="544" />
            <source>已停止</source>
            <translation>Stopped</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="698" />
            <source>已写入：分区 {0} / 阀门 {1} / 管道 {2}</source>
            <translation>Written: {0} zones / {1} valves / {2} pipes</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="734" />
            <source>所选分区尚未写入图层，请先点「写入项目图层」</source>
            <translation>The selected zones have not been written yet; click "Write to Project Layers" first</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="446" />
            <source>所选田块没有有效多边形</source>
            <translation>The selected field has no valid polygon</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="603" />
            <source>所需水源水头：&lt;b&gt;{0:.2f} m&lt;/b&gt;（规划口径 {1:.2f} m；水源 {2:.1f} m）　水头不足的分区：&lt;b&gt;{3}&lt;/b&gt;</source>
            <translation>Required source head: &lt;b&gt;{0:.2f} m&lt;/b&gt; (plan estimate {1:.2f} m; source {2:.1f} m)　Zones short of head: &lt;b&gt;{3}&lt;/b&gt;</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="220" />
            <source>按优先度连通块分域</source>
            <translation>Domain per priority connected component</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="233" />
            <source>按设计流量自动</source>
            <translation>Automatic from design flow</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="278" />
            <source>支管 / 竖引水管</source>
            <translation>Submains / risers</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="206" />
            <source>支管内径 (mm)</source>
            <translation>Submain inner diameter (mm)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="313" />
            <source>无（全区均匀，一个优先度类）</source>
            <translation>None (uniform, a single priority class)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="284" />
            <source>替换上次规划结果</source>
            <translation>Replace the previous plan</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="207" />
            <source>最低滴头压力 (m)</source>
            <translation>Minimum emitter pressure (m)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="474" />
            <source>未找到 aqd_nodes 图层，请先初始化图层</source>
            <translation>Layer aqd_nodes not found; initialize the layers first</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="726" />
            <source>未找到 aqd_zones 图层，请先写入项目图层</source>
            <translation>Layer aqd_zones not found; write the plan to the project layers first</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="633" />
            <source>未覆盖域：{0}</source>
            <translation>Uncovered domains: {0}</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="315" />
            <source>栅格：{0}</source>
            <translation>Raster: {0}</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="279" />
            <source>树状主管</source>
            <translation>Tree mainline</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="617" />
            <source>树状主管 {0:,.0f} m：{1} 条边，其中 {2} 条绕开分区支管 / 阀门布线（长度与造价按布线后的实际走向）</source>
            <translation>Tree mainline {0:,.0f} m: {1} edges, {2} of them routed around zone submains / valves (length and cost follow the routed path)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="259" />
            <source>树状主管（最低造价）</source>
            <translation>Tree mainline (lowest cost)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="260" />
            <source>树状主管（贪心选径）</source>
            <translation>Tree mainline (greedy diameters)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="551" />
            <source>正在取消…</source>
            <translation>Cancelling…</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="565" />
            <source>正在取消…请稍候</source>
            <translation>Cancelling… please wait</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="204" />
            <source>毛管内径 (mm)</source>
            <translation>Lateral inner diameter (mm)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="200" />
            <source>毛管间距 (m)</source>
            <translation>Lateral spacing (m)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="332" />
            <source>水源 #{0}（水头 {1} m）</source>
            <translation>Source #{0} (head {1} m)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="163" />
            <source>水源 (aqd_nodes):</source>
            <translation>Source (aqd_nodes):</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="166" />
            <source>水源水头 (m)</source>
            <translation>Source head (m)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="479" />
            <source>水源水头无效</source>
            <translation>Invalid source head</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="249" />
            <source>求解:</source>
            <translation>Solver:</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="203" />
            <source>流态指数 x</source>
            <translation>Flow exponent x</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="664" />
            <source>满足</source>
            <translation>Meets</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="202" />
            <source>滴头系数 k (L/h·m⁻ˣ)</source>
            <translation>Emitter coefficient k (L/h·m⁻ˣ)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="201" />
            <source>滴头间距 (m)</source>
            <translation>Emitter spacing (m)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="187" />
            <source>滴灌规格</source>
            <translation>Drip specifications</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="742" />
            <source>生成毛管失败：{0}</source>
            <translation>Failed to generate laterals: {0}</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="303" />
            <source>田块 #{0}</source>
            <translation>Field #{0}</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="140" />
            <source>田块 (aqd_fields):</source>
            <translation>Field (aqd_fields):</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="222" />
            <source>碎片吸收入最近域</source>
            <translation>Absorb fragments into the nearest domain</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="586" />
            <source>类 {0}: {1} 区 / {2:.1f} 亩</source>
            <translation>Class {0}: {1} zones / {2:.1f} mu</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="205" />
            <source>糙率 C</source>
            <translation>Roughness C</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="602" />
            <source>行向 θ（各域）：{0}</source>
            <translation>Row direction θ (per domain): {0}</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="243" />
            <source>行向步长 (°):</source>
            <translation>Row direction step (°):</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="514" />
            <source>规划中…</source>
            <translation>Planning…</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="255" />
            <source>规划后逐区精确复核</source>
            <translation>Exact verification of each zone after planning</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="600" />
            <source>规划完成</source>
            <translation>Planning complete</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="545" />
            <source>规划已取消</source>
            <translation>Planning cancelled</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="218" />
            <source>规划条件</source>
            <translation>Planning conditions</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="172" />
            <source>设计流量 (m³/h)</source>
            <translation>Design flow (m³/h)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="721" />
            <source>请先在结果表里选中要生成毛管的分区（可多选）</source>
            <translation>Select the zones to generate laterals for in the result table first (multi-select allowed)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="137" />
            <source>输入</source>
            <translation>Inputs</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="277" />
            <source>进水口节点 + 分区阀门 (GATE)</source>
            <translation>Inlet nodes + zone valves (GATE)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="224" />
            <source>逐域独立选行向</source>
            <translation>Choose row direction per domain</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="606" />
            <source>造价：主管 {0:,.0f}　支管 {1:,.0f}　毛管 {2:,.0f}　阀门 {3:,.0f}　合计 {4:,.0f} 元</source>
            <translation>Cost: mainline {0:,.0f}　submains {1:,.0f}　laterals {2:,.0f}　valves {3:,.0f}　total {4:,.0f} CNY</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="123" />
            <source>需要分区已写入 aqd_zones 图层</source>
            <translation>The zones must already be written to the aqd_zones layer</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="231" />
            <source>面积帽 (亩):</source>
            <translation>Area cap (mu):</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="442" />
            <source>项目中没有田块图层或田块要素（aqd_fields）</source>
            <translation>No field layer or field feature in the project (aqd_fields)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="685" />
            <source>项目里已有 {0} 条管道 / {1} 个阀门不是规划器生成的。

规划写入的支管 / 主管可能与它们重叠。仍要写入吗？</source>
            <translation>The project already contains {0} pipes / {1} valves not created by the planner.

The submains / mainline written by the planner may overlap them. Write anyway?</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="629" />
            <source>代理模型</source>
            <translation>Surrogate model</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="257" />
            <source>代理模型只在训练域内可信：规格须在适用域内（见下方提示），分区面积须在 0.13–0.80 ha 之间。域外的分区改用小区求解器精确求解，与全精确的结果一致。</source>
            <translation>The surrogate model is only reliable inside its training domain: the specifications must be in range (see the hint below) and the zone area must be between 0.13 and 0.80 ha. Zones outside it are solved exactly with the zone solver, giving the same result as the zone solver alone.</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="253" />
            <source>代理模型（全部；规划后可逐区精确复核）</source>
            <translation>Surrogate model (all zones; exact verification of each zone afterwards is optional)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="630" />
            <source>小区求解器</source>
            <translation>Zone solver</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="411" />
            <source>小区求解器给出的已是精确值，这一步只计算各区的 CU 与流量</source>
            <translation>The zone solver already gives exact values; this step only computes the CU and flow of each zone</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="255" />
            <source>小区求解器（全部；较慢，不依赖代理模型）</source>
            <translation>Zone solver (all zones; slower, does not rely on the surrogate model)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="628" />
            <source>求解：{0}（代理模型 {1} 区 / 小区求解器 {2} 区；查询 {3} 次 / 候选 {4} 个，{5:.0f} s）</source>
            <translation>Solver: {0} ({1} zones by surrogate model / {2} zones by zone solver; {3} queries / {4} candidates, {5:.0f} s)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="629" />
            <source>混合</source>
            <translation>Hybrid</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="251" />
            <source>混合：训练域内用代理模型，域外用小区求解器（推荐）</source>
            <translation>Hybrid: surrogate model inside its training domain, zone solver outside (recommended)</translation>
        </message>
        <message>
            <location filename="../ui/zone_planner_dialog.py" line="428" />
            <source>规格超出代理模型适用域，整份规划将改用小区求解器（较慢）：{0}</source>
            <translation>Specifications are outside the surrogate model's domain; the whole plan will use the zone solver (slower): {0}</translation>
        </message>
    </context>
    <context>
        <name>ZonePlannerIO</name>
        <message>
            <location filename="../tools/zone_planner_io.py" line="208" />
            <source>优先度图层与田块没有重叠：没有任何格元取到类标签（&gt; 0）</source>
            <translation>The priority layer does not overlap the field: no cell received a class label (&gt; 0)</translation>
        </message>
        <message>
            <location filename="../tools/zone_planner_io.py" line="179" />
            <source>优先度图层中没有多边形</source>
            <translation>The priority layer contains no polygons</translation>
        </message>
        <message>
            <location filename="../tools/zone_planner_io.py" line="165" />
            <source>优先度图层没有字段「{0}」</source>
            <translation>The priority layer has no field "{0}"</translation>
        </message>
        <message>
            <location filename="../tools/zone_planner_io.py" line="205" />
            <source>优先度数组形状与分析网格不一致</source>
            <translation>Priority array shape does not match the analysis grid</translation>
        </message>
        <message>
            <location filename="../tools/zone_planner_io.py" line="152" />
            <source>优先度栅格没有第 {0} 波段</source>
            <translation>The priority raster has no band {0}</translation>
        </message>
        <message>
            <location filename="../tools/zone_planner_io.py" line="42" />
            <source>分析分辨率须在 (0, 100] m 内</source>
            <translation>Analysis resolution must be within (0, 100] m</translation>
        </message>
        <message>
            <location filename="../tools/zone_planner_io.py" line="53" />
            <source>分析网格过大（{0} × {1} 格），请调大分析分辨率</source>
            <translation>Analysis grid too large ({0} × {1} cells); increase the analysis resolution</translation>
        </message>
        <message>
            <location filename="../tools/zone_planner_io.py" line="221" />
            <source>未找到 aqd_nodes 图层，请先初始化图层</source>
            <translation>Layer aqd_nodes not found; initialize the layers first</translation>
        </message>
        <message>
            <location filename="../tools/zone_planner_io.py" line="197" />
            <source>栅格化优先度多边形</source>
            <translation>Rasterizing priority polygons</translation>
        </message>
        <message>
            <location filename="../tools/zone_planner_io.py" line="118" />
            <source>栅格重采样不可用，且格元数（{0}）超过逐格采样上限；请调大分析分辨率</source>
            <translation>Raster resampling unavailable and the cell count ({0}) exceeds the per-cell sampling limit; increase the analysis resolution</translation>
        </message>
        <message>
            <location filename="../tools/zone_planner_io.py" line="40" />
            <source>田块几何为空</source>
            <translation>Field geometry is empty</translation>
        </message>
        <message>
            <location filename="../tools/zone_planner_io.py" line="47" />
            <source>田块几何无效，无法建立分析网格</source>
            <translation>Invalid field geometry; cannot build the analysis grid</translation>
        </message>
        <message>
            <location filename="../tools/zone_planner_io.py" line="78" />
            <source>田块太小，分析分辨率下没有任何格元</source>
            <translation>The field is too small; no cells at this analysis resolution</translation>
        </message>
        <message>
            <location filename="../tools/zone_planner_io.py" line="132" />
            <source>采样优先度栅格</source>
            <translation>Sampling priority raster</translation>
        </message>
        <message>
            <location filename="../tools/zone_planner_io.py" line="225" />
            <source>项目中没有水源节点，请先添加水源</source>
            <translation>No source node in the project; add a source first</translation>
        </message>
    </context>
    <context>
        <name>ZonePlannerWorker</name>
        <message>
            <location filename="../tools/zone_planner_worker.py" line="70" />
            <source>规划已取消</source>
            <translation>Planning cancelled</translation>
        </message>
        <message>
            <location filename="../tools/zone_planner_worker.py" line="66" />
            <source>设计树状主管…</source>
            <translation>Designing the tree mainline…</translation>
        </message>
    </context>
</TS>