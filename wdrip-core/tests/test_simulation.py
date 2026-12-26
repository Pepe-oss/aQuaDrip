"""Sprint 1.6 — 模拟封装测试"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from wdrip.network import (
    DripNetwork, SourceNode, Junction, EmitterNode,
    Pipe, Pump, Valve, ValveType, ValveStatus,
    FieldInfo, BUILTIN_EMITTERS,
)


class TestDripSimulation(unittest.TestCase):
    """1.6 DripSimulation 集成测试"""
    
    def setUp(self):
        # 构建一个简单管网用于测试
        self.net = DripNetwork("test_sim", field_info=FieldInfo(area=1000))
        
        # 水源
        self.net.add_node(SourceNode("R1", 0, 0, source_type="well", head=30))
        # 节点
        self.net.add_node(Junction("J1", 10, 0, elevation=0))
        self.net.add_node(Junction("J2", 20, 0, elevation=2))
        # 滴头
        self.net.add_node(EmitterNode("E1", 30, 0, elevation=5,
                                       emitter_k=0.506, emitter_x=0.5,
                                       lateral_id="P3"))
        # 管道
        self.net.add_link(Pipe("P1", "R1", "J1", pipe_type="mainline",
                                diameter=50, length=100, roughness=130))
        self.net.add_link(Pipe("P2", "J1", "J2", pipe_type="submain",
                                diameter=40, length=50, roughness=130))
        self.net.add_link(Pipe("P3", "J2", "E1", pipe_type="lateral",
                                diameter=16, length=100, roughness=130))
    
    def test_import(self):
        """验证导入"""
        from wdrip.simulation import DripSimulation
        self.assertIsNotNone(DripSimulation)
    
    def test_build_wntr_model(self):
        """验证 WNTR 模型构建"""
        from wdrip.simulation import DripSimulation
        sim = DripSimulation(self.net)
        wn = sim._build_wntr_model()
        # 验证节点和管道数量
        nodes = list(wn.node_name_list)
        pipes = list(wn.pipe_name_list)
        self.assertEqual(len(nodes), 4)  # R1, J1, J2, E1
        self.assertEqual(len(pipes), 3)  # P1, P2, P3
    
    def test_run_steady_simulation(self):
        """运行稳态模拟"""
        from wdrip.simulation import DripSimulation
        sim = DripSimulation(self.net)
        result = sim.run(duration=0)
        self.assertTrue(result.success, msg=f"模拟失败: {result.message}")
        # 验证结果存在
        self.assertIn("R1", result.node_pressure)
        self.assertIn("P1", result.link_flow)
    
    def test_emitter_flow_extracted(self):
        """验证滴头流量被正确提取"""
        from wdrip.simulation import DripSimulation
        sim = DripSimulation(self.net)
        result = sim.run(duration=0)
        self.assertTrue(result.success)
        # 滴头 E1 应有流量
        if "E1" in result.emitter_flow:
            flow = result.emitter_flow["E1"][0]
            self.assertGreater(flow, 0, "滴头流量应大于 0")
    
    def _new_sim(self, **engine_kwargs):
        from wdrip.simulation import DripSimulation
        from wdrip.simulation.engine import IterativeWNTRSimulatorEngine
        return DripSimulation(self.net, engine=IterativeWNTRSimulatorEngine(**engine_kwargs))

    def test_source_head_zero_is_valid(self):
        """head=0 是有效零表压边界，不再回退为 10 m"""
        from wdrip.simulation import DripSimulation
        self.net.nodes["R1"].head = 0
        sim = DripSimulation(self.net)
        wn = sim._build_wntr_model()
        # R1 高程为 0，head=0 → 总水头 0；旧行为会回退为 10
        self.assertAlmostEqual(wn.get_node("R1").base_head, 0.0)

    def test_source_head_invalid_rejected(self):
        """负值/None/NaN 作为输入错误拒绝，不回退 10 m"""
        for bad in (-1.0, None, float("nan")):
            self.net.nodes["R1"].head = bad
            result = self._new_sim().run(duration=0)
            self.assertFalse(result.success, msg=f"head={bad!r} 应失败")
            self.assertIn("输入错误", result.message)
            self.assertIn("水头", result.message)

    def test_iterative_diagnostics(self):
        result = self._new_sim().run(duration=0)
        self.assertTrue(result.success, msg=result.message)
        self.assertTrue(result.converged, msg=result.message)
        self.assertIsInstance(result.iterations, int)
        self.assertGreaterEqual(result.iterations, 1)
        self.assertLess(result.mass_balance, 5e-3)
        self.assertIsNotNone(result.max_emitter_residual)
        self.assertIsNotNone(result.stopping_residual)
        self.assertIn(result.stopping_reason,
                      ("mass_balance", "max_emitter_relative", "absolute_floor"))
        self.assertIn("迭代", result.message)
        self.assertIn("收敛", result.message)
        self.assertIn("最终质量平衡", result.message)

    def test_iterative_max_iter_is_not_convergence(self):
        result = self._new_sim(max_iter=1).run(duration=0)
        self.assertTrue(result.success, msg=result.message)
        self.assertFalse(result.converged)
        self.assertEqual(result.iterations, 1)
        self.assertEqual(result.stopping_reason, "max_iter")
        self.assertIn("未收敛", result.message)
        self.assertNotIn("模拟成功", result.message)

    @unittest.skip("水质模拟需要额外配置")
    def test_water_quality(self):
        """水质模拟（暂跳）"""
        pass


class TestDripSimulationSimple(unittest.TestCase):
    """极简模拟测试——最小化管网"""
    
    def test_minimal_network(self):
        """最小管网：水源 → 节点 → 滴头"""
        net = DripNetwork("minimal")
        net.add_node(SourceNode("R1", 0, 0, head=20))
        net.add_node(EmitterNode("E1", 10, 0, elevation=0,
                                  emitter_k=0.506, emitter_x=0.5))
        net.add_link(Pipe("P1", "R1", "E1", diameter=20, length=50, roughness=130))
        
        from wdrip.simulation import DripSimulation
        sim = DripSimulation(net)
        result = sim.run(duration=0)
        self.assertTrue(result.success, msg=f"失败: {result.message}")
        # 滴头附近应有压力
        pressure = result.get_pressure_at("E1")
        if pressure is not None:
            self.assertGreater(pressure, 0)


class TestShortSegmentLength(unittest.TestCase):
    """回归测试：短管段(<1 m)长度不得被放大

    旧实现 `length=max(link.length, 1)` 会把滴灌毛管常见的 0.2~0.6 m
    滴头间距强行放大到 1 m，使沿程水头损失被严重高估（间距 0.3 m 时
    放大 3.3 倍）。该缺陷由 Provenzano et al. (2005) 复现时定位。
    """

    def test_short_segment_preserved(self):
        """0.3 m 管段应原样进入 WNTR 模型"""
        from wdrip.simulation import DripSimulation
        net = DripNetwork("short_seg")
        net.add_node(SourceNode("R1", 0, 0, head=20))
        net.add_node(EmitterNode("E1", 0.3, 0, elevation=0,
                                 emitter_k=1.0, emitter_x=0.5))
        net.add_link(Pipe("P1", "R1", "E1", pipe_type="lateral",
                          diameter=16, length=0.3, roughness=130))
        wn = DripSimulation(net).build_wntr_model()
        self.assertAlmostEqual(wn.get_link("P1").length, 0.3, places=9)

    def test_short_segment_head_loss_is_proportional(self):
        """固定流量下压降应与管长成正比（0.3 m vs 1.0 m ≈ 3.33 倍）"""
        from wdrip.simulation import DripSimulation

        demand = 1000.0 / 3600.0 / 1000.0  # 1000 L/h → m³/s

        def head_loss(length):
            net = DripNetwork(f"seg_{length}")
            net.add_node(SourceNode("R1", 0, 0, head=20))
            net.add_node(Junction("J1", length, 0, elevation=0, demand=demand))
            net.add_link(Pipe("P1", "R1", "J1", pipe_type="lateral",
                              diameter=16, length=length, roughness=130))
            res = DripSimulation(net).run(duration=0)
            self.assertTrue(res.success, msg=res.message)
            return 20.0 - float(res.node_pressure["J1"][0])

        loss_short = head_loss(0.3)
        loss_long = head_loss(1.0)
        self.assertGreater(loss_short, 0)
        self.assertAlmostEqual(loss_long / loss_short, 1.0 / 0.3, delta=0.05)


class TestCustomPrecision(unittest.TestCase):
    """custom:N 精度字符串——用户指定最大迭代次数"""

    def test_resolve_custom(self):
        """custom:N 解析:合法范围/非法形式"""
        from wdrip.simulation import DripSimulation
        self.assertEqual(
            DripSimulation._resolve_precision_params("custom:7"),
            {"max_iter": 7, "tolerance": 1e-10})
        # 预设键仍正常
        self.assertEqual(
            DripSimulation._resolve_precision_params("fast")["max_iter"], 15)
        # 非法形式 → None
        for bad in ("custom:abc", "custom:0", "custom:201", "custom:",
                    "custom", "whatever", None):
            self.assertIsNone(
                DripSimulation._resolve_precision_params(bad), msg=str(bad))

    def test_custom_precision_injected(self):
        """custom:N 注入到自动检测的迭代引擎(EPANET 不可用环境)"""
        from wdrip.simulation import DripSimulation
        from wdrip.simulation.engine import IterativeWNTRSimulatorEngine
        net = DripNetwork("custom_prec")
        sim = DripSimulation(net, precision="custom:7")
        if isinstance(sim._engine, IterativeWNTRSimulatorEngine):
            self.assertEqual(sim._engine.max_iter, 7)
            self.assertEqual(sim._engine.tolerance, 1e-10)
        # 无法识别的精度回退 fast(与旧行为一致)
        sim2 = DripSimulation(net, precision="bogus")
        if isinstance(sim2._engine, IterativeWNTRSimulatorEngine):
            self.assertEqual(sim2._engine.max_iter, 15)


class TestGateValve(unittest.TestCase):
    """GATE 开关阀（分区阀门）：开启 = 1 m 畅通短管，关闭 = 关断；调节阀不受影响"""

    def _net(self, link):
        net = DripNetwork("gate")
        net.add_node(SourceNode("R1", 0, 0, head=20))
        net.add_node(Junction("J1", 1, 0))
        net.add_node(Junction("J2", 2, 0))
        net.add_node(EmitterNode("E1", 22, 0, elevation=0,
                                 emitter_k=0.6, emitter_x=0.5, lateral_id="P2"))
        net.add_link(Pipe("P1", "R1", "J1", pipe_type="mainline",
                          diameter=90, length=10, roughness=130))
        net.add_link(link)
        net.add_link(Pipe("P2", "J2", "E1", pipe_type="lateral",
                          diameter=16, length=20, roughness=130))
        return net

    def _run(self, link):
        from wdrip.simulation import DripSimulation
        res = DripSimulation(self._net(link)).run(duration=0)
        self.assertTrue(res.success, msg=res.message)
        return res

    def test_open_gate_equals_plain_short_pipe(self):
        gate = self._run(Valve("V1", "J1", "J2", valve_type=ValveType.GATE,
                               diameter=90))
        pipe = self._run(Pipe("V1", "J1", "J2", pipe_type="submain",
                              diameter=90, length=1, roughness=130))
        for nid in ("J1", "J2", "E1"):
            self.assertAlmostEqual(float(gate.node_pressure[nid][0]),
                                   float(pipe.node_pressure[nid][0]), places=9)
        self.assertAlmostEqual(float(gate.emitter_flow["E1"][0]),
                               float(pipe.emitter_flow["E1"][0]), places=12)
        self.assertGreater(float(gate.emitter_flow["E1"][0]), 0)

    def test_closed_gate_blocks_flow(self):
        """关闭：与其它关闭阀门走同一条关断路径——滴头不出流，上游仍有压"""
        res = self._run(Valve("V1", "J1", "J2", valve_type=ValveType.GATE,
                              status=ValveStatus.CLOSED, diameter=90))
        self.assertEqual(float(res.emitter_flow["E1"][0]), 0.0)
        self.assertLess(abs(float(res.link_flow["P2"][0])), 1e-6)   # 引擎数值残量
        self.assertGreater(float(res.node_pressure["J1"][0]), 19.0)   # 上游仍有压
        # 与关闭的调节阀逐项一致（关断语义与阀门类型无关）
        other = self._run(Valve("V1", "J1", "J2", valve_type=ValveType.PRV,
                                setting=10.0, status=ValveStatus.CLOSED,
                                diameter=90))
        for key in ("node_pressure", "link_flow", "emitter_flow"):
            self.assertEqual(getattr(res, key), getattr(other, key))

    def test_gate_has_no_direction_and_needs_no_setting(self):
        v = Valve("V1", "J1", "J2", valve_type=ValveType.GATE)
        self.assertFalse(v.has_direction)
        self.assertTrue(Valve("V1", "J1", "J2", valve_type=ValveType.PRV,
                              setting=10).has_direction)
        self.assertEqual(ValveType.GATE.value, "GATE")
        self.assertEqual([e for e in self._net(v).validate() if "V1" in e], [])

    def test_prv_unchanged(self):
        res = self._run(Valve("V1", "J1", "J2", valve_type=ValveType.PRV,
                              setting=10.0, diameter=90))
        p_e1 = float(res.node_pressure["E1"][0])
        self.assertTrue(9.5 < p_e1 < 10.1, msg=f"E1 压力 {p_e1}")
        self.assertGreater(float(res.emitter_flow["E1"][0]), 0)
        self.assertGreater(float(res.node_pressure["J1"][0]), 18.0)


if __name__ == "__main__":
    unittest.main()
