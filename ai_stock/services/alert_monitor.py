"""Lifecycle-managed alert polling shared by Web and scheduled entry points."""

from __future__ import annotations

import hashlib
import logging
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from threading import Event, Thread

from sqlalchemy import Connection, text
from sqlalchemy.exc import SQLAlchemyError

from ai_stock.config import Config, get_config
from ai_stock.services.alert_worker import AlertWorker
from ai_stock.utils.sanitize import sanitize_diagnostic_text

logger = logging.getLogger(__name__)
_CONFIG_CHECK_SECONDS = 5


class AlertMonitor:
    """Run one elected alert worker per database, without blocking API requests."""

    def __init__(self, config_provider: Callable[[], Config] = get_config) -> None:
        self.config_provider = config_provider
        self._stop_event = Event()
        self._thread: Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = Thread(target=self._run, name="alert-monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None

    @contextmanager
    def _leadership(self, worker: AlertWorker) -> Generator[tuple[Connection | None, str]]:
        engine = worker.service.db._engine
        database = str(engine.url.database)
        lock_name = "dsa:alert-monitor:" + hashlib.sha256(database.encode()).hexdigest()[:32]
        # MySQL advisory locks are connection-scoped, so all processes/containers
        # using this database elect one monitor without adding a lease table.
        with engine.connect() as connection:
            acquired = False
            try:
                result = connection.execute(text("SELECT GET_LOCK(:name, 0)"), {"name": lock_name}).scalar_one()
                if result not in (0, 1):
                    raise RuntimeError("Unable to acquire alert monitor leadership")
                acquired = result == 1
                connection.commit()
                yield connection if acquired else None, lock_name
            finally:
                if acquired:
                    try:
                        connection.execute(text("SELECT RELEASE_LOCK(:name)"), {"name": lock_name})
                        connection.commit()
                    except SQLAlchemyError as exc:
                        logger.warning(
                            "[AlertMonitor] Failed to release leadership: %s",
                            sanitize_diagnostic_text(str(exc)),
                        )
                        # Never return a possibly locked connection to the pool.
                        connection.invalidate()

    def _poll(self, worker: AlertWorker, connection: Connection, lock_name: str) -> None:
        last_run: float | None = None
        while not self._stop_event.is_set():
            config = self.config_provider()
            if not config.agent_event_monitor_enabled:
                return
            owned = connection.execute(
                text("SELECT IS_USED_LOCK(:name) = CONNECTION_ID()"), {"name": lock_name}
            ).scalar_one()
            connection.commit()
            if owned != 1:
                raise RuntimeError("Alert monitor leadership was lost")

            now = time.monotonic()
            interval = max(1, config.agent_event_monitor_interval_minutes) * 60
            if last_run is None or now - last_run >= interval:
                worker.run_once()
                last_run = now
            self._stop_event.wait(_CONFIG_CHECK_SECONDS)

    def _run(self) -> None:
        worker: AlertWorker | None = None
        while not self._stop_event.is_set():
            try:
                config = self.config_provider()
                if config.agent_event_monitor_enabled:
                    if worker is None:
                        worker = AlertWorker(config_provider=self.config_provider)
                    with self._leadership(worker) as (connection, lock_name):
                        if connection is not None:
                            logger.info("[AlertMonitor] Automatic alert monitoring active")
                            self._poll(worker, connection, lock_name)
                        else:
                            logger.debug("[AlertMonitor] Another process is monitoring alerts")
            except Exception as exc:
                logger.warning(
                    "[AlertMonitor] Polling failed; retrying: %s",
                    sanitize_diagnostic_text(str(exc)),
                )
            self._stop_event.wait(_CONFIG_CHECK_SECONDS)
