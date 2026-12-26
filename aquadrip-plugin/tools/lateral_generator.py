"""LateralGenerator — 从农艺参数自动生成毛管

读取已保存的农田参数（垄间距、每垄滴灌带数、滴灌带间距、方向角度等），
调用 wdrip-core builder 生成毛管拓扑，然后写入 aqd_pipes 图层。
"""

import math
from typing import List, Tuple, Optional

from qgis.core import (
    QgsProject, QgsVectorLayer, QgsFeature, QgsGeometry,
    QgsPointXY, QgsLineString, QgsWkbTypes,
    QgsCoordinateReferenceSystem, QgsCoordinateTransform,
)
from qgis.PyQt.QtCore import QVariant
from qgis.PyQt.QtWidgets import QApplication


class LateralGenerator:
    """毛管生成器"""

    def __init__(self, iface):
        self.iface = iface
        self.project = QgsProject.instance()
        # 凹形地块时，一条扫描线与地块交成多段，仅保留最长段，
        # 此处累计被丢弃的段数用于提示用户
        self._dropped_parts = 0
        # 当前生成所在的图层 CRS（用于单位判定）
        self._src_crs: Optional[QgsCoordinateReferenceSystem] = None
        # 几何是否为地理坐标系（度）——决定是否需要重投影
        self._is_geographic: bool = False

    # ── CRS / 单位适配 ──

    def _resolve_crs(self, feat):
        """推断几何所在 CRS。

        优先用项目 CRS（与「新建项目」流程一致：图层 CRS = 项目 CRS）。
        若项目 CRS 无效，回退到 aqd_fields 图层 CRS，最终回退 EPSG:4326。
        """
        if self.project.crs().isValid():
            return self.project.crs()
        # 回退：从 aqd_fields 图层读 CRS
        for lyr in self.project.mapLayers().values():
            if isinstance(lyr, QgsVectorLayer) and "aqd_fields" in (lyr.source() or ""):
                if lyr.crs().isValid():
                    return lyr.crs()
                break
        return QgsCoordinateReferenceSystem("EPSG:4326")

    @staticmethod
    def _utm_zone_crs(lat: float, lon: float) -> QgsCoordinateReferenceSystem:
        """根据经纬度返回对应的 UTM zone EPSG（北/南半球自动判断）。"""
        from .metric_crs import utm_crs_for
        return utm_crs_for(lat, lon)

    def _reproject_for_layout(self, geom: QgsGeometry) -> QgsGeometry:
        """若几何为地理坐标系（度），重投影到 UTM（米）以便米单位布局计算。

        Returns:
            用于布局计算的几何（米制）。无需变换时返回原几何。
            回投变换器同时保存到 self._back_xform，供 _lines_back_to_src 使用。
        """
        if not self._is_geographic:
            return geom

        centroid = geom.centroid().asPoint()
        utm = self._utm_zone_crs(centroid.y(), centroid.x())
        fwd = QgsCoordinateTransform(self._src_crs, utm, self.project)
        # back_xform 保存到 self，供 _lines_back_to_src 使用
        self._back_xform = QgsCoordinateTransform(utm, self._src_crs, self.project)
        # QgsGeometry.transform(ct) 原地修改并返回 bool，先拷贝避免污染原对象
        layout_geom = QgsGeometry(geom)
        layout_geom.transform(fwd)
        return layout_geom

    def generate(self, feat) -> int:
        """根据一条农田要素的农艺参数生成毛管

        Args:
            feat: aqd_fields 中的要素（需包含农艺参数字段）

        Returns:
            生成的毛管条数

        Raises:
            ValueError: 参数非法（间距 ≤ 0 会导致布局死循环，必须前置拦截）
        """
        # 1. 读取参数
        self._dropped_parts = 0
        geom = feat.geometry()
        if not geom or geom.isEmpty():
            raise ValueError(QApplication.translate("LateralGenerator", "农田几何为空"))

        # 解析 CRS，判定单位：地理坐标系（度）需重投影到 UTM（米）做布局
        self._src_crs = self._resolve_crs(feat)
        self._is_geographic = self._src_crs.isGeographic()
        self._back_xform = None

        planting_pattern = str(feat.attribute("planting_pattern") or "ridge")
        row_spacing = float(feat.attribute("row_spacing") or 0.6)
        tapes_per_ridge = int(feat.attribute("tapes_per_ridge") or 1)
        tape_spacing = float(feat.attribute("tape_spacing") or 0.3)
        ridge_count = int(feat.attribute("ridge_count") or 0)
        direction_type = str(feat.attribute("direction_type") or "long_edge")
        custom_angle = float(feat.attribute("row_direction") or 0)
        emitter_spacing = float(feat.attribute("emitter_spacing") or 0.3)
        emitter_k = float(feat.attribute("emitter_k") or 0.506)
        emitter_x = float(feat.attribute("emitter_x") or 0.5)

        # 2. 参数校验（间距 ≤ 0 会让布局 while 循环永不退出，必须拦截）
        errors = []
        if tape_spacing <= 0:
            errors.append(QApplication.translate("LateralGenerator", "滴灌带间距必须大于 0（当前 {0}）").format(tape_spacing))
        if tapes_per_ridge < 1:
            errors.append(QApplication.translate("LateralGenerator", "每垄滴灌带数必须 ≥ 1（当前 {0}）").format(tapes_per_ridge))
        # 单带模式（tapes_per_ridge==1）同样以 row_spacing 驱动 while 循环，
        # 负值/零会导致死循环——"or 0.6" 兜底只能拦截 0/NULL，拦不住负数
        if row_spacing <= 0:
            errors.append(QApplication.translate("LateralGenerator", "垄间距必须大于 0（当前 {0}）").format(row_spacing))
        if planting_pattern == "ridge_count" and ridge_count <= 0:
            errors.append(QApplication.translate("LateralGenerator", "按垄数模式必须指定垄数 > 0（当前 {0}）").format(ridge_count))
        if emitter_spacing <= 0:
            errors.append(QApplication.translate("LateralGenerator", "滴头间距必须大于 0（当前 {0}）").format(emitter_spacing))
        if errors:
            raise ValueError(QApplication.translate("LateralGenerator", "农艺参数非法：\n") + "\n".join(errors))

        # 3. CRS 适配：地理坐标系（度）→ UTM（米）做布局，算完转回原 CRS
        layout_geom = self._reproject_for_layout(geom)
        if self._is_geographic:
            self.iface.messageBar().pushMessage(
                "aQuaDrip",
                QApplication.translate("LateralGenerator", "图层为地理坐标系（{0}），已临时投影到 UTM（米制）进行布局计算，结果转回原 CRS").format(self._src_crs.authid()),
                level=0, duration=5)

        # 4. 计算方向角度（在投影几何上）
        angle = self._calc_direction_angle(layout_geom, direction_type, custom_angle)

        # 5. 计算毛管位置（米单位空间）
        if planting_pattern == "ridge_count" and ridge_count > 0:
            lines = self._ridge_count_layout(layout_geom, ridge_count, tapes_per_ridge,
                                              tape_spacing, angle)
        else:
            lines = self._ridge_layout(layout_geom, row_spacing, tapes_per_ridge,
                                        tape_spacing, angle)

        # 6. 若做了重投影，把 LineString 转回原 CRS
        if self._is_geographic and self._back_xform is not None and lines:
            lines = self._lines_back_to_src(lines)

        # 诊断：输出实际生成的毛管数量
        self.iface.messageBar().pushMessage(
            "aQuaDrip",
            QApplication.translate("LateralGenerator", "布局计算: pattern={0} tpr={1} rs={2} ts={3} rc={4} → {5} 条毛管").format(planting_pattern, tapes_per_ridge, row_spacing, tape_spacing, ridge_count, len(lines)),
            level=0, duration=6)

        if not lines:
            raise ValueError(
                QApplication.translate("LateralGenerator", "未生成任何毛管：地块可能太小，或间距参数过大"))

        # 7. 写入 aqd_pipes（先清除该地块的旧毛管，避免重复生成叠加）
        count = self._write_to_pipes(lines, emitter_spacing, emitter_k, emitter_x,
                                      field_geom=geom)
        if self._dropped_parts > 0:
            self.iface.messageBar().pushMessage(
                "aQuaDrip",
                QApplication.translate("LateralGenerator", "注意：地块为凹形，{0} 个毛管分段被省略（每行仅保留最长段）").format(self._dropped_parts),
                level=1, duration=6)
        return count

    def generate_for_zones(self, zone_feats, zones_layer) -> int:
        """按分区生成毛管（分区来自 aqd_zones 图层）

        与 generate() 的区别：裁剪范围是分区多边形；方向角 / 毛管间距 / 滴头
        规格取分区属性；毛管带分区标签，规划器产的分区同时标记 origin=planner
        （替换规划结果时随之删除）。底 / 顶边进水的分区在竖引水管位置让出
        半个间距——引水管与毛管平行，这样它落在两条毛管之间。
        每个分区内已有的毛管（含手动放置的）先清除。

        Args:
            zone_feats: aqd_zones 要素列表
            zones_layer: aqd_zones 图层（取 CRS）

        Returns:
            生成的毛管条数（全部分区合计）
        """
        if not zone_feats:
            return 0
        from .layer_utils import find_layer
        from .metric_crs import (geom_ref_point, is_metric, metric_frame,
                                 transform_geometry)
        if not self._get_pipes_layer():
            raise RuntimeError(QApplication.translate("LateralGenerator", "aqd_pipes 图层未找到，请先初始化图层"))
        if zones_layer is not None and zones_layer.crs().isValid():
            crs = zones_layer.crs()
        else:
            crs = self._resolve_crs(None)
        need_proj = not is_metric(crs)
        valves = find_layer(self.project, "aqd_valves")
        self._dropped_parts = 0
        total = 0
        for zf in zone_feats:
            geom = QgsGeometry(zf.geometry())
            if geom is None or geom.isEmpty() or geom.type() != QgsWkbTypes.PolygonGeometry:
                continue
            if not geom.isGeosValid():
                fixed = geom.makeValid()
                if fixed is not None and not fixed.isEmpty():
                    geom = fixed
            _metric, fwd, back = metric_frame(crs, geom_ref_point(geom))
            layout_geom = transform_geometry(geom, fwd) if need_proj else geom
            self._src_crs = crs
            self._is_geographic = bool(crs.isValid() and crs.isGeographic())
            self._back_xform = back if need_proj else None

            label = str(zf.attribute("zone_id") or zf.attribute("zone") or "")
            zone_num = None
            if len(label) > 1 and label[0] == "Z" and label[1:].isdigit():
                zone_num = int(label[1:])
            angle = math.radians(float(zf.attribute("row_direction") or 0))
            spacing = float(zf.attribute("lateral_spacing") or 0)
            if spacing <= 0:
                raise ValueError(QApplication.translate(
                    "LateralGenerator", "分区 {0} 的毛管间距必须大于 0").format(label))
            emitter_spacing = float(zf.attribute("emitter_spacing") or 0.3)
            emitter_k = float(zf.attribute("emitter_k") or 0.506)
            emitter_x = float(zf.attribute("emitter_x") or 0.5)
            diameter = float(zf.attribute("lateral_d_mm") or 16)
            roughness = float(zf.attribute("roughness") or 130)
            origin = str(zf.attribute("origin") or "") or None

            gap = self._riser_gap_point(zf, geom, fwd)
            lines = self._ridge_layout(layout_geom, spacing, 1, spacing, angle,
                                       gap_at=gap)
            if self._back_xform is not None and lines:
                lines = self._lines_back_to_src(lines)
            if not lines:
                continue
            total += self._write_to_pipes(
                lines, emitter_spacing, emitter_k, emitter_x, field_geom=geom,
                zone=label or None, zone_id=zone_num, diameter=diameter,
                roughness=roughness, origin=origin, quiet=True)
        self.iface.messageBar().pushMessage(
            "aQuaDrip",
            QApplication.translate("LateralGenerator", "已为 {0} 个分区生成 {1} 条毛管").format(len(zone_feats), total),
            level=0, duration=5)
        if self._dropped_parts > 0:
            self.iface.messageBar().pushMessage(
                "aQuaDrip",
                QApplication.translate("LateralGenerator", "注意：分区为凹形，{0} 个毛管分段被省略（每行仅保留最长段）").format(self._dropped_parts),
                level=1, duration=6)
        return total

    def _riser_gap_point(self, zf, zone_geom: QgsGeometry, fwd) -> Optional[QgsPointXY]:
        """底 / 顶边进水分区的竖引水管位置（布局坐标系）。

        引水管与分区阀门相连：取该分区开关阀落在分区多边形上的那一端
        （分区进水口节点）。找不到阀门时返回 None（不做避让）。
        """
        if str(zf.attribute("inlet_mode") or "") not in ("mid_bottom", "mid_top"):
            return None
        from .layer_utils import find_layer
        label = str(zf.attribute("zone_id") or zf.attribute("zone") or "")
        valves = find_layer(self.project, "aqd_valves")
        if valves is None or not label:
            return None
        for f in valves.getFeatures():
            if str(f.attribute("zone") or "") != label:
                continue
            g = f.geometry()
            if g is None or g.isEmpty():
                continue
            pts = [QgsPointXY(p.x(), p.y()) for p in g.vertices()]
            if len(pts) < 2:
                continue
            pt = min(pts, key=lambda p: zone_geom.distance(QgsGeometry.fromPointXY(p)))
            return fwd.transform(pt) if fwd is not None else pt
        return None

    # ── CRS 回投 ──

    def _lines_back_to_src(self, lines: List[QgsLineString]) -> List[QgsLineString]:
        """把布局生成的 LineString（UTM 米制）转回要素原 CRS。"""
        if self._back_xform is None:
            return lines
        result = []
        for ln in lines:
            pts = [QgsPointXY(p.x(), p.y()) for p in ln.vertices()]
            transformed = [self._back_xform.transform(p) for p in pts]
            result.append(QgsLineString(transformed))
        return result

    def _calc_direction_angle(self, geom: QgsGeometry,
                               direction_type: str,
                               custom_angle: float) -> float:
        """计算毛管方向角度"""
        if direction_type == "custom":
            return math.radians(custom_angle)
        if direction_type in ("long_edge", "short_edge"):
            pts = self._get_polygon_ring(geom)
            if len(pts) < 2:
                return 0
            # 找到最长或最短边
            best_edge = None
            best_len = -1 if direction_type == "long_edge" else float("inf")
            for i in range(len(pts) - 1):
                dx = pts[i+1].x() - pts[i].x()
                dy = pts[i+1].y() - pts[i].y()
                length = dx*dx + dy*dy
                if (direction_type == "long_edge" and length > best_len) or \
                   (direction_type == "short_edge" and length < best_len):
                    best_len = length
                    best_edge = (dx, dy)
            if best_edge:
                return math.atan2(best_edge[1], best_edge[0])
        return 0

    def _ridge_layout(self, geom: QgsGeometry,
                      row_spacing: float,
                      tapes_per_ridge: int,
                      tape_spacing: float,
                      angle: float,
                      gap_at: QgsPointXY = None) -> List[QgsLineString]:
        """垄模式生成毛管

        规则（与 UI 联动一致）：
        - tapes_per_ridge == 1：单带模式，滴灌带按"垄间距"(row_spacing)等距排列
        - tapes_per_ridge > 1 ：垄模式，每垄 tapes_per_ridge 条带以垄中线
          对称分布（垄内间距 tape_spacing）；"垄间距"(row_spacing) 指相邻
          两垄**中心线**之间的距离。

        gap_at：可选的避让点（米制布局坐标）。单带模式下让毛管避开与该点
        重合的位置——在它两侧各留半个间距（分区竖引水管与毛管平行，用它
        把引水管让到两条毛管之间）。
        """
        center = geom.centroid().asPoint()
        rot_geom = self._rotate_around(geom, angle, center)
        bbox = rot_geom.boundingBox()

        # 1. 计算所有滴灌带的 y 位置
        #    用索引乘法而非累加，避免浮点累积误差在地块边界多生成一条线
        ys: List[float] = []
        if tapes_per_ridge <= 1:
            # 单带模式：每垄 1 条带，垄间距 = row_spacing
            phase = 0.0
            if gap_at is not None and row_spacing > 0:
                # 布局坐标系里毛管沿 x、间距沿 y：把避让点用同一个旋转转到布局系，
                # 再对包络盒下沿取相位（必须用同一坐标系，不能混用相对 / 绝对坐标）
                p_rot = self._rotate_around(
                    QgsGeometry.fromPointXY(QgsPointXY(gap_at)), angle, center).asPoint()
                phase = (p_rot.y() + 0.5 * row_spacing - bbox.yMinimum()) % row_spacing
            i = 0
            while True:
                ly = bbox.yMinimum() + phase + i * row_spacing
                if ly >= bbox.yMaximum():
                    break
                ys.append(ly)
                i += 1
        else:
            # 垄模式：row_spacing = 相邻两垄中心线距离
            # 每垄 tapes_per_ridge 条带以垄中线对称分布
            half = (tapes_per_ridge - 1) * tape_spacing / 2.0
            i = 0
            while True:
                y_center = bbox.yMinimum() + half + i * row_spacing
                if y_center - half >= bbox.yMaximum():
                    break
                for t in range(tapes_per_ridge):
                    ly = y_center - half + t * tape_spacing
                    if ly >= bbox.yMaximum():
                        break
                    ys.append(ly)
                i += 1

        # 2. 逐位置生成水平线并裁剪到地块内
        raw_lines = []
        last_y = None
        for ly in ys:
            # 参数过密（垄间距 < 垄内宽度）时，跳过与前一条重复的位置
            if last_y is not None and abs(ly - last_y) < 1e-6:
                continue
            line = QgsGeometry.fromPolylineXY([
                QgsPointXY(bbox.xMinimum(), ly),
                QgsPointXY(bbox.xMaximum(), ly)])
            clipped = line.intersection(rot_geom)
            if clipped.isEmpty() or clipped.isNull() or clipped.type() != QgsWkbTypes.LineGeometry:
                continue
            if clipped.isMultipart():
                # 凹形地块：一条扫描线交成多段，仅保留最长段并计数
                parts = clipped.asMultiPolyline()
                self._dropped_parts += len(parts) - 1
                pts = max(parts, key=lambda p: QgsGeometry(p).length())
            else:
                pts = clipped.asPolyline()
            if len(pts) >= 2 and QgsGeometry.fromPolylineXY(pts).length() > 0.5:
                raw_lines.append(QgsLineString(pts))
                last_y = ly

        # 统一绕多边形中心逆旋转
        return [QgsLineString(self._rotate_points(
            [p for p in l.vertices()], angle, center)) for l in raw_lines]

    def _ridge_count_layout(self, geom: QgsGeometry,
                            ridge_count: int, tapes_per_ridge: int,
                            tape_spacing: float, angle: float) -> List[QgsLineString]:
        """按垄数生成：地块高度 ridge_count 等分，每垄中线处布置滴灌带

        每垄 tapes_per_ridge 条带以垄中线对称分布（垄内间距 tape_spacing）。
        """
        center = geom.centroid().asPoint()
        rot_geom = self._rotate_around(geom, angle, center)
        bbox = rot_geom.boundingBox()
        row_sp = bbox.height() / max(ridge_count, 1)
        # 垄内带相对垄中线的对称偏移
        half = (tapes_per_ridge - 1) * tape_spacing / 2.0

        raw_lines = []
        last_y = None
        for r in range(ridge_count):
            y = bbox.yMinimum() + row_sp * (r + 0.5)
            for t in range(tapes_per_ridge):
                ly = y - half + t * tape_spacing
                if ly >= bbox.yMaximum():
                    break
                # 带间距过大导致与邻垄重叠时，跳过重复位置
                if last_y is not None and abs(ly - last_y) < 1e-6:
                    continue
                line = QgsGeometry.fromPolylineXY([
                    QgsPointXY(bbox.xMinimum(), ly),
                    QgsPointXY(bbox.xMaximum(), ly)])
                clipped = line.intersection(rot_geom)
                if clipped.isEmpty() or clipped.isNull() or clipped.type() != QgsWkbTypes.LineGeometry:
                    continue
                if clipped.isMultipart():
                    parts = clipped.asMultiPolyline()
                    self._dropped_parts += len(parts) - 1
                    pts = max(parts, key=lambda p: QgsGeometry.fromPolyline(p).length())
                else:
                    pts = clipped.asPolyline()
                if len(pts) >= 2 and QgsGeometry.fromPolylineXY(pts).length() > 0.5:
                    raw_lines.append(QgsLineString(pts))
                    last_y = ly

        return [QgsLineString(self._rotate_points(
            [p for p in l.vertices()], angle, center)) for l in raw_lines]

    @staticmethod
    def _rotate_around(geom: QgsGeometry, angle_rad: float,
                       center: QgsPointXY) -> QgsGeometry:
        """绕指定中心旋转"""
        g = QgsGeometry(geom)
        g.translate(-center.x(), -center.y())
        g.rotate(math.degrees(angle_rad), QgsPointXY(0, 0))
        g.translate(center.x(), center.y())
        return g

    @staticmethod
    def _rotate_points(pts: list, angle_rad: float,
                       center: QgsPointXY) -> list:
        """绕指定中心旋转点列表"""
        cos_a, sin_a = math.cos(angle_rad), math.sin(angle_rad)
        result = []
        for p in pts:
            dx, dy = p.x() - center.x(), p.y() - center.y()
            rx = dx * cos_a - dy * sin_a + center.x()
            ry = dx * sin_a + dy * cos_a + center.y()
            result.append(QgsPointXY(rx, ry))
        return result

    def _write_to_pipes(self, lines: List[QgsLineString],
                        emitter_spacing: float,
                        emitter_k: float,
                        emitter_x: float,
                        field_geom: QgsGeometry = None,
                        zone: str = None,
                        zone_id: int = None,
                        diameter: float = 16,
                        roughness: float = 130,
                        origin: str = None,
                        quiet: bool = False) -> int:
        """写入 aqd_pipes 图层（先清除该地块旧毛管，避免重复生成叠加）

        zone / zone_id：毛管所属轮灌分区（分区规划产物）；origin = "planner"
        标记为规划器生成，替换规划结果时随之删除；quiet = 不逐次弹提示。
        """
        layer = self._get_pipes_layer()
        if not layer:
            raise RuntimeError(QApplication.translate("LateralGenerator", "aqd_pipes 图层未找到，请先初始化图层"))

        need_edit = not layer.isEditable()
        if need_edit:
            layer.startEditing()
        try:
            # 清除该地块的旧毛管
            deleted = 0
            if field_geom is not None:
                deleted = self._delete_existing_laterals(layer, field_geom)

            count = 0
            for line in lines:
                feat = QgsFeature(layer.fields())
                feat.setGeometry(QgsGeometry(line))
                feat.setAttribute("pipe_type", "lateral")
                feat.setAttribute("status", "open")
                feat.setAttribute("material", "PE")
                feat.setAttribute("roughness", roughness)
                feat.setAttribute("diameter", diameter)  # 毛管默认直径 16mm
                feat.setAttribute("emitter_spacing", emitter_spacing)
                feat.setAttribute("emitter_k", emitter_k)
                feat.setAttribute("emitter_x", emitter_x)
                if zone and layer.fields().lookupField("zone") >= 0:
                    feat.setAttribute("zone", zone)
                if zone_id is not None and layer.fields().lookupField("zone_id") >= 0:
                    feat.setAttribute("zone_id", int(zone_id))
                if origin and layer.fields().lookupField("origin") >= 0:
                    feat.setAttribute("origin", origin)
                if not layer.addFeature(feat):
                    raise RuntimeError(QApplication.translate("LateralGenerator", "写入毛管要素失败"))
                count += 1

            if need_edit and not layer.commitChanges():
                raise RuntimeError(
                    QApplication.translate("LateralGenerator", "提交失败: {0}").format('; '.join(layer.commitErrors())))
        except Exception:
            if need_edit:
                layer.rollBack()
            raise

        layer.triggerRepaint()
        if not quiet:
            msg = QApplication.translate("LateralGenerator", "已生成 {0} 条毛管").format(count)
            if deleted:
                msg += QApplication.translate("LateralGenerator", "（已清除 {0} 条旧毛管）").format(deleted)
            self.iface.messageBar().pushMessage("aQuaDrip", msg, level=0, duration=5)
        return count

    def write_manual_lateral(self, field_feat, line_pts) -> int:
        """手动放置单根毛管(不清除已有毛管)

        参数(滴头间距/k/x)从田块字段读取,与自动生成同源——
        用户在属性对话框保存过参数后,手动放置与批量生成的
        毛管属性完全一致。断续行由调用方传入目标段的折线
        (lateral_segment_at 返回全部区段,工具按点击位置选段)。

        Args:
            field_feat: 田块要素(读参数)
            line_pts: 毛管折线点列表 [QgsPointXY, ...]

        Returns:
            写入数量(0/1)
        """
        # 与 generate() 相同的读取方式与默认值,保证手动/自动产物一致
        emitter_spacing = float(field_feat.attribute("emitter_spacing") or 0.3)
        emitter_k = float(field_feat.attribute("emitter_k") or 0.506)
        emitter_x = float(field_feat.attribute("emitter_x") or 0.5)
        return self._write_to_pipes(
            [QgsLineString(line_pts)],
            emitter_spacing, emitter_k, emitter_x,
            field_geom=None)  # None = 不清旧,保留已有毛管

    @staticmethod
    def lateral_segment_at(point, geom, angle_rad, min_len=0.0):
        """过点沿方向与田块求交,返回该行**全部**不相邻区段(按沿线位置排序)

        手动放置模式的核心几何:构造过 point 的双向长线
        (长度=田块 bbox 对角线,保证贯穿),与田块多边形求交。
        断续田块一行可能穿过多个不相邻的田面区段
        (如 111·0000·1111111)——每个区段都是一根真实的滴灌带,
        全部返回,由调用方决定放置哪一段。

        Args:
            point: QgsPointXY 点击位置(图层 CRS)
            geom: 田块 QgsGeometry
            angle_rad: 毛管方向角(弧度,来自 _calc_direction_angle)
            min_len: 最短段长度(图层单位),短于它的碎屑段跳过;
                经纬度图层需由调用方换算成度

        Returns:
            [[QgsPointXY, ...], ...] 各段折线(≥1 段,沿线方向排序)
            或 None(点击在田块外/交为点/全部段都被过滤)
        """
        if geom is None or geom.isEmpty():
            return None
        bbox = geom.boundingBox()
        # 双向足够长:bbox 对角线长度必贯穿任意过内点的直线
        diag = ((bbox.width() ** 2 + bbox.height() ** 2) ** 0.5) * 1.5 + 1.0
        dx, dy = math.cos(angle_rad) * diag, math.sin(angle_rad) * diag
        line = QgsGeometry.fromPolylineXY([
            QgsPointXY(point.x() - dx, point.y() - dy),
            QgsPointXY(point.x() + dx, point.y() + dy)])
        inter = line.intersection(geom)
        if inter is None or inter.isEmpty() or inter.isNull():
            # 不规则手绘田块常有无效几何(自相交/环自触碰/重复点),
            # GEOS 求交会直接拓扑失败返回空——makeValid 修正后重试。
            # 不在入口硬性拒绝无效几何:许多"看起来在田块内"的位置
            # 在无效几何的 GEOS 语义下不在,修正后即恢复
            if not geom.isGeosValid():
                fixed = geom.makeValid()
                if fixed and not fixed.isEmpty():
                    inter = line.intersection(fixed)
            if inter is None or inter.isEmpty() or inter.isNull():
                return None
        # 交可能是 MultiLineString(断续/凹形)——收集全部线段
        if inter.type() == QgsWkbTypes.LineGeometry and not inter.isMultipart():
            candidates = [inter]
        elif inter.isMultipart():
            candidates = [QgsGeometry(part) for part in inter.asGeometryCollection()
                          if part.type() == QgsWkbTypes.LineGeometry]
        else:
            return None  # 点/其他
        segments = []
        for cand in candidates:
            if min_len > 0 and cand.length() < min_len:
                continue  # 碎屑段
            pts = cand.asPolyline()
            if pts and len(pts) >= 2:
                segments.append(pts)
        if not segments:
            return None
        # 按沿线位置排序(起点在方向前方的段在前)
        cos_a, sin_a = math.cos(angle_rad), math.sin(angle_rad)
        segments.sort(
            key=lambda p: p[0].x() * cos_a + p[0].y() * sin_a)
        return segments

    @staticmethod
    def _delete_existing_laterals(layer: QgsVectorLayer,
                                   field_geom: QgsGeometry) -> int:
        """删除质心位于该地块内（或边界附近）的现有毛管

        用质心判定避免误删跨地块手画毛管。
        contains() 严格判定——边界上的质心不算"内部"，
        而毛管横跨地块时质心恰好在边界附近。用距离容差补偿
        （投影坐标 1m，地理坐标 1e-5°≈1m）。
        """
        # 自适应容差：随图层 CRS 单位
        tol = 1e-5 if (layer.crs().isValid() and layer.crs().isGeographic()) else 0.01
        to_delete = []
        for feat in layer.getFeatures():
            if str(feat.attribute("pipe_type") or "") != "lateral":
                continue
            g = feat.geometry()
            if not g or g.isEmpty():
                continue
            centroid = g.centroid()
            # 质心在地块内，或距边界 < tol（边界上的毛管也算）
            if field_geom.contains(centroid) or \
               field_geom.distance(centroid) < tol:
                to_delete.append(feat.id())
        if to_delete:
            layer.deleteFeatures(to_delete)
        return len(to_delete)

    # ── 几何辅助 ──

    @staticmethod
    def _get_polygon_ring(geom: QgsGeometry) -> list:
        """获取多边形外环"""
        if geom.isMultipart():
            parts = geom.asMultiPolygon()
            return parts[0][0] if parts else []
        parts = geom.asPolygon()
        return parts[0] if parts else []

    def _get_pipes_layer(self) -> Optional[QgsVectorLayer]:
        from .layer_utils import find_layer
        return find_layer(self.project, "aqd_pipes")
