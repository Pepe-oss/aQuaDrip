# -*- coding: utf-8 -*-
"""ZonePlannerDialog — 优先度分区规划

输入田块、优先度（栅格 / 多边形 + 整数字段 / 均匀）、水源与滴灌规格，在后台
线程运行 wdrip.zoning 规划器（分域 → 切带 → 切段 → 逐区求最小进口水头 →
评分），给出分区多边形、各域行向、进水口与所需水头。规划结果先在对话框里
汇总，确认后再写入项目图层（aqd_zones / 进水口节点 / 分区阀门 / 支管 /
树状主管），并可按分区生成毛管。
"""

from typing import Dict

from qgis.PyQt.QtCore import Qt, QThread
from qgis.PyQt.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDoubleSpinBox,
    QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
    QProgressBar, QPushButton, QSpinBox, QSplitter, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from ..tools.layer_utils import find_layer
from ..tools.zone_evaluate import inlet_label
from ..tools.zone_planner_io import (
    build_grid, int_fields, polygon_layers, priority_from_polygons,
    priority_from_raster, raster_layers, read_source, suggest_zone_cap_m2,
)
from ..tools.zone_planner_worker import ZonePlannerWorker

ZONE_TABLE_HEADERS = ("分区", "优先度", "域", "面积(亩)", "行向θ(°)", "进水口",
                      "H_lo(m)", "H_lo精确(m)", "CU(%)", "流量(L/h)", "水源满足")
ENGINE_SURROGATE = "surrogate"
ENGINE_HYBRID = "hybrid"
ENGINE_EXACT = "exact"


def _tr(msg: str) -> str:
    return QApplication.translate("ZonePlannerDialog", msg)


def _cell(text, align_right=False, bold=False):
    item = QTableWidgetItem("" if text is None else str(text))
    item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
    if align_right:
        item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    if bold:
        f = item.font()
        f.setBold(True)
        item.setFont(f)
    return item


def _num(v, nd=2):
    if v is None or v != v:
        return ""
    return f"{v:.{nd}f}"


