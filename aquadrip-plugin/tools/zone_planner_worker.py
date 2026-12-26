# -*- coding: utf-8 -*-
"""ZonePlannerWorker — 后台分区规划运行器

在 QThread 中依次执行：规划（plan）→ 精确复核（verify，可选）→ 树状主管
（design_mainline，可选）。网格 / 配置等纯 Python 数据由主线程事先准备好
（见 tools/zone_planner_io.py），后台线程不触碰 QGIS 图层。
"""

import traceback

from qgis.PyQt.QtCore import QObject, pyqtSignal
from qgis.PyQt.QtWidgets import QApplication

from .zone_evaluate import limit_blas_threads


def _tr(msg: str) -> str:
    return QApplication.translate("ZonePlannerWorker", msg)


class ZonePlannerWorker(QObject):
    """后台规划 Worker（必须在 QThread 中运行）"""

    progress_changed = pyqtSignal(int, str)   # (0-100, 描述)
    finished = pyqtSignal(object)              # PlanResult
    error_occurred = pyqtSignal(str)           # 错误 / 取消消息

    def __init__(self, job: dict, parent=None):
        """
        job: {grid: PriorityGrid, config: PlannerConfig, source_xy: (x, y) | None,
              tag: str, verify: bool, mainline: "optimal" | "greedy" | None}
        """
        super().__init__(parent)
        self._job = job
        self._cancelled = False

    def cancel(self):
        """请求取消（在下一个检查点生效）"""
        self._cancelled = True

    def is_cancelled(self) -> bool:
        return self._cancelled

    def _emit_progress(self, lo: float, hi: float):
        def _cb(frac: float, msg: str):
            self.progress_changed.emit(int(round((lo + (hi - lo) * frac) * 100)), msg)
        return _cb

    def run(self):
        """后台执行规划（由 QThread.started 信号触发）"""
        from wdrip.zoning import ZoningCancelled, design_mainline, plan, verify
        job = self._job
        _lim = limit_blas_threads()
        try:
            cancel = self.is_cancelled
            result = plan(job["grid"], job["config"], source_xy=job.get("source_xy"),
                          tag=job.get("tag") or "plan", cancel=cancel,
                          progress=self._emit_progress(0.0, 0.80))
            if job.get("verify"):
                verify(result, cancel=cancel,
                       progress=self._emit_progress(0.80, 0.97))
            ml = job.get("mainline")
            if ml:
                if cancel():
                    raise ZoningCancelled("规划已取消")
                self.progress_changed.emit(98, _tr("设计树状主管…"))
                design_mainline(result, optimal=(ml != "greedy"))
            self.finished.emit(result)
        except ZoningCancelled:
            self.error_occurred.emit(_tr("规划已取消"))
        except Exception as e:
            self.error_occurred.emit(f"{e}\n{traceback.format_exc()}")
