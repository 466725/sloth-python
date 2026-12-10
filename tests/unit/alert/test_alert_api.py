# -*- coding: utf-8 -*-
"""Integration tests for Alert API MVP (Issue #1202 P1)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Session

try:
    import litellm  # noqa: F401
except ModuleNotFoundError:
    sys.modules["litellm"] = MagicMock()

from ai_stock.config import Config
from ai_stock.repositories.alert_repo import RETIRED_RULES_MIGRATION, AlertRepository
from ai_stock.services.alert_service import AlertService
from ai_stock.storage import (
    AlertCooldownRecord,
    AlertNotificationRecord,
    AlertRuleRecord,
    AlertTriggerRecord,
    Base,
    DatabaseManager,
    DatabaseSchemaMigration,
)
from ai_stock_api.app import create_app


@pytest.mark.usefixtures("mysql_unittest")
class AlertApiTestCase(unittest.TestCase):
    """Alert API contract tests for P1 rule and history endpoints."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.env_path = self.data_dir / ".env"
        self.env_path.write_text(
            "\n".join(
                [
                    "STOCK_LIST=600519",
                    "GEMINI_API_KEY=test",
                    'AGENT_EVENT_ALERT_RULES_JSON=[{"stock_code":"000001","alert_type":"price_change_percent","direction":"up","change_pct":10}]',
                    f"DATABASE_URL={self.mysql_db_url}",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        os.environ["ENV_FILE"] = str(self.env_path)
        Config.reset_instance()
        DatabaseManager.reset_instance()
        app = create_app(static_dir=self.data_dir / "empty-static")
        self.client = TestClient(app)
        self.db = DatabaseManager.get_instance()

    def tearDown(self) -> None:
        DatabaseManager.reset_instance()
        Config.reset_instance()
        os.environ.pop("ENV_FILE", None)
        self.temp_dir.cleanup()

    def _create_rule(self, payload: dict | None = None) -> dict:
        body = {
            "target_scope": "single_symbol",
            "target": "600519",
            "alert_type": "price_change_percent",
            "parameters": {"direction": "up", "change_pct": 1800},
            "severity": "warning",
            "enabled": True,
        }
        if payload:
            body.update(payload)
        resp = self.client.post("/api/v1/alerts/rules", json=body)
        self.assertEqual(resp.status_code, 200, resp.text)
        return resp.json()

    def test_only_price_change_is_accepted_by_create_update_and_filters(self) -> None:
        rule = self._create_rule()
        for retired in (
            "price_cross",
            "volume_spike",
            "ma_price_cross",
            "rsi_threshold",
            "macd_cross",
            "kdj_cross",
            "cci_threshold",
            "market_light_status",
            "market_light_score_drop",
            "sentiment_shift",
            "risk_flag",
            "custom",
        ):
            with self.subTest(alert_type=retired):
                body = {
                    "target": "600519",
                    "alert_type": retired,
                    "parameters": {"direction": "up", "change_pct": 3},
                }
                self.assertEqual(
                    self.client.post("/api/v1/alerts/rules", json=body).status_code, 422
                )
                self.assertEqual(
                    self.client.patch(
                        f"/api/v1/alerts/rules/{rule['id']}",
                        json={"alert_type": retired},
                    ).status_code,
                    422,
                )
                self.assertEqual(
                    self.client.get(
                        "/api/v1/alerts/rules",
                        params={"alert_type": retired},
                    ).status_code,
                    422,
                )
        for request in (
            ("post", "/api/v1/alerts/rules", {"target_scope": "watchlist"}),
            ("patch", f"/api/v1/alerts/rules/{rule['id']}", {"target_scope": "watchlist"}),
        ):
            method, endpoint, payload = request
            with self.subTest(method=method):
                self.assertEqual(
                    getattr(self.client, method)(endpoint, json=payload).status_code, 422
                )
        self.assertEqual(self.client.get("/api/v1/alerts/rules").json()["total"], 1)
        self.assertEqual(
            self.client.post(
                "/api/v1/alerts/rules",
                json={
                    "target_scope": "market",
                    "target": "cn",
                    "alert_type": "price_change_percent",
                    "parameters": {"direction": "up", "change_pct": 3},
                },
            ).status_code,
            422,
        )

    def test_retired_rule_cleanup_is_idempotent_and_preserves_price_change_history(self) -> None:
        retained = self._create_rule()
        repo = AlertRepository(self.db)
        retired_types = (
            "price_cross",
            "volume_spike",
            "ma_price_cross",
            "rsi_threshold",
            "macd_cross",
            "kdj_cross",
            "cci_threshold",
            "market_light_status",
            "market_light_score_drop",
        )
        retired_ids = []
        for alert_type in retired_types:
            row = repo.create_rule(
                {
                    "name": "Retired rule",
                    "target_scope": "single_symbol",
                    "target": "600519",
                    "alert_type": alert_type,
                    "parameters": "{}",
                    "enabled": False,
                }
            )
            retired_ids.append(row.id)
        retired_scope = repo.create_rule(
            {
                "name": "Watchlist rule",
                "target_scope": "watchlist",
                "target": "default",
                "alert_type": "price_change_percent",
                "parameters": "{}",
                "enabled": False,
            }
        )
        for rule_id in [retained["id"], *retired_ids, retired_scope.id]:
            trigger = repo.create_trigger(
                {
                    "rule_id": rule_id,
                    "target": "600519",
                    "status": "triggered",
                }
            )
            repo.record_notification_attempt(
                {
                    "trigger_id": trigger.id,
                    "channel": "email",
                    "success": True,
                }
            )
            repo.upsert_cooldown(
                rule_id=rule_id,
                rule_key=str(rule_id),
                target="600519",
                severity="warning",
                last_triggered_at=datetime.now(),
                cooldown_until=datetime.now() + timedelta(hours=1),
                reason="test",
            )

        with self.db.get_session() as session:
            session.delete(session.get(DatabaseSchemaMigration, RETIRED_RULES_MIGRATION))
            session.commit()
        with self.assertLogs("ai_stock.repositories.alert_repo", level="WARNING"):
            cleaned_repo = AlertRepository(self.db)
        self.assertEqual(cleaned_repo.delete_retired_rules(), 0)
        with self.db.get_session() as session:
            self.assertEqual(
                [row.id for row in session.query(AlertRuleRecord).all()], [retained["id"]]
            )
            triggers = {row.rule_id: row for row in session.query(AlertTriggerRecord).all()}
            self.assertEqual(set(triggers), {retained["id"], retired_scope.id})
            self.assertEqual(
                {row.trigger_id for row in session.query(AlertNotificationRecord).all()},
                {triggers[retained["id"]].id, triggers[retired_scope.id].id},
            )
            self.assertEqual(
                {row.rule_id for row in session.query(AlertCooldownRecord).all()},
                {retained["id"]},
            )

    def test_retired_rule_cleanup_avoids_mysql_self_referencing_delete(self) -> None:
        repo = AlertRepository(self.db)
        with patch.object(self.db, "get_session") as get_session:
            session = get_session.return_value.__enter__.return_value
            session.execute.return_value.rowcount = 0
            repo.delete_retired_rules()
        statement = session.execute.call_args_list[-1].args[0]
        sql = str(statement.compile(dialect=mysql.dialect()))
        self.assertNotIn("SELECT", sql)
        self.assertIn("alert_rules.alert_type !=", sql)
        self.assertIn("alert_rules.target_scope !=", sql)

    def test_retired_rule_migration_runs_once_with_concurrent_repositories(self) -> None:
        repo = AlertRepository(self.db)
        retired = repo.create_rule(
            {
                "name": "Retired",
                "target": "600519",
                "alert_type": "price_cross",
                "parameters": "{}",
                "enabled": False,
            }
        )
        with self.db.get_session() as session:
            session.delete(session.get(DatabaseSchemaMigration, RETIRED_RULES_MIGRATION))
            session.commit()

        barrier = threading.Barrier(8)
        errors = []
        original_cleanup = AlertRepository._delete_retired_rules

        def create_repo():
            try:
                barrier.wait(timeout=10)
                AlertRepository(self.db)
            except Exception as exc:
                errors.append(exc)

        with patch.object(
            AlertRepository, "_delete_retired_rules", side_effect=original_cleanup
        ) as cleanup:
            threads = [threading.Thread(target=create_repo) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=20)
            self.assertFalse(any(thread.is_alive() for thread in threads))
            self.assertEqual(errors, [])
            AlertRepository(self.db)
            self.assertEqual(cleanup.call_count, 1)

        with self.db.get_session() as session:
            self.assertIsNone(session.get(AlertRuleRecord, retired.id))
            self.assertIsNotNone(session.get(DatabaseSchemaMigration, RETIRED_RULES_MIGRATION))

    def test_failed_retired_rule_migration_is_retried(self) -> None:
        with self.db.get_session() as session:
            marker = session.get(DatabaseSchemaMigration, RETIRED_RULES_MIGRATION)
            if marker is not None:
                session.delete(marker)
                session.commit()

        with patch.object(
            AlertRepository, "_delete_retired_rules", side_effect=RuntimeError("cleanup failed")
        ):
            with self.assertRaisesRegex(RuntimeError, "cleanup failed"):
                AlertRepository(self.db)
        with self.db.get_session() as session:
            self.assertIsNone(session.get(DatabaseSchemaMigration, RETIRED_RULES_MIGRATION))
        AlertRepository(self.db)
        with self.db.get_session() as session:
            self.assertIsNotNone(session.get(DatabaseSchemaMigration, RETIRED_RULES_MIGRATION))

    def test_history_requests_do_not_repeat_retired_rule_cleanup(self) -> None:
        AlertRepository(self.db)
        with patch.object(AlertRepository, "_delete_retired_rules") as cleanup:
            for path in ("/api/v1/alerts/triggers", "/api/v1/alerts/notifications"):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200, response.text)
            cleanup.assert_not_called()

    def test_price_change_threshold_rejects_nonfinite_or_nonpositive_values(self) -> None:
        service = AlertService(self.db)
        for value in (0, -3, "nan", "inf", "-inf", None):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "change_pct"):
                service.create_rule(
                    {
                        "target": "600519",
                        "alert_type": "price_change_percent",
                        "parameters": {"direction": "up", "change_pct": value},
                    }
                )

    def test_rule_name_is_generated_and_not_client_editable(self) -> None:
        rule = self._create_rule({"name": "Custom rule name"})

        self.assertEqual(rule["name"], "600519 up 1800.0%")
        update_resp = self.client.patch(
            f"/api/v1/alerts/rules/{rule['id']}",
            json={"name": "Updated custom name"},
        )
        self.assertEqual(update_resp.status_code, 400)
        self.assertEqual(update_resp.json()["error"], "validation_error")

        detail_resp = self.client.get(f"/api/v1/alerts/rules/{rule['id']}")
        self.assertEqual(detail_resp.status_code, 200)
        self.assertEqual(detail_resp.json()["name"], rule["name"])

    def test_legacy_generated_rule_name_is_compacted_but_custom_names_are_preserved(self) -> None:
        rule = self._create_rule()
        with self.db.get_session() as session:
            stored_rule = session.query(AlertRuleRecord).filter_by(id=rule["id"]).one()
            stored_rule.name = "600519 change up 1800.0%"
            session.commit()

        detail_resp = self.client.get(f"/api/v1/alerts/rules/{rule['id']}")
        self.assertEqual(detail_resp.json()["name"], "600519 up 1800.0%")

        with self.db.get_session() as session:
            stored_rule = session.query(AlertRuleRecord).filter_by(id=rule["id"]).one()
            stored_rule.name = "Legacy custom name"
            session.commit()

        detail_resp = self.client.get(f"/api/v1/alerts/rules/{rule['id']}")
        self.assertEqual(detail_resp.json()["name"], "Legacy custom name")

    def test_retired_cleanup_rolls_back_all_deletions_on_error(self) -> None:
        repo = AlertRepository(self.db)
        retired = repo.create_rule(
            {
                "name": "Retired",
                "target": "600519",
                "alert_type": "price_cross",
                "parameters": "{}",
                "enabled": True,
            }
        )
        trigger = repo.create_trigger(
            {
                "rule_id": retired.id,
                "target": "600519",
                "status": "triggered",
            }
        )
        repo.record_notification_attempt(
            {
                "trigger_id": trigger.id,
                "channel": "email",
                "success": True,
            }
        )
        repo.upsert_cooldown(
            rule_id=retired.id,
            rule_key="retired",
            target="600519",
            severity="warning",
            last_triggered_at=datetime.now(),
            cooldown_until=datetime.now() + timedelta(hours=1),
            reason="test",
        )
        original_execute = Session.execute
        calls = 0

        def fail_after_dependent_deletes(session, *args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 3:
                raise RuntimeError("cleanup interrupted")
            return original_execute(session, *args, **kwargs)

        with patch.object(Session, "execute", new=fail_after_dependent_deletes):
            with self.assertRaisesRegex(RuntimeError, "cleanup interrupted"):
                repo.delete_retired_rules()
        with self.db.get_session() as session:
            for model in (
                AlertRuleRecord,
                AlertTriggerRecord,
                AlertNotificationRecord,
                AlertCooldownRecord,
            ):
                self.assertEqual(session.query(model).count(), 1)

    def test_price_change_up_and_down_threshold_boundaries(self) -> None:
        for direction, observed, triggered in (
            ("up", 3.0, True),
            ("up", 2.99, False),
            ("up", -3.0, False),
            ("down", -3.0, True),
            ("down", -2.99, False),
            ("down", 3.0, False),
        ):
            with self.subTest(direction=direction, observed=observed):
                rule = self._create_rule({"parameters": {"direction": direction, "change_pct": 3}})
                with patch(
                    "ai_stock.agent.events.EventMonitor._get_realtime_quote",
                    new=AsyncMock(return_value=SimpleNamespace(change_pct=observed)),
                ):
                    response = self.client.post(f"/api/v1/alerts/rules/{rule['id']}/test")
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["triggered"], triggered)
                self.assertEqual(response.json()["observed_value"], observed)

    def test_rule_crud_enable_disable_and_delete(self) -> None:
        created = self._create_rule()
        rule_id = created["id"]
        self.assertEqual(created["target"], "600519")
        self.assertEqual(created["alert_type"], "price_change_percent")
        self.assertEqual(created["parameters"]["change_pct"], 1800.0)
        self.assertTrue(created["enabled"])
        self.assertEqual(created["source"], "api")
        self.assertIsNone(created["last_triggered_at"])
        self.assertIsNone(created["cooldown_until"])
        self.assertFalse(created["cooldown_active"])
        self.assertIsNotNone(created["created_at"])
        self.assertIsNotNone(created["updated_at"])

        list_resp = self.client.get("/api/v1/alerts/rules")
        self.assertEqual(list_resp.status_code, 200)
        payload = list_resp.json()
        self.assertEqual(payload["total"], 1)
        self.assertEqual(payload["items"][0]["id"], rule_id)

        detail_resp = self.client.get(f"/api/v1/alerts/rules/{rule_id}")
        self.assertEqual(detail_resp.status_code, 200)
        self.assertEqual(detail_resp.json()["id"], rule_id)

        patch_resp = self.client.patch(
            f"/api/v1/alerts/rules/{rule_id}",
            json={"enabled": False, "parameters": {"direction": "down", "change_pct": 1600}},
        )
        self.assertEqual(patch_resp.status_code, 200, patch_resp.text)
        self.assertFalse(patch_resp.json()["enabled"])
        self.assertEqual(
            patch_resp.json()["parameters"], {"direction": "down", "change_pct": 1600.0}
        )

        enable_resp = self.client.post(f"/api/v1/alerts/rules/{rule_id}/enable")
        self.assertEqual(enable_resp.status_code, 200)
        self.assertTrue(enable_resp.json()["enabled"])

        disable_resp = self.client.post(f"/api/v1/alerts/rules/{rule_id}/disable")
        self.assertEqual(disable_resp.status_code, 200)
        self.assertFalse(disable_resp.json()["enabled"])

        delete_resp = self.client.delete(f"/api/v1/alerts/rules/{rule_id}")
        self.assertEqual(delete_resp.status_code, 200)
        self.assertEqual(delete_resp.json(), {"deleted": 1})

        missing_resp = self.client.get(f"/api/v1/alerts/rules/{rule_id}")
        self.assertEqual(missing_resp.status_code, 404)

    def test_rule_response_includes_server_cooldown_active_flag(self) -> None:
        created = self._create_rule()
        repo = AlertRepository(self.db)
        now_dt = datetime.now()
        cooldown_until = now_dt + timedelta(minutes=5)
        repo.upsert_cooldown(
            rule_id=created["id"],
            rule_key="single_symbol:600519:price_change_percent:{}",
            target="600519",
            severity="warning",
            last_triggered_at=now_dt,
            cooldown_until=cooldown_until,
            reason="active cooldown",
        )

        list_resp = self.client.get("/api/v1/alerts/rules")
        self.assertEqual(list_resp.status_code, 200, list_resp.text)
        item = list_resp.json()["items"][0]
        self.assertEqual(item["id"], created["id"])
        self.assertEqual(item["cooldown_until"], cooldown_until.isoformat())
        self.assertTrue(item["cooldown_active"])

        expired_at = datetime.now() - timedelta(minutes=5)
        repo.upsert_cooldown(
            rule_id=created["id"],
            rule_key="single_symbol:600519:price_change_percent:{}",
            target="600519",
            severity="warning",
            last_triggered_at=expired_at,
            cooldown_until=expired_at,
            reason="expired cooldown",
        )

        detail_resp = self.client.get(f"/api/v1/alerts/rules/{created['id']}")
        self.assertEqual(detail_resp.status_code, 200, detail_resp.text)
        self.assertFalse(detail_resp.json()["cooldown_active"])

    def test_rule_update_rejects_empty_payload(self) -> None:
        rule = self._create_rule()

        resp = self.client.patch(f"/api/v1/alerts/rules/{rule['id']}", json={})

        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["error"], "validation_error")

    def test_rule_update_rejects_null_for_non_nullable_fields(self) -> None:
        rule = self._create_rule()

        for field_name in ("enabled", "severity"):
            resp = self.client.patch(f"/api/v1/alerts/rules/{rule['id']}", json={field_name: None})
            self.assertEqual(resp.status_code, 400, resp.text)
            self.assertEqual(resp.json()["error"], "validation_error")

        detail_resp = self.client.get(f"/api/v1/alerts/rules/{rule['id']}")
        self.assertEqual(detail_resp.status_code, 200)
        detail = detail_resp.json()
        self.assertTrue(detail["enabled"])
        self.assertEqual(detail["severity"], "warning")
        self.assertEqual(detail["name"], "600519 up 1800.0%")

    def test_rule_update_allows_null_for_reserved_policy_fields(self) -> None:
        rule = self._create_rule(
            {
                "cooldown_policy": {"cooldown_seconds": 60},
                "notification_policy": {"channels": ["wechat"]},
            }
        )

        resp = self.client.patch(
            f"/api/v1/alerts/rules/{rule['id']}",
            json={"cooldown_policy": None, "notification_policy": None},
        )

        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertIsNone(resp.json()["cooldown_policy"])
        self.assertIsNone(resp.json()["notification_policy"])

    def test_supported_rule_types_and_filters(self) -> None:
        self._create_rule()
        self._create_rule(
            {
                "target": "300750",
                "alert_type": "price_change_percent",
                "parameters": {"direction": "down", "change_pct": 3.5},
                "enabled": False,
            }
        )

        resp = self.client.get(
            "/api/v1/alerts/rules",
            params={"alert_type": "price_change_percent", "enabled": False},
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertEqual(payload["total"], 1)
        self.assertEqual(payload["items"][0]["target"], "300750")
        self.assertEqual(payload["items"][0]["parameters"]["change_pct"], 3.5)

    def test_retired_portfolio_alert_scopes_are_rejected(self) -> None:
        for target_scope in ("portfolio_holdings", "portfolio_account"):
            resp = self.client.post(
                "/api/v1/alerts/rules",
                json={
                    "target_scope": target_scope,
                    "target": "all",
                    "alert_type": "price_change_percent",
                    "parameters": {"direction": "up", "change_pct": 10},
                },
            )
            self.assertEqual(resp.status_code, 422, resp.text)

    def test_rejects_unsupported_and_invalid_rules(self) -> None:
        unsupported = self.client.post(
            "/api/v1/alerts/rules",
            json={
                "target_scope": "single_symbol",
                "target": "600519",
                "alert_type": "sentiment_shift",
                "parameters": {},
            },
        )
        self.assertEqual(unsupported.status_code, 422)

        invalid_price = self.client.post(
            "/api/v1/alerts/rules",
            json={
                "target_scope": "single_symbol",
                "target": "600519",
                "alert_type": "price_change_percent",
                "parameters": {"direction": "sideways", "change_pct": 0},
            },
        )
        self.assertEqual(invalid_price.status_code, 400)
        self.assertEqual(invalid_price.json()["error"], "validation_error")

        missing_target = self.client.post(
            "/api/v1/alerts/rules",
            json={
                "target_scope": "single_symbol",
                "alert_type": "price_change_percent",
                "parameters": {"change_pct": 10},
            },
        )
        self.assertEqual(missing_target.status_code, 422)

    def test_dry_run_price_change_percent_uses_mocked_quote_and_does_not_write_history(
        self,
    ) -> None:
        rule = self._create_rule()

        with patch(
            "ai_stock.agent.events.EventMonitor._get_realtime_quote",
            new=AsyncMock(return_value=SimpleNamespace(change_pct=1800.0)),
        ) as quote:
            resp = self.client.post(f"/api/v1/alerts/rules/{rule['id']}/test")

        self.assertEqual(resp.status_code, 200, resp.text)
        payload = resp.json()
        self.assertTrue(payload["triggered"])
        self.assertEqual(payload["status"], "triggered")
        self.assertEqual(payload["observed_value"], 1800.0)
        quote.assert_awaited_once_with("600519")

        self.assertEqual(self.client.get("/api/v1/alerts/triggers").json()["total"], 0)
        self.assertEqual(self.client.get("/api/v1/alerts/notifications").json()["total"], 0)

    def test_dry_run_price_change_percent_not_triggered_keeps_observed_value(self) -> None:
        rule = self._create_rule()

        with patch(
            "ai_stock.agent.events.EventMonitor._get_realtime_quote",
            new=AsyncMock(return_value=SimpleNamespace(change_pct=1700.0)),
        ):
            resp = self.client.post(f"/api/v1/alerts/rules/{rule['id']}/test")

        self.assertEqual(resp.status_code, 200, resp.text)
        payload = resp.json()
        self.assertFalse(payload["triggered"])
        self.assertEqual(payload["status"], "not_triggered")
        self.assertEqual(payload["observed_value"], 1700.0)

    def test_dry_run_quote_exception_returns_evaluation_error_and_sanitizes_message(self) -> None:
        rule = self._create_rule()

        async def _raise_quote_error(_stock_code):
            raise RuntimeError("token=secret-token failed at https://example.com/webhook")

        with patch(
            "ai_stock.agent.events.EventMonitor._get_realtime_quote", new=_raise_quote_error
        ):
            resp = self.client.post(f"/api/v1/alerts/rules/{rule['id']}/test")

        self.assertEqual(resp.status_code, 200, resp.text)
        payload = resp.json()
        self.assertFalse(payload["triggered"])
        self.assertEqual(payload["status"], "evaluation_error")
        self.assertNotIn("secret-token", payload["message"])
        self.assertNotIn("example.com/webhook", payload["message"])

    def test_dry_run_price_change_supports_quote_aliases(self) -> None:
        rule = self._create_rule(
            {
                "target": "300750",
                "alert_type": "price_change_percent",
                "parameters": {"direction": "down", "change_pct": 3.25},
            }
        )

        with patch(
            "ai_stock.agent.events.EventMonitor._get_realtime_quote",
            new=AsyncMock(return_value={"pct_chg": " -3.25% "}),
        ):
            resp = self.client.post(f"/api/v1/alerts/rules/{rule['id']}/test")

        self.assertEqual(resp.status_code, 200, resp.text)
        payload = resp.json()
        self.assertTrue(payload["triggered"])
        self.assertEqual(payload["observed_value"], -3.25)

    def test_dry_run_missing_data_returns_not_triggered(self) -> None:
        rule = self._create_rule()

        with patch(
            "ai_stock.agent.events.EventMonitor._get_realtime_quote",
            new=AsyncMock(return_value=None),
        ):
            resp = self.client.post(f"/api/v1/alerts/rules/{rule['id']}/test")

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "not_triggered")
        self.assertFalse(resp.json()["triggered"])

    def test_legacy_json_config_is_not_rewritten(self) -> None:
        before = self.env_path.read_text(encoding="utf-8")
        self._create_rule()
        after = self.env_path.read_text(encoding="utf-8")
        self.assertEqual(before, after)
        self.assertIn("AGENT_EVENT_ALERT_RULES_JSON", after)

    def test_trigger_and_notification_queries_are_paginated_and_sanitized(self) -> None:
        rule = self._create_rule()
        with self.db.get_session() as session:
            trigger = AlertTriggerRecord(
                rule_id=rule["id"],
                target="600519",
                observed_value=1810.0,
                threshold=1800.0,
                reason="breakout",
                data_source="unit-test",
                triggered_at=datetime(2026, 1, 1, 9, 30),
                status="triggered",
                diagnostics="url=https://example.com/hook?token=secret-token",
            )
            session.add(trigger)
            session.commit()
            session.refresh(trigger)
            notification = AlertNotificationRecord(
                trigger_id=trigger.id,
                channel="wechat",
                attempt=1,
                success=False,
                error_code="timeout",
                retryable=True,
                latency_ms=123,
                diagnostics="Bearer secret-token timeout at https://example.com/webhook?key=secret",
            )
            session.add(notification)
            session.commit()

        trigger_resp = self.client.get(
            "/api/v1/alerts/triggers", params={"page": 1, "page_size": 10}
        )
        self.assertEqual(trigger_resp.status_code, 200)
        trigger_payload = trigger_resp.json()
        self.assertEqual(trigger_payload["total"], 1)
        self.assertNotIn("secret-token", str(trigger_payload))
        self.assertNotIn("example.com/hook", str(trigger_payload))
        self.assertIsNone(trigger_payload["items"][0]["market_phase_summary"])
        self.assertIsNone(trigger_payload["items"][0]["analysis_context_pack_overview"])
        self.assertEqual(trigger_payload["items"][0]["analysis_visibility_source"], "legacy_text")

        notification_resp = self.client.get(
            "/api/v1/alerts/notifications", params={"channel": "wechat"}
        )
        self.assertEqual(notification_resp.status_code, 200)
        notification_payload = notification_resp.json()
        self.assertEqual(notification_payload["total"], 1)
        self.assertTrue(notification_payload["items"][0]["retryable"])
        self.assertNotIn("secret-token", str(notification_payload))
        self.assertNotIn("example.com/webhook", str(notification_payload))

    def test_trigger_query_derives_analysis_visibility_from_json_diagnostics(self) -> None:
        rule = self._create_rule()
        diagnostics = {
            "existing": "keep",
            "analysis_visibility": {
                "source": "analysis_history_snapshot",
                "market_phase_summary": {
                    "phase": "postmarket",
                    "market": "cn",
                    "trigger_source": "alert",
                    "is_partial_bar": False,
                },
                "analysis_context_pack_overview": {
                    "pack_version": "1.0",
                    "subject": {"code": "600519", "market": "cn"},
                    "data_quality": {
                        "overall_score": 88,
                        "level": "good",
                        "limitations": ["news: missing"],
                    },
                    "blocks": [
                        {"key": "quote", "label": "行情", "status": "available"},
                        {"key": "news", "label": "新闻", "status": "missing"},
                    ],
                },
            },
        }
        with self.db.get_session() as session:
            session.add(
                AlertTriggerRecord(
                    rule_id=rule["id"],
                    target="600519",
                    observed_value=1810.0,
                    threshold=1800.0,
                    reason="breakout",
                    data_source="unit-test",
                    triggered_at=datetime(2026, 1, 1, 9, 30),
                    status="triggered",
                    diagnostics=json.dumps(diagnostics),
                )
            )
            session.commit()

        resp = self.client.get("/api/v1/alerts/triggers", params={"page": 1, "page_size": 10})

        self.assertEqual(resp.status_code, 200, resp.text)
        item = resp.json()["items"][0]
        self.assertEqual(item["analysis_visibility_source"], "analysis_history_snapshot")
        self.assertEqual(item["market_phase_summary"]["phase"], "postmarket")
        self.assertEqual(item["analysis_context_pack_overview"]["data_quality"]["level"], "good")

    def test_alert_cooldowns_table_create_all_is_idempotent(self) -> None:
        constraint_names = {
            constraint.name for constraint in AlertCooldownRecord.__table__.constraints
        }
        self.assertIn("uix_alert_cooldown_rule_target_severity", constraint_names)

        Base.metadata.create_all(self.db._engine)
        Base.metadata.create_all(self.db._engine)

        with self.db.get_session() as session:
            session.add(
                AlertCooldownRecord(
                    rule_id=1,
                    rule_key="single_symbol:600519:price_change_percent:{}",
                    target="600519",
                    severity="warning",
                    state="active",
                )
            )
            session.commit()
            count = session.query(AlertCooldownRecord).count()

        self.assertEqual(count, 1)

    def test_alert_cooldown_upsert_keeps_one_row_per_rule_target_severity(self) -> None:
        repo = AlertRepository(self.db)
        first = repo.upsert_cooldown(
            rule_id=1,
            rule_key="single_symbol:600519:price_change_percent:{}",
            target="600519",
            severity="warning",
            last_triggered_at=datetime(2026, 5, 18, 10, 0, 0),
            cooldown_until=datetime(2026, 5, 18, 11, 0, 0),
            reason="first trigger",
        )
        second = repo.upsert_cooldown(
            rule_id=1,
            rule_key="single_symbol:600519:price_change_percent:{}",
            target="600519",
            severity="warning",
            last_triggered_at=datetime(2026, 5, 18, 10, 30, 0),
            cooldown_until=datetime(2026, 5, 18, 11, 30, 0),
            reason="updated trigger",
        )

        with self.db.get_session() as session:
            rows = session.query(AlertCooldownRecord).all()

        self.assertEqual(first.id, second.id)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].reason, "updated trigger")
        self.assertEqual(rows[0].cooldown_until, datetime(2026, 5, 18, 11, 30, 0))


if __name__ == "__main__":
    unittest.main()
