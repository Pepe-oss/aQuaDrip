# -*- coding: utf-8 -*-
"""ZoneEvaluator — 分区水力评估（只读，不改项目数据）

对选中的分区多边形（田块 / 规划分区 / 任意多边形层），在米制坐标系下调用
wdrip.zoning.evaluate_zone：枚举全部进口候选，逐个精确求出满足最低滴头
压力的最小进口水头 H_lo、流量帽对应的水头上沿 H_cap、区流量与 CU，
据此判断现有水源水头是否够用、应从哪里进水。

约定：多边形按毛管坐标系理解——毛管竖直（南北向）、支管水平（东西向）。
非凸多边形取凸包求解并标记。

图层 / 要素的读取只在主线程做（prepare_job）；纯数值求解在
ZoneEvaluateWorker（后台线程）做，二者之间只传普通 Python 数据。
"""

import csv
import os
import traceback
from typing import Callable, Dict, List, Optional, Tuple

from qgis.PyQt.QtCore import QObject, pyqtSignal
from qgis.PyQt.QtWidgets import QApplication
from qgis.core import QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer, QgsWkbTypes

# 评估参数默认值（aQuaDrip 常用规格：2 L/h 非压力补偿滴头、Φ16 毛管、C=130）
DEFAULT_PARAMS = dict(
    lateral_spacing=0.3,      # 毛管间距（m）
    emitter_spacing=0.3,      # 滴头间距（m）
    emitter_k=0.506,          # 滴头系数（L/h·m⁻ˣ）
    emitter_x=0.5,            # 流态指数
    lateral_d_mm=16.0,        # 毛管内径
    roughness=130.0,          # Hazen-Williams C
    submain_d_mm=110.0,       # 支管内径（中部进水的竖引水管同径）
    h_min_req=8.0,            # 最不利滴头最低压力（m）
    source_head_m=15.0,       # 水源水头（m）
    flow_cap_lph=0.0,         # 分区流量帽（L/h），0 = 不计算 H_cap
)

PARAM_LABELS = {
    "lateral_spacing": "毛管间距(m)", "emitter_spacing": "滴头间距(m)",
    "emitter_k": "滴头系数 k", "emitter_x": "流态指数 x",
    "lateral_d_mm": "毛管内径(mm)", "roughness": "糙率 C",
    "submain_d_mm": "支管内径(mm)", "h_min_req": "最低滴头压力(m)",
    "source_head_m": "水源水头(m)", "flow_cap_lph": "流量帽(L/h)",
}

# 进口候选 id → 显示名（毛管坐标系：左 = 西端，右 = 东端，底 = 南边界）
INLET_NAMES = {
    "endL": "端部·西", "endR": "端部·东",
    "mid25": "中部·1/4", "mid50": "中部·1/2", "mid75": "中部·3/4",
    "mid50y40": "中部·低支管", "mid50y60": "中部·高支管",
    "ywide": "覆盖导向",
}


def inlet_label(cid: str) -> str:
    return INLET_NAMES.get(cid, cid)


def _tr(msg: str) -> str:
    return QApplication.translate("ZoneEvaluator", msg)


# ---------------------------------------------------------------- #
# 参数
# ---------------------------------------------------------------- #
def spec_from_params(p: dict):
    """评估参数 → ZoneSpec；参数非法时抛 ValueError。"""
    from wdrip.zoning import ZoneSpec
    errs = []
    for key in ("lateral_spacing", "emitter_spacing", "emitter_k",
                "lateral_d_mm", "roughness", "submain_d_mm"):
        v = float(p.get(key) or 0)
        if v <= 0:
            errs.append(f"{PARAM_LABELS.get(key, key)} 必须大于 0")
    if not (0 < float(p.get("emitter_x") or 0) <= 1.5):
        errs.append(f"{PARAM_LABELS['emitter_x']} 必须在 (0, 1.5] 内")
    if errs:
        raise ValueError(_tr("评估参数非法：") + "；".join(errs))
    spec = ZoneSpec.from_aquadrip(
        emitter_k=float(p["emitter_k"]), emitter_x=float(p["emitter_x"]),
        lateral_spacing=float(p["lateral_spacing"]),
        emitter_spacing=float(p["emitter_spacing"]),
        lateral_d_mm=float(p["lateral_d_mm"]),
        submain_d_mm=float(p["submain_d_mm"]),
        main_d_mm=float(p["submain_d_mm"]),
        roughness=float(p["roughness"]))
    bad = spec.validate()
    if bad:
        raise ValueError(_tr("评估参数非法：") + "；".join(bad))
    return spec


