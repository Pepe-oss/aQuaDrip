# -*- coding: utf-8 -*-
"""ZonePlannerIO — 分区规划器的输入准备与结果回投（主线程，QGIS 相关）

输入：
  - 田块多边形（aqd_fields 或任意多边形层）→ 米制分析网格 PriorityGrid
  - 优先度：栅格图层（GDAL 最近邻重采样到分析网格；无 GDAL 时逐格采样）/
    多边形图层 + 整数字段（格元中心落多边形）/ 不指定（全区均匀 P=1）
  - 水源：aqd_nodes 的 source 要素（位置换算到网格局部坐标；水头；可供流量）
输出：
  - 规划分区的局部坐标（米）→ 图层 CRS 几何

坐标系约定（与 wdrip.zoning.PriorityGrid 一致）：网格原点取田块包络盒
左上角，行号向下增大，格元 (r, c) 中心位于
x = (c + 0.5)·cell，y = −(r + 0.5)·cell；地图坐标 = 局部坐标 + 原点。
"""

import math
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
from qgis.PyQt.QtWidgets import QApplication
from qgis.core import (QgsCoordinateTransform, QgsFeature, QgsGeometry,
                       QgsPointXY, QgsProject, QgsRasterLayer, QgsRectangle,
                       QgsSpatialIndex, QgsVectorLayer, QgsWkbTypes)

MAX_SAMPLE_CELLS = 400000          # 逐格采样（无 GDAL 回退路径）的格元上限


def _tr(msg: str) -> str:
    return QApplication.translate("ZonePlannerIO", msg)


# ---------------------------------------------------------------- #
# 分析网格
# ---------------------------------------------------------------- #
def build_grid(field_geom: QgsGeometry, cell_m: float) -> Tuple[object, dict]:
    """田块多边形（米制）→ 分析网格。返回 (PriorityGrid, 元信息 dict)。"""
    from wdrip.zoning import PriorityGrid
    if field_geom is None or field_geom.isNull() or field_geom.isEmpty():
        raise ValueError(_tr("田块几何为空"))
    if not (0 < cell_m <= 100):
        raise ValueError(_tr("分析分辨率须在 (0, 100] m 内"))
    geom = QgsGeometry(field_geom)
    if not geom.isGeosValid():
        fixed = geom.makeValid()
        if fixed is None or fixed.isEmpty():
            raise ValueError(_tr("田块几何无效，无法建立分析网格"))
        geom = fixed
    bb = geom.boundingBox()
    nx = max(1, int(math.ceil(bb.width() / cell_m - 1e-9)))
    ny = max(1, int(math.ceil(bb.height() / cell_m - 1e-9)))
    if nx * ny > 4_000_000:
        raise ValueError(_tr("分析网格过大（{0} × {1} 格），请调大分析分辨率").format(ny, nx))
    x0, y_top = bb.xMinimum(), bb.yMaximum()
    mask = np.zeros((ny, nx), bool)
    pad = cell_m
    for r in range(ny):
        y = y_top - (r + 0.5) * cell_m
        if y < bb.yMinimum() - 1e-9:
            break
        line = QgsGeometry.fromPolylineXY([QgsPointXY(bb.xMinimum() - pad, y),
                                           QgsPointXY(bb.xMaximum() + pad, y)])
        inter = line.intersection(geom)
        if inter is None or inter.isEmpty() or inter.isNull():
            continue
        if inter.type() != QgsWkbTypes.LineGeometry:
            continue
        parts = inter.asMultiPolyline() if inter.isMultipart() else [inter.asPolyline()]
        for part in parts:
            if len(part) < 2:
                continue
            xs = [p.x() for p in part]
            c_lo = max(int(math.ceil((min(xs) - x0) / cell_m - 0.5 - 1e-9)), 0)
            c_hi = min(int(math.floor((max(xs) - x0) / cell_m - 0.5 + 1e-9)), nx - 1)
            if c_hi >= c_lo:
                mask[r, c_lo:c_hi + 1] = True
    if not mask.any():
        raise ValueError(_tr("田块太小，分析分辨率下没有任何格元"))
    prio = np.where(mask, 1, 0).astype(np.int16)
    grid = PriorityGrid(mask, prio, float(cell_m), origin_x=x0, origin_y=y_top)
    meta = dict(nx=nx, ny=ny, origin=(x0, y_top),
                area_m2=float(mask.sum()) * cell_m * cell_m)
    return grid, meta


def _cell_centers_map(grid, rows, cols):
    """格元中心的地图坐标（米制 CRS）"""
    x = grid.origin_x + (cols + 0.5) * grid.cell_m
    y = grid.origin_y - (rows + 0.5) * grid.cell_m
    return x, y


