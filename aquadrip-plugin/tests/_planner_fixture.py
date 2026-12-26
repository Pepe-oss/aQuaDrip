# -*- coding: utf-8 -*-
"""分区规划测试共用夹具：在临时 GPKG 里建 aQuaDrip 项目并放入一块合成田块。

田块：EPSG:32650 下 200 m × 160 m 的矩形（32000 m² = 48 亩），左下角
(500000, 4200000)；水源在田块正南方 200 m 处。
"""
import os
import shutil
import sqlite3

from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform,
                       QgsFeature, QgsGeometry, QgsPointXY, QgsProject,
                       QgsVectorLayer)

CRS = "EPSG:32650"
X0, Y0 = 500000.0, 4200000.0
W, H = 200.0, 160.0
SOURCE_XY = (X0 + W / 2, Y0 - 200.0)


def make_project(iface, tmp, crs=CRS):
    """新建项目并加入田块 / 水源；返回 {图层 key: QgsVectorLayer}"""
    from tools.layer_setup import LayerSetupAction
    from tools.layer_utils import find_layer
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    gpkg = os.path.join(tmp, "proj.gpkg")
    assert LayerSetupAction(iface).setup_layers(gpkg, target_crs=QgsCoordinateReferenceSystem(crs))
    project = QgsProject.instance()
    project.setCrs(QgsCoordinateReferenceSystem(crs))
    layers = {}
    for key in ("aqd_fields", "aqd_pipes", "aqd_pumps", "aqd_valves", "aqd_nodes",
                "aqd_obs_points", "aqd_zones"):
        ly = find_layer(project, key)
        assert ly is not None, key
        layers[key] = ly

    def add(layer, geom, attrs):
        layer.startEditing()
        f = QgsFeature(layer.fields())
        f.setGeometry(geom)
        for k, v in attrs.items():
            if layer.fields().lookupField(k) >= 0:
                f.setAttribute(k, v)
        layer.addFeature(f)
        assert layer.commitChanges(), layer.commitErrors()
        return f

    # 田块坐标 → 目标 CRS（经纬度项目走真实坐标变换）
    if crs == CRS:
        tf = lambda x, y: QgsPointXY(x, y)
    else:
        xform = QgsCoordinateTransform(QgsCoordinateReferenceSystem(CRS),
                                       QgsCoordinateReferenceSystem(crs),
                                       QgsProject.instance())
        tf = xform.transform
    layers["field"] = add(layers["aqd_fields"], QgsGeometry.fromPolygonXY([[
        tf(X0, Y0), tf(X0 + W, Y0), tf(X0 + W, Y0 + H), tf(X0, Y0 + H), tf(X0, Y0)]]),
        {"name": "测试田块", "emitter_spacing": 0.3, "emitter_k": 0.506, "emitter_x": 0.5,
         "row_spacing": 0.3, "tapes_per_ridge": 1})
    sx, sy = tf(*SOURCE_XY)
    layers["source"] = add(layers["aqd_nodes"], QgsGeometry.fromPointXY(QgsPointXY(sx, sy)),
                           {"node_type": "source", "head": 15.0, "available_flow": 0.03})
    layers["gpkg"] = gpkg
    layers["to_layer_xy"] = tf
    return layers


def feature_count(layer, expr=None):
    if expr is None:
        return layer.featureCount()
    return sum(1 for _ in layer.getFeatures(expr))


def table_exists(gpkg, name):
    con = sqlite3.connect(gpkg)
    try:
        row = con.execute("SELECT 1 FROM gpkg_contents WHERE table_name = ?", (name,)).fetchone()
    finally:
        con.close()
    return row is not None


def columns(gpkg, table):
    con = sqlite3.connect(gpkg)
    try:
        return [r[1] for r in con.execute(f'PRAGMA table_info("{table}")')]
    finally:
        con.close()


def make_priority_raster(path, cell=10.0):
    """与田块同范围的整型 GeoTIFF：西半 2、东半 1（EPSG:32650）"""
    import numpy as np
    from osgeo import gdal, osr
    nx, ny = int(W / cell), int(H / cell)
    ds = gdal.GetDriverByName("GTiff").Create(path, nx, ny, 1, gdal.GDT_Int16)
    ds.SetGeoTransform((X0, cell, 0, Y0 + H, 0, -cell))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(32650)
    ds.SetProjection(srs.ExportToWkt())
    arr = np.where(np.arange(nx)[None, :] < nx // 2, 2, 1).astype(np.int16)
    arr = np.repeat(arr, ny, axis=0)              # (ny, nx)
    assert arr.shape == (ny, nx)
    ds.GetRasterBand(1).WriteArray(arr)
    ds.FlushCache()
    ds = None
    return path


def make_priority_polygons():
    """内存多边形层（WGS84）：西半 cls=2、东半 cls=1（坐标由 UTM 正变换得到）"""
    tf = QgsCoordinateTransform(QgsCoordinateReferenceSystem(CRS),
                                QgsCoordinateReferenceSystem("EPSG:4326"),
                                QgsProject.instance())

    def t(x, y):
        return tf.transform(QgsPointXY(x, y))

    lyr = QgsVectorLayer("Polygon?crs=EPSG:4326", "优先度多边形", "memory")
    from qgis.PyQt.QtCore import QMetaType
    from qgis.core import QgsField
    lyr.dataProvider().addAttributes([QgsField("cls", QMetaType.Type.Int)])
    lyr.updateFields()
    feats = []
    for cls, xa, xb in ((2, X0 - 5, X0 + W / 2), (1, X0 + W / 2, X0 + W + 5)):
        f = QgsFeature(lyr.fields())
        f.setGeometry(QgsGeometry.fromPolygonXY([[
            t(xa, Y0 - 5), t(xb, Y0 - 5), t(xb, Y0 + H + 5), t(xa, Y0 + H + 5), t(xa, Y0 - 5)]]))
        f.setAttribute("cls", cls)
        feats.append(f)
    assert lyr.dataProvider().addFeatures(feats), "优先度多边形写入失败"
    lyr.updateExtents()
    QgsProject.instance().addMapLayer(lyr)
    return lyr
