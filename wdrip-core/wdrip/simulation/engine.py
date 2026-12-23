"""模拟引擎策略 — 支持切换不同的求解器"""

from abc import ABC, abstractmethod
import logging
from typing import Optional, TYPE_CHECKING

import numpy as np

from .result import SimulationResult

if TYPE_CHECKING:
    import wntr

logger = logging.getLogger(__name__)

# EPANET toolkit 子进程探测结果缓存（None=未探测）
_EPANET_TOOLKIT_OK: Optional[bool] = None


def _epanet_toolkit_works() -> bool:
    """在子进程中探测 EPANET toolkit 是否可用

    EPANET 库的二进制崩溃（如 macOS 系统升级后 wntr 自带 libepanet
    的兼容性段错误）以 SIGKILL/SIGSEGV 信号而非异常的形式发生，
    进程内 try/except 无法拦截——主进程会被直接杀死。必须用子进程
    探测，崩溃只损失探测本身。结果进程级缓存，只探测一次。

    前置防御：QGIS 内嵌 Python 的 sys.executable 可能指向 QGIS
    主程序（如 /Applications/QGIS.app/Contents/MacOS/QGIS）而非
    Python 解释器——用它跑子进程会拉起一个**新的 QGIS GUI 窗口**
    并阻塞等待其退出。仅当可执行文件确实是 Python 时才探测，
    否则直接回退迭代求解器（表现为无 EPANET，功能不受影响）。
    """
    global _EPANET_TOOLKIT_OK
    if _EPANET_TOOLKIT_OK is not None:
        return _EPANET_TOOLKIT_OK
    import os
    import subprocess
    import sys
    exe = os.path.basename(sys.executable or "").lower()
    if "python" not in exe:
        logger.info(
            f"sys.executable 不是 Python 解释器({sys.executable!r},"
            "可能为 QGIS 主程序)——跳过子进程探测,回退迭代求解器")
        _EPANET_TOOLKIT_OK = False
        return _EPANET_TOOLKIT_OK
    code = "from wntr.epanet.toolkit import ENepanet; ENepanet()"
    try:
        r = subprocess.run([sys.executable, "-c", code],
                           capture_output=True, timeout=60)
        _EPANET_TOOLKIT_OK = (r.returncode == 0)
    except Exception as e:
        logger.info(f"EPANET toolkit 探测异常: {e}")
        _EPANET_TOOLKIT_OK = False
    if not _EPANET_TOOLKIT_OK:
        logger.info("EPANET toolkit 不可用（未安装或二进制崩溃），"
                    "回退 WNTR 迭代求解器")
    return _EPANET_TOOLKIT_OK


class SimulationEngine(ABC):
    """模拟引擎基类"""
    
    name = "base"
    display_name = "Base Engine"
    description = ""
    
    def __init__(self):
        self._wn: Optional['wntr.network.WaterNetworkModel'] = None
    
    @abstractmethod
    def run(self, wn_model) -> SimulationResult:
        ...


class WNTRSimulatorEngine(SimulationEngine):
    """WNTRSimulator — Python 原生求解器
    
    优点: 无需外部依赖，跨平台
    局限: 不支持 emitter_coefficient，忽略滴头引起的沿程损失
    """
    
    name = "wntr"
    display_name = "WNTRSimulator (Python原生)"
    description = "纯 Python 求解器，无需 EPANET 依赖，但不计算滴头沿程损失"
    
    def run(self, wn_model) -> SimulationResult:
        import wntr
        self._wn = wn_model
        # 需求恒定(DDA):本引擎不设滴头需求(全 0),PDD/DDA 结果相同;
        # 且 WNTRSimulator 的 PDD 建模硬性要求 required_pressure > 平滑
        # 宽度(硬编码 0.05),与 required_pressure=1e-6(见 DripSimulation
        # _build_wntr_model)冲突,切 DDA 绕开该限制
        wn_model.options.hydraulic.demand_model = "DDA"
        sim = wntr.sim.WNTRSimulator(wn_model)
        wntr_results = sim.run_sim()
        return wntr_results


