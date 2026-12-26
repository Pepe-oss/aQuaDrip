# -*- coding: utf-8 -*-
"""ZonePlanWriter — 把分区规划结果写入项目图层（主线程）

每个分区写入：
  - aqd_zones：分区多边形 + 规划 / 复核属性（标签 Z001…）
  - aqd_nodes：进水口节点（分区侧）与阀门上游节点
  - aqd_valves：一段 1 m 的开关阀（GATE，开启），zone 标签 = 分区号
  - aqd_pipes：支管（submain，带 zone 标签）；底 / 顶边进水时再加一段竖引水
    管（mainline 类型，带 zone 标签——主管层级只与支管连接、与毛管交叉不连接）
  - aqd_pipes：树状主管各边（mainline，zone = "0" 公共区），几何取内核的避让
    布线折线——绕开各分区的支管 / 竖引水管 / 阀门，拓扑上只在分区阀门上游
    接驳，分区阀门不会被主管旁路

阀门短管、竖引水管、支管的位置都来自内核 PlannedZone.hardware_xy，与主管
布线用的障碍完全一致。「替换上次规划结果」时先删除 origin = planner 的旧要素
（分区、节点、阀门、管道，含按这些分区生成的毛管）。全部写入走
layer_utils.edit_session，出错自动回滚。
"""

from typing import Dict, List, Optional, Tuple

from qgis.PyQt.QtWidgets import QApplication
from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer

from .layer_utils import edit_session, find_layer
from .zone_planner_io import line_geometry, zone_geometry

PLANNER_ORIGIN = "planner"
ROTATION_MIN = 60.0                # 轮灌时长默认值（min）
WRITE_OPTIONS = ("zones", "valves", "submains", "mainline")


def _tr(msg: str) -> str:
    return QApplication.translate("ZonePlanWriter", msg)


def row_direction_of(theta_deg: float) -> float:
    """规划行向 θ → aQuaDrip 毛管方向角（自东逆时针，0~180°）。"""
    return (90.0 + theta_deg) % 180.0


def _set(feat: QgsFeature, name: str, value) -> None:
    """字段存在才写（老项目缺字段时不报错）"""
    if feat.fieldNameIndex(name) >= 0:
        feat.setAttribute(name, value)


def _has_field(layer: QgsVectorLayer, name: str) -> bool:
    return layer is not None and layer.fields().lookupField(name) >= 0


