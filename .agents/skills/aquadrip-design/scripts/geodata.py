# -*- coding: utf-8 -*-
"""geodata — aqd 脚本的矢量 / 栅格读取与 GeoJSON 写出（不依赖 QGIS / GDAL 绑定）。

坐标必须是米制 CRS。插件里经纬度会自动投到 UTM，这里不做投影，直接拒绝并提示
在 QGIS 里导出。支持三种来源：
  - GeoJSON（.geojson / .json）：按 RFC 7946，没有 crs 成员即 WGS84 经纬度
  - GeoPackage（.gpkg）：stdlib sqlite3 读表，自行解析 GPKG 几何 BLOB
    （"GP" 魔数 + 包络 + WKB），CRS 查 gpkg_spatial_ref_sys
  - 栅格（.tif / .tiff / .img …）：需要 rasterio（可选依赖），最近邻采样
"""

import json
import os
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import shapely
from shapely import wkb
from shapely.geometry import mapping, shape
from shapely.geometry.base import BaseGeometry

# 常见地理坐标系（经纬度）EPSG；其余靠 WKT 定义与坐标范围判断
GEOGRAPHIC_EPSG = {4326, 4490, 4258, 4269, 4283, 4019, 4277, 4322, 4230, 4610}
RASTER_EXT = (".tif", ".tiff", ".img", ".dat", ".asc")
METRIC_HINT = ("请在 QGIS 里右键图层 → 导出 → 要素另存为 GeoJSON，CRS 选项目的米制坐标系"
               "（如 CGCS2000 3 度带 / UTM 投影带），或先重投影 GeoPackage。")
_GENERIC_TYPES = ("GEOMETRY", "GEOMCOLLECTION", "UNKNOWN", "")


class CrsRejected(ValueError):
    """坐标系不是米制（消息里带导出提示）"""


class MissingDep(RuntimeError):
    """缺少可选依赖（如 rasterio）"""


@dataclass
class Feat:
    """一个要素：显示名 + 属性表 + shapely 几何"""
    name: str
    properties: dict
    geometry: BaseGeometry


@dataclass
class CRS:
    epsg: Optional[int] = None
    name: str = ""
    definition: str = ""
    ok: bool = True
    why: str = ""


def num(v, default=None) -> Optional[float]:
    """属性值 → float（None / 空串 / 非数值 → default）"""
    if v is None or v == "":
        return default
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------- #
# CRS
# ---------------------------------------------------------------- #
def _epsg_from_name(name: str) -> Optional[int]:
    """'urn:ogc:def:crs:EPSG::32650' / 'EPSG:32650' → 32650；CRS84 → 4326"""
    if not name:
        return None
    up = name.upper()
    if "CRS84" in up:
        return 4326
    m = re.search(r"EPSG\s*[:/]+\s*(?::)?(\d+)\s*$", up)
    return int(m.group(1)) if m else None


def _total_bounds(geoms: Sequence[BaseGeometry]):
    arr = np.array([g.bounds for g in geoms], float)
    return arr[:, 0].min(), arr[:, 1].min(), arr[:, 2].max(), arr[:, 3].max()


def assess_crs(crs: CRS, geoms: Sequence[BaseGeometry]) -> CRS:
    """判断坐标是否米制：已知地理 EPSG、WKT 以 GEOGCS/GEOGCRS 开头、坐标范围像经纬度。"""
    defn = (crs.definition or "").lstrip().upper()
    if crs.epsg in GEOGRAPHIC_EPSG or defn.startswith(("GEOGCS", "GEOGCRS")):
        return CRS(crs.epsg, crs.name, crs.definition, False,
                   f"坐标系是地理坐标系（经纬度，EPSG:{crs.epsg or crs.name}），不能用米制网格分析。{METRIC_HINT}")
    geoms = [g for g in geoms if g is not None and not g.is_empty]
    if geoms:
        minx, miny, maxx, maxy = _total_bounds(geoms)
        if (-180 <= minx and maxx <= 180 and -90 <= miny and maxy <= 90
                and (maxx - minx) < 1.0 and (maxy - miny) < 1.0):
            return CRS(crs.epsg, crs.name, crs.definition, False,
                       f"坐标范围 {maxx - minx:.4f}° × {maxy - miny:.4f}° 像经纬度"
                       f"（EPSG:{crs.epsg or '未声明'}）。{METRIC_HINT}")
    if crs.epsg is None:
        return CRS(None, crs.name, crs.definition, True, "未声明 CRS，按米制坐标处理")
    return CRS(crs.epsg, crs.name, crs.definition, True, "")


def check_metric(feats: Sequence[Feat], crs: CRS) -> CRS:
    a = assess_crs(crs, [f.geometry for f in feats])
    if not a.ok:
        raise CrsRejected(a.why)
    return a


