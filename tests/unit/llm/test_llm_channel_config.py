# -*- coding: utf-8 -*-
"""Tests for direct provider configuration and temperature handling."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.unit.llm.litellm_stub import ensure_litellm_stub

ensure_litellm_stub()

from ai_stock.config import (
    ANSPIRE_LLM_BASE_URL_DEFAULT,
    ANSPIRE_LLM_MODEL_DEFAULT,
    Config,
    get_api_keys_for_model,
    normalize_litellm_temperature,
)
from ai_stock.llm.generation_params import (
    apply_litellm_generation_params,
    resolve_litellm_temperature_directive,
)


class LLMChannelConfigTestCase(unittest.TestCase):
    @patch("ai_stock.config.setup_env")
    def test_removed_yaml_and_channel_settings_do_not_override_direct_keys(
        self, _mock_setup_env
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.yaml"
            path.write_text(
                "model_list:\n"
                "  - model_name: openai/old\n"
                "    litellm_params:\n"
                "      model: openai/old\n"
                "      api_key: old-key\n",
                encoding="utf-8",
            )
            for channel_enabled in (True, False):
                env = {
                    "LITELLM_CONFIG": str(path),
                    "OPENAI_API_KEY": "legacy-test-key",
                    "LITELLM_MODEL": "openai/current",
                }
                if channel_enabled:
                    env.update(
                        {
                            "LLM_CHANNELS": "primary",
                            "LLM_PRIMARY_PROTOCOL": "openai",
                            "LLM_PRIMARY_API_KEY": "channel-test-key",
                            "LLM_PRIMARY_MODELS": "current",
                        }
                    )
                with (
                    self.subTest(channel_enabled=channel_enabled),
                    patch.dict(os.environ, env, clear=True),
                ):
                    config = Config._load_from_env()
                    self.assertEqual(config.llm_models_source, "legacy_env")
                    self.assertEqual(config.openai_api_keys, ["legacy-test-key"])
                    self.assertNotIn("openai/old", str(config.llm_model_list))

    @patch("ai_stock.config.setup_env")
    def test_existing_multi_keys_use_first_for_ai_but_preserve_anspire_search(
        self, _mock_setup_env
    ) -> None:
        env = {
            "ANSPIRE_API_KEYS": "anspire-first,anspire-second",
            "GEMINI_API_KEYS": "gemini-first,gemini-second",
            "DEEPSEEK_API_KEYS": "deepseek-first,deepseek-second",
            "OPENAI_API_KEYS": "openai-first,openai-second",
            "LITELLM_MODEL": "openai/test",
        }
        with (
            patch.dict(os.environ, env, clear=True),
            self.assertLogs("ai_stock.config", level="WARNING"),
        ):
            config = Config._load_from_env()

        self.assertEqual(config.gemini_api_keys, ["gemini-first"])
        self.assertEqual(config.deepseek_api_keys, ["deepseek-first"])
        self.assertEqual(config.openai_api_keys, ["openai-first"])
        self.assertEqual(config.anspire_api_keys, ["anspire-first", "anspire-second"])

    @patch("ai_stock.config.setup_env")
    def test_short_first_key_does_not_fall_back_to_another_key(self, _mock_setup_env) -> None:
        env = {
            "OPENAI_API_KEYS": "short,second-key",
            "OPENAI_API_KEY": "single-key",
            "LITELLM_MODEL": "openai/test",
        }
        with (
            patch.dict(os.environ, env, clear=True),
            self.assertLogs("ai_stock.config", level="WARNING"),
        ):
            config = Config._load_from_env()
            self.assertEqual(get_api_keys_for_model("openai/test", config), ["short"])

    @patch("ai_stock.config.setup_env")
    def test_anspire_key_enables_openai_compatible_legacy_model(self, _mock_setup_env) -> None:
        env = {
            "ANSPIRE_API_KEYS": "sk-anspire-test-value",
        }

        with patch.dict(os.environ, env, clear=True):
            config = Config._load_from_env()

        self.assertEqual(config.anspire_api_keys, ["sk-anspire-test-value"])
        self.assertEqual(config.openai_api_keys, ["sk-anspire-test-value"])
        self.assertEqual(config.openai_base_url, ANSPIRE_LLM_BASE_URL_DEFAULT)
        self.assertEqual(config.litellm_model, f"openai/{ANSPIRE_LLM_MODEL_DEFAULT}")
        self.assertEqual(config.llm_models_source, "legacy_env")
        params = config.llm_model_list[0]["litellm_params"]
        self.assertEqual(params["model"], "__legacy_openai__")
        self.assertEqual(params["api_base"], ANSPIRE_LLM_BASE_URL_DEFAULT)

    @patch("ai_stock.config.setup_env")
    def test_removed_channel_cannot_disable_anspire_or_override_temperature(
        self, _mock_setup_env
    ) -> None:
        env = {
            "ANSPIRE_API_KEYS": "sk-anspire-test-value",
            "LLM_CHANNELS": "anspire",
            "LLM_ANSPIRE_ENABLED": "false",
            "LLM_ANSPIRE_API_KEY": "obsolete-key",
            "LLM_ANSPIRE_MODELS": "obsolete-model",
            "LLM_TEMPERATURE": "0.3",
        }
        with patch.dict(os.environ, env, clear=True):
            config = Config._load_from_env()

        self.assertEqual(config.openai_api_keys, ["sk-anspire-test-value"])
        self.assertEqual(config.openai_base_url, ANSPIRE_LLM_BASE_URL_DEFAULT)
        self.assertEqual(config.litellm_model, f"openai/{ANSPIRE_LLM_MODEL_DEFAULT}")
        self.assertEqual(config.llm_temperature, 0.3)

    @patch("ai_stock.config.setup_env")
    def test_anspire_legacy_overrides_stale_openai_base_url(self, _mock_setup_env) -> None:
        env = {
            "ANSPIRE_API_KEYS": "sk-anspire-test-value",
            "OPENAI_BASE_URL": "https://stale-openai-compatible.example/v1",
        }

        with patch.dict(os.environ, env, clear=True):
            config = Config._load_from_env()

        self.assertEqual(config.openai_api_keys, ["sk-anspire-test-value"])
        self.assertEqual(config.openai_base_url, ANSPIRE_LLM_BASE_URL_DEFAULT)
        params = config.llm_model_list[0]["litellm_params"]
        self.assertEqual(params["api_base"], ANSPIRE_LLM_BASE_URL_DEFAULT)

    @patch("ai_stock.config.setup_env")
    def test_explicit_provider_routes_each_model_with_both_openai_keys(
        self, _mock_setup_env
    ) -> None:
        env = {
            "ANSPIRE_API_KEYS": "anspire-first,anspire-search",
            "OPENAI_API_KEY": "openai-key",
            "OPENAI_BASE_URL": "https://openai.example/v1",
            "DEEPSEEK_API_KEY": "deepseek-key",
            "GEMINI_API_KEY": "gemini-key",
            "LLM_TEMPERATURE": "0.3",
        }
        cases = [
            ("anspire", "openai/doubao", "anspire-first", ANSPIRE_LLM_BASE_URL_DEFAULT),
            ("openai", "openai/gpt-5.5", "openai-key", "https://openai.example/v1"),
            ("deepseek", "deepseek/deepseek-chat", "deepseek-key", None),
            ("gemini", "gemini/gemini-test", "gemini-key", None),
        ]
        for provider, model, key, base in cases:
            with (
                self.subTest(provider=provider),
                patch.dict(
                    os.environ,
                    {**env, "LLM_ACTIVE_PROVIDER": provider, "LITELLM_MODEL": model},
                    clear=True,
                ),
            ):
                config = Config._load_from_env()
                self.assertEqual(config.effective_llm_provider, provider)
                self.assertEqual(get_api_keys_for_model(model, config), [key])
                self.assertEqual(config.anspire_api_keys, ["anspire-first", "anspire-search"])
                self.assertEqual(config.llm_temperature, 0.3)
                if base:
                    self.assertEqual(config.openai_base_url, base)

    @patch("ai_stock.config.setup_env")
    def test_explicit_provider_never_uses_other_openai_compatible_key(
        self, _mock_setup_env
    ) -> None:
        cases = [
            {"LLM_ACTIVE_PROVIDER": "anspire", "OPENAI_API_KEY": "openai-key"},
            {
                "LLM_ACTIVE_PROVIDER": "anspire",
                "OPENAI_API_KEY": "openai-key",
                "ANSPIRE_API_KEYS": "anspire-key",
                "ANSPIRE_LLM_ENABLED": "false",
            },
            {"LLM_ACTIVE_PROVIDER": "openai", "ANSPIRE_API_KEYS": "anspire-key"},
        ]
        for env in cases:
            with (
                self.subTest(env=env),
                patch.dict(os.environ, {**env, "LITELLM_MODEL": "openai/model"}, clear=True),
            ):
                config = Config._load_from_env()
                with self.assertRaisesRegex(ValueError, "No API key configured"):
                    get_api_keys_for_model("openai/model", config)

    @patch("ai_stock.config.setup_env")
    def test_auto_routing_still_prefers_openai_when_both_keys_exist(self, _mock_setup_env) -> None:
        env = {
            "ANSPIRE_API_KEYS": "anspire-key",
            "OPENAI_API_KEY": "openai-key",
            "LITELLM_MODEL": "openai/model",
        }
        with patch.dict(os.environ, env, clear=True):
            config = Config._load_from_env()
        self.assertEqual(config.effective_llm_provider, "openai")
        self.assertEqual(get_api_keys_for_model("openai/model", config), ["openai-key"])

    @patch("ai_stock.config.setup_env")
    def test_llm_temperature_ignores_removed_provider_values(self, _mock_setup_env) -> None:
        env = {
            "GEMINI_API_KEY": "secret-key-value",
            "GEMINI_TEMPERATURE": "0.25",
            "OPENAI_TEMPERATURE": "1.5",
        }

        with patch.dict(os.environ, env, clear=True):
            config = Config._load_from_env()

        self.assertEqual(config.llm_temperature, 0.7)
        self.assertFalse(hasattr(config, "gemini_temperature"))
        self.assertFalse(hasattr(config, "openai_temperature"))

        with patch.dict(os.environ, {**env, "LLM_TEMPERATURE": "high"}, clear=True):
            with self.assertLogs("ai_stock.config", level="WARNING") as logs:
                config = Config._load_from_env()
        self.assertEqual(config.llm_temperature, 0.7)
        self.assertIn("LLM_TEMPERATURE", " ".join(logs.output))

    def test_gpt5_family_temperature_is_omitted_at_request_build_time(self) -> None:
        directive = resolve_litellm_temperature_directive("openai/gpt5.5-ferr")
        self.assertTrue(directive.omit_temperature)

        call_kwargs = apply_litellm_generation_params(
            {"model": "openai/gpt5.5-ferr", "messages": [], "temperature": 0.2},
            "openai/gpt5.5-ferr",
            0.2,
        )

        self.assertNotIn("temperature", call_kwargs)
        self.assertAlmostEqual(normalize_litellm_temperature("openai/gpt5.5-ferr", 0.2), 0.2)

    @patch("ai_stock.config.setup_env")
    def test_removed_agent_model_setting_is_ignored(self, _mock_setup_env) -> None:
        env = {
            "OPENAI_API_KEY": "sk-test-value",
            "OPENAI_MODEL": "gpt-4o-mini",
            "AGENT_LITELLM_MODEL": "deepseek/deepseek-chat",
        }

        with patch.dict(os.environ, env, clear=True):
            config = Config._load_from_env()

        self.assertFalse(hasattr(config, "agent_litellm_model"))
        self.assertEqual(config.litellm_model, "openai/gpt-4o-mini")

    @patch("ai_stock.config.setup_env")
    def test_legacy_fallback_settings_are_ignored(self, _mock_setup_env) -> None:
        env = {
            "OPENAI_API_KEY": "sk-test-value",
            "LITELLM_MODEL": "gemini/gemini-2.5-flash",
            "AGENT_LITELLM_MODEL": "openai/gpt-4o-mini",
            "LITELLM_FALLBACK_MODELS": "openai/gpt-4o-mini,openai/gpt-4o-mini,gemini/gemini-2.5-flash",
        }

        with patch.dict(os.environ, env, clear=True):
            config = Config._load_from_env()

        self.assertEqual(config.litellm_model, "gemini/gemini-2.5-flash")
        self.assertFalse(hasattr(config, "litellm_fallback_models"))


if __name__ == "__main__":
    unittest.main()