class EpanetSimulatorEngine(SimulationEngine):
    """EpanetSimulator — 调用 EPANET C 库
    
    优点: 完全精确，支持 emitter_coefficient，计算沿程损失
    局限: 需要系统安装 EPANET 库
    """
    
    name = "epanet"
    display_name = "EpanetSimulator (EPANET库)"
    description = "调用 EPANET C 库，结果精确，需安装 EPANET"
    
    def run(self, wn_model) -> SimulationResult:
        import tempfile, os, wntr
        self._wn = wn_model
        # WNTR EpanetSimulator 默认把 temp.inp/.bin/.rpt 写到当前目录，
        # 在 macOS QGIS 插件沙箱中当前目录可能只读（Errno 30）。
        # 改为写到系统临时目录。
        tmpdir = tempfile.mkdtemp(prefix='aquadrip_epanet_')
        logger.debug(f"EPANET 临时目录: {tmpdir}")
        try:
            file_prefix = os.path.join(tmpdir, 'temp')
            sim = wntr.sim.EpanetSimulator(wn_model)
            # 显式禁用 hydraulics file 的 load/save，避免在某些环境下
            # EPANET 内部尝试打开 hydraulics 文件失败（Error 305）
            wntr_results = sim.run_sim(file_prefix=file_prefix,
                                       use_hyd=False, save_hyd=False)
        finally:
            # 清理临时文件
            import shutil
            try:
                shutil.rmtree(tmpdir)
            except Exception:
                pass
        return wntr_results