# ---------------------------------------------------------------- #
# 几何工具
# ---------------------------------------------------------------- #
def _flatten(g: BaseGeometry) -> List[BaseGeometry]:
    return list(g.geoms) if hasattr(g, "geoms") else [g]


def valid_polygon(geom: Optional[BaseGeometry]) -> BaseGeometry:
    """无效多边形 → make_valid 并只保留面部分；仍无效则抛 ValueError（同 QgsGeometry.makeValid）。"""
    if geom is None or geom.is_empty:
        raise ValueError("田块几何为空")
    if geom.geom_type not in ("Polygon", "MultiPolygon"):
        raise ValueError(f"几何不是多边形（{geom.geom_type}）")
    if geom.is_valid:
        return geom
    parts = [p for g in _flatten(shapely.make_valid(geom))
             for p in _flatten(g) if p.geom_type == "Polygon"]
    merged = shapely.union_all(parts) if parts else None
    if merged is None or merged.is_empty:
        raise ValueError("田块几何无效，无法建立分析网格")
    return merged


def polygon_parts(geom: BaseGeometry) -> List[BaseGeometry]:
    if geom.geom_type == "MultiPolygon":
        return list(geom.geoms)
    return [geom] if geom.geom_type == "Polygon" else []


def exterior_points(geom: BaseGeometry) -> List[Tuple[float, float]]:
    """各部件外环顶点（去掉闭合点），顺序同插件 polygon_points。"""
    pts: List[Tuple[float, float]] = []
    for part in polygon_parts(geom):
        ring = list(part.exterior.coords)
        if len(ring) > 1 and ring[0] == ring[-1]:
            ring = ring[:-1]
        pts.extend((float(x), float(y)) for x, y in ring)
    return pts


def feature_name(props: dict, idx: int) -> str:
    for key in ("name", "zone", "zone_id"):
        v = props.get(key)
        if v not in (None, ""):
            return str(v)
    return f"要素 {idx + 1}"


# ---------------------------------------------------------------- #
# GeoJSON
# ---------------------------------------------------------------- #
def read_geojson(path: str, kind: Optional[str]) -> Tuple[List[Feat], CRS]:
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    crs = CRS(epsg=_epsg_from_name(((data.get("crs") or {}).get("properties") or {}).get("name", "")))
    if data.get("type") == "FeatureCollection":
        items = data.get("features") or []
    elif data.get("type") == "Feature":
        items = [data]
    else:
        items = [{"type": "Feature", "properties": {}, "geometry": data}]
    feats: List[Feat] = []
    for i, it in enumerate(items):
        try:
            geom = shape(it["geometry"]) if it.get("geometry") else None
        except (KeyError, ValueError, TypeError, AttributeError):
            geom = None
        if geom is None or geom.is_empty or not _kind_ok(geom, kind):
            continue
        props = dict(it.get("properties") or {})
        feats.append(Feat(feature_name(props, i), props, geom))
    return feats, crs


# ---------------------------------------------------------------- #
# GeoPackage
# ---------------------------------------------------------------- #
def _gpkg_geometry(blob) -> Optional[BaseGeometry]:
    """GPKG 几何 BLOB：'GP' 魔数(2) + 版本(1) + 标志(1) + srs_id(4) + 包络 + WKB。"""
    b = bytes(blob)
    if len(b) < 8 or b[:2] != b"GP":
        try:
            return wkb.loads(b)            # 少数工具直接存 WKB
        except Exception:
            return None
    flags = b[3]
    if flags & 0x10:                       # 空几何标志
        return None
    env = (flags >> 1) & 0x07
    off = 8 + {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}.get(env, 0)
    try:
        return wkb.loads(b[off:])
    except Exception:
        return None


def _kind_ok(geom: BaseGeometry, kind: Optional[str]) -> bool:
    if kind == "polygon":
        return geom.geom_type in ("Polygon", "MultiPolygon")
    if kind == "point":
        return geom.geom_type in ("Point", "MultiPoint")
    return True


def _gpkg_connect(path: str) -> sqlite3.Connection:
    """普通连接而非 mode=ro：WAL 模式的库只读打开需要 -wal/-shm 已存在（QGIS 关掉项目后
    它们被清掉，只读连接会报 unable to open database file）。只读查询不会改数据，还能正确
    读到 QGIS 正在写的 WAL 内容。目录不可写时退回 immutable=1（忽略 WAL，仅适合已关闭的项目）。"""
    try:
        return sqlite3.connect(path)
    except sqlite3.OperationalError:
        return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro&immutable=1", uri=True)


