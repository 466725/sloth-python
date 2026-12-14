"""Background signal outcome evaluation managed by the Web application."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import Connection, text

from ai_stock.services.alert_monitor import AlertMonitor
from ai_stock.services.decision_signal_outcome_service import DecisionSignalOutcomeService
from ai_stock.services.system_config_service import SystemConfigService, read_watchlist_codes
from ai_stock.utils.sanitize import sanitize_diagnostic_text

logger = logging.getLogger(__name__)

_INTERVAL_SECONDS = 6 * 60 * 60
_LEADERSHIP_RETRY_SECONDS = 5
_WATCHLIST_LIMIT = 6
_BATCH_LIMIT = 100


class DecisionSignalOutcomeMonitor(AlertMonitor):
    """Run one independent evaluator per database while the Web app is running."""

    _lock_prefix = "dsa:signal-outcomes:"
    _thread_name = "signal-outcome-monitor"

    def __init__(self, config_service: SystemConfigService) -> None:
        super().__init__()
        self.config_service = config_service

    @staticmethod
    def _worker_engine(worker: Any):
        return worker.repo.db._engine

    def _run_once(self, worker: DecisionSignalOutcomeService) -> None:
        codes = list(dict.fromkeys(read_watchlist_codes(self.config_service)[:_WATCHLIST_LIMIT]))
        for code in codes:
            if self._stop_event.is_set():
                break
            try:
                result = worker.run_outcomes(
                    stock_code=code, limit=_BATCH_LIMIT, fetch_missing=True
                )
                logger.info(
                    "[SignalOutcomes] %s: evaluated=%s, skipped=%s",
                    code,
                    result["evaluated"],
                    result["skipped"],
                )
            except Exception as exc:
                logger.warning(
                    "[SignalOutcomes] Evaluation failed for %s; will retry: %s",
                    code,
                    sanitize_diagnostic_text(str(exc)),
                )

    def _poll(self, worker: Any, connection: Connection, lock_name: str) -> None:
        while not self._stop_event.is_set():
            owned = connection.execute(
                text("SELECT IS_USED_LOCK(:name) = CONNECTION_ID()"), {"name": lock_name}
            ).scalar_one()
            connection.commit()
            if owned != 1:
                raise RuntimeError("Signal outcome monitor leadership was lost")
            self._run_once(worker)
            self._stop_event.wait(_INTERVAL_SECONDS)

    def _run(self) -> None:
        worker = None
        while not self._stop_event.is_set():
            try:
                if worker is None:
                    worker = DecisionSignalOutcomeService()
                with self._leadership(worker) as (connection, lock_name):
                    if connection is not None:
                        logger.info("[SignalOutcomes] Automatic evaluation active")
                        self._poll(worker, connection, lock_name)
            except Exception as exc:
                logger.warning(
                    "[SignalOutcomes] Monitoring failed; retrying: %s",
                    sanitize_diagnostic_text(str(exc)),
                )
            self._stop_event.wait(_LEADERSHIP_RETRY_SECONDS)
