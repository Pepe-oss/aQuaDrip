# -*- coding: utf-8 -*-
"""ZoneEvaluateDialog — 分区水力评估（只读）

对活动图层上选中的多边形（田块 / 规划分区 / 任意多边形层）逐个做精确水力
评估：枚举全部进口候选，求满足最低滴头压力的最小进口水头 H_lo、流量帽
对应的 H_cap、区流量与 CU，并与水源水头比较。结果只在界面上显示，
可导出 CSV、以临时内存图层显示在地图上；不修改项目数据。

求解在后台线程进行（ZoneEvaluateWorker），可随时取消。
"""

from qgis.PyQt.QtCore import Qt, QThread
from qgis.PyQt.QtWidgets import (
    QApplication, QCheckBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGroupBox, QHBoxLayout, QHeaderView, QLabel, QProgressBar, QPushButton,
    QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QMessageBox,
)

from ..tools.zone_evaluate import (DEFAULT_PARAMS, PARAM_LABELS, ZoneEvaluator,
                                   ZoneEvaluateWorker, inlet_label, write_csv)


def _tr(msg: str) -> str:
    return QApplication.translate("ZoneEvaluateDialog", msg)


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


def _num(v, nd=1):
    if v is None or v != v:
        return ""
    return f"{v:.{nd}f}"


SUMMARY_HEADERS = ("名称", "形状", "面积(m²)", "滴头数", "覆盖率η", "最优进水口",
                   "H_lo(m)", "H_cap(m)", "流量(L/h)", "CU(%)", "结论")
DETAIL_HEADERS = ("进水口", "覆盖率η", "H_lo(m)", "H_cap(m)", "流量(L/h)",
                  "CU(%)", "最不利压力(m)", "滴头数", "说明")


