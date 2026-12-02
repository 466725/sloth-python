# -*- coding: utf-8 -*-
"""Tests for fallback LiteLLM pricing registration."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch

try:
    import litellm  # noqa: F401
except ModuleNotFoundError:
    from tests.unit.llm.litellm_stub import ensure_litellm_stub

    ensure_litellm_stub()

from ai_stock.agent import llm_adapter
from ai_stock.analyzer import GeminiAnalyzer
from ai_stock.llm.analysis_metadata import (
    current_analysis_llm,
    record_analysis_llm,
    track_analysis_llm,
)
from ai_stock.llm.generation_params import clear_litellm_generation_param_recovery_cache


def _fake_litellm_response(content: str = "agent ok") -> SimpleNamespace:
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=content,
                    tool_calls=[],
                )
            )
        ],
        usage=SimpleNamespace(prompt_tokens=1, completion_tokens=2, total_tokens=3),
    )


def _fake_agent_config(**overrides) -> SimpleNamespace:
    config = {
        "litellm_model": "openai/mimo-alpha",
        "litellm_fallback_models": [],
        "llm_model_list": [],
        "llm_temperature": 0.7,
        "gemini_api_keys": [],
        "anthropic_api_keys": [],
        "openai_api_keys": [],
        "deepseek_api_keys": [],
        "explicit_llm_provider": "",
        "openai_base_url": None,
    }
    config.update(overrides)
    return SimpleNamespace(**config)


class LiteLLMFallbackPricingTestCase(unittest.TestCase):
    def test_concurrent_analysis_metadata_is_isolated(self) -> None:
        barrier = Barrier(2)

        @track_analysis_llm
        def analyze(model, temperature):
            record_analysis_llm(model, temperature)
            barrier.wait(timeout=5)
            metadata = current_analysis_llm()
            return metadata.model, metadata.temperature

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(analyze, "openai/first", 0.2)
            second = pool.submit(analyze, "openai/second", 0.8)
            self.assertEqual(first.result(), ("openai/first", 0.2))
            self.assertEqual(second.result(), ("openai/second", 0.8))

    def test_analysis_records_successful_retry_temperature(self) -> None:
        clear_litellm_generation_param_recovery_cache()
        analyzer = GeminiAnalyzer.__new__(GeminiAnalyzer)
        analyzer._config_override = _fake_agent_config(litellm_model="openai/temp-retry-history")

        @track_analysis_llm
        def call():
            analyzer._call_litellm("prompt", {"temperature": 0.3})
            metadata = current_analysis_llm()
            return metadata.model, metadata.temperature

        error = RuntimeError(
            "Unsupported value: 'temperature' does not support 0.3 with this model. "
            "Only the default (1.0) value is supported."
        )
        with (
            patch.object(analyzer, "_dispatch_litellm_completion", side_effect=[error, object()]),
            patch.object(analyzer, "_extract_completion_text", return_value="ok"),
            patch.object(analyzer, "_normalize_usage", return_value={}),
        ):
            self.assertEqual(call(), ("openai/temp-retry-history", 1.0))

    def test_agent_records_omitted_temperature_after_retry(self) -> None:
        clear_litellm_generation_param_recovery_cache()
        adapter = llm_adapter.LLMToolAdapter.__new__(llm_adapter.LLMToolAdapter)
        adapter._config = _fake_agent_config(litellm_model="openai/agent-history-retry")

        @track_analysis_llm
        def call():
            adapter._call_litellm_model(
                [{"role": "user", "content": "hi"}], [], adapter._config.litellm_model
            )
            metadata = current_analysis_llm()
            return metadata.model, metadata.temperature

        with patch.object(
            llm_adapter.litellm,
            "completion",
            side_effect=[
                RuntimeError("Unsupported parameter: temperature is not supported"),
                _fake_litellm_response(),
            ],
        ):
            self.assertEqual(call(), ("openai/agent-history-retry", None))

    def test_streamed_analysis_records_request_metadata(self) -> None:
        analyzer = GeminiAnalyzer.__new__(GeminiAnalyzer)
        analyzer._config_override = _fake_agent_config(litellm_model="openai/history-stream")

        @track_analysis_llm
        def call():
            analyzer._call_litellm("prompt", {"temperature": 0.4}, stream=True)
            metadata = current_analysis_llm()
            return metadata.model, metadata.temperature

        with (
            patch.object(analyzer, "_dispatch_litellm_completion", return_value=object()),
            patch.object(analyzer, "_consume_litellm_stream", return_value=("ok", {})),
            patch("ai_stock.analyzer.attach_message_hmacs", return_value={}),
        ):
            self.assertEqual(call(), ("openai/history-stream", 0.4))

    def test_register_fallback_pricing_registers_unknown_openai_model(self) -> None:
        registered = []

        def _register(payload):
            registered.append(payload)

        with patch.object(
            llm_adapter.litellm, "register_model", side_effect=_register, create=True
        ):
            with patch.object(llm_adapter.litellm, "model_cost", {}, create=True):
                llm_adapter._FALLBACK_MODEL_PRICING_REGISTERED.clear()
                llm_adapter.register_fallback_model_pricing(["openai/mimo-alpha"])

        self.assertTrue(any("mimo-alpha" in payload for payload in registered))

    def test_register_fallback_pricing_skips_models_with_existing_pricing(self) -> None:
        registered = []

        def _register(payload):
            registered.append(payload)

        with patch.object(
            llm_adapter.litellm, "register_model", side_effect=_register, create=True
        ):
            with patch.object(
                llm_adapter.litellm,
                "model_cost",
                {"already-priced-model": {"input_cost_per_token": 1.0}},
                create=True,
            ):
                llm_adapter._FALLBACK_MODEL_PRICING_REGISTERED.clear()
                llm_adapter.register_fallback_model_pricing(
                    ["openai/already-priced-model", "openai/mimo-beta"]
                )

        self.assertFalse(any("already-priced-model" in payload for payload in registered))
        self.assertTrue(any("mimo-beta" in payload for payload in registered))

    def test_llm_tool_adapter_registers_fallback_pricing_for_direct_model(self) -> None:
        adapter = llm_adapter.LLMToolAdapter.__new__(llm_adapter.LLMToolAdapter)
        adapter._config = _fake_agent_config(litellm_model="openai/mimo-alpha")

        events = []

        def _register(models):
            events.append(("register", list(models)))

        def _completion(**_kwargs):
            events.append(("completion", _kwargs["model"]))
            return _fake_litellm_response()

        with (
            patch.object(llm_adapter, "register_fallback_model_pricing", side_effect=_register),
            patch.object(llm_adapter.litellm, "completion", side_effect=_completion),
        ):
            result = adapter._call_litellm_model(
                [{"role": "user", "content": "hi"}],
                [],
                "openai/mimo-alpha",
            )

        self.assertEqual(result.content, "agent ok")
        self.assertEqual(
            events[:2], [("register", ["openai/mimo-alpha"]), ("completion", "openai/mimo-alpha")]
        )