class ZonePlannerDialog(QDialog):
    """分区规划对话框"""

    def __init__(self, iface, parent=None):
        super().__init__(parent or iface.mainWindow())
        self.iface = iface
        self._thread = None
        self._worker = None
        self._result = None
        self._frame = None
        self._job = None
        self._table_start = 1          # 结果表分区标签的起始号（写入后仍沿用）

        self.setWindowTitle(_tr("aQuaDrip 分区规划"))
        self.setMinimumSize(900, 760)
        self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        layout = QVBoxLayout(self)

        # ── 输入 ──
        self._build_input(layout)
        self._build_spec(layout)
        self._build_conditions(layout)
        self._build_write_options(layout)

        # ── 运行 ──
        run_row = QHBoxLayout()
        self.btn_run = QPushButton(_tr("▶ 开始规划"))
        self.btn_run.setStyleSheet("font-weight: bold;")
        self.btn_run.clicked.connect(self._on_run)
        run_row.addWidget(self.btn_run)
        self.btn_cancel = QPushButton(_tr("✕ 取消"))
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self._on_cancel)
        run_row.addWidget(self.btn_cancel)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        run_row.addWidget(self.progress, 1)
        self.status = QLabel("")
        self.status.setMinimumWidth(260)
        run_row.addWidget(self.status)
        layout.addLayout(run_row)

        # ── 结果 ──
        splitter = QSplitter(Qt.Vertical)
        self.summary = QLabel(_tr("尚未规划。选择输入后点「开始规划」。"))
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.RichText)
        self.summary.setStyleSheet("font-size: 12px;")
        splitter.addWidget(self.summary)
        self.table = QTableWidget(0, len(ZONE_TABLE_HEADERS))
        self.table.setHorizontalHeaderLabels([_tr(h) for h in ZONE_TABLE_HEADERS])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        splitter.addWidget(self.table)
        splitter.setSizes([230, 260])
        layout.addWidget(splitter, 1)

        bottom = QHBoxLayout()
        self.btn_write = QPushButton(_tr("✎ 写入项目图层"))
        self.btn_write.setStyleSheet("font-weight: bold;")
        self.btn_write.setEnabled(False)
        self.btn_write.clicked.connect(self._on_write)
        bottom.addWidget(self.btn_write)
        self.btn_laterals = QPushButton(_tr("为选中分区生成毛管"))
        self.btn_laterals.setToolTip(_tr("需要分区已写入 aqd_zones 图层"))
        self.btn_laterals.setEnabled(False)
        self.btn_laterals.clicked.connect(self._on_generate_laterals)
        bottom.addWidget(self.btn_laterals)
        bottom.addStretch(1)
        self.btn_close = QPushButton(_tr("关闭"))
        self.btn_close.clicked.connect(self.reject)
        bottom.addWidget(self.btn_close)
        layout.addLayout(bottom)

        self.reload_inputs()

    # ── UI 构建 ──
    def _build_input(self, layout):
        box = QGroupBox(_tr("输入"))
        grid = QGridLayout()
        self.combo_field = QComboBox()
        grid.addWidget(QLabel(_tr("田块 (aqd_fields):")), 0, 0)
        grid.addWidget(self.combo_field, 0, 1, 1, 2)
        self.btn_reload = QPushButton(_tr("↻ 重新读取"))
        self.btn_reload.clicked.connect(self.reload_inputs)
        grid.addWidget(self.btn_reload, 0, 3)

        self.combo_priority = QComboBox()
        grid.addWidget(QLabel(_tr("优先度:")), 1, 0)
        grid.addWidget(self.combo_priority, 1, 1)
        self.combo_prio_field = QComboBox()
        self.combo_prio_field.setToolTip(_tr("多边形图层用作优先度时，取整数字段作类标签"))
        grid.addWidget(self.combo_prio_field, 1, 2)

        self.spin_cell = QDoubleSpinBox()
        self.spin_cell.setRange(0.5, 20.0)
        self.spin_cell.setDecimals(1)
        self.spin_cell.setSingleStep(0.5)
        self.spin_cell.setValue(2.0)
        self.spin_cell.setSuffix(" m")
        grid.addWidget(QLabel(_tr("分析分辨率:")), 2, 0)
        grid.addWidget(self.spin_cell, 2, 1)

        self.combo_source = QComboBox()
        grid.addWidget(QLabel(_tr("水源 (aqd_nodes):")), 3, 0)
        grid.addWidget(self.combo_source, 3, 1)
        form = QGridLayout()
        form.addWidget(QLabel(_tr("水源水头 (m)")), 0, 0)
        self.spin_head = QDoubleSpinBox()
        self.spin_head.setRange(0.0, 500.0)
        self.spin_head.setDecimals(1)
        self.spin_head.setValue(15.0)
        form.addWidget(self.spin_head, 0, 1)
        form.addWidget(QLabel(_tr("设计流量 (m³/h)")), 0, 2)
        self.spin_flow = QDoubleSpinBox()
        self.spin_flow.setRange(0.0, 1e6)
        self.spin_flow.setDecimals(1)
        self.spin_flow.setValue(100.0)
        self.spin_flow.valueChanged.connect(self._auto_zone_cap)
        form.addWidget(self.spin_flow, 0, 3)
        grid.addLayout(form, 3, 2, 1, 2)
        box.setLayout(grid)
        layout.addWidget(box)

        self.combo_priority.currentIndexChanged.connect(self._on_priority_layer_changed)
        self.combo_source.currentIndexChanged.connect(self._on_source_changed)

    def _build_spec(self, layout):
        box = QGroupBox(_tr("滴灌规格"))
        form = QGridLayout()
        self.spins: Dict[str, QDoubleSpinBox] = {}

        def spin(key, lo, hi, dec, step):
            s = QDoubleSpinBox()
            s.setRange(lo, hi)
            s.setDecimals(dec)
            s.setSingleStep(step)
            self.spins[key] = s
            return s

        items = (
            (_tr("毛管间距 (m)"), spin("lateral_spacing", 0.1, 10.0, 2, 0.05)),
            (_tr("滴头间距 (m)"), spin("emitter_spacing", 0.05, 5.0, 2, 0.05)),
            (_tr("滴头系数 k (L/h·m⁻ˣ)"), spin("emitter_k", 0.01, 50.0, 3, 0.01)),
            (_tr("流态指数 x"), spin("emitter_x", 0.01, 1.5, 2, 0.05)),
            (_tr("毛管内径 (mm)"), spin("lateral_d_mm", 6.0, 75.0, 1, 1.0)),
            (_tr("糙率 C"), spin("roughness", 90.0, 150.0, 0, 1.0)),
            (_tr("支管内径 (mm)"), spin("submain_d_mm", 40.0, 300.0, 0, 5.0)),
            (_tr("最低滴头压力 (m)"), spin("h_min_req", 2.0, 20.0, 1, 0.5)),
        )
        for i, (label, w) in enumerate(items):
            form.addWidget(QLabel(label), i // 4, 2 * (i % 4))
            form.addWidget(w, i // 4, 2 * (i % 4) + 1)
        box.setLayout(form)
        layout.addWidget(box)
        for key in ("lateral_spacing", "emitter_spacing", "emitter_k"):
            self.spins[key].valueChanged.connect(self._auto_zone_cap)

    def _build_conditions(self, layout):
        box = QGroupBox(_tr("规划条件"))
        grid = QGridLayout()
        self.chk_group = QCheckBox(_tr("按优先度连通块分域"))
        self.chk_group.setChecked(True)
        self.chk_absorb = QCheckBox(_tr("碎片吸收入最近域"))
        self.chk_absorb.setChecked(True)
        self.chk_local_theta = QCheckBox(_tr("逐域独立选行向"))
        self.chk_local_theta.setChecked(True)
        self.chk_min_zones = QCheckBox(_tr("区数最少"))
        self.chk_min_zones.setChecked(True)
        for col, chk in enumerate((self.chk_group, self.chk_absorb,
                                   self.chk_local_theta, self.chk_min_zones)):
            grid.addWidget(chk, 0, col)
        grid.addWidget(QLabel(_tr("面积帽 (亩):")), 1, 0)
        cap_row = QHBoxLayout()
        self.chk_cap_auto = QCheckBox(_tr("按设计流量自动"))
        self.chk_cap_auto.setChecked(True)
        self.spin_cap = QDoubleSpinBox()
        self.spin_cap.setRange(0.5, 30.0)
        self.spin_cap.setDecimals(2)
        self.spin_cap.setSingleStep(0.5)
        self.chk_cap_auto.toggled.connect(self.spin_cap.setEnabled)
        cap_row.addWidget(self.chk_cap_auto)
        cap_row.addWidget(self.spin_cap)
        grid.addLayout(cap_row, 1, 1)
        grid.addWidget(QLabel(_tr("行向步长 (°):")), 1, 2)
        self.spin_theta_step = QSpinBox()
        self.spin_theta_step.setRange(5, 90)
        self.spin_theta_step.setValue(15)
        grid.addWidget(self.spin_theta_step, 1, 3)

        grid.addWidget(QLabel(_tr("求解:")), 2, 0)
        self.combo_engine = QComboBox()
        self.combo_engine.addItem(_tr("混合：训练域内用代理模型，域外用小区求解器（推荐）"),
                                  ENGINE_HYBRID)
        self.combo_engine.addItem(_tr("代理模型（全部；规划后可逐区精确复核）"),
                                  ENGINE_SURROGATE)
        self.combo_engine.addItem(_tr("小区求解器（全部；较慢，不依赖代理模型）"),
                                  ENGINE_EXACT)
        self.combo_engine.setToolTip(_tr(
            "代理模型只在训练域内可信：规格须在适用域内（见下方提示），分区面积须在"
            " 0.13–0.80 ha 之间。域外的分区改用小区求解器精确求解，与全精确的结果一致。"))
        grid.addWidget(self.combo_engine, 2, 1)
        self.chk_verify = QCheckBox(_tr("规划后逐区精确复核"))
        self.chk_verify.setChecked(True)
        grid.addWidget(self.chk_verify, 2, 2)
        self.combo_mainline = QComboBox()
        self.combo_mainline.addItem(_tr("树状主管（最低造价）"), "optimal")
        self.combo_mainline.addItem(_tr("树状主管（贪心选径）"), "greedy")
        self.combo_mainline.addItem(_tr("不设计主管（仅分区）"), None)
        grid.addWidget(self.combo_mainline, 2, 3)
        box.setLayout(grid)
        layout.addWidget(box)
        self.domain_label = QLabel("")
        self.domain_label.setStyleSheet("color: #e65100; font-size: 11px;")
        self.domain_label.setWordWrap(True)
        layout.addWidget(self.domain_label)
        for s in self.spins.values():
            s.valueChanged.connect(self._update_domain_hint)
        self.combo_engine.currentIndexChanged.connect(self._on_engine_changed)

    def _build_write_options(self, layout):
        box = QGroupBox(_tr("写入选项"))
        row = QHBoxLayout()
        self.write_checks: Dict[str, QCheckBox] = {}
        for key, text in (("zones", _tr("分区图层 aqd_zones")),
                          ("valves", _tr("进水口节点 + 分区阀门 (GATE)")),
                          ("submains", _tr("支管 / 竖引水管")),
                          ("mainline", _tr("树状主管"))):
            chk = QCheckBox(text)
            chk.setChecked(True)
            self.write_checks[key] = chk
            row.addWidget(chk)
        self.chk_replace = QCheckBox(_tr("替换上次规划结果"))
        self.chk_replace.setChecked(True)
        row.addWidget(self.chk_replace)
        box.setLayout(row)
        layout.addWidget(box)
        self.combo_mainline.currentIndexChanged.connect(
            lambda _i: self.write_checks["mainline"].setEnabled(
                self.combo_mainline.currentData() is not None))

    # ── 输入 ──
    def reload_inputs(self):
        """读取田块 / 优先度图层 / 水源，并预填规格"""
        from qgis.core import QgsProject
        project = QgsProject.instance()
        self.combo_field.clear()
        fields = find_layer(project, "aqd_fields")
        if fields is not None:
            first = True
            for f in fields.getFeatures():
                name = str(f.attribute("name") or "") or _tr("田块 #{0}").format(f.id())
                self.combo_field.addItem(name, f.id())
                if fields.selectedFeatureIds() and f.id() in fields.selectedFeatureIds():
                    self.combo_field.setCurrentIndex(self.combo_field.count() - 1)
                if first:
                    self._prefill_spec(f)        # 用第一个田块预填滴灌规格
                    first = False

        self.combo_priority.blockSignals(True)
        self.combo_priority.clear()
        self.combo_priority.addItem(_tr("无（全区均匀，一个优先度类）"), ("none", None))
        for ly in raster_layers():
            self.combo_priority.addItem(_tr("栅格：{0}").format(ly.name()), ("raster", ly.id()))
        for ly in polygon_layers():
            flds = int_fields(ly)
            if flds:
                self.combo_priority.addItem(_tr("多边形：{0}").format(ly.name()), ("polygon", ly.id()))
        self.combo_priority.blockSignals(False)
        self._on_priority_layer_changed()

        self.combo_source.blockSignals(True)
        self.combo_source.clear()
        nodes = find_layer(project, "aqd_nodes")
        if nodes is not None:
            for f in nodes.getFeatures():
                if str(f.attribute("node_type") or "") != "source":
                    continue
                head = f.attribute("head")
                self.combo_source.addItem(
                    _tr("水源 #{0}（水头 {1} m）").format(f.id(), head), f.id())
        self.combo_source.blockSignals(False)
        self._on_source_changed()
        self._update_domain_hint()

    def _prefill_spec(self, feat) -> None:
        """用田块要素预填滴灌规格（间距 / 滴头）"""
        from ..tools.zone_evaluate import params_from_features
        self.set_params(params_from_features([feat]))

    def _on_priority_layer_changed(self, *_args):
        from qgis.core import QgsProject
        self.combo_prio_field.clear()
        data = self.combo_priority.currentData()
        if not data or data[0] != "polygon":
            self.combo_prio_field.setEnabled(False)
            return
        ly = QgsProject.instance().mapLayer(data[1])
        flds = int_fields(ly) if ly is not None else []
        for name in flds:
            self.combo_prio_field.addItem(name, name)
        self.combo_prio_field.setEnabled(True)

    def _on_source_changed(self, *_args):
        data = self.combo_source.currentData()
        ly = find_layer(_project(), "aqd_nodes")
        if data is None or ly is None:
            return
        for f in ly.getFeatures():
            if f.id() == data:
                head = f.attribute("head")
                if head not in (None, ""):
                    try:
                        self.spin_head.setValue(float(head))
                    except (TypeError, ValueError):
                        pass
                flow = f.attribute("available_flow")
                if flow not in (None, ""):
                    try:
                        if float(flow) > 0:
                            self.spin_flow.setValue(float(flow) * 3600.0)
                    except (TypeError, ValueError):
                        pass
                return

    def params(self) -> dict:
        return {key: s.value() for key, s in self.spins.items()}

    def set_params(self, p: dict) -> None:
        for key, s in self.spins.items():
            if key in p and p[key] is not None:
                s.setValue(float(p[key]))

    def _spec(self):
        from ..tools.zone_evaluate import spec_from_params
        return spec_from_params(self.params())

    def _auto_zone_cap(self, *_args):
        if not self.chk_cap_auto.isChecked():
            return
        try:
            cap = suggest_zone_cap_m2(self._spec(), self.spin_flow.value() * 1000.0)
        except ValueError:
            return
        from wdrip.zoning import MU
        self.spin_cap.setValue(round(cap / MU, 2))

    def _on_engine_changed(self, *_args):
        """全精确时规划口径已是精确值：复核只用来算各区的 CU 与流量，没有开关的必要"""
        exact_only = self.combo_engine.currentData() == ENGINE_EXACT
        self.chk_verify.setChecked(True)
        self.chk_verify.setEnabled(not exact_only)
        self.chk_verify.setToolTip(_tr(
            "小区求解器给出的已是精确值，这一步只计算各区的 CU 与流量") if exact_only else "")
        self._update_domain_hint()

    def _update_domain_hint(self, *_args):
        """规格超出代理模型适用域时提示（规划器会整份改用小区求解器）"""
        exact_only = self.combo_engine.currentData() == ENGINE_EXACT
        try:
            from wdrip.zoning import in_domain
            ok, reasons = in_domain(self._spec())
        except ValueError as e:
            self.domain_label.setText(str(e))
            return
        if ok or exact_only:
            self.domain_label.setText("")
        else:
            self.domain_label.setText(
                _tr("规格超出代理模型适用域，整份规划将改用小区求解器（较慢）：{0}").format(
                    "；".join(reasons)))
        self._auto_zone_cap()

    def _config(self):
        from wdrip.zoning import MU, PlannerConfig
        thetas = tuple(range(0, 180, self.spin_theta_step.value()))
        return PlannerConfig(
            priority_grouping=self.chk_group.isChecked(),
            absorption=self.chk_absorb.isChecked(),
            local_theta=self.chk_local_theta.isChecked(),
            minimize_zones=self.chk_min_zones.isChecked(),
            thetas=thetas,
            zone_cap_area_m2=self.spin_cap.value() * MU,
            source_head_m=self.spin_head.value(),
            h_min_req_m=self.spins["h_min_req"].value(),
            engine=self.combo_engine.currentData(),
            spec=self._spec(),
        )

    def build_job(self) -> dict:
        """主线程：读取图层、建立分析网格与优先度，组装后台任务。

        返回 job（含 frame：原点 / 坐标变换，供写入图层时使用）。
        """
        from qgis.core import QgsGeometry, QgsProject, QgsWkbTypes
        from ..tools.metric_crs import geom_ref_point, is_metric, metric_frame
        from ..tools.zone_planner_io import apply_priority

        fields = find_layer(QgsProject.instance(), "aqd_fields")
        fid = self.combo_field.currentData()
        if fields is None or fid is None:
            raise ValueError(_tr("项目中没有田块图层或田块要素（aqd_fields）"))
        feat = fields.getFeature(fid)
        geom = QgsGeometry(feat.geometry())
        if geom is None or geom.isEmpty() or geom.type() != QgsWkbTypes.PolygonGeometry:
            raise ValueError(_tr("所选田块没有有效多边形"))
        crs = fields.crs() if fields.crs().isValid() else QgsProject.instance().crs()
        metric_crs, fwd, back = metric_frame(crs, geom_ref_point(geom))
        if not is_metric(crs):
            geom = QgsGeometry(geom)
            geom.transform(fwd)
        grid, meta = build_grid(geom, self.spin_cell.value())

        prio_data = self.combo_priority.currentData()
        priority_kind = prio_data[0] if prio_data else "none"
        if priority_kind == "raster":
            ly = QgsProject.instance().mapLayer(prio_data[1])
            if ly is None:
                raise ValueError(_tr("优先度栅格图层已不存在"))
            prio, how = priority_from_raster(grid, metric_crs, ly)
        elif priority_kind == "polygon":
            ly = QgsProject.instance().mapLayer(prio_data[1])
            if ly is None or self.combo_prio_field.currentData() is None:
                raise ValueError(_tr("优先度多边形图层 / 字段无效"))
            prio = priority_from_polygons(grid, metric_crs, ly,
                                          self.combo_prio_field.currentData())
        else:
            prio = grid.priority
        apply_priority(grid, prio)

        nodes = find_layer(QgsProject.instance(), "aqd_nodes")
        src_fid = self.combo_source.currentData()
        if nodes is None:
            raise ValueError(_tr("未找到 aqd_nodes 图层，请先初始化图层"))
        if src_fid is not None and nodes.selectedFeatureIds() != {src_fid}:
            nodes.selectByIds([src_fid])
        source = read_source(nodes, metric_crs, meta["origin"])
        if source["head"] <= 0 and self.spin_head.value() <= 0:
            raise ValueError(_tr("水源水头无效"))

        config = self._config()
        # 规格超出代理模型适用域时整份规划实际走小区求解器：规划口径已是精确值，
        # 复核只算各区的 CU 与流量（很快），不管勾选都执行
        from wdrip.zoning import in_domain
        verify = self.chk_verify.isChecked() or not in_domain(config.spec)[0]
        job = dict(grid=grid, config=config, source_xy=(source["x"], source["y"]),
                   tag=f"{config.tag()}-{self.spin_cell.value():g}m",
                   verify=verify,
                   mainline=self.combo_mainline.currentData())
        frame = dict(origin=meta["origin"], back_xform=back if not is_metric(crs) else None,
                     crs=crs, metric_crs=metric_crs, cell_m=self.spin_cell.value(),
                     replace=self.chk_replace.isChecked(),
                     source_fid=source["fid"])
        job["frame"] = frame
        job["meta"] = meta
        return job

    # ── 运行 ──
    def _on_run(self):
        try:
            job = self.build_job()
        except Exception as e:
            QMessageBox.warning(self, "aQuaDrip", str(e))
            return
        self._start(job)

    def _start(self, job: dict):
        """在后台线程运行规划（job 由 build_job 生成）"""
        self._job = job
        self._result = None
        self._frame = job["frame"]
        self.btn_run.setEnabled(False)
        self.btn_reload.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.btn_write.setEnabled(False)
        self.progress.setValue(0)
        self.status.setText(_tr("规划中…"))

        worker = ZonePlannerWorker(job)
        thread = QThread()
        worker.moveToThread(thread)
        worker.progress_changed.connect(self._on_progress)
        worker.finished.connect(self._on_finished)
        worker.error_occurred.connect(self._on_error)
        thread.started.connect(worker.run)
        worker.finished.connect(thread.quit)
        worker.error_occurred.connect(thread.quit)
        thread.finished.connect(self._on_thread_done)
        self._worker, self._thread = worker, thread
        thread.start()

    def _on_progress(self, pct: int, msg: str):
        self.progress.setValue(pct)
        self.status.setText(msg)

    def _on_thread_done(self):
        self._thread = None
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None
        self.btn_run.setEnabled(True)
        self.btn_reload.setEnabled(True)
        self.btn_cancel.setEnabled(False)

    def _on_error(self, msg: str):
        self.progress.setValue(0)
        self.status.setText(_tr("已停止"))
        if _tr("规划已取消") not in msg:
            QMessageBox.critical(self, "aQuaDrip", msg)

    def _on_cancel(self):
        if self._worker is not None:
            self._worker.cancel()
            self.status.setText(_tr("正在取消…"))

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.isRunning()

    def cancel_and_wait(self, ms: int = 15000) -> bool:
        if not self.is_running():
            return True
        if self._worker is not None:
            self._worker.cancel()
        return self._thread.wait(ms)

    def closeEvent(self, event):
        if not self.cancel_and_wait():
            self.status.setText(_tr("正在取消…请稍候"))
            event.ignore()
            return
        event.accept()

    # ── 结果 ──
    def _on_finished(self, result):
        self.show_result(result)

    def show_result(self, result):
        """汇总 + 分区表"""
        from wdrip.zoning import MU, zone_costs, zone_head_demand
        self._result = result
        self.progress.setValue(100)
        h_req, n_short = zone_head_demand(result)
        cfg = result.config
        costs = zone_costs(result)
        by_prio: Dict[int, List] = {}
        for z in result.zones:
            by_prio.setdefault(int(z.label), []).append(z)
        prio_html = "　".join(
            _tr("类 {0}: {1} 区 / {2:.1f} 亩").format(
                p, len(zs), sum(z.area_m2 for z in zs) / MU)
            for p, zs in sorted(by_prio.items()))

        n_exact = sum(1 for z in result.zones if z.method == "exact")
        n_surr = result.n_zones - n_exact
        verify_html = ""
        if result.verified and n_surr:
            import numpy as np
            d = np.array([z.h_lo_exact - z.h_lo for z in result.zones
                          if z.method != "exact" and z.h_lo_exact is not None])
            if len(d):
                verify_html = _tr("　精确复核 {0} 区：MAE {1:.2f} m，最大 {2:.2f} m").format(
                    len(d), float(np.abs(d).mean()), float(np.abs(d).max()))
        lines = [
            f"<b>{_tr('规划完成')}</b>　" + _tr("{0} 个域，{1} 个分区，覆盖率 {2:.1%}").format(
                result.n_domains, result.n_zones, result.coverage) + verify_html,
            _tr("行向 θ（各域）：{0}").format(", ".join(f"{t:g}" for t in result.thetas)),
            _tr("所需水源水头：<b>{0:.2f} m</b>（规划口径 {1:.2f} m；水源 {2:.1f} m）　"
                "水头不足的分区：<b>{3}</b>").format(
                h_req, result.h_req, cfg.source_head_m, n_short),
            _tr("造价：主管 {0:,.0f}　支管 {1:,.0f}　毛管 {2:,.0f}　阀门 {3:,.0f}　合计 {4:,.0f} 元").format(
                costs["mainline"], costs["submain"], costs["lateral"], costs["valve"],
                costs["total"]),
            prio_html,
            _tr("求解：{0}（代理模型 {1} 区 / 小区求解器 {2} 区；查询 {3} 次 / 候选 {4} 个，{5:.0f} s）").format(
                {"hybrid": _tr("混合"), "surrogate": _tr("代理模型"),
                 "exact": _tr("小区求解器")}.get(result.engine, result.engine),
                n_surr, n_exact, result.n_queries, result.n_cands, result.seconds),
        ]
        ml = result.mainline
        if ml is not None:
            lines.append(_tr("树状主管 {0:,.0f} m：{1} 条边，其中 {2} 条绕开分区支管 / "
                             "阀门布线（长度与造价按布线后的实际走向）").format(
                                 ml.length, len(ml.edges), ml.n_detour))
            if ml.n_blocked:
                lines.append(_tr("<span style='color:#c62828'>⚠ {0} 条主管边绕不开相邻分区的"
                                 "支管 / 阀门，落图时会跳过——这些进水口需要手动接主管</span>").format(
                                     ml.n_blocked))
        for note in result.notes:
            lines.append(f"<span style='color:#e65100'>⚠ {note}</span>")
        if result.coverage < 0.98:
            lines.append(_tr("<span style='color:#c62828'>⚠ 覆盖率偏低（{0:.1%}）：{1} 个域没有可行的切分，"
                             "试试更小的面积帽或不同的行向步长</span>").format(
                result.coverage, len(result.uncovered_domains)))
        if result.uncovered_domains:
            lines.append(_tr("未覆盖域：{0}").format(result.uncovered_domains))
        self.summary.setText("<br>".join(lines))
        self.status.setText(_tr("完成：{0} 个分区，所需水头 {1:.2f} m").format(
            result.n_zones, h_req))
        self._fill_table(result)
        self.btn_write.setEnabled(result.n_zones > 0)
        self.btn_laterals.setEnabled(find_layer(_project(), "aqd_zones") is not None)

    def _next_zone_number(self) -> int:
        """写入时将使用的起始分区号（与 ZonePlanWriter 一致）"""
        try:
            from ..tools.zone_planner_writer import ZonePlanWriter
            return ZonePlanWriter(self.iface).next_zone_number(
                ZonePlanWriter(self.iface).layers())
        except Exception:
            return 1

    def _fill_table(self, result):
        cfg = result.config
        start = self._next_zone_number()
        self._table_start = start
        self.table.setRowCount(0)
        self.table.setRowCount(len(result.zones))
        for row, z in enumerate(result.zones):
            h = z.h_lo_exact if z.h_lo_exact is not None else z.h_lo
            loss = z.hf_main_mst if z.hf_main_mst is not None else z.hf_main
            ok = h + loss <= cfg.source_head_m + 1e-9
            vals = (f"Z{start + row:03d}", int(z.label), int(z.dom) + 1,
                    f"{z.area_m2 / 666.67:.2f}", f"{z.theta:g}",
                    inlet_label(z.inlet), _num(z.h_lo), _num(z.h_lo_exact),
                    _num(z.cu, 1), _num(z.q_lph if z.q_lph is not None else z.q_m3s * 3.6e6, 1),
                    _tr("满足") if ok else _tr("不足"))
            for col, v in enumerate(vals):
                self.table.setItem(row, col, _cell(
                    v, align_right=1 <= col <= 9, bold=(col == 10 and not ok)))

    # ── 写入 ──
    def write_options(self) -> dict:
        opts = {k: chk.isEnabled() and chk.isChecked()
                for k, chk in self.write_checks.items()}
        return opts

    def _on_write(self):
        if self._result is None or self._frame is None:
            return
        from ..tools.zone_planner_writer import ZonePlanWriter
        try:
            writer = ZonePlanWriter(self.iface)
            n_pipes, n_valves = writer.count_user_pipes()
            if (n_pipes or n_valves) and self._frame.get("replace", True):
                ret = QMessageBox.question(
                    self, "aQuaDrip",
                    _tr("项目里已有 {0} 条管道 / {1} 个阀门不是规划器生成的。\n\n"
                        "规划写入的支管 / 主管可能与它们重叠。仍要写入吗？").format(n_pipes, n_valves),
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                if ret != QMessageBox.Yes:
                    return
            info = writer.write(self._result, self._frame, self.write_options())
        except Exception as e:
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "aQuaDrip", _tr("写入失败：{0}").format(e))
            return
        self._table_start = info["start"]     # 以实际写入的起始号为准
        added = info["added"]
        self.status.setText(_tr("已写入：分区 {0} / 阀门 {1} / 管道 {2}").format(
            added.get("aqd_zones", 0), added.get("aqd_valves", 0), added.get("aqd_pipes", 0)))
        self.iface.messageBar().pushMessage(
            "aQuaDrip",
            _tr("分区规划已写入图层（{0} 个分区）。下一步：为分区生成毛管 → 生成交叉节点 → 运行模拟 / 轮灌。").format(
                added.get("aqd_zones", 0)),
            level=0, duration=10)
        self.btn_laterals.setEnabled(True)
        if info.get("n_blocked"):
            self.iface.messageBar().pushWarning(
                "aQuaDrip",
                _tr("{0} 条主管边绕不开相邻分区的支管 / 阀门，未写入；"
                    "请手动把这些进水口接到主管上").format(info["n_blocked"]))
        canvas = self.iface.mapCanvas()
        if canvas is not None:
            canvas.refreshAllLayers()

    def _on_generate_laterals(self):
        """为分区结果表里选中的分区生成毛管（分区须已写入 aqd_zones）"""
        rows = [ix.row() for ix in self.table.selectionModel().selectedRows()] \
            if self.table.selectionModel() else []
        if self._result is None or not rows:
            self.iface.messageBar().pushWarning(
                "aQuaDrip", _tr("请先在结果表里选中要生成毛管的分区（可多选）"))
            return
        zones_layer = find_layer(_project(), "aqd_zones")
        if zones_layer is None:
            self.iface.messageBar().pushWarning(
                "aQuaDrip", _tr("未找到 aqd_zones 图层，请先写入项目图层"))
            return
        # 标签沿用结果表的起始号——写入后再取「下一个分区号」会越过这些分区
        wanted = {f"Z{self._table_start + r:03d}" for r in rows}
        feats = [f for f in zones_layer.getFeatures()
                 if str(f.attribute("zone_id") or "") in wanted]
        if not feats:
            self.iface.messageBar().pushWarning(
                "aQuaDrip", _tr("所选分区尚未写入图层，请先点「写入项目图层」"))
            return
        try:
            from ..tools.lateral_generator import LateralGenerator
            LateralGenerator(self.iface).generate_for_zones(feats, zones_layer)
        except Exception as e:
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "aQuaDrip", _tr("生成毛管失败：{0}").format(e))
            return
        canvas = self.iface.mapCanvas()
        if canvas is not None:
            canvas.refreshAllLayers()


def _project():
    from qgis.core import QgsProject
    return QgsProject.instance()
