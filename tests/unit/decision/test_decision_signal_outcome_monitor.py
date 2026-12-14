"""Tests for background signal outcome evaluation."""

import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine

from ai_stock.services.alert_monitor import AlertMonitor
from ai_stock.services.decision_signal_outcome_monitor import DecisionSignalOutcomeMonitor
from ai_stock_api.app import app_lifespan, create_app


def test_monitor_evaluates_only_first_six_and_continues_after_failure(caplog):
    config = MagicMock()
    config.get_config.return_value = {
        "items": [{"key": "STOCK_LIST", "value": "A,B,C,D,E,F,G"}]
    }
    worker = MagicMock()
    worker.run_outcomes.side_effect = [
        RuntimeError("provider failed"),
        *[{"evaluated": 1, "skipped": 0} for _ in range(5)],
    ]
    monitor = DecisionSignalOutcomeMonitor(config)
    monitor._run_once(worker)
    assert [call.kwargs["stock_code"] for call in worker.run_outcomes.call_args_list] == [
        "A", "B", "C", "D", "E", "F"
    ]
    assert all(call.kwargs["fetch_missing"] for call in worker.run_outcomes.call_args_list)
    assert "provider failed" in caplog.text


def test_monitor_checks_leadership_and_runs_immediately():
    monitor = DecisionSignalOutcomeMonitor(MagicMock())
    worker = MagicMock()
    connection = MagicMock()
    connection.execute.return_value.scalar_one.return_value = 1
    with patch.object(monitor, "_run_once", side_effect=lambda _: monitor._stop_event.set()) as run:
        monitor._poll(worker, connection, "lock")
    run.assert_called_once_with(worker)

    monitor._stop_event.clear()
    connection.execute.return_value.scalar_one.return_value = 0
    with pytest.raises(RuntimeError, match="leadership"):
        monitor._poll(worker, connection, "lock")


def test_outcome_leadership_is_exclusive_and_independent_of_alerts(mysql_db_url):
    engine = create_engine(mysql_db_url)
    db = SimpleNamespace(_engine=engine)
    alert_worker = SimpleNamespace(service=SimpleNamespace(db=db))
    outcome_worker = SimpleNamespace(repo=SimpleNamespace(db=db))
    alert = AlertMonitor()
    first = DecisionSignalOutcomeMonitor(MagicMock())
    second = DecisionSignalOutcomeMonitor(MagicMock())
    try:
        with alert._leadership(alert_worker) as (alert_connection, _):
            assert alert_connection is not None
            with first._leadership(outcome_worker) as (leader, _):
                assert leader is not None
                with second._leadership(outcome_worker) as (follower, _):
                    assert follower is None
        with second._leadership(outcome_worker) as (replacement, _):
            assert replacement is not None
    finally:
        engine.dispose()


def test_web_lifespan_starts_and_stops_outcome_monitor():
    async def exercise():
        app = create_app()
        with (
            patch("ai_stock_api.app.AlertMonitor"),
            patch("ai_stock_api.app.DecisionSignalOutcomeMonitor") as monitor_cls,
        ):
            async with app_lifespan(app):
                monitor_cls.return_value.start.assert_called_once_with()
                monitor_cls.return_value.stop.assert_not_called()
            monitor_cls.return_value.stop.assert_called_once_with()

    asyncio.run(exercise())