def _num(feat: QgsFeature, name: str, default=None):
    """读数值字段；字段不存在 / NULL / 非数值时返回 default。"""
    if feat.fieldNameIndex(name) < 0:
        return default
    v = feat.attribute(name)
    if v is None or v == "":
        return default
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _lateral_spacing_of_field(feat: QgsFeature) -> Optional[float]:
    """田块要素的毛管间距：单带模式 = 垄中心距；多带模式 = 垄中心距 / 每垄带数。"""
    row = _num(feat, "row_spacing")
    if not row or row <= 0:
        return None
    try:
        tpr = int(feat.attribute("tapes_per_ridge") or 1)
    except (TypeError, ValueError):
        tpr = 1
    return row if tpr <= 1 else row / tpr


def params_from_features(feats) -> dict:
    """由选中要素预填评估参数（取第一个带规格信息的要素）。"""
    p = dict(DEFAULT_PARAMS)
    for feat in feats or []:
        got = False
        lat = _num(feat, "lateral_spacing")
        if lat is None:
            lat = _lateral_spacing_of_field(feat)
        if lat and lat > 0:
            p["lateral_spacing"] = lat
            got = True
        for key in ("emitter_spacing", "emitter_k", "emitter_x"):
            v = _num(feat, key)
            if v and v > 0:
                p[key] = v
                got = True
        if got:
            break
    # 水源：取第一个水源节点的水头 / 可供流量
    try:
        from .layer_utils import find_layer
        nodes = find_layer(QgsProject.instance(), "aqd_nodes")
        for feat in (nodes.getFeatures() if nodes is not None else []):
            if str(feat.attribute("node_type") or "") == "source":
                head = _num(feat, "head")
                if head is not None and head > 0:
                    p["source_head_m"] = head
                flow = _num(feat, "available_flow")
                if flow and flow > 0:
                    p["flow_cap_lph"] = round(flow * 3.6e6, 1)
                break
    except Exception:
        pass
    return p


# ---------------------------------------------------------------- #
# 几何
# ---------------------------------------------------------------- #
def polygon_points(geom: QgsGeometry) -> List[Tuple[float, float]]:
    """多边形外环顶点 [(x, y), ...]（多部件时取全部外环）。"""
    if geom is None or geom.isNull() or geom.isEmpty():
        return []
    if geom.type() != QgsWkbTypes.PolygonGeometry:
        return []
    parts = geom.asMultiPolygon() if geom.isMultipart() else [geom.asPolygon()]
    pts: List[Tuple[float, float]] = []
    for part in parts:
        if part:
            for p in part[0]:
                pts.append((p.x(), p.y()))
    return pts


def feature_name(feat: QgsFeature, index: int) -> str:
    for key in ("name", "zone", "zone_id"):
        if feat.fieldNameIndex(key) >= 0:
            v = feat.attribute(key)
            if v not in (None, ""):
                return str(v)
    return f"#{feat.id()}" if index < 0 else _tr("多边形 {0}").format(index + 1)


# ---------------------------------------------------------------- #
# 评估
# ---------------------------------------------------------------- #
def evaluate_job(job: dict, progress: Optional[Callable[[float, str], None]] = None,
                 cancel: Optional[Callable[[], bool]] = None) -> List[dict]:
    """执行评估任务（纯数值，可在后台线程运行）。

    job = {items: [{fid, name, polygon, geom}], spec, h_min_req,
           q_cap_m3s | None, source_head_m}
    返回 [{item, evaluation | error}, ...]，顺序同 items。
    """
    from wdrip.zoning import ZoningCancelled, evaluate_zone
    items = job["items"]
    results: List[dict] = []
    n = max(len(items), 1)
    for i, item in enumerate(items):
        if cancel is not None and cancel():
            raise ZoningCancelled("评估已取消")

        def on_progress(frac: float, msg: str, _i=i, _name=item["name"]):
            if progress is not None:
                progress((_i + frac) / n, f"{_name}：{msg}")

        try:
            ev = evaluate_zone(
                item["polygon"], job["spec"], h_min_req=job["h_min_req"],
                q_cap_m3s=job.get("q_cap_m3s"),
                source_head_m=job.get("source_head_m"),
                progress=on_progress, cancel=cancel)
            results.append(dict(item=item, evaluation=ev, error=None))
        except ZoningCancelled:
            raise
        except Exception as e:  # noqa: BLE001  单个多边形失败不中断整体
            results.append(dict(item=item, evaluation=None, error=f"{e}"))
    return results