class ZoneEvaluateDialog(QDialog):
    """分区水力评估对话框"""

    def __init__(self, iface, parent=None):
        super().__init__(parent or iface.mainWindow())
        self.iface = iface
        self.evaluator = ZoneEvaluator(iface)
        self._layer = None
        self._feats = []
        self._job = None
        self._results = None
        self._thread = None
        self._worker = None

        self.setWindowTitle(_tr("aQuaDrip 分区水力评估"))
        self.setMinimumSize(820, 640)
        self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        layout = QVBoxLayout(self)

        # ── 输入 ──
        top = QHBoxLayout()
        self.input_label = QLabel(_tr("请先在地图上选中要评估的多边形"))
        self.input_label.setWordWrap(True)
        top.addWidget(self.input_label, 1)
        self.btn_reload = QPushButton(_tr("↻ 重新读取选中要素"))
        self.btn_reload.clicked.connect(self.reload_selection)
        top.addWidget(self.btn_reload)
        layout.addLayout(top)

        box = QGroupBox(_tr("滴灌规格与评估条件"))
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        self.spins = {}

        def spin(key, lo, hi, dec, step, suffix=""):
            s = QDoubleSpinBox()
            s.setRange(lo, hi)
            s.setDecimals(dec)
            s.setSingleStep(step)
            if suffix:
                s.setSuffix(suffix)
            self.spins[key] = s
            return s

        form.addRow(_tr("毛管间距 (m)"), spin("lateral_spacing", 0.05, 20.0, 2, 0.05))
        form.addRow(_tr("滴头间距 (m)"), spin("emitter_spacing", 0.05, 5.0, 2, 0.05))
        form.addRow(_tr("滴头系数 k (L/h·m⁻ˣ)"), spin("emitter_k", 0.01, 50.0, 3, 0.01))
        form.addRow(_tr("流态指数 x"), spin("emitter_x", 0.01, 1.5, 2, 0.05))
        form.addRow(_tr("毛管内径 (mm)"), spin("lateral_d_mm", 4.0, 200.0, 1, 1.0))
        form.addRow(_tr("糙率 C"), spin("roughness", 60.0, 160.0, 0, 1.0))
        form.addRow(_tr("支管内径 (mm)"), spin("submain_d_mm", 20.0, 400.0, 1, 5.0))
        form.addRow(_tr("最低滴头压力 (m)"), spin("h_min_req", 0.0, 50.0, 1, 0.5))

        src_row = QHBoxLayout()
        self.spins_source = spin("source_head_m", 0.0, 500.0, 1, 0.5)
        self.chk_source = QCheckBox(_tr("与水源水头比较"))
        self.chk_source.setChecked(True)
        self.chk_source.toggled.connect(self.spins_source.setEnabled)
        src_row.addWidget(self.spins_source, 1)
        src_row.addWidget(self.chk_source)
        form.addRow(_tr("水源水头 (m)"), src_row)
        form.addRow(_tr("分区流量帽 (L/h)"), spin(
            "flow_cap_lph", 0.0, 1e7, 0, 1000.0, suffix=" " + _tr("0 = 不算")))
        box.setLayout(form)
        layout.addWidget(box)

        note = QLabel(_tr("逐进口候选精确求解（平地、Hazen-Williams）。非凸多边形按凸包评估；"
                          "毛管按南北向、支管按东西向理解。本工具不修改项目数据。"))
        note.setStyleSheet("color: gray; font-size: 11px;")
        note.setWordWrap(True)
        layout.addWidget(note)

        # ── 运行 ──
        run_row = QHBoxLayout()
        self.btn_run = QPushButton(_tr("▶ 开始评估"))
        self.btn_run.setStyleSheet("font-weight: bold;")
        self.btn_run.clicked.connect(self._on_run)
        run_row.addWidget(self.btn_run)
        self.btn_cancel = QPushButton(_tr("✕ 取消"))
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self._on_cancel)
        run_row.addWidget(self.btn_cancel)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        run_row.addWidget(self.progress, 1)
        self.status = QLabel("")
        self.status.setMinimumWidth(220)
        run_row.addWidget(self.status)
        layout.addLayout(run_row)

        # ── 结果 ──
        splitter = QSplitter(Qt.Vertical)
        self.table = QTableWidget(0, len(SUMMARY_HEADERS))
        self.table.setHorizontalHeaderLabels([_tr(h) for h in SUMMARY_HEADERS])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self._fill_detail)
        splitter.addWidget(self.table)
        self.detail = QTableWidget(0, len(DETAIL_HEADERS))
        self.detail.setHorizontalHeaderLabels([_tr(h) for h in DETAIL_HEADERS])
        self.detail.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.detail.setEditTriggers(QTableWidget.NoEditTriggers)
        splitter.addWidget(self.detail)
        splitter.setSizes([260, 220])
        layout.addWidget(splitter, 1)

        # ── 导出 / 显示 ──
        bottom = QHBoxLayout()
        self.btn_csv = QPushButton(_tr("保存 CSV"))
        self.btn_csv.clicked.connect(self._on_save_csv)
        self.btn_csv.setEnabled(False)
        bottom.addWidget(self.btn_csv)
        self.btn_map = QPushButton(_tr("在地图上显示"))
        self.btn_map.clicked.connect(self._on_show_map)
        self.btn_map.setEnabled(False)
        bottom.addWidget(self.btn_map)
        bottom.addStretch(1)
        self.btn_close = QPushButton(_tr("关闭"))
        self.btn_close.clicked.connect(self.reject)
        bottom.addWidget(self.btn_close)
        layout.addLayout(bottom)

        self.set_params(dict(DEFAULT_PARAMS))
        self.reload_selection()

    # ── 输入 ──
    def set_params(self, p: dict):
        for key, s in self.spins.items():
            if key in p and p[key] is not None:
                s.setValue(float(p[key]))

    def params(self) -> dict:
        p = {key: s.value() for key, s in self.spins.items()}
        if not self.chk_source.isChecked():
            p["source_head_m"] = None
        return p

    def reload_selection(self):
        """读取当前活动图层的选中要素并预填规格"""
        layer, feats = self.evaluator.selected_polygons()
        self._layer, self._feats = layer, list(feats or [])
        if layer is None:
            self.input_label.setText(_tr("请先在图层面板选中多边形图层和要素（可多选）"))
            self.btn_run.setEnabled(False)
            return
        self.set_params(self._prefill_params())
        self.input_label.setText(
            _tr("图层「{0}」：已选中 {1} 个多边形").format(layer.name(), len(self._feats)))
        self.btn_run.setEnabled(True)

    def _prefill_params(self) -> dict:
        from ..tools.zone_evaluate import params_from_features
        try:
            return params_from_features(self._feats)
        except Exception:
            return dict(DEFAULT_PARAMS)

    # ── 运行 ──
    def _on_run(self):
        try:
            job = self.evaluator.prepare_job(self._layer, self._feats, self.params())
        except Exception as e:
            QMessageBox.warning(self, "aQuaDrip", str(e))
            return
        self._job = job
        self._results = None
        self.btn_run.setEnabled(False)
        self.btn_reload.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.btn_csv.setEnabled(False)
        self.btn_map.setEnabled(False)
        self.progress.setValue(0)
        self.status.setText(_tr("评估中…"))

        worker = ZoneEvaluateWorker(job)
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

    def _on_finished(self, results):
        self._results = results
        self.progress.setValue(100)
        n_ok = sum(1 for r in results if r.get("evaluation") is not None)
        n_fail = sum(1 for r in results if r.get("evaluation") is not None
                     and r["evaluation"].meets_source is False)
        self.status.setText(_tr("完成：{0} 个分区，{1} 个水头不足").format(n_ok, n_fail))
        self.fill_results(results)
        self.btn_csv.setEnabled(True)
        self.btn_map.setEnabled(True)

    def _on_error(self, msg: str):
        self.progress.setValue(0)
        self.status.setText(_tr("已停止"))
        if _tr("评估已取消") not in msg:
            QMessageBox.critical(self, "aQuaDrip", msg)

    def _on_thread_done(self):
        """后台线程结束后恢复按钮"""
        self._thread = None
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None
        self.btn_run.setEnabled(self._layer is not None)
        self.btn_reload.setEnabled(True)
        self.btn_cancel.setEnabled(False)

    def _on_cancel(self):
        if self._worker is not None:
            self._worker.cancel()
            self.status.setText(_tr("正在取消…"))

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.isRunning()

    def cancel_and_wait(self, ms: int = 15000) -> bool:
        """取消后台评估并等待线程结束；返回是否已结束"""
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
    def fill_results(self, results):
        self._results = results
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(0)
        self.table.setRowCount(len(results))
        for row, r in enumerate(results):
            item, ev, err = r["item"], r.get("evaluation"), r.get("error")
            best = ev.best if ev is not None else None
            if ev is None:
                verdict = _tr("失败：{0}").format(err or "")
            elif best is None:
                verdict = _tr("无可行进口（覆盖率不足或水头不够）")
            elif ev.meets_source is None:
                verdict = _tr("未与水源比较")
            elif ev.meets_source:
                verdict = _tr("满足")
            else:
                verdict = _tr("水头不足（需 {0} m）").format(f"{best.h_lo:.1f}")
            vals = (
                item["name"],
                _tr("凸") if (ev is not None and ev.convex) else (_tr("凸包") if ev is not None else ""),
                _num(ev.area_m2, 0) if ev is not None else "",
                best.n_emitters if best is not None else "",
                _num(best.eta, 2) if best is not None else "",
                inlet_label(best.cid) if best is not None else "",
                _num(best.h_lo, 2) if best is not None else "",
                _num(best.h_cap, 2) if best is not None else "",
                _num(best.q_lph, 1) if best is not None else "",
                _num(best.cu, 1) if best is not None else "",
                verdict)
            for col, v in enumerate(vals):
                self.table.setItem(row, col, _cell(
                    v, align_right=2 <= col <= 9, bold=(col == 10 and ev is not None
                                                        and ev.meets_source is False)))
        self.table.setUpdatesEnabled(True)
        if results:
            self.table.selectRow(0)
        else:
            self.detail.setRowCount(0)

    def _fill_detail(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows or self._results is None:
            return
        r = self._results[rows[0].row()]
        ev = r.get("evaluation")
        self.detail.setUpdatesEnabled(False)
        self.detail.setRowCount(0)
        if ev is not None:
            self.detail.setRowCount(len(ev.inlets))
            for row, res in enumerate(ev.inlets):
                if res.error:
                    note = res.error
                elif res.censored:
                    note = _tr("截尾：二分上界处仍达不到最低压力")
                elif not res.eligible:
                    note = _tr("覆盖率低于 {0}").format(f"{ev.eta_min:.2f}")
                elif ev.best is not None and res.cid == ev.best.cid:
                    note = _tr("最优")
                else:
                    note = ""
                vals = (inlet_label(res.cid), _num(res.eta, 3), _num(res.h_lo, 2),
                        _num(res.h_cap, 2), _num(res.q_lph, 1), _num(res.cu, 1),
                        _num(res.h_min, 2), res.n_emitters if res.n_emitters is not None else "",
                        note)
                for col, v in enumerate(vals):
                    self.detail.setItem(row, col, _cell(
                        v, align_right=1 <= col <= 7,
                        bold=(ev.best is not None and res.cid == ev.best.cid)))
        self.detail.setUpdatesEnabled(True)

    # ── 导出 / 显示 ──
    def _on_save_csv(self):
        if not self._results:
            return
        path, _f = QFileDialog.getSaveFileName(
            self, _tr("保存评估结果"), "zone_evaluation.csv", "CSV (*.csv)")
        if not path:
            return
        if not path.lower().endswith(".csv"):
            path += ".csv"
        try:
            n = write_csv(path, self._results)
        except Exception as e:
            QMessageBox.critical(self, "aQuaDrip", _tr("保存失败：{0}").format(e))
            return
        self.iface.messageBar().pushMessage(
            "aQuaDrip", _tr("已保存 {0} 行到 {1}").format(n, path), level=0, duration=5)

    def _on_show_map(self):
        if not self._results or self._job is None:
            return
        try:
            self.evaluator.show_on_map(self._results, self._job.get("crs"))
        except Exception as e:
            QMessageBox.critical(self, "aQuaDrip", _tr("显示失败：{0}").format(e))
            return
        canvas = self.iface.mapCanvas()
        if canvas is not None:
            canvas.refreshAllLayers()
