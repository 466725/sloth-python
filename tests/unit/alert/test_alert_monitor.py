"""Managed alert polling and Web lifecycle regression tests."""

import asyncio
from threading import Event
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine

from ai_stock.services.alert_monitor import AlertMonitor
from ai_stock_api.app import app_lifespan, create_app


def _config(interval=5):
    return SimpleNamespace(
        agent_event_monitor_interval_minutes=interval,
    )


def test_web_lifespan_starts_and_stops_alert_monitor():
    async def exercise():
        app = create_app()
        with (
            patch("ai_stock_api.app.AlertMonitor") as monitor_cls,
            patch("ai_stock_api.app.DecisionSignalOutcomeMonitor"),
        ):
            monitor = monitor_cls.return_value
            async with app_lifespan(app):
                monitor.start.assert_called_once_with()
                monitor.stop.assert_not_called()
            monitor.stop.assert_called_once_with()

    asyncio.run(exercise())


def test_web_lifespan_stops_monitor_on_failure():
    async def exercise():
        app = create_app()
        with (
            patch("ai_stock_api.app.AlertMonitor") as monitor_cls,
            patch("ai_stock_api.app.DecisionSignalOutcomeMonitor"),
        ):
            with pytest.raises(RuntimeError, match="request failed"):
                async with app_lifespan(app):
                    raise RuntimeError("request failed")
            monitor_cls.return_value.stop.assert_called_once_with()

    asyncio.run(exercise())


def test_poll_runs_immediately_and_picks_up_interval_changes():
    configs = iter([_config(), _config(interval=1)])
    monitor = AlertMonitor(config_provider=lambda: next(configs))
    worker = MagicMock()
    connection = MagicMock()
    connection.execute.return_value.scalar_one.return_value = 1
    with (
        patch("ai_stock.services.alert_monitor.time.monotonic", side_effect=[0, 60]),
        patch.object(monitor, "_stop_event") as stop,
    ):
        stop.is_set.side_effect = [False, False, True]
        monitor._poll(worker, connection, "test-lock")
    assert worker.run_once.call_count == 2


def test_stop_wakes_and_joins_background_thread():
    started = Event()
    monitor = AlertMonitor()

    def wait_for_stop():
        started.set()
        monitor._stop_event.wait()

    with patch.object(monitor, "_run", side_effect=wait_for_stop):
        monitor.start()
        assert started.wait(timeout=5)
        monitor.start()
        monitor.stop()
    assert monitor._thread is None


def test_retired_disable_setting_does_not_stop_monitoring():
    config = _config()
    config.agent_event_monitor_enabled = False
    monitor = AlertMonitor(config_provider=lambda: config)
    with (
        patch("ai_stock.services.alert_monitor.AlertWorker") as worker_cls,
        patch.object(monitor, "_leadership") as leadership,
        patch.object(monitor, "_poll", side_effect=lambda *_: monitor._stop_event.set()) as poll,
    ):
        connection = MagicMock()
        leadership.return_value.__enter__.return_value = (connection, "test-lock")
        monitor._run()
    worker_cls.assert_called_once()
    poll.assert_called_once_with(worker_cls.return_value, connection, "test-lock")


def test_lost_leadership_prevents_evaluation():
    monitor = AlertMonitor(config_provider=_config)
    worker = MagicMock()
    connection = MagicMock()
    connection.execute.return_value.scalar_one.return_value = 0
    with pytest.raises(RuntimeError, match="leadership"):
        monitor._poll(worker, connection, "test-lock")
    worker.run_once.assert_not_called()


def test_poll_failure_is_logged_and_retried(caplog):
    monitor = AlertMonitor(config_provider=_config)
    worker = MagicMock()
    connection = MagicMock()
    connection.execute.return_value.scalar_one.return_value = 1

    def run_once():
        if worker.run_once.call_count == 1:
            raise RuntimeError("quote fetch failed")
        monitor._stop_event.set()

    worker.run_once.side_effect = run_once
    with (
        patch("ai_stock.services.alert_monitor.AlertWorker", return_value=worker),
        patch.object(monitor, "_leadership") as leadership,
        patch.object(monitor._stop_event, "wait", return_value=False),
    ):
        leadership.return_value.__enter__.return_value = (connection, "test-lock")
        monitor._run()
    assert worker.run_once.call_count == 2
    assert "quote fetch failed" in caplog.text


def test_database_leadership_excludes_peer_and_is_released(mysql_db_url):
    engine = create_engine(mysql_db_url)
    worker = SimpleNamespace(service=SimpleNamespace(db=SimpleNamespace(_engine=engine)))
    first = AlertMonitor()
    peer = AlertMonitor()
    try:
        with first._leadership(worker) as (leader, _):
            assert leader is not None
            with peer._leadership(worker) as (follower, _):
                assert follower is None
        with peer._leadership(worker) as (replacement, _):
            assert replacement is not None
    finally:
        engine.dispose()