class ZoneEvaluator:
    """分区水力评估（只读）"""

    def __init__(self, iface):
        self.iface = iface
        self.project = QgsProject.instance()

    # ---- 输入收集（主线程）----
    def selected_polygons(self):
        """返回 (图层, 要素列表)；不满足条件时弹提示并返回 (None, None)。"""
        layer = self.iface.activeLayer()
        if layer is None or not hasattr(layer, "selectedFeatures"):
            self.iface.messageBar().pushWarning(
                "aQuaDrip", _tr("请先在图层面板选中多边形图层和要素"))
            return None, None
        if not isinstance(layer, QgsVectorLayer) or layer.geometryType() != 2:
            self.iface.messageBar().pushWarning(
                "aQuaDrip", _tr("当前活动图层不是多边形图层（请选中田块 / 分区 / 任意多边形层）"))
            return None, None
        feats = list(layer.selectedFeatures())
        if not feats:
            self.iface.messageBar().pushWarning(
                "aQuaDrip", _tr("请先在地图上选中要评估的多边形（可多选）"))
            return None, None
        return layer, feats

    def prepare_job(self, layer, feats, params: dict) -> dict:
        """主线程：读取几何并投影到米制坐标系，组装后台任务。"""
        from .metric_crs import geom_ref_point, metric_frame, transform_geometry
        spec = spec_from_params(params)
        crs = layer.crs() if layer is not None and layer.crs().isValid() \
            else self.project.crs()
        items = []
        skipped = []
        for i, feat in enumerate(feats):
            geom = QgsGeometry(feat.geometry())
            if geom.isNull() or geom.isEmpty() or geom.type() != QgsWkbTypes.PolygonGeometry:
                skipped.append(feature_name(feat, i))
                continue
            if not geom.isGeosValid():
                fixed = geom.makeValid()
                if fixed is not None and not fixed.isEmpty() \
                        and fixed.type() == QgsWkbTypes.PolygonGeometry:
                    geom = fixed
            ref = geom_ref_point(geom)
            metric, fwd, _back = metric_frame(crs, ref)
            pts = polygon_points(transform_geometry(geom, fwd))
            if len(pts) < 3:
                skipped.append(feature_name(feat, i))
                continue
            items.append(dict(fid=feat.id(), name=feature_name(feat, i),
                              polygon=pts, geom=geom))
        if skipped:
            self.iface.messageBar().pushMessage(
                "aQuaDrip",
                _tr("已跳过 {0} 个无有效面的要素：{1}").format(
                    len(skipped), ", ".join(skipped[:5])),
                level=1, duration=6)
        if not items:
            raise ValueError(_tr("选中的要素中没有可评估的多边形"))
        cap = float(params.get("flow_cap_lph") or 0)
        return dict(items=items, spec=spec,
                    h_min_req=float(params.get("h_min_req") or 8.0),
                    q_cap_m3s=(cap / 3.6e6) if cap > 0 else None,
                    source_head_m=params.get("source_head_m"),
                    crs=crs)

    # ---- 结果展示（主线程）----
    def show_on_map(self, results: List[dict], crs=None):
        """把评估结果写成临时内存图层（分类着色：满足 / 不足 / 无可行进口）。"""
        from qgis.PyQt.QtCore import QVariant
        from qgis.core import (QgsCategorizedSymbolRenderer, QgsField,
                               QgsFillSymbol, QgsPalLayerSettings,
                               QgsRendererCategory, QgsTextFormat,
                               QgsVectorLayerSimpleLabeling)
        name = _tr("分区水力评估")
        for lid, lyr in list(self.project.mapLayers().items()):
            if lyr.name() == name:
                self.project.removeMapLayer(lid)
        crs_id = crs.authid() if crs is not None and crs.isValid() else "EPSG:4326"
        layer = QgsVectorLayer(f"Polygon?crs={crs_id}", name, "memory")
        dp = layer.dataProvider()
        text_cols = ("name", "inlet", "status")
        dp.addAttributes([
            QgsField(nm, QVariant.String if nm in text_cols else QVariant.Double)
            for nm in ("name", "area_m2", "inlet", "h_lo", "cu", "status")])
        layer.updateFields()
        feats_out = []
        for r in results:
            item, ev, err = r["item"], r.get("evaluation"), r.get("error")
            best = ev.best if ev is not None else None
            status = "none" if best is None else (
                "ok" if (ev.source_head_m is None or best.h_lo <= ev.source_head_m)
                else "fail")
            if err:
                status = "error"
            f = QgsFeature(layer.fields())
            f.setGeometry(item["geom"])
            f.setAttributes([
                item["name"],
                float(ev.area_m2) if ev is not None else None,
                inlet_label(best.cid) if best is not None else "",
                float(best.h_lo) if best is not None else None,
                float(best.cu) if (best is not None and best.cu is not None
                                   and best.cu == best.cu) else None,
                status])
            feats_out.append(f)
        dp.addFeatures(feats_out)

        cats = []
        for value, label, color in (
                ("ok", _tr("满足水源水头"), "#66bb6a"),
                ("fail", _tr("水头不足"), "#ef5350"),
                ("none", _tr("无可行进口"), "#ffa726"),
                ("error", _tr("评估失败"), "#9e9e9e")):
            sym = QgsFillSymbol.createSimple({
                "color": color, "outline_color": "#37474f", "outline_width": "0.4"})
            cats.append(QgsRendererCategory(value, sym, label))
        layer.setRenderer(QgsCategorizedSymbolRenderer("status", cats))
        lbl = QgsPalLayerSettings()
        lbl.isExpression = True
        lbl.fieldName = "\"name\" || '  H_lo=' || round(\"h_lo\"*100)/100 || ' m'"
        fmt = QgsTextFormat()
        fmt.setSize(9)
        lbl.setFormat(fmt)
        layer.setLabeling(QgsVectorLayerSimpleLabeling(lbl))
        layer.setLabelsEnabled(True)
        self.project.addMapLayer(layer)
        layer.triggerRepaint()
        return layer


