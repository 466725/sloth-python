# -*- coding: utf-8 -*-
"""
Regression tests for single-stock notification behavior in StockAnalysisPipeline.
"""

import os
import sys
import threading
import time
import unittest
from unittest.mock import MagicMock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

from tests.unit.llm.litellm_stub import ensure_litellm_stub

ensure_litellm_stub()

from ai_stock.analyzer import AnalysisResult
from ai_stock.core.pipeline import StockAnalysisPipeline
from ai_stock.enums import ReportType


class _TrackingNotifier:
    def __init__(self):
        self.thread_names = []
        self.email_stock_codes = []
        self.sent_reports = []
        self._lock = threading.Lock()
        self._inflight = 0
        self.max_inflight = 0
        self.is_available = MagicMock(return_value=True)
        self.generate_dashboard_report = MagicMock(
            side_effect=lambda results: "dashboard:" + ",".join(r.code for r in results)
        )
        self.generate_brief_report = MagicMock(
            side_effect=lambda results: "brief:" + ",".join(r.code for r in results)
        )
        self.generate_single_stock_report = MagicMock(
            side_effect=lambda result: f"single:{result.code}"
        )
        self.send = MagicMock(side_effect=self._send)

    def _send(
        self,
        content,
        email_stock_codes=None,
        route_type=None,
        severity=None,
        dedup_key=None,
        cooldown_key=None,
    ):
        with self._lock:
            self._inflight += 1
            self.max_inflight = max(self.max_inflight, self._inflight)

        self.thread_names.append(threading.current_thread().name)
        self.email_stock_codes.append(email_stock_codes)
        self.sent_reports.append(content)
        time.sleep(0.01)

        with self._lock:
            self._inflight -= 1

        return True


def _make_result(code: str, success: bool = True) -> AnalysisResult:
    return AnalysisResult(
        code=code,
        name=f"股票{code}",
        sentiment_score=80,
        trend_prediction="看多",
        operation_advice="持有",
        analysis_summary="测试结果",
        success=success,
        error_message=None if success else "JSON解析失败",
    )


class TestPipelineSingleStockNotify(unittest.TestCase):


    def test_process_single_stock_direct_path_keeps_notify_compatibility(self):
        pipeline = StockAnalysisPipeline.__new__(StockAnalysisPipeline)
        pipeline.fetch_and_save_stock_data = MagicMock(return_value=(True, None))
        pipeline.analyze_stock = MagicMock(return_value=_make_result("600519"))
        pipeline.notifier = _TrackingNotifier()

        result = pipeline.process_single_stock(
            code="600519",
            single_stock_notify=True,
            report_type=ReportType.BRIEF,
            analysis_query_id="query-1",
        )

        self.assertIsNotNone(result)
        pipeline.notifier.generate_brief_report.assert_called_once_with([result])
        pipeline.notifier.send.assert_called_once_with(
            "brief:600519",
            email_stock_codes=["600519"],
            route_type="report",
            severity="info",
            dedup_key="report:single:600519:brief",
            cooldown_key="report:single:600519:brief",
        )

    def test_process_single_stock_updates_saved_diagnostics_after_notification(self):
        pipeline = StockAnalysisPipeline.__new__(StockAnalysisPipeline)
        pipeline.fetch_and_save_stock_data = MagicMock(return_value=(True, None))
        pipeline.analyze_stock = MagicMock(return_value=_make_result("600519"))
        pipeline.notifier = _TrackingNotifier()
        pipeline.db = MagicMock()
        pipeline.save_context_snapshot = False

        pipeline.process_single_stock(
            code="600519",
            single_stock_notify=True,
            report_type=ReportType.SIMPLE,
            analysis_query_id="query-1",
        )

        pipeline.db.update_analysis_history_diagnostics.assert_called_once()
        kwargs = pipeline.db.update_analysis_history_diagnostics.call_args.kwargs
        self.assertEqual(kwargs["query_id"], "query-1")
        self.assertEqual(kwargs["code"], "600519")
        self.assertEqual(kwargs["diagnostics"]["query_id"], "query-1")
        self.assertEqual(kwargs["diagnostics"]["notification_runs"][-1]["status"], "success")


    def test_process_single_stock_direct_path_does_not_notify_when_failed(self):
        pipeline = StockAnalysisPipeline.__new__(StockAnalysisPipeline)
        pipeline.fetch_and_save_stock_data = MagicMock(return_value=(True, None))
        pipeline.analyze_stock = MagicMock(return_value=_make_result("600519", success=False))
        pipeline.notifier = _TrackingNotifier()

        result = pipeline.process_single_stock(
            code="600519",
            single_stock_notify=True,
            report_type=ReportType.BRIEF,
            analysis_query_id="query-1",
        )

        self.assertIsNotNone(result)
        self.assertFalse(result.success)
        pipeline.notifier.generate_brief_report.assert_not_called()
        pipeline.notifier.send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
