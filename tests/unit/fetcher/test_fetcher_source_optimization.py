# -*- coding: utf-8 -*-
"""Regression tests for fetcher routing and optional-source pruning."""

import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pandas as pd

if "litellm" not in sys.modules:
    sys.modules["litellm"] = MagicMock()
if "json_repair" not in sys.modules:
    sys.modules["json_repair"] = MagicMock()

from ai_stock.stock_data.base import (
    BaseFetcher,
    DataFetchError,
    DataFetcherManager,
    STANDARD_COLUMNS,
)
from ai_stock.stock_data.realtime_types import RealtimeSource, UnifiedRealtimeQuote


class _StubFetcher:
    def __init__(self, name: str, priority: int):
        self.name = name
        self.priority = priority


class _EmptyRawFetcher(BaseFetcher):
    name = "EmptyRawFetcher"
    priority = 0
    allow_empty_daily_data = True

    def _fetch_raw_data(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        return pd.DataFrame()

    def _normalize_data(self, df: pd.DataFrame, stock_code: str) -> pd.DataFrame:
        raise AssertionError("empty raw daily data should not be normalized")


class _DefaultEmptyRawFetcher(_EmptyRawFetcher):
    name = "DefaultEmptyRawFetcher"
    allow_empty_daily_data = False


def _make_quote(code: str = "AAPL") -> UnifiedRealtimeQuote:
    return UnifiedRealtimeQuote(
        code=code,
        name="Apple",
        source=RealtimeSource.FALLBACK,
        price=188.8,
        change_pct=1.2,
        volume_ratio=1.0,
        turnover_rate=0.2,
        pe_ratio=20.0,
        pb_ratio=3.0,
        total_mv=1000.0,
        circ_mv=900.0,
        amplitude=2.0,
    )


def _make_daily_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "date": "2026-05-01",
                "open": 100.0,
                "high": 102.0,
                "low": 99.0,
                "close": 101.0,
                "volume": 1000,
                "amount": 101000.0,
                "pct_chg": 1.0,
            }
        ]
    )


