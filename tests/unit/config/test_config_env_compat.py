# -*- coding: utf-8 -*-
"""Tests for backward-compatible config env aliases."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_stock.config import Config, setup_env


class ConfigEnvCompatibilityTestCase(unittest.TestCase):
    def tearDown(self):
        Config.reset_instance()

    @patch("ai_stock.config.setup_env")
    def test_notification_timezone_default_and_override(self, _mock_setup_env):
        cases = [
            ({}, "Asia/Shanghai"),
            ({"NOTIFICATION_TIMEZONE": ""}, "Asia/Shanghai"),
            ({"NOTIFICATION_TIMEZONE": "  "}, "Asia/Shanghai"),
            ({"NOTIFICATION_TIMEZONE": " America/New_York "}, "America/New_York"),
        ]
        for env, expected in cases:
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True):
                self.assertEqual(Config._load_from_env().notification_timezone, expected)

    @patch("ai_stock.config.setup_env")
    def test_removed_json_alert_rules_warn_and_are_not_loaded(self, _mock_setup_env):
        with (
            patch.dict(os.environ, {"AGENT_EVENT_ALERT_RULES_JSON": "[{}]"}, clear=True),
            self.assertLogs("ai_stock.config", level="WARNING") as logs,
        ):
            config = Config._load_from_env()
        self.assertFalse(hasattr(config, "agent_event_alert_rules_json"))
        self.assertTrue(any("no longer supported" in message for message in logs.output))

    @patch("ai_stock.config.setup_env")
    def test_retired_monitor_disable_setting_is_ignored(self, _mock_setup_env):
        with (
            patch.dict(os.environ, {"AGENT_EVENT_MONITOR_ENABLED": "false"}, clear=True),
            self.assertLogs("ai_stock.config", level="WARNING") as logs,
        ):
            config = Config._load_from_env()
        self.assertFalse(hasattr(config, "agent_event_monitor_enabled"))
        self.assertTrue(any("always enabled" in message for message in logs.output))

    @patch("ai_stock.config.setup_env")
    def test_context_compression_defaults_and_overrides(self, _mock_setup_env):
        cases = [
            ({}, True, "balanced", 5),
            ({"AGENT_CONTEXT_COMPRESSION_ENABLED": "false"}, False, "balanced", 5),
            ({"AGENT_CONTEXT_COMPRESSION_PROFILE": "cost"}, True, "cost", 2),
            ({"AGENT_CONTEXT_PROTECTED_TURNS": "3"}, True, "balanced", 3),
        ]
        for env, enabled, profile, protected_turns in cases:
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True):
                config = Config._load_from_env()
                self.assertEqual(config.agent_context_compression_enabled, enabled)
                self.assertEqual(config.agent_context_compression_profile, profile)
                self.assertEqual(config.agent_context_protected_turns, protected_turns)

    @patch("ai_stock.config.setup_env")
    def test_removed_agent_skill_directory_variables_are_ignored(self, _mock_setup_env):
        with patch.dict(
            os.environ,
            {
                "AGENT_SKILL_DIR": "my_skills",
                "AGENT_STRATEGY_DIR": "my_strategies",
            },
            clear=True,
        ):
            config = Config._load_from_env()

        self.assertFalse(hasattr(config, "agent_skill_dir"))

    @patch("ai_stock.config.setup_env")
    def test_removed_debug_setting_is_ignored(self, _mock_setup_env):
        with patch.dict(os.environ, {"DEBUG": "true", "LOG_LEVEL": "INFO"}, clear=True):
            config = Config._load_from_env()

        self.assertFalse(hasattr(config, "debug"))
        self.assertEqual(config.log_level, "INFO")

    @patch("ai_stock.config.setup_env")
    def test_removed_snapshot_setting_is_ignored(self, _mock_setup_env):
        with patch.dict(os.environ, {"SAVE_CONTEXT_SNAPSHOT": "false"}, clear=True):
            config = Config._load_from_env()

        self.assertFalse(hasattr(config, "save_context_snapshot"))

    def test_proxy_settings_in_dotenv_are_not_loaded_or_configured(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text(
                "HTTP_PROXY=http://legacy-proxy.example:8080\n"
                "HTTPS_PROXY=http://legacy-proxy.example:8080\n"
                "LOG_LEVEL=INFO\n",
                encoding="utf-8",
            )
            with (
                patch("ai_stock.config.Config._capture_bootstrap_runtime_env_overrides"),
                patch.dict(os.environ, {"ENV_FILE": str(env_path)}, clear=True),
            ):
                setup_env()
                self.assertNotIn("HTTP_PROXY", os.environ)
                self.assertNotIn("HTTPS_PROXY", os.environ)
                self.assertNotIn("http_proxy", os.environ)
                self.assertNotIn("https_proxy", os.environ)
                self.assertEqual(os.environ["LOG_LEVEL"], "INFO")
                config = Config._load_from_env()

        self.assertFalse(hasattr(config, "http_proxy"))
        self.assertFalse(hasattr(config, "https_proxy"))

    def test_setup_env_preserves_process_level_proxy_environment(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text("HTTP_PROXY=http://dotenv-proxy.example:8080\n", encoding="utf-8")
            with (
                patch("ai_stock.config.Config._capture_bootstrap_runtime_env_overrides"),
                patch.dict(
                    os.environ,
                    {
                        "ENV_FILE": str(env_path),
                        "HTTP_PROXY": "http://process-proxy.example:8080",
                    },
                    clear=True,
                ),
            ):
                setup_env(override=True)

                self.assertEqual(
                    os.environ.get("HTTP_PROXY"),
                    "http://process-proxy.example:8080",
                )

    @patch("ai_stock.config.setup_env")
    def test_legacy_searxng_environment_settings_are_ignored(self, _mock_setup_env):
        with patch.dict(
            os.environ,
            {
                "SEARXNG_BASE_URLS": "https://private.example",
                "SEARXNG_PUBLIC_INSTANCES_ENABLED": "false",
            },
            clear=True,
        ):
            config = Config._load_from_env()

        self.assertEqual(config.searxng_base_urls, [])
        self.assertTrue(config.searxng_public_instances_enabled)
        self.assertTrue(config.has_search_capability_enabled())


    @patch("ai_stock.config.setup_env")
    def test_removed_openai_vision_model_is_ignored(self, _mock_setup_env):
        for vision_model in ("", "gemini/current"):
            with (
                self.subTest(vision_model=vision_model),
                patch.dict(
                    os.environ,
                    {"OPENAI_VISION_MODEL": "openai/old", "VISION_MODEL": vision_model},
                    clear=True,
                ),
            ):
                config = Config._load_from_env()
                self.assertEqual(config.vision_model, vision_model)
                self.assertFalse(hasattr(config, "openai_vision_model"))
                self.assertFalse(
                    any(
                        issue.field == "OPENAI_VISION_MODEL"
                        for issue in config.validate_structured()
                    )
                )

    @patch("ai_stock.config.setup_env")
    def test_removed_tickflow_key_is_ignored(self, _mock_setup_env):
        with patch.dict(
            os.environ,
            {
                "STOCK_LIST": "600519",
                "TICKFLOW_API_KEY": "unused-test-key",
            },
            clear=True,
        ):
            config = Config._load_from_env()

        self.assertFalse(hasattr(config, "tickflow_api_key"))
        self.assertEqual(
            config.realtime_source_priority,
            "tencent,akshare_sina,efinance,akshare_em",
        )

    @patch("ai_stock.config.setup_env")
    def test_load_from_env_uses_stable_fundamental_timeout_defaults(self, _mock_setup_env):
        with patch.dict(
            os.environ,
            {
                "STOCK_LIST": "600519",
            },
            clear=True,
        ):
            config = Config._load_from_env()

        self.assertEqual(config.fundamental_stage_timeout_seconds, 8.0)
        self.assertEqual(config.fundamental_fetch_timeout_seconds, 3.0)







    @patch("ai_stock.config.setup_env")
    def test_news_intel_env_vars_do_not_affect_llm_layer(
        self,
        _mock_setup_env,
    ) -> None:
        with patch.dict(
            os.environ,
            {
                "STOCK_LIST": "600519",
                "LITELLM_MODEL": "openai/gpt-5.5",
                "OPENAI_MODEL": "gpt-5.5",
                "OPENAI_API_KEY": "sk-openai-test",
                "OPENAI_BASE_URL": "https://openai.example/v1",
                "NEWS_INTEL_RETENTION_DAYS": "14",
                "NEWS_INTEL_FETCH_TIMEOUT_SEC": "12",
                "NEWS_INTEL_MAX_ITEMS_PER_SOURCE": "75",
                "NEWSNOW_BASE_URL": "https://newsnow.example.com/base/",
            },
            clear=True,
        ):
            config = Config._load_from_env()

        self.assertEqual(config.litellm_model, "openai/gpt-5.5")
        self.assertEqual(config.openai_model, "gpt-5.5")
        self.assertEqual(config.openai_base_url, "https://openai.example/v1")
        self.assertEqual(config.news_intel_retention_days, 14)
        self.assertEqual(config.news_intel_fetch_timeout_sec, 12.0)
        self.assertEqual(config.news_intel_max_items_per_source, 75)
        self.assertEqual(config.newsnow_base_url, "https://newsnow.example.com/base")

    @patch("ai_stock.config.setup_env")
    def test_report_language_prefers_preexisting_process_env_over_env_file(
        self,
        _mock_setup_env,
    ) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text("REPORT_LANGUAGE=zh\n", encoding="utf-8")

            with patch.dict(
                os.environ,
                {
                    "ENV_FILE": str(env_path),
                    "REPORT_LANGUAGE": "en",
                },
                clear=True,
            ):
                config = Config._load_from_env()

        self.assertEqual(config.report_language, "en")

    @patch("ai_stock.config.setup_env")
    def test_report_language_uses_env_file_when_process_env_is_absent(
        self,
        _mock_setup_env,
    ) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text("REPORT_LANGUAGE=en\n", encoding="utf-8")

            with patch.dict(
                os.environ,
                {
                    "ENV_FILE": str(env_path),
                },
                clear=True,
            ):
                config = Config._load_from_env()

        self.assertEqual(config.report_language, "en")

    @patch("ai_stock.config.setup_env")
    def test_report_show_llm_model_defaults_true_and_can_be_disabled(
        self,
        _mock_setup_env,
    ) -> None:
        with patch.dict(os.environ, {}, clear=True):
            config = Config._load_from_env()
        self.assertTrue(config.report_show_llm_model)

        with patch.dict(os.environ, {"REPORT_SHOW_LLM_MODEL": "false"}, clear=True):
            config = Config._load_from_env()
        self.assertFalse(config.report_show_llm_model)

        with patch.dict(os.environ, {"REPORT_SHOW_LLM_MODEL": ""}, clear=True):
            config = Config._load_from_env()
        self.assertFalse(config.report_show_llm_model)

    @patch("ai_stock.config.setup_env")
    def test_market_review_color_scheme_defaults_and_accepts_red_up(
        self,
        _mock_setup_env,
    ) -> None:
        with patch.dict(os.environ, {}, clear=True):
            config = Config._load_from_env()
        self.assertEqual(config.market_review_color_scheme, "green_up")

        with patch.dict(os.environ, {"MARKET_REVIEW_COLOR_SCHEME": "red-up"}, clear=True):
            config = Config._load_from_env()
        self.assertEqual(config.market_review_color_scheme, "red_up")

    @patch("ai_stock.config.setup_env")
    def test_daily_market_context_enabled_defaults_on_and_can_disable(
        self,
        _mock_setup_env,
    ) -> None:
        with patch.dict(os.environ, {}, clear=True):
            config = Config._load_from_env()
        self.assertTrue(config.daily_market_context_enabled)

        with patch.dict(os.environ, {"DAILY_MARKET_CONTEXT_ENABLED": "false"}, clear=True):
            config = Config._load_from_env()
        self.assertFalse(config.daily_market_context_enabled)


    def test_stock_list_reloads_from_updated_env_file_after_runtime_refresh(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text("STOCK_LIST=600519\n", encoding="utf-8")
            with patch.dict(
                os.environ,
                {"ENV_FILE": str(env_path), "STOCK_LIST": "600519"},
                clear=True,
            ):
                initial = Config._load_from_env()
                self.assertEqual(initial.stock_list, ["600519"])
                env_path.write_text("STOCK_LIST=300750,TSLA\n", encoding="utf-8")
                Config.reset_instance()
                setup_env(override=True)
                refreshed = Config._load_from_env()
                self.assertEqual(refreshed.stock_list, ["300750", "TSLA"])

    def test_runtime_mutable_keys_prefer_process_env_when_values_differ(
        self,
    ) -> None:
        """When process env explicitly sets a WEBUI-mutable key to a value
        that differs from .env (e.g. via docker-compose ``environment:``),
        the process env must win because ``_capture_bootstrap_runtime_env_overrides``
        runs before dotenv loads and the mismatch proves an intentional override.
        """
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text(
                "\n".join(
                    [
                        "STOCK_LIST=300750,TSLA",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            with patch.dict(
                os.environ,
                {
                    "ENV_FILE": str(env_path),
                    "STOCK_LIST": "600519,000001",
                },
                clear=True,
            ):
                config = Config._load_from_env()

        # Explicit process env overrides win when values differ from .env
        self.assertEqual(config.stock_list, ["600519", "000001"])

    def test_runtime_mutable_keys_use_process_env_when_absent_from_file(
        self,
    ) -> None:
        """When a WEBUI-mutable key exists only in process env (not in .env),
        it IS a genuine explicit override and must be honoured.
        """
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            # .env has no STOCK_LIST key.
            env_path.write_text("LOG_LEVEL=INFO\n", encoding="utf-8")

            with patch.dict(
                os.environ,
                {
                    "ENV_FILE": str(env_path),
                    "STOCK_LIST": "600519,000001",
                },
                clear=True,
            ):
                config = Config._load_from_env()

        self.assertEqual(config.stock_list, ["600519", "000001"])

    def test_refresh_stock_list_preserves_empty_required_config(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text("STOCK_LIST=\n", encoding="utf-8")

            config = Config(stock_list=["600519"])
            with patch.dict(os.environ, {"ENV_FILE": str(env_path)}, clear=True):
                config.refresh_stock_list()

        self.assertEqual(config.stock_list, [])
        issues = config.validate_structured()
        self.assertTrue(
            any(issue.severity == "error" and issue.field == "STOCK_LIST" for issue in issues)
        )

    def test_parse_report_language_accepts_known_alias_without_warning(self) -> None:
        with self.assertNoLogs("ai_stock.config", level="WARNING"):
            parsed = Config._parse_report_language("zh-cn")

        self.assertEqual(parsed, "zh")

    @patch("ai_stock.config.setup_env")
    def test_invalid_numeric_env_values_fall_back_to_defaults(
        self,
        _mock_setup_env,
    ) -> None:
        env = {
            "AGENT_ORCHESTRATOR_TIMEOUT_S": "oops",
            "NEWS_MAX_AGE_DAYS": "bad",
            "MAX_WORKERS": "",
            "WEBUI_PORT": "invalid",
        }

        with patch.dict(os.environ, env, clear=True):
            config = Config._load_from_env()

        self.assertEqual(config.agent_orchestrator_timeout_s, 600)
        self.assertEqual(config.news_max_age_days, 3)
        self.assertEqual(config.max_workers, 3)
        self.assertEqual(config.webui_port, 8000)

    @patch("ai_stock.config.setup_env")
    def test_stock_email_groups_support_case_insensitive_env_names(
        self,
        _mock_setup_env,
    ) -> None:
        env = {
            "STOCK_LIST": "600519,300750",
            "Stock_Group_1": "600519",
            "Email_Group_1": "user1@example.com",
            "stock_group_2": "300750",
            "email_group_2": "user2@example.com",
        }

        with patch.dict(os.environ, env, clear=True):
            config = Config._load_from_env()

        self.assertEqual(
            config.stock_email_groups,
            [
                (["600519"], ["user1@example.com"]),
                (["300750"], ["user2@example.com"]),
            ],
        )

    @patch("ai_stock.config.setup_env")
    def test_stock_email_groups_normalize_codes_at_parse_time(
        self,
        _mock_setup_env,
    ) -> None:
        """STOCK_GROUP codes are canonicalized at parse time so that
        runtime email routing matches the same equivalence used in
        validate_structured()."""
        env = {
            "STOCK_LIST": "600519,000001",
            "STOCK_GROUP_1": "SH600519,000001.SZ",
            "EMAIL_GROUP_1": "user@example.com",
        }

        with patch.dict(os.environ, env, clear=True):
            config = Config._load_from_env()

        stocks, emails = config.stock_email_groups[0]
        self.assertEqual(stocks, ["600519", "000001"])
        self.assertEqual(emails, ["user@example.com"])


if __name__ == "__main__":
    unittest.main()
