# -*- coding: utf-8 -*-
"""在有 WNTR 的解释器里运行分区规划落图后的管网：分区 GATE 阀门开启 / 关闭对比、逐区轮灌。

QGIS 自带的 Python 通常没有 WNTR，所以由测试把 SyncManager 构建的 DripNetwork pickle 后
交给这里（子进程）；当前解释器有 WNTR 时也可以直接 import 后调用。用法：

    python _sim_gate_check.py <net.pkl> <wdrip-core 目录> <阀门 link id,逗号分隔> \\
        <该分区毛管要素 fid,逗号分隔>
    python _sim_gate_check.py --rotation <net.pkl> <wdrip-core 目录>
        # net.pkl 为 (DripNetwork, {阀门 id: dict(zin, q, …)}, 水源水头)

stdout 最后一行为 JSON 结果。sim_python() 供测试挑选装有 WNTR 的解释器。
"""
import json
import os
import pickle
import shutil
import subprocess
import sys


def sim_python():
    """装有 WNTR 的解释器：WDRIP_SIM_PYTHON → 当前解释器 → PATH 上的 python3 / 3.13 / 3.12"""
    tried = []
    for exe in filter(None, [os.environ.get("WDRIP_SIM_PYTHON"), sys.executable,
                             shutil.which("python3"), shutil.which("python3.13"),
                             shutil.which("python3.12")]):
        if exe in tried or not os.path.exists(exe):
            continue
        tried.append(exe)
        env = {k: v for k, v in os.environ.items()
               if k not in ("PYTHONHOME", "PYTHONPATH")}
        r = subprocess.run([exe, "-c", "import wntr"], capture_output=True, env=env, timeout=120)
        if r.returncode == 0:
            return exe
    return None


def run(net, valve_ids, lateral_fids, precision="standard") -> dict:
    import numpy as np
    from wdrip.analysis import UniformityAnalyzer
    from wdrip.network import ValveStatus
    from wdrip.simulation import DripSimulation

    def zone_emitters(network):
        out = []
        for nd in network.nodes.values():
            lid = getattr(nd, "lateral_id", None)
            if lid and lid.startswith("L"):
                base = lid.split("_")[0][1:]
                if base.isdigit() and int(base) in lateral_fids:
                    out.append(nd)
        return out

    res = DripSimulation(net, precision=precision).run(duration=0)
    out = dict(success=bool(res.success), message=res.message)
    if not res.success:
        return out
    valves = [net.links[i] for i in valve_ids if i in net.links]
    ems = zone_emitters(net)
    p = np.array([float(res.node_pressure[e.id][0]) for e in ems])
    q = np.array([float(res.emitter_flow[e.id][0]) for e in ems])      # L/h
    out.update(
        n_emitters=len(ems),
        # 开启的 GATE = 1 m 与支管同径的畅通短管：压差即这段管沿程损失
        valve_drops=[abs(float(res.node_pressure[v.from_node][0]) - float(res.node_pressure[v.to_node][0]))
                     for v in valves],
        h_min=float(p.min()) if len(p) else None,
        cu=float(UniformityAnalyzer.cu(q)) if len(q) else None,
        q_mean=float(q.mean()) if len(q) else None,
        # 水源在 WNTR 里是水库（压力恒 0），用水侧最近的阀门上游节点代表水源侧压力
        up_head=float(min(res.node_pressure[v.from_node][0] for v in valves)) if valves else None,
    )
    if not valves:
        return out
    for v in valves:                                   # 关闭该分区全部阀门
        v.status = ValveStatus.CLOSED
    res2 = DripSimulation(net, precision=precision).run(duration=0)
    out.update(success_closed=bool(res2.success), message_closed=res2.message)
    if res2.success:
        q2 = [float(res2.emitter_flow[e.id][0]) for e in ems if e.id in res2.emitter_flow]
        others = [l for l in net.links.values()
                  if getattr(l, "valve_type", None) is not None and l not in valves
                  and l.to_node in res2.node_pressure]
        out.update(
            closed_max_q=max(q2) if q2 else None,
            closed_up_head=float(min(res2.node_pressure[v.from_node][0] for v in valves)),
            others_min_head=float(min(res2.node_pressure[l.to_node][0] for l in others)) if others else None,
        )
    return out


def rotation_shifts(net, dem, src_head) -> list:
    """逐区轮灌：每次只开一个分区阀门，把该区的设计流量作为进水口需水（m³/s）。

    dem: {阀门 link id: dict(zin=进水口节点 id, q=设计流量, hf=规划器算的该区主管损失, …)}。
    返回每个分区一条记录（dem 的字段 + 阀门上游 / 进水口压力 up / zin、通过阀门的流量 q、
    diff = 水源到阀门上游的损失 − 规划器 hf），失败的带 error。
    """
    from wdrip.network import ValveStatus
    from wdrip.simulation import DripSimulation

    valves = [net.links[k] for k in dem if k in net.links]
    for v in valves:
        v.status = ValveStatus.CLOSED
    for d in dem.values():
        net.nodes[d["zin"]].demand = 0.0
    out = []
    for v in valves:
        v.status = ValveStatus.OPEN
        net.nodes[dem[v.id]["zin"]].demand = dem[v.id]["q"]
        r = DripSimulation(net, precision="standard").run(duration=0)
        rec = dict(dem[v.id], q_zone=dem[v.id]["q"])
        if r.success and v.id in r.link_flow:
            rec.update(up=float(r.node_pressure[v.from_node][0]),
                       zin=float(r.node_pressure[v.to_node][0]),
                       q=float(r.link_flow[v.id][0]),
                       diff=float(src_head - r.node_pressure[v.from_node][0] - dem[v.id].get("hf", 0.0)))
        else:
            rec["error"] = r.message[:200]
        out.append(rec)
        v.status = ValveStatus.CLOSED
        net.nodes[dem[v.id]["zin"]].demand = 0.0
    return out


def main(argv) -> int:
    if argv[1] == "--rotation":
        net_pkl, core = argv[2:4]
        sys.path.insert(0, core)
        with open(net_pkl, "rb") as fh:
            net, dem, src_head = pickle.load(fh)
        print(json.dumps(rotation_shifts(net, dem, src_head), ensure_ascii=False, default=float))
        return 0
    net_pkl, core, valve_ids, lat_fids = argv[1:5]
    sys.path.insert(0, core)
    with open(net_pkl, "rb") as fh:
        net = pickle.load(fh)
    out = run(net, [s for s in valve_ids.split(",") if s],
              {int(s) for s in lat_fids.split(",") if s})
    print(json.dumps(out, ensure_ascii=False, default=float))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