class TestFetcherSourceOptimization(unittest.TestCase):
    def test_market_data_uses_existing_providers_in_priority_order(self):
        primary = MagicMock(name="primary")
        primary.name = "Primary"
        primary.priority = 1
        primary.get_main_indices.side_effect = RuntimeError("unavailable")
        primary.get_market_stats.return_value = {}
        backup = MagicMock(name="backup")
        backup.name = "Backup"
        backup.priority = 2
        backup.get_main_indices.return_value = [{"code": "index"}]
        backup.get_market_stats.return_value = {"up_count": 1}
        manager = DataFetcherManager(fetchers=[backup, primary])

        for region in ("cn", "us"):
            with self.subTest(region=region):
                self.assertEqual(manager.get_main_indices(region), [{"code": "index"}])
                backup.get_main_indices.assert_called_with(region=region)
        self.assertEqual(manager.get_market_stats(purpose="market_review:cn"), {"up_count": 1})
        primary.get_market_stats.assert_called_once_with()
        backup.get_market_stats.assert_called_once_with()

    @patch("ai_stock.config.get_config")
    def test_us_realtime_quotes_reach_yfinance(self, mock_get_config):
        mock_get_config.return_value = SimpleNamespace(enable_realtime_quote=True)
        yfinance = MagicMock()
        yfinance.name = "YfinanceFetcher"
        yfinance.priority = 4
        manager = DataFetcherManager(fetchers=[yfinance])

        for code in ("AAPL", "SPX"):
            with self.subTest(code=code):
                quote = _make_quote(code)
                yfinance.get_realtime_quote.return_value = quote
                self.assertIs(manager.get_realtime_quote(code), quote)

    def test_us_daily_data_uses_existing_provider_order(self):
        DataFetcherManager.reset_daily_source_health()
        finnhub = MagicMock()
        finnhub.name = "FinnhubFetcher"
        finnhub.priority = 2
        finnhub.get_daily_data.return_value = pd.DataFrame()
        yfinance = MagicMock()
        yfinance.name = "YfinanceFetcher"
        yfinance.priority = 4
        yfinance.get_daily_data.return_value = _make_daily_df()
        manager = DataFetcherManager(fetchers=[finnhub, yfinance])

        try:
            for code in ("AAPL", "SPX"):
                with self.subTest(code=code):
                    finnhub.get_daily_data.reset_mock()
                    result, source = manager.get_daily_data(code)
                    self.assertFalse(result.empty)
                    self.assertEqual(source, "YfinanceFetcher")
                    self.assertEqual(finnhub.get_daily_data.called, code == "AAPL")
        finally:
            DataFetcherManager.reset_daily_source_health()

    def test_base_fetcher_returns_opt_in_empty_daily_data_without_error(self):
        df = _EmptyRawFetcher().get_daily_data(
            "000001",
            start_date="2026-05-01",
            end_date="2026-05-08",
        )

        self.assertTrue(df.empty)
        self.assertEqual(list(df.columns), STANDARD_COLUMNS)

    def test_base_fetcher_rejects_empty_daily_data_by_default(self):
        with self.assertRaises(DataFetchError):
            _DefaultEmptyRawFetcher().get_daily_data(
                "000001",
                start_date="2026-05-01",
                end_date="2026-05-08",
            )

    @patch("ai_stock.config.get_config")
    def test_unsupported_daily_code_is_rejected_before_provider_fallback(self, mock_get_config):
        mock_get_config.return_value = SimpleNamespace(
            longbridge_app_key="app-key",
            longbridge_app_secret="app-secret",
            longbridge_access_token="access-token",
        )

        longbridge = MagicMock()
        longbridge.name = "LongbridgeFetcher"
        longbridge.priority = 5
        longbridge.is_available_for_request.return_value = False

        akshare = MagicMock()
        akshare.name = "AkshareFetcher"
        akshare.priority = 1
        akshare.get_daily_data.return_value = _make_daily_df()

        manager = DataFetcherManager(fetchers=[longbridge, akshare])

        with self.assertRaises(DataFetchError):
            manager.get_daily_data("HK00700", start_date="2026-05-01", end_date="2026-05-08")

        akshare.get_daily_data.assert_not_called()
        longbridge.get_daily_data.assert_not_called()

    @patch("ai_stock.config.get_config")
    def test_daily_source_health_skips_repeatedly_failing_source(self, mock_get_config):
        mock_get_config.return_value = SimpleNamespace()
        DataFetcherManager.reset_daily_source_health()
        try:
            flaky = MagicMock()
            flaky.name = "EfinanceFetcher"
            flaky.priority = 0
            flaky.get_daily_data.side_effect = RuntimeError("timeout")

            backup = MagicMock()
            backup.name = "TencentFetcher"
            backup.priority = 1
            backup.get_daily_data.return_value = _make_daily_df()

            manager = DataFetcherManager(fetchers=[flaky, backup])

            for _ in range(3):
                df, source = manager.get_daily_data(
                    "000001", start_date="2026-05-01", end_date="2026-05-08"
                )
                self.assertFalse(df.empty)
                self.assertEqual(source, "TencentFetcher")

            flaky.get_daily_data.reset_mock(side_effect=True)
            flaky.get_daily_data.side_effect = RuntimeError("should be skipped")

            df, source = manager.get_daily_data(
                "000001", start_date="2026-05-01", end_date="2026-05-08"
            )

            self.assertFalse(df.empty)
            self.assertEqual(source, "TencentFetcher")
            flaky.get_daily_data.assert_not_called()
        finally:
            DataFetcherManager.reset_daily_source_health()

    @patch("ai_stock.config.get_config")
    def test_daily_source_health_does_not_skip_source_after_empty_results(self, mock_get_config):
        mock_get_config.return_value = SimpleNamespace()
        DataFetcherManager.reset_daily_source_health()
        try:
            primary = MagicMock()
            primary.name = "EfinanceFetcher"
            primary.priority = 0
            primary.get_daily_data.return_value = pd.DataFrame()

            backup = MagicMock()
            backup.name = "TencentFetcher"
            backup.priority = 1
            backup.get_daily_data.return_value = _make_daily_df()

            manager = DataFetcherManager(fetchers=[primary, backup])

            for _ in range(3):
                df, source = manager.get_daily_data(
                    "000001", start_date="2026-05-01", end_date="2026-05-08"
                )
                self.assertFalse(df.empty)
                self.assertEqual(source, "TencentFetcher")

            primary.get_daily_data.reset_mock()
            primary.get_daily_data.return_value = _make_daily_df()

            df, source = manager.get_daily_data(
                "000001", start_date="2026-05-01", end_date="2026-05-08"
            )

            self.assertFalse(df.empty)
            self.assertEqual(source, "EfinanceFetcher")
            primary.get_daily_data.assert_called_once()
        finally:
            DataFetcherManager.reset_daily_source_health()

    @patch("ai_stock.config.get_config")
    def test_daily_source_health_does_not_preconsume_half_open_fallback(self, mock_get_config):
        mock_get_config.return_value = SimpleNamespace()
        DataFetcherManager.reset_daily_source_health()
        try:
            primary = MagicMock()
            primary.name = "EfinanceFetcher"
            primary.priority = 0
            primary.get_daily_data.return_value = _make_daily_df()

            backup = MagicMock()
            backup.name = "TencentFetcher"
            backup.priority = 1
            backup.get_daily_data.return_value = _make_daily_df()

            manager = DataFetcherManager(fetchers=[primary, backup])
            health_key = DataFetcherManager._daily_health_key(backup, "cn")
            breaker = DataFetcherManager._daily_source_health
            for _ in range(breaker.failure_threshold):
                breaker.record_failure(health_key, error="timeout")
            with breaker._lock:
                breaker._states[health_key]["last_failure_time"] -= breaker.cooldown_seconds + 1

            df, source = manager.get_daily_data(
                "000001", start_date="2026-05-01", end_date="2026-05-08"
            )

            self.assertFalse(df.empty)
            self.assertEqual(source, "EfinanceFetcher")
            backup.get_daily_data.assert_not_called()

            primary.get_daily_data.reset_mock()
            primary.get_daily_data.side_effect = RuntimeError("primary down")

            df, source = manager.get_daily_data(
                "000001", start_date="2026-05-01", end_date="2026-05-08"
            )

            self.assertFalse(df.empty)
            self.assertEqual(source, "TencentFetcher")
            backup.get_daily_data.assert_called_once()
        finally:
            DataFetcherManager.reset_daily_source_health()

    @patch("ai_stock.config.get_config")
    def test_daily_source_health_releases_half_open_probe_after_empty_result(self, mock_get_config):
        mock_get_config.return_value = SimpleNamespace()
        DataFetcherManager.reset_daily_source_health()
        try:
            primary = MagicMock()
            primary.name = "EfinanceFetcher"
            primary.priority = 0
            primary.get_daily_data.side_effect = RuntimeError("primary down")

            half_open = MagicMock()
            half_open.name = "TencentFetcher"
            half_open.priority = 1
            half_open.get_daily_data.return_value = pd.DataFrame()

            backup = MagicMock()
            backup.name = "AkshareFetcher"
            backup.priority = 2
            backup.get_daily_data.return_value = _make_daily_df()

            manager = DataFetcherManager(fetchers=[primary, half_open, backup])
            health_key = DataFetcherManager._daily_health_key(half_open, "cn")
            breaker = DataFetcherManager._daily_source_health
            for _ in range(breaker.failure_threshold):
                breaker.record_failure(health_key, error="timeout")
            with breaker._lock:
                breaker._states[health_key]["last_failure_time"] -= breaker.cooldown_seconds + 1

            df, source = manager.get_daily_data(
                "000001", start_date="2026-05-01", end_date="2026-05-08"
            )

            self.assertFalse(df.empty)
            self.assertEqual(source, "AkshareFetcher")
            half_open.get_daily_data.assert_called_once()

            half_open.get_daily_data.reset_mock()
            half_open.get_daily_data.return_value = _make_daily_df()

            df, source = manager.get_daily_data(
                "000001", start_date="2026-05-01", end_date="2026-05-08"
            )

            self.assertFalse(df.empty)
            self.assertEqual(source, "TencentFetcher")
            half_open.get_daily_data.assert_called_once()
        finally:
            DataFetcherManager.reset_daily_source_health()


if __name__ == "__main__":
    unittest.main()
