# -*- coding: utf-8 -*-
"""米制坐标系工具——把几何投影到米制 CRS 做布局 / 水力计算，结果再转回图层 CRS。

aQuaDrip 项目常以 EPSG:4326（度）建库；所有以米为单位的算法（毛管布局、
分区规划、分区水力评估）都先投影到投影带再计算。图层本身已是米制投影
坐标系时原样使用；地理坐标系按参考点所在 UTM 带投影。
"""

import math

from qgis.core import (Qgis, QgsCoordinateReferenceSystem,
                       QgsCoordinateTransform, QgsGeometry, QgsPointXY,
                       QgsProject, QgsUnitTypes)


def utm_crs_for(lat: float, lon: float) -> QgsCoordinateReferenceSystem:
    """根据经纬度返回对应的 UTM 带 EPSG（北/南半球自动判断）。"""
    zone = int(math.floor((lon + 180) / 6) + 1)
    epsg = 32600 + zone if lat >= 0 else 32700 + zone
    return QgsCoordinateReferenceSystem(f"EPSG:{epsg}")


def _unit_meters():
    units = getattr(Qgis, "DistanceUnit", None)       # QGIS ≥ 3.30
    if units is not None:
        return units.Meters
    return QgsUnitTypes.DistanceUnit.Meters           # QGIS 3.28


def is_metric(crs: QgsCoordinateReferenceSystem) -> bool:
    """CRS 有效、非地理坐标系且地图单位为米。"""
    if crs is None or not crs.isValid() or crs.isGeographic():
        return False
    try:
        return crs.mapUnits() == _unit_meters()
    except Exception:
        return True


def metric_crs_for(crs, ref_point: QgsPointXY) -> QgsCoordinateReferenceSystem:
    """给定图层 CRS 与一个参考点（该 CRS 坐标），返回用于计算的米制 CRS。

    - CRS 无效：按经纬度（度）理解参考点，取其 UTM 带
    - 地理坐标系：取参考点所在 UTM 带
    - 投影坐标系但单位不是米（如英尺）：先转成经纬度再取 UTM 带
    - 米制投影坐标系：原样返回
    """
    if is_metric(crs):
        return crs
    if ref_point is None:
        raise ValueError("缺少参考点，无法确定投影带")
    lat, lon = ref_point.y(), ref_point.x()
    if crs is not None and crs.isValid() and not crs.isGeographic():
        to_wgs = QgsCoordinateTransform(
            crs, QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance())
        ll = to_wgs.transform(ref_point)
        lat, lon = ll.y(), ll.x()
    return utm_crs_for(lat, lon)


def make_transform(src_crs, dst_crs) -> QgsCoordinateTransform:
    """src → dst 坐标变换（经 QGIS 项目变换上下文）。"""
    return QgsCoordinateTransform(src_crs, dst_crs, QgsProject.instance())


def transform_geometry(geom: QgsGeometry, xform: QgsCoordinateTransform) -> QgsGeometry:
    """返回变换后的几何副本（不修改传入几何）。"""
    g = QgsGeometry(geom)
    g.transform(xform)
    return g


def metric_frame(crs, ref_point: QgsPointXY):
    """返回 (米制 CRS, 图层→米制 变换, 米制→图层 变换)。

    图层已是米制坐标系时两个变换仍可用（恒等变换），调用方无需分支。
    """
    metric = metric_crs_for(crs, ref_point)
    return metric, make_transform(crs, metric), make_transform(metric, crs)


def geom_ref_point(geom: QgsGeometry) -> QgsPointXY:
    """几何代表点（用于判断投影带）：质心，失败时退回包络盒中心。"""
    if geom is None or geom.isNull() or geom.isEmpty():
        raise ValueError("几何为空，无法确定投影带")
    try:
        c = geom.centroid()
        if c is not None and not c.isNull():
            return c.asPoint()
    except Exception:
        pass
    bb = geom.boundingBox()
    return QgsPointXY(0.5 * (bb.xMinimum() + bb.xMaximum()),
                      0.5 * (bb.yMinimum() + bb.yMaximum()))
