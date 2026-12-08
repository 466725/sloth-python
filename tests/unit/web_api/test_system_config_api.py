# -*- coding: utf-8 -*-
"""Integration tests for system configuration API endpoints."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from tests.unit.llm.litellm_stub import ensure_litellm_stub

ensure_litellm_stub()

from ai_stock_api.v1.endpoints import system_config
from ai_stock_api.v1.schemas.system_config import (
    ImportSystemConfigRequest,
    TestNotificationChannelRequest,
    UpdateSystemConfigRequest,
)
from ai_stock.config import ANSPIRE_LLM_BASE_URL_DEFAULT, Config, get_api_keys_for_model
from ai_stock.core.config_manager import ConfigManager
from ai_stock.services.system_config_service import ConfigValidationError, SystemConfigService


class SystemConfigApiTestCase(unittest.TestCase):
    """System config API tests in isolation without loading the full app."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.env_path = Path(self.temp_dir.name) / ".env"
        self.env_path.write_text(
            "\n".join(
                [
                    "STOCK_LIST=600519,000001",
                    "GEMINI_API_KEY=secret-key-value",
                    "SCHEDULE_TIME=18:00",
                    "LOG_LEVEL=INFO",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        self._orig_dsa_desktop_mode = os.environ.get("DSA_DESKTOP_MODE")
        self._orig_state_dir = os.environ.get("STATE_DIR")
        os.environ["ENV_FILE"] = str(self.env_path)
        os.environ["STATE_DIR"] = self.temp_dir.name
        os.environ["DSA_DESKTOP_MODE"] = "true"
        Config.reset_instance()

        self.manager = ConfigManager(env_path=self.env_path)
        self.service = SystemConfigService(manager=self.manager)

    def tearDown(self) -> None:
        Config.reset_instance()
        os.environ.pop("ENV_FILE", None)
        if self._orig_dsa_desktop_mode is None:
            os.environ.pop("DSA_DESKTOP_MODE", None)
        else:
            os.environ["DSA_DESKTOP_MODE"] = self._orig_dsa_desktop_mode
        if self._orig_state_dir is None:
            os.environ.pop("STATE_DIR", None)
        else:
            os.environ["STATE_DIR"] = self._orig_state_dir
        self.temp_dir.cleanup()

    def _rewrite_env(self, *lines: str) -> None:
        self.env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        Config.reset_instance()
        self.manager = ConfigManager(env_path=self.env_path)
        self.service = SystemConfigService(manager=self.manager)

    def test_shared_language_controls_new_config_and_survives_reload(self) -> None:
        app = FastAPI()
        app.include_router(system_config.router)
        client = TestClient(app)
        with patch.dict(os.environ, {"REPORT_LANGUAGE": "zh"}):
            Config.reset_instance()
            in_flight = Config.get_instance()
            self.assertEqual(client.get("/language").json(), {"language": "zh"})
            self.assertEqual(
                client.put("/language", json={"language": "en"}).json(), {"language": "en"}
            )
            self.assertEqual(in_flight.report_language, "zh")
            self.assertEqual(Config.get_instance().report_language, "en")
            Config.reset_instance()
            self.assertEqual(Config.get_instance().report_language, "en")
            self.assertEqual(client.get("/language").json(), {"language": "en"})
            result = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "from ai_stock.config import get_config; print(get_config().report_language)",
                ],
                check=True,
                capture_output=True,
                text=True,
                env=os.environ.copy(),
            )
            self.assertEqual(result.stdout.strip().splitlines()[-1], "en")
            self.assertEqual(client.put("/language", json={"language": "fr"}).status_code, 422)
            self.assertEqual(client.get("/language").json(), {"language": "en"})

    def test_shared_language_errors_are_not_silenced(self) -> None:
        app = FastAPI()
        app.include_router(system_config.router)
        client = TestClient(app, raise_server_exceptions=False)
        with patch(
            "ai_stock_api.v1.endpoints.system_config.write_system_language",
            side_effect=OSError("disk"),
        ):
            self.assertEqual(client.put("/language", json={"language": "en"}).status_code, 500)
        (Path(self.temp_dir.name) / "system-language").write_text("invalid", encoding="utf-8")
        self.assertEqual(client.get("/language").status_code, 500)

    def test_report_language_is_hidden_from_settings(self) -> None:
        self._rewrite_env("REPORT_LANGUAGE=en")
        for include_schema in (True, False):
            with self.subTest(include_schema=include_schema):
                keys = {item["key"] for item in self.service.get_config(include_schema)["items"]}
                self.assertNotIn("REPORT_LANGUAGE", keys)
        keys = {
            field["key"]
            for category in self.service.get_schema()["categories"]
            for field in category["fields"]
        }
        self.assertNotIn("REPORT_LANGUAGE", keys)

    def test_retired_catalog_setting_is_hidden_and_rejected(self) -> None:
        key = "STOCK_INDEX_REMOTE_UPDATE_ENABLED"
        self._rewrite_env(f"{key}=true")
        for include_schema in (True, False):
            keys = {item["key"] for item in self.service.get_config(include_schema)["items"]}
            self.assertNotIn(key, keys)
        schema_keys = {
            field["key"]
            for category in self.service.get_schema()["categories"]
            for field in category["fields"]
        }
        self.assertNotIn(key, schema_keys)
        result = self.service.validate([{"key": key, "value": "true"}])
        self.assertFalse(result["valid"])
        self.assertEqual(result["issues"][0]["code"], "removed_data_source_setting")

    def test_get_config_keeps_regular_secret_value_unmasked(self) -> None:
        payload = system_config.get_system_config(
            include_schema=True, service=self.service
        ).model_dump(by_alias=True)
        item_map = {item["key"]: item for item in payload["items"]}
        self.assertEqual(item_map["GEMINI_API_KEY"]["value"], "secret-key-value")
        self.assertFalse(item_map["GEMINI_API_KEY"]["is_masked"])

    def test_single_stock_notify_schema_default_matches_runtime(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            payload = self.service.get_config(include_schema=True)
        item = next(item for item in payload["items"] if item["key"] == "SINGLE_STOCK_NOTIFY")
        self.assertEqual(item["value"], "true")
        self.assertEqual(item["schema"]["default_value"], "true")

    def test_config_reports_runtime_primary_model_without_persisting_inference(self) -> None:
        self._rewrite_env("")
        cases = [
            ({"ANSPIRE_API_KEYS": "anspire-test-key"}, "openai/Doubao-Seed-2.0-lite", "anspire"),
            ({"GEMINI_API_KEY": "gemini-test-key"}, "gemini/gemini-3.1-pro-preview", "gemini"),
            ({"DEEPSEEK_API_KEY": "deepseek-test-key"}, "deepseek/deepseek-chat", "deepseek"),
            ({}, "", ""),
        ]
        for env, expected, provider in cases:
            with (
                self.subTest(env=env),
                patch.dict(os.environ, env, clear=True),
                patch("ai_stock.config.setup_env"),
            ):
                Config.reset_instance()
                payload = system_config.get_system_config(include_schema=True, service=self.service)
                self.assertEqual(payload.effective_primary_model, expected)
                self.assertEqual(payload.effective_primary_provider, provider)
                item = next(item for item in payload.items if item.key == "LITELLM_MODEL")
                self.assertEqual(item.value, "")
                self.assertNotIn("LITELLM_MODEL", self.manager.read_config_map())

    def test_provider_selection_is_validated_and_persisted(self) -> None:
        self.assertFalse(
            self.service.validate([{"key": "LLM_ACTIVE_PROVIDER", "value": "other"}])["valid"]
        )
        payload = self.service.get_config(include_schema=True)
        self.service.update(
            config_version=payload["config_version"],
            items=[
                {"key": "LLM_ACTIVE_PROVIDER", "value": "anspire"},
                {"key": "LITELLM_MODEL", "value": "openai/doubao"},
            ],
            reload_now=False,
        )
        self.assertEqual(self.manager.read_config_map()["LLM_ACTIVE_PROVIDER"], "anspire")

    def test_switching_providers_reloads_and_routes_runtime_config(self) -> None:
        self._rewrite_env(
            "ANSPIRE_API_KEYS=anspire-key,search-key",
            "OPENAI_API_KEY=openai-key",
            "DEEPSEEK_API_KEY=deepseek-key",
            "GEMINI_API_KEY=gemini-key",
            "OPENAI_BASE_URL=https://openai.example/v1",
        )
        env = {
            "ENV_FILE": str(self.env_path),
            "STATE_DIR": self.temp_dir.name,
            "DSA_DESKTOP_MODE": "true",
        }
        cases = [
            ("anspire", "openai/doubao", "anspire-key"),
            ("openai", "openai/gpt-5.5", "openai-key"),
            ("gemini", "gemini/model", "gemini-key"),
            ("deepseek", "deepseek/model", "deepseek-key"),
            ("anspire", "openai/doubao", "anspire-key"),
        ]
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(SystemConfigService, "_reload_runtime_singletons"),
        ):
            for provider, model, key in cases:
                with self.subTest(provider=provider):
                    payload = self.service.get_config(include_schema=True)
                    result = self.service.update(
                        config_version=payload["config_version"],
                        items=[
                            {"key": "LLM_ACTIVE_PROVIDER", "value": provider},
                            {"key": "LITELLM_MODEL", "value": model},
                            *(
                                [{"key": "ANSPIRE_LLM_ENABLED", "value": "true"}]
                                if provider == "anspire"
                                else []
                            ),
                        ],
                        reload_now=True,
                    )
                    self.assertTrue(result["reload_triggered"])
                    runtime = self.service.get_config(include_schema=True)
                    self.assertEqual(runtime["effective_primary_provider"], provider)
                    self.assertEqual(runtime["effective_primary_model"], model)
                    config = Config.get_instance()
                    self.assertEqual(get_api_keys_for_model(model, config), [key])
                    self.assertEqual(config.anspire_api_keys, ["anspire-key", "search-key"])
                    if provider == "anspire":
                        self.assertEqual(config.openai_base_url, ANSPIRE_LLM_BASE_URL_DEFAULT)
                    elif provider == "openai":
                        self.assertEqual(config.openai_base_url, "https://openai.example/v1")

    def test_config_reports_active_model_even_when_saved_override_differs(self) -> None:
        self._rewrite_env("LITELLM_MODEL=gemini/new-model")
        with patch.object(
            Config, "get_instance", return_value=Config(litellm_model="openai/active-model")
        ):
            payload = self.service.get_config()
        self.assertEqual(payload["effective_primary_model"], "openai/active-model")
        self.assertEqual(
            next(item["value"] for item in payload["items"] if item["key"] == "LITELLM_MODEL"),
            "gemini/new-model",
        )

    def test_provider_endpoint_display_reflects_environment_and_alias(self) -> None:
        self._rewrite_env("OPENAI_API_BASE=https://openai.example/v1")
        with patch.dict(
            os.environ,
            {
                "GEMINI_API_BASE": "https://gemini.example",
                "DEEPSEEK_API_BASE": "https://deepseek.example",
            },
            clear=True,
        ):
            items = {
                item["key"]: item for item in self.service.get_config(include_schema=True)["items"]
            }
        self.assertEqual(items["GEMINI_API_BASE"]["value"], "https://gemini.example")
        self.assertFalse(items["GEMINI_API_BASE"]["schema"]["is_editable"])
        self.assertEqual(items["DEEPSEEK_API_BASE"]["value"], "https://deepseek.example")
        self.assertFalse(items["DEEPSEEK_API_BASE"]["schema"]["is_editable"])
        self.assertEqual(items["OPENAI_BASE_URL"]["value"], "https://openai.example/v1")

    def test_existing_multi_key_is_displayed_and_replaced_by_single_key(self) -> None:
        self._rewrite_env(
            "OPENAI_API_KEYS=first-test-key,second-test-key", "OPENAI_API_KEY=older-test-key"
        )
        with patch.dict(os.environ, {}, clear=True):
            payload = self.service.get_config(include_schema=True)
            items = {item["key"]: item for item in payload["items"]}
            self.assertNotIn("OPENAI_API_KEYS", items)
            self.assertEqual(items["OPENAI_API_KEY"]["value"], "first-test-key")
            self.service.update(
                config_version=payload["config_version"],
                items=[{"key": "OPENAI_API_KEY", "value": "replacement-test-key"}],
                reload_now=False,
            )
            config = self.manager.read_config_map()
            self.assertEqual(config["OPENAI_API_KEY"], "replacement-test-key")
            self.assertEqual(config["OPENAI_API_KEYS"], "")

    def test_single_ai_key_rejects_multiple_values(self) -> None:
        result = self.service.validate([{"key": "GEMINI_API_KEY", "value": "first-key,second-key"}])
        self.assertFalse(result["valid"])
        self.assertIn("multiple_api_keys", {issue["code"] for issue in result["issues"]})

    def test_removed_model_fallback_settings_are_hidden_without_rewriting_env(self) -> None:
        self._rewrite_env(
            "GEMINI_MODEL_FALLBACK=gemini-backup",
            "LITELLM_FALLBACK_MODELS=openai/backup",
        )
        for include_schema in (True, False):
            items = {
                item["key"]
                for item in self.service.get_config(include_schema=include_schema)["items"]
            }
            self.assertNotIn("GEMINI_MODEL_FALLBACK", items)
            self.assertNotIn("LITELLM_FALLBACK_MODELS", items)
        self.assertIn(
            "GEMINI_MODEL_FALLBACK=gemini-backup", self.env_path.read_text(encoding="utf-8")
        )

    def test_removed_routing_config_is_hidden_without_rewriting_env(self) -> None:
        self._rewrite_env("LITELLM_CONFIG=old-routing.yaml")
        for include_schema in (True, False):
            items = {
                item["key"]
                for item in self.service.get_config(include_schema=include_schema)["items"]
            }
            self.assertNotIn("LITELLM_CONFIG", items)
        self.assertIn("LITELLM_CONFIG=old-routing.yaml", self.env_path.read_text(encoding="utf-8"))

    def test_removed_openai_vision_model_is_hidden_without_rewriting_env(self) -> None:
        self._rewrite_env("OPENAI_VISION_MODEL=old-model")
        for include_schema in (True, False):
            items = {
                item["key"]
                for item in self.service.get_config(include_schema=include_schema)["items"]
            }
            self.assertNotIn("OPENAI_VISION_MODEL", items)
        self.assertIn("OPENAI_VISION_MODEL=old-model", self.env_path.read_text(encoding="utf-8"))

    def test_removed_agent_model_is_hidden_without_rewriting_env(self) -> None:
        self._rewrite_env("AGENT_LITELLM_MODEL=openai/old-model")
        schema_keys = {
            field["key"]
            for category in self.service.get_schema()["categories"]
            for field in category["fields"]
        }
        self.assertNotIn("AGENT_LITELLM_MODEL", schema_keys)
        self.assertIn("LITELLM_MODEL", schema_keys)
        for include_schema in (True, False):
            items = {
                item["key"]
                for item in self.service.get_config(include_schema=include_schema)["items"]
            }
            self.assertNotIn("AGENT_LITELLM_MODEL", items)
        self.assertIn(
            "AGENT_LITELLM_MODEL=openai/old-model", self.env_path.read_text(encoding="utf-8")
        )

    def test_removed_llm_channels_are_hidden_without_rewriting_env(self) -> None:
        self._rewrite_env("LLM_CHANNELS=primary", "LLM_PRIMARY_API_KEY=old-key")
        for include_schema in (True, False):
            items = {
                item["key"]
                for item in self.service.get_config(include_schema=include_schema)["items"]
            }
            self.assertNotIn("LLM_CHANNELS", items)
            self.assertNotIn("LLM_PRIMARY_API_KEY", items)
        self.assertIn("LLM_CHANNELS=primary", self.env_path.read_text(encoding="utf-8"))

    def test_temperature_is_saved_and_loaded(self) -> None:
        payload = self.service.get_config(include_schema=True)
        self.service.update(
            config_version=payload["config_version"],
            items=[{"key": "LLM_TEMPERATURE", "value": "0.3"}],
            reload_now=False,
        )
        saved = self.manager.read_config_map()
        self.assertEqual(saved["LLM_TEMPERATURE"], "0.3")
        with patch("ai_stock.config.setup_env"), patch.dict(os.environ, saved, clear=True):
            self.assertEqual(Config._load_from_env().llm_temperature, 0.3)

    def test_removed_provider_temperatures_are_hidden_without_rewriting_env(self) -> None:
        self._rewrite_env("GEMINI_TEMPERATURE=0.2", "OPENAI_TEMPERATURE=1.5")
        removed = {"GEMINI_TEMPERATURE", "OPENAI_TEMPERATURE"}
        schema_keys = {
            field["key"]
            for category in self.service.get_schema()["categories"]
            for field in category["fields"]
        }
        self.assertTrue(removed.isdisjoint(schema_keys))
        self.assertIn("LLM_TEMPERATURE", schema_keys)
        for include_schema in (True, False):
            items = {
                item["key"]
                for item in self.service.get_config(include_schema=include_schema)["items"]
            }
            self.assertTrue(removed.isdisjoint(items))
        saved = self.env_path.read_text(encoding="utf-8")
        self.assertIn("GEMINI_TEMPERATURE=0.2", saved)
        self.assertIn("OPENAI_TEMPERATURE=1.5", saved)

    def test_get_config_masks_llm_usage_hmac_secret(self) -> None:
        self._rewrite_env(
            "STOCK_LIST=600519,000001",
            "GEMINI_API_KEY=secret-key-value",
            "LLM_USAGE_HMAC_SECRET=telemetry-secret",
            "LLM_USAGE_HMAC_KEY_VERSION=test-v1",
        )

        payload = system_config.get_system_config(
            include_schema=True, service=self.service
        ).model_dump(by_alias=True)
        item_map = {item["key"]: item for item in payload["items"]}

        self.assertEqual(item_map["LLM_USAGE_HMAC_SECRET"]["value"], payload["mask_token"])
        self.assertTrue(item_map["LLM_USAGE_HMAC_SECRET"]["is_masked"])
        self.assertTrue(item_map["LLM_USAGE_HMAC_SECRET"]["raw_value_exists"])
        self.assertEqual(item_map["LLM_USAGE_HMAC_KEY_VERSION"]["value"], "test-v1")
        self.assertFalse(item_map["LLM_USAGE_HMAC_KEY_VERSION"]["is_masked"])

    def test_database_urls_are_masked_outside_the_settings_schema(self) -> None:
        self._rewrite_env(
            "DATABASE_URL=mysql+mysqlconnector://test:synthetic-password@localhost/test",
            "DOCKER_DATABASE_URL=mysql+mysqlconnector://test:synthetic-password@mysql/test",
        )
        payload = self.service.get_config(include_schema=False)
        items = {item["key"]: item for item in payload["items"]}
        for key in ("DATABASE_URL", "DOCKER_DATABASE_URL"):
            self.assertEqual(items[key]["value"], payload["mask_token"])
            self.assertTrue(items[key]["is_masked"])
        self.assertNotIn("synthetic-password", str(payload))

    def test_mysql_setup_check_reports_connection_failure_without_credentials(self) -> None:
        with patch(
            "ai_stock.services.system_config_service.create_engine",
            side_effect=ValueError("synthetic-password"),
        ):
            result = self.service._build_setup_storage_check(
                {"DATABASE_URL": "mysql+mysqlconnector://test:synthetic-password@localhost/test"}
            )
        self.assertEqual(result["status"], "needs_action")
        self.assertNotIn("synthetic-password", str(result))

    def test_setup_check_requires_database_url(self) -> None:
        result = self.service._build_setup_storage_check({})
        self.assertEqual(result["status"], "needs_action")
        self.assertIn("DATABASE_URL", result["next_step"])

    def test_get_config_schema_uses_env_for_stock_list(self) -> None:
        payload = system_config.get_system_config(
            include_schema=True, service=self.service
        ).model_dump(by_alias=True)
        item_map = {item["key"]: item for item in payload["items"]}

        self.assertNotIn("STOCK_LIST", item_map)
        self.assertNotIn(
            "base", {category["category"] for category in self.service.get_schema()["categories"]}
        )
        self.assertIn("STOCK_LIST=600519,000001", self.env_path.read_text(encoding="utf-8"))

    def test_runtime_stock_list_is_available_without_schema_but_hidden_from_editor(self) -> None:
        self._rewrite_env("LOG_LEVEL=INFO")
        with patch.dict(os.environ, {"STOCK_LIST": "600519,000001"}):
            without_schema = self.service.get_config(include_schema=False)
            with_schema = self.service.get_config(include_schema=True)

        self.assertEqual(
            {item["key"]: item["value"] for item in without_schema["items"]}["STOCK_LIST"],
            "600519,000001",
        )
        self.assertNotIn("STOCK_LIST", {item["key"] for item in with_schema["items"]})

    def test_removed_provider_fields_are_hidden_without_changing_saved_config(self) -> None:
        self._rewrite_env(
            "ANTHROPIC_API_KEY=old-key-value",
            "ANTHROPIC_MODEL=old-model",
            "GEMINI_API_KEY=secret-key-value",
        )

        for include_schema in (True, False):
            payload = self.service.get_config(include_schema=include_schema)
            keys = {item["key"] for item in payload["items"]}
            self.assertFalse(any(key.startswith("ANTHROPIC_") for key in keys))
            self.assertIn("GEMINI_API_KEY", keys)
        self.assertIn("ANTHROPIC_API_KEY=old-key-value", self.env_path.read_text(encoding="utf-8"))

    def test_get_config_schema_includes_notification_noise_fields(self) -> None:
        payload = system_config.get_system_config(
            include_schema=True, service=self.service
        ).model_dump(by_alias=True)
        item_map = {item["key"]: item for item in payload["items"]}

        self.assertEqual(
            item_map["NOTIFICATION_DEDUP_TTL_SECONDS"]["schema"]["data_type"], "integer"
        )
        self.assertEqual(
            item_map["NOTIFICATION_COOLDOWN_SECONDS"]["schema"]["data_type"], "integer"
        )
        self.assertNotIn("NOTIFICATION_DAILY_DIGEST_ENABLED", item_map)
        min_severity_schema = item_map["NOTIFICATION_MIN_SEVERITY"]["schema"]
        self.assertEqual(min_severity_schema["options"][0]["value"], "")
        self.assertIn("", min_severity_schema["validation"]["enum"])
        self.assertIn("warning", min_severity_schema["validation"]["enum"])

    def test_removed_notification_settings_are_hidden_without_rewriting_env(self) -> None:
        self._rewrite_env(
            "NOTIFICATION_QUIET_HOURS=23:00-07:00\n"
            "NOTIFICATION_DAILY_DIGEST_ENABLED=true\n"
            "NOTIFICATION_SYSTEM_ERROR_CHANNELS=email\n"
            "NOTIFICATION_ALERT_CHANNELS=email\n"
            "NOTIFICATION_REPORT_CHANNELS=email\n"
            "REPORT_SUMMARY_ONLY=true"
        )
        schema_keys = {
            field["key"]
            for category in self.service.get_schema()["categories"]
            for field in category["fields"]
        }
        self.assertNotIn("NOTIFICATION_QUIET_HOURS", schema_keys)
        self.assertNotIn("NOTIFICATION_DAILY_DIGEST_ENABLED", schema_keys)
        self.assertNotIn("NOTIFICATION_SYSTEM_ERROR_CHANNELS", schema_keys)
        self.assertNotIn("NOTIFICATION_ALERT_CHANNELS", schema_keys)
        self.assertNotIn("NOTIFICATION_REPORT_CHANNELS", schema_keys)
        self.assertNotIn("REPORT_SUMMARY_ONLY", schema_keys)
        self.assertIn("NOTIFICATION_TIMEZONE", schema_keys)
        for include_schema in (True, False):
            payload = self.service.get_config(include_schema=include_schema)
            config_keys = {item["key"] for item in payload["items"]}
            self.assertNotIn("NOTIFICATION_QUIET_HOURS", config_keys)
            self.assertNotIn("NOTIFICATION_DAILY_DIGEST_ENABLED", config_keys)
            self.assertNotIn("NOTIFICATION_SYSTEM_ERROR_CHANNELS", config_keys)
            self.assertNotIn("NOTIFICATION_ALERT_CHANNELS", config_keys)
            self.assertNotIn("NOTIFICATION_REPORT_CHANNELS", config_keys)
            self.assertNotIn("REPORT_SUMMARY_ONLY", config_keys)
        env_content = self.env_path.read_text(encoding="utf-8")
        self.assertIn("NOTIFICATION_QUIET_HOURS=23:00-07:00", env_content)
        self.assertIn("NOTIFICATION_DAILY_DIGEST_ENABLED=true", env_content)
        self.assertIn("NOTIFICATION_SYSTEM_ERROR_CHANNELS=email", env_content)
        self.assertIn("NOTIFICATION_ALERT_CHANNELS=email", env_content)
        self.assertIn("NOTIFICATION_REPORT_CHANNELS=email", env_content)
        self.assertIn("REPORT_SUMMARY_ONLY=true", env_content)

    def test_removed_notification_settings_are_rejected_on_update(self) -> None:
        for key in (
            "NOTIFICATION_DAILY_DIGEST_ENABLED",
            "NOTIFICATION_SYSTEM_ERROR_CHANNELS",
            "NOTIFICATION_ALERT_CHANNELS",
            "NOTIFICATION_REPORT_CHANNELS",
            "REPORT_SUMMARY_ONLY",
        ):
            with self.subTest(key=key):
                issues = self.service._collect_issues(
                    items=[{"key": key, "value": "true"}],
                    mask_token="******",
                )
                self.assertEqual(issues[0]["code"], "removed_notification_setting")

    def test_removed_report_summary_setting_cannot_be_saved_or_imported(self) -> None:
        version = self.manager.get_config_version()
        original = self.env_path.read_text(encoding="utf-8")
        self.assertFalse(
            self.service.validate([{"key": "REPORT_SUMMARY_ONLY", "value": "true"}])["valid"]
        )
        with self.assertRaises(ConfigValidationError):
            self.service.update(
                version, [{"key": "REPORT_SUMMARY_ONLY", "value": "true"}], reload_now=False
            )
        with self.assertRaises(ConfigValidationError):
            self.service.import_env(
                config_version=version, content="REPORT_SUMMARY_ONLY=true", reload_now=False
            )
        self.assertEqual(self.env_path.read_text(encoding="utf-8"), original)

    def test_legacy_searxng_settings_are_hidden_and_rejected_without_rewriting_env(self) -> None:
        content = (
            "SEARXNG_BASE_URLS=https://private.example\nSEARXNG_PUBLIC_INSTANCES_ENABLED=false\n"
        )
        self._rewrite_env(content.rstrip())
        keys = {"SEARXNG_BASE_URLS", "SEARXNG_PUBLIC_INSTANCES_ENABLED"}
        schema_keys = {
            field["key"]
            for category in self.service.get_schema()["categories"]
            for field in category["fields"]
        }
        self.assertTrue(keys.isdisjoint(schema_keys))
        for include_schema in (True, False):
            payload = self.service.get_config(include_schema=include_schema)
            self.assertTrue(keys.isdisjoint(item["key"] for item in payload["items"]))
        version = self.manager.get_config_version()
        for key in keys:
            with self.subTest(key=key):
                items = [{"key": key, "value": "false"}]
                self.assertFalse(self.service.validate(items)["valid"])
                with self.assertRaises(ConfigValidationError):
                    self.service.update(version, items, reload_now=False)
                with self.assertRaises(ConfigValidationError):
                    self.service.import_env(
                        config_version=version, content=f"{key}=false", reload_now=False
                    )
        self.assertEqual(self.env_path.read_text(encoding="utf-8"), content)

    def test_removed_report_template_settings_are_hidden_and_rejected(self) -> None:
        content = "REPORT_TEMPLATES_DIR=custom_templates\nREPORT_RENDERER_ENABLED=true\n"
        self._rewrite_env(content.rstrip())
        keys = {"REPORT_TEMPLATES_DIR", "REPORT_RENDERER_ENABLED"}
        schema_keys = {
            field["key"]
            for category in self.service.get_schema()["categories"]
            for field in category["fields"]
        }
        self.assertTrue(keys.isdisjoint(schema_keys))
        for include_schema in (True, False):
            payload = self.service.get_config(include_schema=include_schema)
            self.assertTrue(keys.isdisjoint(item["key"] for item in payload["items"]))
        version = self.manager.get_config_version()
        for key in keys:
            with self.subTest(key=key):
                items = [{"key": key, "value": "true"}]
                self.assertFalse(self.service.validate(items)["valid"])
                with self.assertRaises(ConfigValidationError):
                    self.service.update(version, items, reload_now=False)
                with self.assertRaises(ConfigValidationError):
                    self.service.import_env(
                        config_version=version, content=f"{key}=true", reload_now=False
                    )
        self.assertEqual(self.env_path.read_text(encoding="utf-8"), content)

    def test_removed_proxy_settings_are_hidden_and_rejected_without_rewriting_env(self) -> None:
        content = (
            "HTTP_PROXY=http://legacy-proxy.example:8080\n"
            "HTTPS_PROXY=http://legacy-proxy.example:8080\n"
            "USE_PROXY=true\n"
            "PROXY_HOST=legacy-proxy.example\n"
            "PROXY_PORT=8080\n"
        )
        self._rewrite_env(content.rstrip())
        keys = {"HTTP_PROXY", "HTTPS_PROXY", "USE_PROXY", "PROXY_HOST", "PROXY_PORT"}
        schema_keys = {
            field["key"]
            for category in self.service.get_schema()["categories"]
            for field in category["fields"]
        }
        self.assertTrue(keys.isdisjoint(schema_keys))
        for include_schema in (True, False):
            payload = self.service.get_config(include_schema=include_schema)
            self.assertTrue(keys.isdisjoint(item["key"] for item in payload["items"]))
        version = self.manager.get_config_version()
        for key in keys:
            with self.subTest(key=key):
                items = [{"key": key, "value": "http://legacy-proxy.example:8080"}]
                self.assertFalse(self.service.validate(items)["valid"])
                with self.assertRaises(ConfigValidationError):
                    self.service.update(version, items, reload_now=False)
                with self.assertRaises(ConfigValidationError):
                    self.service.import_env(
                        config_version=version,
                        content=f"{key}=http://legacy-proxy.example:8080",
                        reload_now=False,
                    )
        self.assertEqual(self.env_path.read_text(encoding="utf-8"), content)

    def test_snapshot_setting_is_hidden_and_rejected_without_rewriting_env(self) -> None:
        content = "SAVE_CONTEXT_SNAPSHOT=false\nLOG_LEVEL=INFO\n"
        self._rewrite_env(content.rstrip())
        schema_keys = {
            field["key"]
            for category in self.service.get_schema()["categories"]
            for field in category["fields"]
        }
        self.assertNotIn("SAVE_CONTEXT_SNAPSHOT", schema_keys)
        for include_schema in (True, False):
            items = self.service.get_config(include_schema=include_schema)["items"]
            self.assertNotIn("SAVE_CONTEXT_SNAPSHOT", {item["key"] for item in items})
        version = self.manager.get_config_version()
        items = [{"key": "SAVE_CONTEXT_SNAPSHOT", "value": "false"}]
        validation = self.service.validate(items)
        self.assertFalse(validation["valid"])
        self.assertEqual(validation["issues"][0]["code"], "removed_system_setting")
        with self.assertRaises(ConfigValidationError):
            self.service.update(version, items, reload_now=False)
        with self.assertRaises(ConfigValidationError):
            self.service.import_env(
                config_version=version, content="SAVE_CONTEXT_SNAPSHOT=false", reload_now=False
            )
        self.assertEqual(self.env_path.read_text(encoding="utf-8"), content)
        self.service.update(version, [{"key": "LOG_LEVEL", "value": "WARNING"}], reload_now=False)
        self.assertEqual(
            self.env_path.read_text(encoding="utf-8"),
            "SAVE_CONTEXT_SNAPSHOT=false\nLOG_LEVEL=WARNING\n",
        )

    def test_agent_memory_setting_is_hidden_and_rejected(self) -> None:
        content = "AGENT_MEMORY_ENABLED=false\nLOG_LEVEL=INFO\n"
        self._rewrite_env(content.rstrip())
        schema_keys = {
            field["key"]
            for category in self.service.get_schema()["categories"]
            for field in category["fields"]
        }
        self.assertNotIn("AGENT_MEMORY_ENABLED", schema_keys)
        for include_schema in (True, False):
            items = self.service.get_config(include_schema=include_schema)["items"]
            self.assertNotIn("AGENT_MEMORY_ENABLED", {item["key"] for item in items})
        version = self.manager.get_config_version()
        items = [{"key": "AGENT_MEMORY_ENABLED", "value": "false"}]
        validation = self.service.validate(items)
        self.assertFalse(validation["valid"])
        self.assertEqual(validation["issues"][0]["code"], "removed_system_setting")
        with self.assertRaises(ConfigValidationError):
            self.service.update(version, items, reload_now=False)
        with self.assertRaises(ConfigValidationError):
            self.service.import_env(config_version=version, content=content, reload_now=False)
        self.assertEqual(self.env_path.read_text(encoding="utf-8"), content)
        self.service.update(version, [{"key": "LOG_LEVEL", "value": "WARNING"}], reload_now=False)
        self.assertEqual(
            self.env_path.read_text(encoding="utf-8"),
            "AGENT_MEMORY_ENABLED=false\nLOG_LEVEL=WARNING\n",
        )

    def test_strategy_autoweight_settings_are_hidden_and_rejected(self) -> None:
        content = "AGENT_SKILL_AUTOWEIGHT=false\nAGENT_STRATEGY_AUTOWEIGHT=false\nLOG_LEVEL=INFO\n"
        self._rewrite_env(content.rstrip())
        keys = {"AGENT_SKILL_AUTOWEIGHT", "AGENT_STRATEGY_AUTOWEIGHT"}
        schema_keys = {
            field["key"]
            for category in self.service.get_schema()["categories"]
            for field in category["fields"]
        }
        self.assertTrue(keys.isdisjoint(schema_keys))
        for include_schema in (True, False):
            items = self.service.get_config(include_schema=include_schema)["items"]
            self.assertTrue(keys.isdisjoint(item["key"] for item in items))
        version = self.manager.get_config_version()
        for key in keys:
            with self.subTest(key=key):
                items = [{"key": key, "value": "false"}]
                validation = self.service.validate(items)
                self.assertFalse(validation["valid"])
                self.assertEqual(validation["issues"][0]["code"], "removed_system_setting")
                with self.assertRaises(ConfigValidationError):
                    self.service.update(version, items, reload_now=False)
                with self.assertRaises(ConfigValidationError):
                    self.service.import_env(
                        config_version=version, content=f"{key}=false", reload_now=False
                    )
        self.assertEqual(self.env_path.read_text(encoding="utf-8"), content)
        self.service.update(version, [{"key": "LOG_LEVEL", "value": "WARNING"}], reload_now=False)
        self.assertEqual(
            self.env_path.read_text(encoding="utf-8"), content.replace("INFO", "WARNING")
        )

    def test_removed_debug_setting_is_hidden_and_rejected(self) -> None:
        content = "DEBUG=true\nLOG_LEVEL=INFO\n"
        self._rewrite_env(content.rstrip())
        schema_keys = {
            field["key"]
            for category in self.service.get_schema()["categories"]
            for field in category["fields"]
        }
        self.assertNotIn("DEBUG", schema_keys)
        self.assertIn("LOG_LEVEL", schema_keys)
        for include_schema in (True, False):
            payload = self.service.get_config(include_schema=include_schema)
            keys = {item["key"] for item in payload["items"]}
            self.assertNotIn("DEBUG", keys)
            self.assertIn("LOG_LEVEL", keys)
        version = self.manager.get_config_version()
        items = [{"key": "DEBUG", "value": "false"}]
        self.assertFalse(self.service.validate(items)["valid"])
        with self.assertRaises(ConfigValidationError):
            self.service.update(version, items, reload_now=False)
        with self.assertRaises(ConfigValidationError):
            self.service.import_env(config_version=version, content="DEBUG=false", reload_now=False)
        self.assertEqual(self.env_path.read_text(encoding="utf-8"), content)
        self.service.update(version, [{"key": "LOG_LEVEL", "value": "WARNING"}], reload_now=False)
        self.assertEqual(
            self.env_path.read_text(encoding="utf-8"), "DEBUG=true\nLOG_LEVEL=WARNING\n"
        )

    def test_removed_agent_skill_directory_settings_are_hidden_and_rejected(self) -> None:
        content = "AGENT_SKILL_DIR=./my_skills\nAGENT_STRATEGY_DIR=./my_strategies\n"
        self._rewrite_env(content.rstrip())
        keys = {"AGENT_SKILL_DIR", "AGENT_STRATEGY_DIR"}
        schema_keys = {
            field["key"]
            for category in self.service.get_schema()["categories"]
            for field in category["fields"]
        }
        self.assertTrue(keys.isdisjoint(schema_keys))
        for include_schema in (True, False):
            payload = self.service.get_config(include_schema=include_schema)
            self.assertTrue(keys.isdisjoint(item["key"] for item in payload["items"]))
        version = self.manager.get_config_version()
        for key in keys:
            with self.subTest(key=key):
                items = [{"key": key, "value": "./my_skills"}]
                self.assertFalse(self.service.validate(items)["valid"])
                with self.assertRaises(ConfigValidationError):
                    self.service.update(version, items, reload_now=False)
                with self.assertRaises(ConfigValidationError):
                    self.service.import_env(
                        config_version=version, content=f"{key}=./my_skills", reload_now=False
                    )
        self.assertEqual(self.env_path.read_text(encoding="utf-8"), content)

    def test_get_setup_status_returns_readiness_payload(self) -> None:
        self.env_path.write_text(
            "\n".join(
                [
                    "LITELLM_MODEL=gemini/gemini-3-flash-preview",
                    "AGENT_LITELLM_MODEL=openai/unavailable-old-model",
                    "GEMINI_API_KEY=secret-key-value",
                    "STOCK_LIST=600519",
                    "DATABASE_URL=mysql+mysqlconnector://test:placeholder@localhost/test",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        with (
            patch.dict(os.environ, {}, clear=True),
            patch("ai_stock.services.system_config_service.create_engine"),
        ):
            payload = system_config.get_setup_status(service=self.service).model_dump()

        self.assertTrue(payload["is_complete"])
        self.assertTrue(payload["ready_for_smoke"])
        self.assertEqual(payload["required_missing_keys"], [])
        check_map = {check["key"]: check for check in payload["checks"]}
        self.assertEqual(check_map["llm_primary"]["status"], "configured")
        self.assertEqual(check_map["llm_agent"]["status"], "inherited")

    def test_put_config_updates_secret_and_plain_field(self) -> None:
        current = system_config.get_system_config(
            include_schema=False, service=self.service
        ).model_dump()
        payload = system_config.update_system_config(
            request=UpdateSystemConfigRequest(
                config_version=current["config_version"],
                mask_token="******",
                reload_now=False,
                items=[
                    {"key": "GEMINI_API_KEY", "value": "new-secret-value"},
                    {"key": "LOG_LEVEL", "value": "DEBUG"},
                ],
            ),
            service=self.service,
        ).model_dump()

        self.assertEqual(payload["applied_count"], 2)
        self.assertEqual(payload["skipped_masked_count"], 0)

        env_content = self.env_path.read_text(encoding="utf-8")
        self.assertIn("LOG_LEVEL=DEBUG", env_content)
        self.assertIn("GEMINI_API_KEY=new-secret-value", env_content)

    def test_put_config_returns_conflict_when_version_is_stale(self) -> None:
        with self.assertRaises(HTTPException) as context:
            system_config.update_system_config(
                request=UpdateSystemConfigRequest(
                    config_version="stale-version",
                    items=[{"key": "LOG_LEVEL", "value": "DEBUG"}],
                ),
                service=self.service,
            )

        self.assertEqual(context.exception.status_code, 409)
        self.assertEqual(context.exception.detail["error"], "config_version_conflict")

    def test_put_config_preserves_comments_and_blank_lines(self) -> None:
        self.env_path.write_text(
            "\n".join(
                [
                    "# Runtime settings",
                    "STOCK_LIST=600519,000001",
                    "",
                    "# Secrets",
                    "GEMINI_API_KEY=secret-key-value",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        current = system_config.get_system_config(
            include_schema=False, service=self.service
        ).model_dump()
        payload = system_config.update_system_config(
            request=UpdateSystemConfigRequest(
                config_version=current["config_version"],
                mask_token="******",
                reload_now=False,
                items=[{"key": "LOG_LEVEL", "value": "DEBUG"}],
            ),
            service=self.service,
        ).model_dump()

        self.assertTrue(payload["success"])
        env_content = self.env_path.read_text(encoding="utf-8")
        self.assertIn("# Runtime settings\n", env_content)
        self.assertIn("\n\n# Secrets\n", env_content)
        self.assertIn("LOG_LEVEL=DEBUG\n", env_content)

    def test_put_config_returns_startup_only_schedule_warning(self) -> None:
        current = system_config.get_system_config(
            include_schema=False, service=self.service
        ).model_dump()
        payload = system_config.update_system_config(
            request=UpdateSystemConfigRequest(
                config_version=current["config_version"],
                reload_now=True,
                items=[
                    {"key": "RUN_IMMEDIATELY", "value": "false"},
                    {"key": "SCHEDULE_RUN_IMMEDIATELY", "value": "true"},
                ],
            ),
            service=self.service,
        ).model_dump()

        self.assertTrue(payload["success"])
        run_warning = next(
            warning for warning in payload["warnings"] if "RUN_IMMEDIATELY 已写入 .env" in warning
        )
        schedule_warning = next(
            warning for warning in payload["warnings"] if "SCHEDULE_RUN_IMMEDIATELY" in warning
        )

        self.assertIn("非 schedule 模式", run_warning)
        self.assertNotIn("以 schedule 模式", run_warning)
        self.assertIn("不会因为本次保存启动、停止或重建 scheduler", schedule_warning)
        self.assertIn("以 schedule 模式重新启动后生效", schedule_warning)
        self.assertNotIn("它属于启动期单次运行配置", schedule_warning)

    def test_put_config_returns_schedule_time_runtime_rebind_warning(self) -> None:
        current = system_config.get_system_config(
            include_schema=False, service=self.service
        ).model_dump()
        payload = system_config.update_system_config(
            request=UpdateSystemConfigRequest(
                config_version=current["config_version"],
                reload_now=True,
                items=[
                    {"key": "SCHEDULE_TIME", "value": "09:30"},
                ],
            ),
            service=self.service,
        ).model_dump()

        self.assertTrue(payload["success"])
        schedule_time_warning = next(
            warning
            for warning in payload["warnings"]
            if "SCHEDULE_TIME=09:30 已写入 .env" in warning
        )

        self.assertIn("已经以 schedule 模式运行", schedule_time_warning)
        self.assertIn("自动重建 daily job", schedule_time_warning)
        self.assertIn("不会启动 scheduler", schedule_time_warning)
        self.assertNotIn("重启当前进程", schedule_time_warning)

    def test_export_system_config_returns_raw_env_content(self) -> None:
        self.env_path.write_text(
            "# Web config\nSTOCK_LIST=600519,000001\nGEMINI_API_KEY=secret-key-value\n",
            encoding="utf-8",
        )
        self.manager = ConfigManager(env_path=self.env_path)
        self.service = SystemConfigService(manager=self.manager)
        Config.reset_instance()

        payload = system_config.export_system_config(
            service=self.service,
        ).model_dump()

        self.assertEqual(
            payload["content"],
            "# Web config\nSTOCK_LIST=600519,000001\nGEMINI_API_KEY=secret-key-value\n",
        )
        self.assertEqual(payload["config_version"], self.manager.get_config_version())

    def test_import_system_config_merges_updates(self) -> None:
        current = system_config.get_system_config(
            include_schema=False, service=self.service
        ).model_dump()

        payload = system_config.import_system_config(
            request=ImportSystemConfigRequest(
                config_version=current["config_version"],
                content="STOCK_LIST=300750\nCUSTOM_NOTE=config backup\n",
                reload_now=False,
            ),
            service=self.service,
        ).model_dump()

        self.assertTrue(payload["success"])
        env_content = self.env_path.read_text(encoding="utf-8")
        self.assertIn("STOCK_LIST=300750\n", env_content)
        self.assertIn("CUSTOM_NOTE=config backup\n", env_content)
        self.assertIn("GEMINI_API_KEY=secret-key-value\n", env_content)

    def test_import_system_config_returns_conflict_when_version_is_stale(self) -> None:
        with self.assertRaises(HTTPException) as context:
            system_config.import_system_config(
                request=ImportSystemConfigRequest(
                    config_version="stale-version",
                    content="STOCK_LIST=300750\n",
                    reload_now=False,
                ),
                service=self.service,
            )

        self.assertEqual(context.exception.status_code, 409)
        self.assertEqual(context.exception.detail["error"], "config_version_conflict")

    def test_import_system_config_returns_bad_request_for_invalid_content(self) -> None:
        current = system_config.get_system_config(
            include_schema=False, service=self.service
        ).model_dump()

        with self.assertRaises(HTTPException) as context:
            system_config.import_system_config(
                request=ImportSystemConfigRequest(
                    config_version=current["config_version"],
                    content="# comments only\n\n",
                    reload_now=False,
                ),
                service=self.service,
            )

        self.assertEqual(context.exception.status_code, 400)
        self.assertEqual(context.exception.detail["error"], "invalid_import_file")

    def test_import_system_config_returns_bad_request_for_empty_content(self) -> None:
        current = system_config.get_system_config(
            include_schema=False, service=self.service
        ).model_dump()

        with self.assertRaises(HTTPException) as context:
            system_config.import_system_config(
                request=ImportSystemConfigRequest(
                    config_version=current["config_version"],
                    content="",
                    reload_now=False,
                ),
                service=self.service,
            )

        self.assertEqual(context.exception.status_code, 400)
        self.assertEqual(context.exception.detail["error"], "invalid_import_file")

    def test_config_env_endpoints_reject_without_backup_access(self) -> None:
        with patch.dict(
            os.environ,
            {"DSA_DESKTOP_MODE": "false"},
            clear=False,
        ):
            self.env_path.write_text(
                "\n".join(
                    [
                        "STOCK_LIST=600519,000001",
                        "GEMINI_API_KEY=secret-key-value",
                        "SCHEDULE_TIME=18:00",
                        "LOG_LEVEL=INFO",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            self.manager = ConfigManager(env_path=self.env_path)
            self.service = SystemConfigService(manager=self.manager)
            Config.reset_instance()

            current = system_config.get_system_config(
                include_schema=False, service=self.service
            ).model_dump()

            with self.assertRaises(HTTPException) as export_ctx:
                system_config.export_system_config(
                    service=self.service,
                )
            self.assertEqual(export_ctx.exception.status_code, 403)
            self.assertEqual(export_ctx.exception.detail["error"], "env_backup_access_denied")

            with self.assertRaises(HTTPException) as import_ctx:
                system_config.import_system_config(
                    request=ImportSystemConfigRequest(
                        config_version=current["config_version"],
                        content="STOCK_LIST=300750\n",
                        reload_now=False,
                    ),
                    service=self.service,
                )
            self.assertEqual(import_ctx.exception.status_code, 403)
            self.assertEqual(import_ctx.exception.detail["error"], "env_backup_access_denied")

    def test_config_env_endpoints_require_explicit_true_for_desktop_bypass(self) -> None:
        with patch.dict(
            os.environ,
            {"DSA_DESKTOP_MODE": "desktop"},
            clear=False,
        ):
            self.env_path.write_text(
                "\n".join(
                    [
                        "STOCK_LIST=600519,000001",
                        "GEMINI_API_KEY=secret-key-value",
                        "SCHEDULE_TIME=18:00",
                        "LOG_LEVEL=INFO",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            self.manager = ConfigManager(env_path=self.env_path)
            self.service = SystemConfigService(manager=self.manager)
            Config.reset_instance()

            with self.assertRaises(HTTPException) as export_ctx:
                system_config.export_system_config(
                    service=self.service,
                )

            self.assertEqual(export_ctx.exception.status_code, 403)
            self.assertEqual(export_ctx.exception.detail["error"], "env_backup_access_denied")

    def test_config_env_endpoints_return_server_error_for_storage_permission_error(self) -> None:
        current = system_config.get_system_config(
            include_schema=False, service=self.service
        ).model_dump()

        with patch.object(self.service, "export_env", side_effect=PermissionError("read denied")):
            with self.assertRaises(HTTPException) as export_ctx:
                system_config.export_system_config(
                    service=self.service,
                )

        self.assertEqual(export_ctx.exception.status_code, 500)
        self.assertEqual(export_ctx.exception.detail["error"], "internal_error")

        with patch.object(self.service, "import_env", side_effect=PermissionError("write denied")):
            with self.assertRaises(HTTPException) as import_ctx:
                system_config.import_system_config(
                    request=ImportSystemConfigRequest(
                        config_version=current["config_version"],
                        content="STOCK_LIST=300750\n",
                        reload_now=False,
                    ),
                    service=self.service,
                )

        self.assertEqual(import_ctx.exception.status_code, 500)
        self.assertEqual(import_ctx.exception.detail["error"], "internal_error")

    def test_test_notification_channel_endpoint_returns_service_payload(self) -> None:
        with patch.object(
            self.service,
            "test_notification_channel",
            return_value={
                "success": True,
                "message": "notification ok",
                "error_code": None,
                "stage": "notification_send",
                "retryable": False,
                "latency_ms": 42,
                "attempts": [
                    {
                        "channel": "email",
                        "success": True,
                        "message": "sent",
                        "target": "r***@example.com",
                        "error_code": None,
                        "stage": "notification_send",
                        "retryable": False,
                        "latency_ms": 42,
                        "http_status": 200,
                    }
                ],
            },
        ) as mock_test:
            payload = system_config.test_notification_channel(
                request=TestNotificationChannelRequest(
                    channel="email",
                    items=[{"key": "EMAIL_SENDER", "value": "sender@example.com"}],
                    title="DSA 通知测试",
                    content="hello",
                    timeout_seconds=5,
                ),
                service=self.service,
            ).model_dump()

        self.assertTrue(payload["success"])
        self.assertEqual(payload["attempts"][0]["channel"], "email")
        self.assertEqual(payload["attempts"][0]["latency_ms"], 42)
        mock_test.assert_called_once()
        self.assertEqual(mock_test.call_args.kwargs["channel"], "email")
        self.assertEqual(mock_test.call_args.kwargs["timeout_seconds"], 5)

    def test_test_notification_channel_schema_rejects_removed_channels(self) -> None:
        for channel in (
            "wechat",
            "feishu",
            "telegram",
            "pushover",
            "ntfy",
            "gotify",
            "pushplus",
            "serverchan3",
            "custom",
            "discord",
            "slack",
            "astrbot",
        ):
            with self.subTest(channel=channel), self.assertRaises(ValidationError):
                TestNotificationChannelRequest(channel=channel, items=[])


if __name__ == "__main__":
    unittest.main()
