"""DripSimulation — WNTR 模拟封装

将 DripNetwork 转换为 WNTR 模型，运行水力/水质模拟。
"""

import logging
import math
from typing import Dict, List, Optional, Tuple, TYPE_CHECKING

import numpy as np

from .result import SimulationResult

if TYPE_CHECKING:
    from wdrip.network import DripNetwork, EmitterNode, Pipe, Pump, Valve
    from wdrip.network import SourceNode

logger = logging.getLogger(__name__)


class DripSimulation:
    """滴灌管网模拟器
    
    封装 WNTR，提供滴灌专用的模拟接口。
    支持切换不同的模拟引擎：WNTRSimulator / EpanetSimulator / 迭代求解器。
    
    Args:
        network: 滴灌管网
        engine: 模拟引擎实例。不指定则调用 auto_detect_engine()
        precision: 精度预设 "fast"/"standard"/"high"（仅对迭代引擎生效）
    """

    # 精度预设(迭代引擎):收敛判据统一为总流量缺口<0.5%(主,
    # 等于质量平衡缺口)+ 单滴头缺口<0.1%(兜底,见 engine.py),
    # tolerance 为统一绝对下限兜底(1e-10);三档差异 = 迭代上限(安全
    # 预算)——阻尼(0.5)下缺口每轮约减半,典型 9 轮收敛,15/20/25 充裕。
    # 另支持 "custom:N"(用户指定最多迭代次数,见 _resolve_precision_params)
    PRESETS = {
        "fast":     {"max_iter": 15, "tolerance": 1e-10},
        "standard": {"max_iter": 20, "tolerance": 1e-10},
        "high":     {"max_iter": 25, "tolerance": 1e-10},
    }

    # custom:N 允许的迭代上限范围(与 UI SpinBox 范围一致)
    CUSTOM_MAX_ITER_RANGE = (1, 200)

    @classmethod
    def _resolve_precision_params(cls, precision: str) -> Optional[dict]:
        """精度字符串 → 迭代引擎参数 dict;无法识别返回 None

        支持两种形式:
          - 预设键: "fast" / "standard" / "high"
          - 自定义: "custom:N"(N 为 1..200 整数)——用户指定最多迭代
            次数;tolerance 取统一绝对下限 1e-10。收敛判据(总流量
            缺口<0.5%)满足即提前停止,N 只是安全预算上限
        """
        if precision in cls.PRESETS:
            return dict(cls.PRESETS[precision])
        if isinstance(precision, str) and precision.startswith("custom:"):
            try:
                n = int(precision.split(":", 1)[1])
            except (TypeError, ValueError):
                return None
            lo, hi = cls.CUSTOM_MAX_ITER_RANGE
            if lo <= n <= hi:
                return {"max_iter": n, "tolerance": 1e-10}
        return None
    
    def __init__(self, network: 'DripNetwork', engine: Optional['SimulationEngine'] = None,
                 precision: str = "fast"):
        from .engine import auto_detect_engine, SimulationEngine
        self.network = network
        self._wn = None  # WNTR WaterNetworkModel
        self._wntr_results = None

        if engine is not None:
            self._engine = engine
        else:
            self._engine = auto_detect_engine()
            # 对迭代引擎注入精度参数(预设键或 custom:N;
            # 无法识别时回退 fast,与旧行为一致)
            params = self._resolve_precision_params(precision) \
                or dict(self.PRESETS["fast"])
            if hasattr(self._engine, 'max_iter'):
                self._engine.max_iter = params["max_iter"]
                self._engine.tolerance = params["tolerance"]

        self._precision = precision
    
    @property
    def engine_name(self) -> str:
        """当前使用的引擎名称"""
        return self._engine.display_name
    
    # ---- 模型转换 ----
    
    def _build_wntr_model(self) -> object:
        """构建 WNTR 模型"""
        import wntr
        
        wn = wntr.network.WaterNetworkModel()
        
        # 1. 创建节点
        for nid, node in self.network.nodes.items():
            self._add_wntr_node(wn, nid, node)
        
        # 2. 创建管道
        for lid, link in self.network.links.items():
            self._add_wntr_link(wn, lid, link)
        
        # 3. 设置模拟选项
        wn.options.time.duration = 0  # 稳态模拟
        wn.options.hydraulic.headloss = "H-W"  # Hazen-Williams
        # INP 以 SI(LPS)写出:WNTR 在 traditional units(默认 GPM)下对
        # 滴头系数按指数 0.5 硬编码 √psi 换算, x≠0.5 时引入系统性流量
        # 偏差(x=0.48 约 0.7%, x=0.05 约 15%); EPANET 路径统一用 LPS,
        # 与求解器内部 m³/s 一致,也便于与独立 EPANET 运行对照。
        wn.options.hydraulic.inpfile_units = "LPS"
        # PDD（压力依赖用水）：emitter 滴头才能按 q=k·P^x 出水；
        # 默认 DDA 模式下 emitter 被忽略，管网不出水、全静压
        wn.options.hydraulic.demand_model = "PDD"
        # required_pressure 压到物理压力范围之下(1e-6 m),PDD 的需求
        # 缩放不进入物理压力区:原 0.1 m 会让 P<0.1 m 的低压滴头需求被
        # 缩放(实测可占全网 25%)。EPANET 引擎路径 base_demand=0,
        # 数值上无影响。WNTR 系引擎(迭代/纯 WNTR)在 engine.py 中切
        # DDA——需求由迭代写死,PDD 缩放会污染不动点;且 WNTRSimulator
        # 的 PDD 建模硬性要求 required_pressure > 平滑宽度(硬编码
        # 0.05),1e-6 无法满足,原先的 0.1 正是为越过该限制。
        wn.options.hydraulic.required_pressure = 1e-6

        # 3.1 emitter 流态指数(EPANET/WNTR 的 emitter 指数是全局 option,
        # 节点上挂的 emitter_exponent 仅供迭代引擎逐节点读取):
        # - 全网滴头 x 一致 → 写入全局 option,EPANET 引擎路径也精确
        # - x 混合(PC 0.05 + 普通 0.5) → 单一全局指数无法表达,挂标记,
        #   run() 检测后把 EPANET 引擎切换为迭代引擎
        xs = {round(n.emitter_x, 4) for n in self.network.nodes.values()
              if getattr(n, "emitter_k", 0) > 0
              and getattr(n, "emitter_x", None) is not None}
        wn._aquadrip_mixed_emitter_exponent = len(xs) > 1
        if len(xs) == 1:
            wn.options.hydraulic.emitter_exponent = next(iter(xs))
            logger.debug(f"全局 emitter 指数 = {next(iter(xs))}")

        return wn
    
    def _add_wntr_node(self, wn, nid: str, node):
        """添加 WNTR 节点"""
        from wdrip.network import SourceNode
        import wntr

        if isinstance(node, SourceNode):
            # SourceNode → wntr.Reservoir
            # 用类型而非 head>0 判定：head=0 也是有效的水头边界
            # （零表压/重力边界），不应落入 Junction 分支导致全网无压力源。
            head = node.head
            if head is None:
                raise ValueError(f"水源 {nid} 缺少水头值")
            try:
                head = float(head)
            except (TypeError, ValueError):
                raise ValueError(f"水源 {nid} 的水头不是有效数值: {node.head!r}")
            if not math.isfinite(head):
                raise ValueError(f"水源 {nid} 的水头不是有限数值: {node.head!r}")
            if head < 0:
                raise ValueError(f"水源 {nid} 的水头不能为负: {head} m")
            # head 语义 = 相对于水源自身高程的压力水头(m):
            # WNTR Reservoir 的 base_head 是绝对总水头(高程基准),
            # 必须加上水源高程——否则 DEM 高程会"吞掉"水头导致全网
            # 负压。无 DEM 时 elevation=0,行为与旧版一致。
            elev = getattr(node, "elevation", 0.0) or 0.0
            wn.add_reservoir(nid, base_head=elev + head,
                             coordinates=(node.x, node.y))
            logger.debug(f"  Reservoir: {nid} base_head={elev + head} "
                         f"(elev={elev} + head={head})")

        elif hasattr(node, "emitter_k"):
            # EmitterNode → wntr.Junction + emitter
            wn.add_junction(nid, base_demand=node.demand,
                           elevation=node.elevation,
                           coordinates=(node.x, node.y))
            # 设置发射器参数
            # WNTR 使用 SI 单位 (m³/s)，我们的 k 是 L/h / m^x
            # 转换: 1 L/h = 2.77778e-7 m³/s
            emitter_coeff_si = node.emitter_k * 2.77778e-7
            wn.get_node(nid).emitter_coefficient = emitter_coeff_si
            # 挂自定义属性：迭代求解器通过 getattr(node, 'emitter_exponent', 0.5)
            # 读取每个滴头的流态指数（WNTR Junction 原生无此属性）
            wn.get_node(nid).emitter_exponent = node.emitter_x
            logger.debug(f"  Emitter: {nid} k={node.emitter_k} x={node.emitter_x}")
        
        else:
            # Junction → wntr.Junction
            wn.add_junction(nid, base_demand=getattr(node, "demand", 0),
                           elevation=node.elevation,
                           coordinates=(node.x, node.y))
            logger.debug(f"  Junction: {nid} elev={node.elevation}")
    
    def _add_wntr_link(self, wn, lid: str, link):
        """添加 WNTR 链路"""
        import wntr
        
        if hasattr(link, "pump_type"):
            # Pump (Link!) — 用 POWER 模式（功率），无需曲线
            # Q-H 曲线模式（HEAD）需要先创建 Curve，复杂且数据可能缺失；
            # POWER 模式只需功率值，WNTR 内部自动求解。
            # 功率 P(kW) ≈ ρgQH/η = 9.81 × Q(m³/s) × H(m) / η
            # 若用户未提供 rated_power，从 rated_flow/rated_head 估算
            q_cms = (link.rated_flow or 0) / 3600.0  # m³/h → m³/s
            h_m = link.rated_head or 0
            if getattr(link, "rated_power", 0) and link.rated_power > 0:
                power_kw = link.rated_power
            elif q_cms > 0 and h_m > 0:
                eff = (getattr(link, "efficiency", 0) or 60) / 100.0
                power_kw = 9.81 * q_cms * h_m / max(eff, 0.1)
            else:
                power_kw = 0.5  # 兜底 0.5 kW
            wn.add_pump(lid, link.from_node, link.to_node,
                       pump_type="POWER",
                       pump_parameter=power_kw)
            logger.debug(f"  Pump: {lid} {link.from_node}→{link.to_node} P={power_kw:.2f}kW")
        
        elif hasattr(link, "valve_type"):
            # Valve (Link!)
            # 关闭阀门：WNTRSimulator 忽略阀门的 initial_status
            # （实测关闭的 PRV 仍全流量通过），但尊重**管道**的
            # CLOSED 状态——统一以 CLOSED 短管表示关断语义
            # （与阀门降级策略一致，EPANET 路径下同样有效）
            from wdrip.network.links import ValveStatus
            if getattr(link, "status", None) == ValveStatus.CLOSED:
                diameter_m = link.diameter / 1000.0 if link.diameter > 0 else 0.02
                wn.add_pipe(lid, link.from_node, link.to_node,
                            length=1, diameter=diameter_m,
                            roughness=130, minor_loss=link.minor_loss,
                            initial_status="CLOSED")
                logger.info(f"阀门 {lid} 关闭，以 CLOSED 短管参与求解（关断语义）")
                return

            vtype = str(link.valve_type.name).upper()
            # WNTR 支持的阀门类型（调节阀）
            WNTR_VALVE_TYPES = {"PRV", "PSV", "FCV"}
            if vtype == "GATE":
                # 开关阀：无水力调节作用，开启 = 1 m 畅通短管
                diameter_m = link.diameter / 1000.0 if link.diameter > 0 else 0.02
                wn.add_pipe(lid, link.from_node, link.to_node,
                            length=1, diameter=diameter_m,
                            roughness=130, minor_loss=link.minor_loss)
                logger.debug(f"  Valve: {lid} GATE 开启，以 1 m 短管参与求解")
                return
            needs_downgrade = vtype not in WNTR_VALVE_TYPES

            # PRV/PSV/FCV 不能直连 Reservoir/Tank，否则 WNTR 报错
            if not needs_downgrade:
                src_node = self.network.get_node(link.from_node)
                dst_node = self.network.get_node(link.to_node)
                from wdrip.network import SourceNode
                if (isinstance(src_node, SourceNode)
                        or isinstance(dst_node, SourceNode)):
                    logger.warning(
                        f"阀门 {lid} 类型 '{vtype}' 直连水源，已降级为普通管道")
                    needs_downgrade = True

            if needs_downgrade:
                logger.warning(
                    f"阀门 {lid} 类型 '{vtype}' 不被当前引擎支持，已降级为普通管道")
                diameter_m = link.diameter / 1000.0 if link.diameter > 0 else 0.02
                wn.add_pipe(lid, link.from_node, link.to_node,
                           length=1,  # 阀门视为短管道
                           diameter=diameter_m,
                           roughness=130,
                           minor_loss=link.minor_loss)
            else:
                diameter_m = link.diameter / 1000.0 if link.diameter > 0 else None
                # 映射 ValveStatus → WNTR initial_status
                from wdrip.network.links import ValveStatus
                wn_status = "CLOSED" if link.status == ValveStatus.CLOSED else "ACTIVE"
                wn.add_valve(lid, link.from_node, link.to_node,
                            valve_type=vtype,
                            diameter=diameter_m,
                            initial_setting=link.setting,
                            initial_status=wn_status)
                logger.debug(f"  Valve: {lid} type={vtype} setting={link.setting}")
        
        else:
            # Pipe
            diameter_m = link.diameter / 1000.0 if link.diameter > 0 else 0.02
            # 管段长度必须保留原始值：滴灌毛管滴头间距常见 0.2~0.6 m，
            # 旧实现 max(length, 1) 会把短管段强行放大到 1 m，导致沿程
            # 水头损失被严重高估（间距 0.3 m 时放大 3.3 倍）。仅在
            # length<=0 时用极小值兜底，避免 WNTR 拒绝零长度管道。
            length_m = link.length if (link.length and link.length > 0) else 1e-6
            wn.add_pipe(lid, link.from_node, link.to_node,
                       length=length_m,
                       diameter=diameter_m,
                       roughness=link.roughness,
                       minor_loss=link.minor_loss,
                       initial_status=(
                           "CLOSED" if str(getattr(link, "status", "OPEN")).upper() == "CLOSED"
                           else "OPEN"))
            logger.debug(f"  Pipe: {lid} {link.from_node}→{link.to_node} L={link.length}")
    
    def build_wntr_model(self):
        """将 DripNetwork 构建为 WNTR WaterNetworkModel（不运行模拟）

        用于 INP 导出 / 独立模型检查等场景。需要 wntr 已安装。
        """
        self._wn = self._build_wntr_model()
        return self._wn

    # ---- 运行模拟 ----

    def _validate_source_heads(self) -> Optional[str]:
        """校验所有水源水头：0 有效，负值/缺失/NaN 返回错误说明。"""
        from wdrip.network import SourceNode
        for nid, node in self.network.nodes.items():
            if not isinstance(node, SourceNode):
                continue
            head = node.head
            if head is None:
                return f"水源 {nid} 缺少水头值"
            try:
                h = float(head)
            except (TypeError, ValueError):
                return f"水源 {nid} 的水头不是有效数值: {head!r}"
            if not math.isfinite(h):
                return f"水源 {nid} 的水头不是有限数值: {head!r}"
            if h < 0:
                return f"水源 {nid} 的水头不能为负: {h} m"
        return None

    def _final_balance_diagnostics(self, result: 'SimulationResult'):
        """从最终提取的结果计算最终质量平衡和最大单滴头残差。

        返回 (mass_balance_fraction, max_residual_m3s)。源流入由与水源相连
        的管段流量求和；节点需求由最终管段流量按连续性反推。
        """
        from wdrip.network import SourceNode
        demand = {}
        source_inflow = 0.0
        for lid, link in self.network.links.items():
            arr = result.link_flow.get(lid)
            if arr is None or len(arr) == 0:
                continue
            f = float(arr[0]) * 3.6e6  # m³/s -> L/h
            u = getattr(link, 'from_node', None)
            v = getattr(link, 'to_node', None)
            if u is not None:
                demand[u] = demand.get(u, 0.0) - f
            if v is not None:
                demand[v] = demand.get(v, 0.0) + f
            if (isinstance(self.network.nodes.get(u), SourceNode)
                    or isinstance(self.network.nodes.get(v), SourceNode)):
                source_inflow += abs(f)
        emitter_sum = 0.0
        max_res = 0.0
        for nid, node in self.network.nodes.items():
            if not hasattr(node, 'emitter_k') or node.emitter_k <= 0:
                continue
            arr = result.emitter_flow.get(nid)
            q = float(arr[0]) if arr is not None and len(arr) > 0 else 0.0
            emitter_sum += q
            d = demand.get(nid, 0.0)
            max_res = max(max_res, abs(d - q))
        mb = (emitter_sum - source_inflow) / source_inflow if source_inflow > 0 else None
        return mb, max_res / 3.6e6

    def _annotate_iterative_result(self, result: 'SimulationResult') -> 'SimulationResult':
        """把迭代引擎的收敛诊断写入结果对象和 message。"""
        if self._engine.name != "iterative":
            result.message = f"模拟成功 (引擎: {self._engine.display_name}, 精度: {self._precision})"
            return result
        e = self._engine
        result.converged = e.converged
        result.iterations = e.iterations
        result.mass_balance, result.max_emitter_residual = \
            self._final_balance_diagnostics(result)
        result.stopping_residual = getattr(e, 'last_rel_total', None)
        result.stopping_max_change = getattr(e, 'last_max_change', None)
        result.stopping_reason = getattr(e, 'stopping_reason', None)
        status = "已收敛" if e.converged else "未收敛"
        mb = 0.0 if result.mass_balance is None else result.mass_balance * 100
        mr = 0.0 if result.max_emitter_residual is None else result.max_emitter_residual * 3.6e6
        sr = 0.0 if result.stopping_residual is None else result.stopping_residual * 100
        result.message = (
            f"模拟{'成功' if e.converged else '完成'} "
            f"(引擎: {e.display_name}, 精度: {self._precision}, "
            f"迭代: {e.iterations}, {status}, 最终质量平衡缺口: {mb:.3f}%, "
            f"最终最大单滴头残差: {mr:.4f} L/h, 停止判据残差: {sr:.3f}%, "
            f"停止原因: {result.stopping_reason})"
        )
        return result

    def run(self, duration: int = 0, timestep: int = 3600,
            progress_callback=None) -> 'SimulationResult':
        """运行水力模拟
        
        Args:
            duration: 模拟时长（seconds）。0=稳态，>0=延时
            timestep: 报告时间步长（seconds）
            progress_callback: 可选进度回调 (percent: int, message: str)
            
        Returns:
            模拟结果
        """
        err = self._validate_source_heads()
        if err:
            return SimulationResult(
                success=False,
                message=f"输入错误: {err}"
            )

        try:
            import wntr
        except ImportError:
            return SimulationResult(
                success=False,
                message="WNTR 未安装。请运行: pip install wntr"
            )
        
        try:
            # 构建模型
            self._wn = self._build_wntr_model()
            if progress_callback:
                progress_callback(5, "构建 WNTR 模型完成")

            # 设置模拟时间
            if duration > 0:
                self._wn.options.time.duration = duration
                self._wn.options.time.report_timestep = timestep
            else:
                self._wn.options.time.duration = 0

            # 注入进度回调到引擎
            if progress_callback and hasattr(self._engine, 'progress_callback'):
                self._engine.progress_callback = progress_callback

            # 混合滴头流态指数(PC/非PC 并存)时,EPANET 的单一全局
            # emitter 指数无法表达逐节点 x → 切换为逐节点指数的迭代引擎
            if getattr(self._wn, "_aquadrip_mixed_emitter_exponent", False) \
                    and self._engine.name == "epanet":
                from .engine import IterativeWNTRSimulatorEngine
                logger.info("管网混合滴头流态指数(PC/非PC),"
                            "EPANET 全局指数无法表达,切换迭代引擎")
                self._engine = IterativeWNTRSimulatorEngine()
                params = self._resolve_precision_params(self._precision)
                if params:
                    self._engine.max_iter = params["max_iter"]
                    self._engine.tolerance = params["tolerance"]
                if progress_callback:
                    self._engine.progress_callback = progress_callback

            # 使用当前引擎运行
            logger.info(f"使用引擎: {self._engine.display_name}")
            wntr_results = self._engine.run(self._wn)

            if progress_callback:
                progress_callback(95, "提取模拟结果...")

            # 提取结果
            result = self._extract_results(wntr_results, duration)
            result.success = True
            result = self._annotate_iterative_result(result)

            if progress_callback:
                progress_callback(100, "完成")

            return result
        
        except Exception as e:
            logger.exception("模拟失败")
            # 含阀门的管网求解失败(如 WNTRSimulator 对 FCV+PDD 的
            # 兼容性问题)→ 阀门降级为等径短管后重跑:
            # 开启阀门≈畅通管,关闭阀门=CLOSED 管;损失 FCV 限流语义
            # 但保证得到物理合理的结果,并在消息中注明
            from wdrip.network import Pipe
            from wdrip.network.links import ValveStatus
            if any(hasattr(l, "valve_type") for l in self.network.links.values()):
                logger.warning("求解失败,尝试将阀门降级为普通管道后重跑")
                try:
                    sub = self.network.sub_network(lambda _l: True)
                    for lid, link in list(sub.links.items()):
                        if not hasattr(link, "valve_type"):
                            continue
                        closed = (getattr(link, "status", None) == ValveStatus.CLOSED)
                        sub.links[lid] = Pipe(
                            lid, link.from_node, link.to_node,
                            length=1.0,
                            diameter=link.diameter or 110.0,
                            roughness=130.0,
                            minor_loss=getattr(link, "minor_loss", 0.0) or 0.0,
                            status="CLOSED" if closed else "OPEN",
                            pipe_type="mainline")
                    sim2 = DripSimulation(sub, precision=self._precision)
                    result = sim2.run(duration=duration, timestep=timestep)
                    if result.success:
                        result.message += " [注意: 阀门已降级为普通管道(限流语义未参与计算)]"
                        return result
                except Exception as e2:
                    logger.exception("阀门降级重跑也失败: %s", e2)

            # EPANET 引擎失败时自动回退到迭代引擎
            if self._engine.name == "epanet":
                from .engine import IterativeWNTRSimulatorEngine
                logger.warning(f"EPANET 引擎失败 ({e})，回退到迭代求解器")
                try:
                    self._engine = IterativeWNTRSimulatorEngine()
                    params = self._resolve_precision_params(self._precision)
                    if params:
                        self._engine.max_iter = params["max_iter"]
                        self._engine.tolerance = params["tolerance"]
                    # 注入进度回调，否则迭代引擎不会上报迭代进度
                    if progress_callback:
                        self._engine.progress_callback = progress_callback
                    wntr_results = self._engine.run(self._wn)
                    result = self._extract_results(wntr_results, duration)
                    result.success = True
                    result = self._annotate_iterative_result(result)
                    return result
                except Exception as e2:
                    logger.exception("迭代引擎也失败")
                    return SimulationResult(
                        success=False,
                        message=f"模拟失败: {e2}"
                    )
            return SimulationResult(
                success=False,
                message=f"模拟失败: {e}"
            )
    
    def run_water_quality(self, duration: int = 7200, timestep: int = 3600) -> 'SimulationResult':
        """运行水质（水肥）模拟
        
        Args:
            duration: 模拟时长（seconds）
            timestep: 报告时间步长（seconds）
            
        Returns:
            含水质结果的模拟结果
        """
        err = self._validate_source_heads()
        if err:
            return SimulationResult(success=False, message=f"输入错误: {err}")

        try:
            import wntr
        except ImportError:
            return SimulationResult(success=False, message="WNTR 未安装")
        
        try:
            self._wn = self._build_wntr_model()
            self._wn.options.time.duration = duration
            self._wn.options.time.report_timestep = timestep
            
            # 设置水质模拟
            self._wn.options.quality.parameter = "CHEMICAL"
            self._wn.options.quality.trace_node = None
            
            # 为水源节点设置水质边界条件
            for nid, node in self.network.nodes.items():
                if hasattr(node, "water_quality") and node.water_quality > 0:
                    wntr_node = self._wn.get_node(nid)
                    if wntr_node:
                        wntr_node.initial_quality = node.water_quality
            
            self._sim = wntr.sim.WNTRSimulator(self._wn)
            wntr_results = self._sim.run_sim()
            
            result = self._extract_results(wntr_results, duration)
            # 提取水质结果
            if 'quality' in wntr_results.node:
                for nid in self.network.nodes:
                    arr = wntr_results.node['quality'].loc[:, nid].values
                    result.node_quality[nid] = arr
            
            result.success = True
            result.message = "水肥模拟成功"
            return result
        
        except Exception as e:
            logger.exception("水质模拟失败")
            return SimulationResult(success=False, message=f"水质模拟失败: {e}")
    
    # ---- 结果提取 ----
    
    def _extract_results(self, wntr_results, duration: int) -> 'SimulationResult':
        """从 WNTR 结果提取滴灌专用结果"""
        result = SimulationResult(duration_seconds=duration)
        
        # 时间步 — EpanetSimulator 结果没有 .time 属性，从 DataFrame index 提取
        if hasattr(wntr_results, 'time'):
            result.time_steps = np.array(wntr_results.time)
        else:
            try:
                # 从任意节点或管段数据的 index 获取时间序列
                sample_df = next(iter(wntr_results.node.values()))
                result.time_steps = np.array(sample_df.index)
            except (StopIteration, AttributeError):
                result.time_steps = np.array([0])
        
        # 节点压力
        for nid, node in self.network.nodes.items():
            try:
                arr = wntr_results.node['pressure'].loc[:, nid].values
                result.node_pressure[nid] = arr
            except (KeyError, AttributeError):
                pass
        
        # 节点流量（用水量）
        for nid, node in self.network.nodes.items():
            try:
                arr = wntr_results.node['demand'].loc[:, nid].values
                result.node_demand[nid] = arr
            except (KeyError, AttributeError):
                pass
        
        # 管段流量
        for lid, link in self.network.links.items():
            try:
                arr = wntr_results.link['flowrate'].loc[:, lid].values
                result.link_flow[lid] = arr
            except (KeyError, AttributeError):
                pass
        
        # 管段流速
        for lid, link in self.network.links.items():
            try:
                arr = wntr_results.link['velocity'].loc[:, lid].values
                result.link_velocity[lid] = arr
            except (KeyError, AttributeError):
                pass
        
        # 滴头流量（从压力手动计算，WNTRSimulator 不自动计算 emitter flow）
        for nid, node in self.network.nodes.items():
            if hasattr(node, "emitter_k") and node.emitter_k > 0:
                pressure_arr = result.node_pressure.get(nid)
                if pressure_arr is not None and len(pressure_arr) > 0:
                    # q (L/h) = k * max(P, 0)^x  （k 单位 L/h, P 单位 m）
                    # 统一公式，与迭代引擎(IterativeWNTRSimulatorEngine)一致：
                    # PC 滴头(x≈0.05)在工作压力下 P^x≈1 结果近似额定值，
                    # 压力为 0 时正确归零——原先恒报 k 会虚报无压滴头流量
                    flow_arr = node.emitter_k * (
                        np.maximum(pressure_arr, 0) ** node.emitter_x)
                    result.emitter_flow[nid] = flow_arr
        
        return result