# ---------------------------------------------------------------- #
# 后台 Worker
# ---------------------------------------------------------------- #
def limit_blas_threads():
    """规划 / 评估为小矩阵密集运算，多线程 BLAS 反而变慢；能限制则限制。"""
    try:
        from threadpoolctl import threadpool_limits
        return threadpool_limits(limits=1)
    except Exception:
        return None


class ZoneEvaluateWorker(QObject):
    """后台评估 Worker（必须在 QThread 中运行）"""

    progress_changed = pyqtSignal(int, str)   # (0-100, 描述)
    finished = pyqtSignal(object)              # evaluate_job 的结果列表
    error_occurred = pyqtSignal(str)           # 错误 / 取消消息

    def __init__(self, job: dict, parent=None):
        super().__init__(parent)
        self._job = job
        self._cancelled = False

    def cancel(self):
        """请求取消（在下一个检查点生效）"""
        self._cancelled = True

    def is_cancelled(self) -> bool:
        return self._cancelled

    def run(self):
        """后台执行评估（由 QThread.started 信号触发）"""
        from wdrip.zoning import ZoningCancelled
        _lim = limit_blas_threads()
        try:
            results = evaluate_job(
                self._job,
                progress=lambda f, m: self.progress_changed.emit(int(round(f * 100)), m),
                cancel=self.is_cancelled)
            self.finished.emit(results)
        except ZoningCancelled:
            self.error_occurred.emit(_tr("评估已取消"))
        except Exception as e:
            self.error_occurred.emit(f"{e}\n{traceback.format_exc()}")


# ---------------------------------------------------------------- #
# 导出
# ---------------------------------------------------------------- #
def _fmt(v, nd=1):
    """数值 → 表格 / CSV 文本（None / NaN → 空）"""
    if v is None or v != v:
        return ""
    return f"{v:.{nd}f}"


def write_csv(path: str, results: List[dict]) -> int:
    """把逐进口明细写成 CSV（UTF-8 带 BOM，Excel 可直接打开）。返回行数。"""
    header = [_tr(s) for s in ("名称", "最优", "进水口", "进口候选id", "覆盖率",
                               "H_lo(m)", "H_cap(m)", "流量(L/h)", "CU(%)",
                               "最不利压力(m)", "滴头数", "面积(m²)", "截尾", "错误")]
    rows = []
    for r in results:
        item = r["item"]
        ev, err = r.get("evaluation"), r.get("error")
        if ev is None:
            rows.append([item["name"]] + [""] * 11 + ["", err or ""])
            continue
        best_cid = ev.best.cid if ev.best is not None else None
        for res in ev.inlets:
            rows.append([
                item["name"], "√" if res.cid == best_cid else "",
                inlet_label(res.cid), res.cid,
                _fmt(res.eta, 3), _fmt(res.h_lo, 2), _fmt(res.h_cap, 2),
                _fmt(res.q_lph, 1), _fmt(res.cu, 1), _fmt(res.h_min, 2),
                "" if res.n_emitters is None else res.n_emitters,
                _fmt(ev.area_m2, 1), "√" if res.censored else "", res.error or ""])
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    return len(rows)
