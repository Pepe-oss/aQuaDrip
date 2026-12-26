"""滴灌管网管道/链路模型

重要：Pump（水泵）和 Valve（阀门）均为 Link 类型（继承自 DripLink），
不是 Node。在 WNTR/EPANET 中它们都是 Link（边），连接两个节点。
在 QGIS 中渲染为 LineString（线要素）。
"""

from abc import ABC
from dataclasses import dataclass
from enum import Enum
from typing import Optional, List, Tuple


class ValveType(Enum):
    """阀门类型（三种有水力调节作用的调节阀 + 开关阀）"""
    PRV = "PRV"             # 减压阀（高压侧→低压侧，设定下游压力）
    FCV = "FCV"             # 流量控制阀（设定流量上限）
    PSV = "PSV"             # 持压阀（维持上游压力）
    GATE = "GATE"           # 开关阀（分区阀门：开启 = 畅通短管，关闭 = 关断）


class ValveStatus(Enum):
    """阀门状态"""
    OPEN = "OPEN"
    CLOSED = "CLOSED"


@dataclass
class DripLink(ABC):
    """管网链路基类
    
    所有 Link 有明确的方向：from_node → to_node。
    Pipe 双向流通，方向仅用于定义拓扑。
    Pump 和 Valve 有方向约束。
    
    Attributes:
        id: 链路唯一标识（如 "P001", "L001", "PU001", "V001"）
        from_node: 起点节点 ID（定义正方向）
        to_node: 终点节点 ID
        description: 描述/备注
        tag: 标签
    """
    id: str
    from_node: str
    to_node: str
    description: str = ""
    tag: str = ""

    @property
    def direction(self) -> str:
        """正方向描述"""
        return f"{self.from_node} \u2192 {self.to_node}"

    def reverse(self):
        """反转方向：交换 from_node 和 to_node"""
        self.from_node, self.to_node = self.to_node, self.from_node


@dataclass
class Pipe(DripLink):
    """管道 — 映射为 WNTR Pipe，双向流通
    
    管道类型由 pipe_type 区分：
    - "mainline": 干管
    - "submain": 支管
    - "lateral": 毛管
    
    毛管（Lateral）特殊说明：
    - from_node：如果没有支管连接则为第一个 EmitterNode，
      有支管交叉连接时为交叉点生成的 Junction
    - to_node：最后一个 EmitterNode（末端）
    - 沿毛管均匀分布的是 EmitterNode（滴头节点）
    - 转换为 WNTR 时展开为多段 Pipe 连接相邻节点
    
    Attributes:
        pipe_type: 管道类型（mainline/submain/lateral）
        diameter: 管径（mm）
        length: 管长（m）
        roughness: 糙率系数（HW 公式默认 130，DW 公式为糙率高度 mm）
        material: 材质（PE/PVC/Steel 等）
        minor_loss: 局部水头损失系数
        status: 状态（OPEN/CLOSED，默认 OPEN）
    """
    pipe_type: str = "mainline"  # mainline / submain / lateral
    diameter: float = 0.0        # mm
    length: float = 0.0          # m
    roughness: float = 130.0     # HW C 值
    material: str = "PE"
    minor_loss: float = 0.0
    status: str = "OPEN"
    max_pressure: float = 0.0    # 最大承压（m 水柱），0=未设置


@dataclass
class Pump(DripLink):
    """水泵 — 映射为 WNTR Pump（Link 类型）
    
    方向约束：
    - from_node = 进水侧（吸入端，suction side）
    - to_node = 出水侧（压出端，discharge side）
    - WNTR 中 Pump 不允许反向流动
    - 用户绘制时：先点击进水端 → 再点击出水端
    
    Attributes:
        pump_type: 水泵类型（centrifugal=离心泵, submersible=潜水泵）
        rated_head: 额定扬程（m）
        rated_flow: 额定流量（m³/h）
        rated_power: 额定功率（kW）
        efficiency: 效率（%，0-100）
        speed: 转速比（VFD 变频控制，默认 1.0）
        curve: Q-H 曲线点集 [(flow, head), ...]
        is_reversible: 是否可反转（默认 False）
    """
    pump_type: str = "centrifugal"
    rated_head: float = 0.0      # m
    rated_flow: float = 0.0      # m³/h
    rated_power: float = 0.0     # kW
    efficiency: float = 0.0      # %
    speed: float = 1.0
    curve: Optional[List[Tuple[float, float]]] = None
    is_reversible: bool = False


@dataclass
class Valve(DripLink):
    """阀门 — 映射为 WNTR Valve（Link 类型）

    方向约束（与 ValveType 枚举一致）：
    - PRV: from_node = 高压侧, to_node = 低压侧，设定下游压力
    - PSV: 维持上游（from_node 侧）压力
    - FCV: 限制流量上限（方向为水流方向）
    - GATE: 开关阀，无方向约束、无设定值；开启时按 1 m 畅通短管参与求解，
      关闭时按关断短管参与求解（分区规划写入的分区阀门即此类型）

    Attributes:
        valve_type: 阀门类型（ValveType 枚举：PRV/FCV/PSV/GATE）
        setting: 设定值（PRV/PSV=压力 m, FCV=流量）
        status: 状态（OPEN/CLOSED）
        diameter: 口径（mm）
        has_direction: 是否有方向约束（三种调节阀为 True，GATE 为 False）
        minor_loss: 局部水头损失系数
    """
    valve_type: ValveType = ValveType.PRV
    setting: float = 0.0
    status: ValveStatus = ValveStatus.OPEN
    diameter: float = 0.0        # mm
    minor_loss: float = 0.0

    @property
    def has_direction(self) -> bool:
        """是否有方向约束（PRV/FCV/PSV 有，GATE 无）"""
        return self.valve_type in (ValveType.PRV, ValveType.FCV, ValveType.PSV)