# ---------------------------------------------------------------- #
# 优先度
# ---------------------------------------------------------------- #
def _class_values(vals: np.ndarray) -> np.ndarray:
    """栅格值 → 正整数类标签：≤ 0 / NaN 视为未分配（0），其余四舍五入。"""
    v = np.asarray(vals, float)
    out = np.where(np.isfinite(v) & (v > 0), np.rint(v), 0)
    return np.clip(out, 0, 32000).astype(np.int16)


def priority_from_raster(grid, metric_crs, raster_layer, band: int = 1,
                         progress: Optional[Callable[[float, str], None]] = None
                         ) -> Tuple[np.ndarray, str]:
    """栅格 → 分析网格上的优先度类标签。返回 (int16 数组, 所用方法)。"""
    from .metric_crs import make_transform
    mask = grid.mask
    try:
        prio = _warp_raster(grid, metric_crs, raster_layer, band)
        if prio is not None:
            return np.where(mask, prio, 0), "gdal"
    except Exception:
        pass
    # 回退：逐格采样
    n = int(mask.sum())
    if n > MAX_SAMPLE_CELLS:
        raise ValueError(_tr("栅格重采样不可用，且格元数（{0}）超过逐格采样上限；"
                             "请调大分析分辨率").format(n))
    provider = raster_layer.dataProvider()
    xform = make_transform(metric_crs, raster_layer.crs())
    rows, cols = np.nonzero(mask)
    xs, ys = _cell_centers_map(grid, rows, cols)
    prio = np.zeros(mask.shape, np.int16)
    done = 0
    for r, c, x, y in zip(rows, cols, xs, ys):
        val, ok = provider.sample(xform.transform(QgsPointXY(float(x), float(y))), band)
        if ok and val is not None and val == val:
            prio[r, c] = val
        done += 1
        if progress is not None and done % 2000 == 0:
            progress(done / n, _tr("采样优先度栅格"))
    return np.where(mask, _class_values(prio), 0), "sample"


def _warp_raster(grid, metric_crs, raster_layer, band: int) -> Optional[np.ndarray]:
    """GDAL 最近邻重采样到分析网格；不可用时返回 None。"""
    from osgeo import gdal
    gdal.UseExceptions()
    src = (raster_layer.source() or "").split("|")[0].strip('"')
    if not src:
        return None
    ny, nx = grid.mask.shape
    bounds = [grid.origin_x, grid.origin_y - ny * grid.cell_m,
              grid.origin_x + nx * grid.cell_m, grid.origin_y]
    ds = gdal.Warp("", src, format="MEM", outputBounds=bounds, width=nx, height=ny,
                   dstSRS=metric_crs.toWkt(), resampleAlg="near",
                   outputType=gdal.GDT_Float64)
    if ds is None:
        return None
    if ds.RasterCount < band:
        raise ValueError(_tr("优先度栅格没有第 {0} 波段").format(band))
    arr = ds.GetRasterBand(band).ReadAsArray()      # 源栅格未覆盖处为 0
    ds = None
    if arr.shape != (ny, nx):
        arr = np.asarray(arr).reshape(ny, nx)
    return _class_values(arr)


def priority_from_polygons(grid, metric_crs, layer: QgsVectorLayer, field_name: str,
                           progress: Optional[Callable[[float, str], None]] = None
                           ) -> np.ndarray:
    """多边形图层 + 整数字段 → 格元中心所在多边形的类标签。"""
    if layer.fields().lookupField(field_name) < 0:
        raise ValueError(_tr("优先度图层没有字段「{0}」").format(field_name))
    from .metric_crs import make_transform
    xform = make_transform(metric_crs, layer.crs())
    idx = QgsSpatialIndex()
    feats: List[QgsFeature] = []
    pos: Dict[int, int] = {}            # 要素 id → feats 下标
    for f in layer.getFeatures():
        g = f.geometry()
        if g is None or g.isEmpty() or g.type() != QgsWkbTypes.PolygonGeometry:
            continue
        pos[f.id()] = len(feats)
        idx.addFeature(f)
        feats.append(f)
    if not feats:
        raise ValueError(_tr("优先度图层中没有多边形"))
    rows, cols = np.nonzero(grid.mask)
    xs, ys = _cell_centers_map(grid, rows, cols)
    prio = np.zeros(grid.mask.shape, np.int16)
    n = len(rows)
    for k, (r, c, x, y) in enumerate(zip(rows, cols, xs, ys)):
        pt = xform.transform(QgsPointXY(float(x), float(y)))
        for fid in idx.intersects(QgsRectangle(pt, pt)):
            j = pos[fid]
            g = feats[j].geometry()
            if not g.contains(pt) and g.distance(pt) > 1e-6:
                continue
            try:
                prio[r, c] = int(round(float(feats[j].attribute(field_name))))
            except (TypeError, ValueError):
                prio[r, c] = 0
            break
        if progress is not None and (k + 1) % 4000 == 0:
            progress((k + 1) / n, _tr("栅格化优先度多边形"))
    return np.where((prio > 0) & grid.mask, prio, 0).astype(np.int16)