class ZonePlanWriter:
    """分区规划结果写入器"""

    def __init__(self, iface):
        self.iface = iface
        self.project = QgsProject.instance()

    # ---- 图层 ----
    def layers(self) -> Dict[str, Optional[QgsVectorLayer]]:
        return {key: find_layer(self.project, key)
                for key in ("aqd_zones", "aqd_nodes", "aqd_valves", "aqd_pipes")}

    def _require(self, lyrs: dict, keys: Tuple[str, ...]) -> None:
        missing = [k for k in keys if lyrs.get(k) is None]
        if missing:
            raise ValueError(_tr("未找到图层 {0}，请先初始化 / 打开 aQuaDrip 项目").format(", ".join(missing)))

    # ---- 旧结果 ----
    def count_planner_features(self) -> Dict[str, int]:
        """各图层里由规划器写入的要素数"""
        out = {}
        for key, lyr in self.layers().items():
            n = 0
            if lyr is not None and _has_field(lyr, "origin"):
                for f in lyr.getFeatures("\"origin\" = 'planner'"):
                    n += 1
            out[key] = n
        return out

    def count_user_pipes(self) -> Tuple[int, int]:
        """用户自己画的管道 / 阀门数（规划写入前用于确认）"""
        n_pipes = n_valves = 0
        for key in ("aqd_pipes", "aqd_valves"):
            lyr = find_layer(self.project, key)
            if lyr is None:
                continue
            for f in lyr.getFeatures():
                if str(f.attribute("origin") or "") != PLANNER_ORIGIN:
                    if key == "aqd_pipes":
                        n_pipes += 1
                    else:
                        n_valves += 1
        return n_pipes, n_valves

    def clear_previous(self, lyrs: dict) -> Dict[str, int]:
        """删除上次规划写入的要素（含按分区生成的毛管）"""
        removed = {}
        for key, lyr in lyrs.items():
            if lyr is None or not _has_field(lyr, "origin"):
                removed[key] = 0
                continue
            ids = [f.id() for f in lyr.getFeatures("\"origin\" = 'planner'")]
            if ids:
                with edit_session(lyr):
                    lyr.deleteFeatures(ids)
            removed[key] = len(ids)
        return removed

    def next_zone_number(self, lyrs: dict) -> int:
        """下一个可用分区号（接在已有 Z### 之后）"""
        lyr = lyrs.get("aqd_zones")
        n = 0
        if lyr is not None and _has_field(lyr, "zone_id"):
            for f in lyr.getFeatures():
                v = str(f.attribute("zone_id") or "")
                if len(v) > 1 and v[0] == "Z" and v[1:].isdigit():
                    n = max(n, int(v[1:]))
        return n + 1

    # ---- 写入 ----
    def write(self, result, frame: dict, options: Optional[dict] = None) -> dict:
        """把 PlanResult 写入图层。

        frame: {origin: (x0, y0), back_xform: 米制→图层 CRS 变换或 None,
                replace: bool}
        options: {zones, valves, submains, mainline} 各 bool
        """
        from wdrip.zoning import zone_head_demand
        options = dict({k: True for k in WRITE_OPTIONS}, **(options or {}))
        lyrs = self.layers()
        self._require(lyrs, ("aqd_zones", "aqd_pipes", "aqd_nodes", "aqd_valves"))
        origin = frame["origin"]
        back = frame.get("back_xform")
        spec = result.config.spec
        removed = self.clear_previous(lyrs) if frame.get("replace", True) else {}
        # 分区号接在图层里现存的最大分区号之后（替换模式下只剩手动分区）
        start = self.next_zone_number(lyrs)

        h_req, n_short = zone_head_demand(result)
        src_head = result.config.source_head_m

        def geom_line(pts_local):
            return line_geometry(pts_local, origin, back)

        zone_feats: List[QgsFeature] = []
        node_feats: List[QgsFeature] = []
        valve_feats: List[QgsFeature] = []
        pipe_feats: List[QgsFeature] = []
        stubs: List[Tuple[Tuple[float, float], Tuple[float, float]]] = []   # (zup, zin) 局部坐标

        for i, z in enumerate(result.zones):
            num = start + i
            label = f"Z{num:03d}"
            # —— 分区硬件（内核给出的局部坐标线段：支管、阀门短管、竖引水管）——
            hw = z.hardware_xy(spec)
            (sx0, sy0, sx1, sy1) = hw[0]
            zup, zin = (hw[1][0], hw[1][1]), (hw[1][2], hw[1][3])
            riser = hw[2] if len(hw) > 2 else None
            stubs.append((zup, zin))

            # —— 分区多边形 ——
            zf = QgsFeature(lyrs["aqd_zones"].fields())
            zf.setGeometry(zone_geometry(z.polygon_xy, origin, back))
            h_lo = z.h_lo_exact if z.h_lo_exact is not None else z.h_lo
            loss = z.hf_main_mst if z.hf_main_mst is not None else z.hf_main
            _set(zf, "zone_id", label)
            _set(zf, "zone", label)
            _set(zf, "domain", int(z.dom) + 1)
            _set(zf, "priority", int(z.label))
            _set(zf, "theta", float(z.theta))
            _set(zf, "row_direction", row_direction_of(z.theta))
            _set(zf, "inlet", z.inlet)
            _set(zf, "inlet_mode", z.inlet_mode)
            _set(zf, "h_lo", float(z.h_lo))
            _set(zf, "h_lo_exact", None if z.h_lo_exact is None else float(z.h_lo_exact))
            _set(zf, "h_cap", None)
            _set(zf, "eta", float(z.eta))
            _set(zf, "q_lph", float(z.q_lph) if z.q_lph is not None else float(z.q_m3s * 3.6e6))
            _set(zf, "cu", None if z.cu is None or z.cu != z.cu else float(z.cu))
            _set(zf, "area_m2", float(z.area_m2))
            _set(zf, "impurity", float(z.imp))
            _set(zf, "feasible", 1 if h_lo + loss <= src_head + 1e-9 else 0)
            _set(zf, "h_eff_need", float(h_lo + loss))
            _set(zf, "n_emitters", int(z.n_emitters or 0))
            _set(zf, "lateral_spacing", float(spec.lateral_spacing))
            _set(zf, "emitter_spacing", float(spec.emitter_spacing))
            _set(zf, "emitter_k", float(spec.emitter_k_lph))
            _set(zf, "emitter_x", float(spec.emitter_x))
            _set(zf, "lateral_d_mm", float(spec.lateral_d_mm))
            _set(zf, "roughness", float(spec.roughness))
            _set(zf, "submain_d_mm", float(spec.submain_d_mm))
            _set(zf, "cost", float(z.cost))
            _set(zf, "plan_tag", result.tag)
            _set(zf, "origin", PLANNER_ORIGIN)
            zone_feats.append(zf)

            if options["valves"]:
                # —— 阀门：上游节点 → 分区进水口节点，1 m 开关阀 ——
                for pt, ntype in ((zup, "main_junction" if riser else "sub_junction"),
                                  (zin, "sub_junction")):
                    nf = QgsFeature(lyrs["aqd_nodes"].fields())
                    nf.setGeometry(_point_geom(pt, origin, back))
                    _set(nf, "node_type", ntype)
                    _set(nf, "origin", PLANNER_ORIGIN)
                    node_feats.append(nf)
                vf = QgsFeature(lyrs["aqd_valves"].fields())
                vf.setGeometry(geom_line([zup, zin]))
                _set(vf, "valve_type", "GATE")
                _set(vf, "status", "open")
                _set(vf, "diameter", float(spec.submain_d_mm))
                _set(vf, "setting", 0.0)
                _set(vf, "zone", label)
                _set(vf, "rotation_order", num)
                _set(vf, "rotation_duration_min", ROTATION_MIN)
                _set(vf, "origin", PLANNER_ORIGIN)
                valve_feats.append(vf)

            if options["submains"]:
                # —— 支管 ——
                sub = QgsFeature(lyrs["aqd_pipes"].fields())
                sub.setGeometry(geom_line([(sx0, sy0), (sx1, sy1)]))
                _fill_pipe(sub, "submain", spec.submain_d_mm, spec.roughness, label, num, spec)
                pipe_feats.append(sub)
                if riser:
                    # —— 竖引水管（分区边界 → 支管），主管层级：只与支管连接 ——
                    rf = QgsFeature(lyrs["aqd_pipes"].fields())
                    rf.setGeometry(geom_line([(riser[0], riser[1]), (riser[2], riser[3])]))
                    _fill_pipe(rf, "mainline", spec.main_d_mm, spec.roughness, label, num, spec)
                    pipe_feats.append(rf)

        n_blocked = 0
        if options["mainline"] and result.mainline is not None:
            mains, n_blocked = self._mainline_pipes(result, stubs, geom_line, spec)
            pipe_feats.extend(mains)

        added = {}
        for key, feats in (("aqd_zones", zone_feats), ("aqd_nodes", node_feats),
                           ("aqd_valves", valve_feats), ("aqd_pipes", pipe_feats)):
            if not feats:
                added[key] = 0
                continue
            with edit_session(lyrs[key]) as lyr:
                if not lyr.addFeatures(feats):
                    raise RuntimeError(_tr("写入 {0} 失败").format(key))
            added[key] = len(feats)

        if added.get("aqd_pipes"):
            try:
                from .zone_divider import ZoneDivider
                ZoneDivider(self.iface)._apply_zone_renderer()
            except Exception:
                pass
        for key in ("aqd_zones", "aqd_nodes", "aqd_valves", "aqd_pipes"):
            if lyrs.get(key) is not None:
                lyrs[key].triggerRepaint()
        return dict(added=added, removed=removed, start=start,
                    labels=[f"Z{n:03d}" for n in range(start, start + len(result.zones))],
                    h_req=h_req, n_short=n_short, n_blocked=n_blocked)

    def _mainline_pipes(self, result, stubs, geom_line, spec
                        ) -> Tuple[List[QgsFeature], int]:
        """树状主管各边（水源 / 父分区的阀门上游节点 → 子分区的阀门上游节点）。

        几何取内核的避让布线折线（MainlineEdge.path）；未布线的直线边按两端点
        画；整条边都在其他树边上的不画；绕不开的边不画，返回其条数供提示。
        """
        lyrs = self.layers()
        members = result.mainline_members
        if not members:
            return [], 0

        def node_xy(k: int):
            if k == 0:
                return result.source_xy
            return stubs[members[k - 1][0]][0]          # 该进水口对应分区的 zup

        out, blocked = [], 0
        for e in result.mainline.edges:
            if e.blocked:
                blocked += 1
                continue
            if e.path:
                pts = [(float(p[0]), float(p[1])) for p in e.path]
            elif e.path is None:
                pts = [node_xy(e.parent), node_xy(e.child)]
            else:
                continue                                 # 已在已有树边上（三通接出）
            f = QgsFeature(lyrs["aqd_pipes"].fields())
            f.setGeometry(geom_line(pts))
            _fill_pipe(f, "mainline", e.d_mm, spec.roughness, "0", 0, spec)
            out.append(f)
        return out, blocked


def _point_geom(pt_local, origin, back) -> QgsGeometry:
    geom = QgsGeometry.fromPointXY(QgsPointXY(origin[0] + pt_local[0],
                                              origin[1] + pt_local[1]))
    if back is not None:
        g = QgsGeometry(geom)
        g.transform(back)
        return g
    return geom


def _fill_pipe(feat: QgsFeature, pipe_type: str, diameter: float, roughness: float,
               zone: str, zone_id: int, spec) -> None:
    _set(feat, "pipe_type", pipe_type)
    _set(feat, "status", "open")
    _set(feat, "diameter", float(diameter))
    _set(feat, "roughness", float(roughness))
    _set(feat, "material", "PE")
    _set(feat, "zone", zone)
    _set(feat, "zone_id", int(zone_id))
    if pipe_type == "submain":
        _set(feat, "lateral_spacing", float(spec.lateral_spacing))
    _set(feat, "origin", PLANNER_ORIGIN)