class IterativeWNTRSimulatorEngine(SimulationEngine):
    """迭代式 WNTRSimulator — 通过迭代逼近 emitter 真实流量
    
    在 WNTRSimulator 基础上，通过"设置 demand→求解→修正→再求解"迭代，
    逼近包含沿程损失的正确结果，无需 EPANET 库。

    停止规则（任一满足即停，OR）：
      (1) 主判据 |Σq−Σd| / max(Σd, 1e-12) < rel_tol_total（默认 5e-3）；
      (2) 次级判据 max|q−d| / q_max < rel_tol_max（默认 1e-3）；
      (3) 绝对下限 max|q−d| < tolerance（默认 1e-10 m³/s）。
    Σd=0 时用 1e-12 分母，只有 Σq=0 才满足主判据。
    达到 k=k_max 仍未满足上述判据时，converged=False、stopping_reason='max_iter'，
    仅作为终止，不视为收敛。
    """
    
    name = "iterative"
    display_name = "WNTR迭代求解器"
    description = "通过迭代逼近 emitter 沿程损失，无需 EPANET，但速度较慢"
    
    def __init__(self, max_iter: int = 25, tolerance: float = 1e-10,
                 rel_tol_total: float = 5e-3, rel_tol_max: float = 1e-3,
                 progress_callback=None):
        super().__init__()
        # 收敛以总流量判据为主(见 run):Σq 相对变化 < 0.5% ≈ 质量平衡
        # 缺口 < 0.5%(DDA 下源流量=Σ施加需求,报告出流=Σ新算 q);
        # 单滴头相对变化 < 0.1% 与绝对下限为兜底。
        # tolerance(m³/s)是绝对下限兜底:1e-10 ≈ 3.6e-7 L/h,数值零变化,
        # 覆盖滴头流量极小的退化场景。旧默认 1e-7 ≈ 0.36 L/h,与单滴头
        # 流量(~2 L/h)同量级——变化还占滴头流量很大比例时就假收敛。
        # max_iter=25:总流量判据下典型田块 5~6 轮收敛,预算充裕。
        self.max_iter = max_iter
        self.tolerance = tolerance
        # 可配置收敛阈值:主判据(总流量/质量平衡缺口)与单滴头兜底判据。
        # 默认 5e-3 / 1e-3 与旧行为一致;对照/验证时可收紧到 1e-9 / 1e-12。
        self.rel_tol_total = rel_tol_total
        self.rel_tol_max = rel_tol_max
        self.converged = False
        self.iterations = 0
        self.stopping_reason = None
        self.last_rel_total = None
        self.last_max_change = None
        self.last_max_ratio = None
        # 可选进度回调: callback(percent: int, message: str)
        self.progress_callback = progress_callback
    
    def run(self, wn_model) -> SimulationResult:
        import wntr
        self._wn = wn_model
        # 迭代引擎把 q=kP^x 写进 base_demand 后求解,需要需求恒定(DDA):
        # PDD 会按压力缩放需求(P<required_pressure 时),与不动点假设
        # 冲突——原 required_pressure=0.1 m 时,P<0.1 m 的低压滴头
        # (实测可占全网 25%)需求被缩放,求解器所用流量与 q=kP^x 对不上。
        # 且 WNTRSimulator 的 PDD 建模硬性要求 required_pressure > 平滑
        # 宽度(硬编码 0.05),阈值无法压到物理压力范围之下,故切 DDA。
        wn_model.options.hydraulic.demand_model = "DDA"
        
        # 识别 emitter 节点并记录原始参数
        emitter_nodes = []
        for nid in wn_model.node_name_list:
            node = wn_model.get_node(nid)
            if hasattr(node, 'emitter_coefficient') and node.emitter_coefficient is not None and node.emitter_coefficient > 0:
                emitter_nodes.append({
                    'id': nid,
                    'coeff': node.emitter_coefficient,
                    'exponent': getattr(node, 'emitter_exponent', 0.5),
                })
                # 初始 demand = 0（通过 demand_timeseries_list）
                wn_node_start = wn_model.get_node(nid)
                if wn_node_start and wn_node_start.demand_timeseries_list:
                    wn_node_start.demand_timeseries_list[0].base_value = 0
        
        # prev_flows 记录各滴头当前施加的需求 d(初始 0;阻尼更新见下)。
        # 收敛判据以"施加需求"为基准:DDA 下源流量=Σd,报告出流=Σq,
        # |Σq−Σd|/Σd 即质量平衡缺口,与阻尼系数无关。
        prev_flows = {n['id']: 0.0 for n in emitter_nodes}
        rel_total = float('inf')  # 供未收敛警告使用(循环未执行时也安全)

        for iteration in range(self.max_iter):
            sim = wntr.sim.WNTRSimulator(wn_model)
            wntr_results = sim.run_sim()

            # 从压力计算真实 emitter 流量，更新 base_demand
            max_change = 0
            total_q = 0.0    # 本轮新算出流 Σq
            max_q = 0.0      # 全网最大单滴头出流
            # 本轮求解实际施加的总需求 Σd(prev_flows 更新前捕获)
            total_demand = sum(prev_flows.values())
            for n in emitter_nodes:
                try:
                    # 用 iloc[0] 取首个时间步：WNTR 1.5 在同一模型上重复
                    # run_sim() 时结果时间戳会推进（0→3600→7200…），
                    # loc[0] 只在首次求解有效，后续会 KeyError 误判 p=0
                    p = float(wntr_results.node['pressure'][n['id']].iloc[0])
                except (KeyError, IndexError):
                    p = 0

                if p > 0:
                    # 流量 = coeff × P^exponent (WNTR 单位 m³/s)
                    q_cms = n['coeff'] * (p ** n['exponent'])
                else:
                    q_cms = 0

                # 残差 = 新算出流 − 本轮施加需求(单滴头质量缺口)
                change = abs(q_cms - prev_flows[n['id']])
                max_change = max(max_change, change)
                total_q += q_cms
                max_q = max(max_q, q_cms)
                # WNTR 1.x: base_demand 是只读属性，通过 demand_timeseries_list 修改
                # 欠松弛(阻尼系数 0.5):需求 = 旧需求与新算流量的均值。
                # 直接写新值在刚性管网上定点迭代易在上下界间振荡,阻尼
                # 使其单调逼近。
                # 干节点投影:P≤0 时出流必为 0,需求立即清零退出需求集
                # (阻尼均值会给干节点留半截需求,物理上不成立且拖慢
                # 脱水支路的收敛);压力回升后按阻尼正常重新进入,
                # 通常几轮即稳定
                if p <= 0:
                    d_new = 0.0
                else:
                    d_new = 0.5 * prev_flows[n['id']] + 0.5 * q_cms
                prev_flows[n['id']] = d_new
                wn_node = wn_model.get_node(n['id'])
                if wn_node and wn_node.demand_timeseries_list:
                    wn_node.demand_timeseries_list[0].base_value = d_new

            # 总流量判据(主判据):Σq 对上本轮施加需求 Σd——DDA 下求解器
            # 强制源流量 = Σd,报告出流是 Σq,故 rel_total 直接等于质量
            # 平衡缺口(阻尼下 d≠q,必须按此口径测;若比两轮原始出流,
            # 阻尼会让出流序列"看似不变"而假收敛)——审稿要报的数
            rel_total = abs(total_q - total_demand) / max(total_demand, 1e-12)
            q_scale = max(max_q, 1e-9)
            self.last_rel_total = rel_total
            self.last_max_change = max_change
            self.last_max_ratio = max_change / q_scale

            logger.debug(f"  迭代{iteration+1}: max_change={max_change:.3e} "
                         f"rel_total={rel_total:.3e}")
            if self.progress_callback:
                pct = int((iteration + 1) / self.max_iter * 100)
                self.progress_callback(pct, f"迭代 {iteration+1}/{self.max_iter}")
            if rel_total < self.rel_tol_total:
                # 总流量缺口(即质量平衡缺口)低于阈值
                self.converged = True
                self.iterations = iteration + 1
                self.stopping_reason = "mass_balance"
                logger.info(f"  迭代求解器第{iteration+1}轮收敛 "
                            f"(总流量缺口 {rel_total:.2e})")
                break
            # 单滴头判据(兜底):最大单滴头缺口 |q−d| / 全网最大滴头出流
            # < 0.1% 即收敛。绝对值判据与滴头流量量级耦合(单滴头 ~2 L/h
            # ≈ 5.6e-7 m³/s,旧 tolerance 1e-7 m³/s ≈ 整个滴头流量),小
            # 流量田块会假收敛。1e-9 下限防全 0 流量除零;
            # tolerance 作绝对下限兜底(数值零变化),保留参数语义不破坏 API
            if max_change / q_scale < self.rel_tol_max:
                self.converged = True
                self.iterations = iteration + 1
                self.stopping_reason = "max_emitter_relative"
                logger.info(f"  迭代求解器第{iteration+1}轮收敛 "
                            f"(单滴头缺口 {max_change / q_scale:.2e})")
                break
            if max_change < self.tolerance:
                self.converged = True
                self.iterations = iteration + 1
                self.stopping_reason = "absolute_floor"
                logger.info(f"  迭代求解器第{iteration+1}轮收敛 "
                            f"(单滴头绝对残差 {max_change:.2e} m³/s)")
                break
        
        if not self.converged:
            self.iterations = self.max_iter
            self.stopping_reason = "max_iter"
            logger.warning(f"  迭代求解器达到最大迭代次数 {self.max_iter} 仍未收敛 "
                           f"(总流量缺口 {rel_total:.2e});结果按未收敛返回")

        # 最终结果
        sim = wntr.sim.WNTRSimulator(wn_model)
        wntr_results = sim.run_sim()

        # 结果校验:部分阀门拓扑(如 FCV+PDD 组合)下 WNTRSimulator
        # 可能静默返回空结果——显式报错,交由上层降级重试,
        # 而不是以"成功"状态输出空/NaN 结果误导用户
        try:
            pdf = wntr_results.node['pressure']
            if pdf is None or len(pdf) == 0 or pdf.isna().all().all():
                raise RuntimeError(
                    "WNTRSimulator 返回了空的压力结果"
                    "(可能与阀门/需求拓扑有关)")
        except KeyError:
            raise RuntimeError("WNTRSimulator 结果中缺少压力数据")
        return wntr_results


def auto_detect_engine() -> SimulationEngine:
    """自动检测可用的最佳引擎

    滴灌场景含 emitter 滴头，WNTRSimulator 会忽略 emitter_coefficient
    （管网静压、不出水），因此 EPANET 库缺失时回退到迭代求解器
    而非 WNTRSimulator。

    检测策略：
    1. 尝试通过 WNTR 内置的 EPANET toolkit 加载库（WNTR pip 安装时自带
       各平台的预编译 libepanet2，无需额外安装）。探测在子进程中进行
       ——二进制崩溃以信号形式发生时主进程不受牵连。
    2. 如果 WNTR 自带库不可用，回退到迭代求解器
    """
    if _epanet_toolkit_works():
        try:
            from wntr.epanet.toolkit import ENepanet
            en = ENepanet()
            if en.ENlib is not None:
                logger.info("检测到 WNTR 内置 EPANET 库，使用 EpanetSimulator")
                return EpanetSimulatorEngine()
        except Exception:
            pass
    logger.info("WNTR 内置 EPANET 库不可用，使用 WNTR 迭代求解器（逼近 emitter 出水）")
    return IterativeWNTRSimulatorEngine()