def apply_priority(grid, prio: np.ndarray) -> None:
    """把优先度写回网格（田块外一律 0）；没有任何格元取到类标签时报错。"""
    p = np.asarray(prio)
    if p.shape != grid.mask.shape:
        raise ValueError(_tr("优先度数组形状与分析网格不一致"))
    grid.priority = np.where(grid.mask, np.clip(p, 0, 32000), 0).astype(np.int16)
    if not (grid.priority > 0).any():
        raise ValueError(_tr("优先度图层与田块没有重叠：没有任何格元取到类标签（> 0）"))


# ---------------------------------------------------------------- #
# 水源
# ---------------------------------------------------------------- #
def read_source(nodes_layer: Optional[QgsVectorLayer], metric_crs,
                origin: Tuple[float, float]) -> dict:
    """aqd_nodes 的 source 要素 → 局部坐标 / 水头 / 可供流量。

    选中多个水源时取选中的第一个，否则取图层中第一个；没有水源报错。
    """
    if nodes_layer is None:
        raise ValueError(_tr("未找到 aqd_nodes 图层，请先初始化图层"))
    sources = [f for f in nodes_layer.getFeatures()
               if str(f.attribute("node_type") or "") == "source"]
    if not sources:
        raise ValueError(_tr("项目中没有水源节点，请先添加水源"))
    selected_ids = set(nodes_layer.selectedFeatureIds())
    pick = next((f for f in sources if f.id() in selected_ids), sources[0])
    pt = pick.geometry().asPoint()
    crs = nodes_layer.crs() if nodes_layer.crs().isValid() else QgsProject.instance().crs()
    if crs.isValid() and metric_crs.isValid() and crs != metric_crs:
        pt = QgsCoordinateTransform(crs, metric_crs, QgsProject.instance()).transform(pt)
    head = pick.attribute("head")
    flow = pick.attribute("available_flow")

    def _f(v):
        try:
            return float(v) if v is not None and v != "" else 0.0
        except (TypeError, ValueError):
            return 0.0

    return dict(x=pt.x() - origin[0], y=pt.y() - origin[1], fid=pick.id(),
                head=_f(head), flow_m3s=_f(flow))


# ---------------------------------------------------------------- #
# 结果几何
# ---------------------------------------------------------------- #
def zone_geometry(points_local: List[Tuple[float, float]], origin: Tuple[float, float],
                  back_xform: Optional[QgsCoordinateTransform]) -> QgsGeometry:
    """局部坐标多边形 → 图层 CRS 的 QgsGeometry。"""
    ring = [QgsPointXY(origin[0] + x, origin[1] + y) for x, y in points_local]
    if ring and ring[0] != ring[-1]:
        ring.append(ring[0])
    geom = QgsGeometry.fromPolygonXY([ring])
    if back_xform is not None:
        g = QgsGeometry(geom)
        g.transform(back_xform)
        return g
    return geom


def line_geometry(points_local: List[Tuple[float, float]], origin: Tuple[float, float],
                  back_xform: Optional[QgsCoordinateTransform]) -> QgsGeometry:
    """局部坐标折线 → 图层 CRS 的 QgsGeometry。"""
    pts = [QgsPointXY(origin[0] + x, origin[1] + y) for x, y in points_local]
    geom = QgsGeometry.fromPolylineXY(pts)
    if back_xform is not None:
        g = QgsGeometry(geom)
        g.transform(back_xform)
        return g
    return geom


def suggest_zone_cap_m2(spec, flow_cap_lph: float) -> float:
    """按流量帽与规格估算单区面积帽：全部滴头按额定出流时的分区面积。"""
    from wdrip.zoning import MU
    if not flow_cap_lph or flow_cap_lph <= 0:
        return 6.5 * MU
    area = flow_cap_lph * spec.lateral_spacing * spec.emitter_spacing / spec.emitter_q_lph
    return float(min(max(area, 2.0 * MU), 10.0 * MU))


def raster_layers() -> List[QgsRasterLayer]:
    return [ly for ly in QgsProject.instance().mapLayers().values()
            if isinstance(ly, QgsRasterLayer)]


def polygon_layers() -> List[QgsVectorLayer]:
    out = []
    for ly in QgsProject.instance().mapLayers().values():
        if isinstance(ly, QgsVectorLayer) and ly.geometryType() == QgsWkbTypes.PolygonGeometry:
            out.append(ly)
    return out


def int_fields(layer: QgsVectorLayer) -> List[str]:
    """图层中的整数字段名（可作优先度类标签）。"""
    from qgis.PyQt.QtCore import QVariant
    names = []
    for f in layer.fields():
        if f.type() in (QVariant.Int, QVariant.LongLong):
            names.append(f.name())
    return names
