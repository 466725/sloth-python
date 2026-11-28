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
    get_effective_agent_primary_model,
    normalize_litellm_temperature,
)
from ai_stock.llm.generation_params import (
    apply_litellm_generation_params,
    resolve_litellm_temperature_directive,
)


class LLMChannelConfigTestCase(unittest.TestCase):
    @patch("ai_stock.config.setup_env")
    def test_removed_yaml_and_channel_settings_do_not_override_direct_keys(self, _mock_setup_env) -> None:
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
                    env.update({
                        "LLM_CHANNELS": "primary",
                        "LLM_PRIMARY_PROTOCOL": "openai",
                        "LLM_PRIMARY_API_KEY": "channel-test-key",
                        "LLM_PRIMARY_MODELS": "current",
                    })
                with self.subTest(channel_enabled=channel_enabled), patch.dict(os.environ, env, clear=True):
                    config = Config._load_from_env()
                    self.assertEqual(config.llm_models_source, "legacy_env")
                    self.assertEqual(config.openai_api_keys, ["legacy-test-key"])
                    self.assertNotIn("openai/old", str(config.llm_model_list))

    @patch("ai_stock.config.setup_env")
    def test_existing_multi_keys_use_first_for_ai_but_preserve_anspire_search(self, _mock_setup_env) -> None:
        env = {
            "ANSPIRE_API_KEYS": "anspire-first,anspire-second",
            "GEMINI_API_KEYS": "gemini-first,gemini-second",
            "DEEPSEEK_API_KEYS": "deepseek-first,deepseek-second",
            "OPENAI_API_KEYS": "openai-first,openai-second",
            "LITELLM_MODEL": "openai/test",
        }
        with patch.dict(os.environ, env, clear=True), self.assertLogs("ai_stock.config", level="WARNING"):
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
        with patch.dict(os.environ, env, clear=True), self.assertLogs("ai_stock.config", level="WARNING"):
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
    def test_removed_channel_cannot_disable_anspire_or_override_temperature(self, _mock_setup_env) -> None:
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
    def test_llm_temperature_ignores_invalid_value(self, _mock_setup_env) -> None:
        env = {
            "GEMINI_API_KEY": "secret-key-value",
            "LLM_TEMPERATURE": "high",
            "GEMINI_TEMPERATURE": "0.25",
        }

        with patch.dict(os.environ, env, clear=True):
            config = Config._load_from_env()

        self.assertAlmostEqual(config.llm_temperature, 0.25)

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
    def test_agent_model_empty_inherits_primary_model(self, _mock_setup_env) -> None:
        env = {
            "OPENAI_API_KEY": "sk-test-value",
            "OPENAI_MODEL": "gpt-4o-mini",
            "AGENT_LITELLM_MODEL": "",
        }

        with patch.dict(os.environ, env, clear=True):
            config = Config._load_from_env()

        self.assertEqual(config.agent_litellm_model, "")
        self.assertEqual(get_effective_agent_primary_model(config), "openai/gpt-4o-mini")

    @patch("ai_stock.config.setup_env")
    def test_agent_model_without_provider_prefix_is_normalized(self, _mock_setup_env) -> None:
        env = {
            "OPENAI_API_KEY": "sk-test-value",
            "OPENAI_MODEL": "gpt-4o-mini",
            "AGENT_LITELLM_MODEL": "deepseek-chat",
        }

        with patch.dict(os.environ, env, clear=True):
            config = Config._load_from_env()

        self.assertEqual(config.agent_litellm_model, "openai/deepseek-chat")
        self.assertEqual(get_effective_agent_primary_model(config), "openai/deepseek-chat")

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

        self.assertEqual(get_effective_agent_primary_model(config), "openai/gpt-4o-mini")
        self.assertFalse(hasattr(config, "litellm_fallback_models"))


if __name__ == "__main__":
    unittest.main()