def gpkg_layers(path: str, kind: Optional[str] = None) -> List[Tuple[str, str]]:
    con = _gpkg_connect(path)
    try:
        rows = con.execute(
            "SELECT table_name, geometry_type_name FROM gpkg_geometry_columns").fetchall()
    finally:
        con.close()
    if kind == "polygon":
        rows = [r for r in rows if "POLYGON" in (r[1] or "").upper() or (r[1] or "").upper() in _GENERIC_TYPES]
    elif kind == "point":
        rows = [r for r in rows if "POINT" in (r[1] or "").upper() or (r[1] or "").upper() in _GENERIC_TYPES]
    return [(r[0], r[1] or "") for r in rows]


def pick_layer(path: str, layer: Optional[str], kind: Optional[str]) -> str:
    layers = gpkg_layers(path, None if layer else kind)
    names = [n for n, _ in layers]
    if layer:
        if layer not in names:
            raise ValueError(f"GeoPackage 里没有图层「{layer}」，可用：{', '.join(names) or '（无）'}")
        return layer
    if len(layers) == 1:
        return layers[0][0]
    if not layers:
        raise ValueError(f"GeoPackage 里没有{'面' if kind == 'polygon' else '点'}图层")
    raise ValueError(f"GeoPackage 里有多个图层，请在作业文件里指定 layer：{', '.join(names)}")


def read_gpkg(path: str, layer: Optional[str], kind: Optional[str]) -> Tuple[List[Feat], CRS]:
    table = pick_layer(path, layer, kind)
    con = _gpkg_connect(path)
    try:
        geom_col, srs_id = con.execute(
            "SELECT column_name, srs_id FROM gpkg_geometry_columns WHERE table_name = ?",
            (table,)).fetchone()
        crs = CRS()
        try:
            # GDAL / QGIS 建的表没有 srs_name 列，只取规范保证存在的列
            srs = con.execute(
                "SELECT organization, organization_coordsys_id, definition "
                "FROM gpkg_spatial_ref_sys WHERE srs_id = ?", (srs_id,)).fetchone()
        except sqlite3.Error:
            srs = None
        if srs:
            crs = CRS(int(srs[1]) if srs[0] == "EPSG" else None, "", srs[2] or "")
        cur = con.execute(f'SELECT * FROM "{table}"')
        cols = [d[0] for d in cur.description]
        feats: List[Feat] = []
        for i, row in enumerate(cur.fetchall()):
            rec = dict(zip(cols, row))
            geom = _gpkg_geometry(rec.pop(geom_col, None))
            if geom is None or geom.is_empty or not _kind_ok(geom, kind):
                continue
            feats.append(Feat(feature_name(rec, i), rec, geom))
    finally:
        con.close()
    return feats, crs


# ---------------------------------------------------------------- #
# 统一入口 / 栅格
# ---------------------------------------------------------------- #
def read_vectors(path: str, layer: Optional[str] = None,
                 kind: Optional[str] = None) -> Tuple[List[Feat], CRS]:
    """读 GeoJSON / GeoPackage → (要素列表, CRS)。kind = 'polygon' | 'point' | None。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".gpkg":
        return read_gpkg(path, layer, kind)
    if ext in (".geojson", ".json"):
        return read_geojson(path, kind)
    raise ValueError(f"不支持的矢量格式「{ext}」，请用 GeoPackage（.gpkg）或 GeoJSON（.geojson）")


def is_raster(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in RASTER_EXT


def sample_raster(path: str, xs: np.ndarray, ys: np.ndarray, band: int = 1) -> np.ndarray:
    """栅格在给定点的最近邻值（nodata → NaN）。栅格须为米制 CRS。"""
    try:
        import rasterio
    except ImportError:
        raise MissingDep("读取栅格优先度需要 rasterio：pip install rasterio，或改用多边形优先度 / 全区均匀")
    with rasterio.open(path) as ds:
        if ds.crs is not None and ds.crs.is_geographic:
            raise CrsRejected(f"优先度栅格是地理坐标系（{ds.crs}）。请先在 QGIS 里重投影为米制坐标系。")
        vals = np.array([v[0] for v in ds.sample(zip(xs.tolist(), ys.tolist()), indexes=[band])], float)
        if ds.nodata is not None:
            vals[vals == float(ds.nodata)] = np.nan
    return vals


# ---------------------------------------------------------------- #
# 写出
# ---------------------------------------------------------------- #
def feat_dict(geom: BaseGeometry, props: dict) -> dict:
    return {"type": "Feature", "properties": props, "geometry": mapping(geom)}


def write_geojson(path: str, features: List[dict], epsg: Optional[int] = None, name: str = "aqd") -> None:
    """写 GeoJSON；给定 EPSG 时带 legacy crs 成员，QGIS 载入即识别坐标系。"""
    fc: dict = {"type": "FeatureCollection", "name": name, "features": features}
    if epsg:
        fc["crs"] = {"type": "name", "properties": {"name": f"urn:ogc:def:crs:EPSG::{epsg}"}}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(fc, fh, ensure_ascii=False, indent=1)
