# -*- coding: utf-8 -*-
"""
Regression tests for shared stock-name lookup behavior.
"""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch
from types import SimpleNamespace

import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

from ai_stock.stock_data.base import DataFetcherManager
from ai_stock.core.pipeline import StockAnalysisPipeline


class _DummyFetcher:
    name = "DummyFetcher"

    @staticmethod
    def get_stock_name(_stock_code):
        return "测试股票"


class _FallbackNameFetcher:
    name = "FallbackNameFetcher"
    priority = 99

    def __init__(self, name: str = "备用名称"):
        self.return_name = name
        self.calls = []

    def get_stock_name(self, stock_code):
        self.calls.append(stock_code)
        return self.return_name




class TestStockNames(unittest.TestCase):

    def test_get_stock_name_skips_realtime_when_allow_realtime_false(self):
        manager = DataFetcherManager.__new__(DataFetcherManager)
        manager._fetchers = [_DummyFetcher()]
        manager.get_realtime_quote = MagicMock(return_value=MagicMock(name="实时名称"))

        name = DataFetcherManager.get_stock_name(manager, "123456", allow_realtime=False)

        self.assertEqual(name, "测试股票")
        manager.get_realtime_quote.assert_not_called()

    def test_get_stock_name_prefers_static_mapping_before_remote_fetchers(self):
        manager = DataFetcherManager.__new__(DataFetcherManager)
        remote_fetcher = MagicMock()
        remote_fetcher.name = "RemoteFetcher"
        remote_fetcher.get_stock_name.return_value = "远程名称"
        manager._fetchers = [remote_fetcher]
        manager.get_realtime_quote = MagicMock()

        with patch("ai_stock.stock_data.base.get_index_stock_name", return_value=None):
            name = DataFetcherManager.get_stock_name(manager, "600519", allow_realtime=False)

        self.assertEqual(name, "贵州茅台")
        manager.get_realtime_quote.assert_not_called()
        remote_fetcher.get_stock_name.assert_not_called()
        self.assertEqual(manager._stock_name_cache["600519"], "贵州茅台")

    def test_get_stock_name_prefers_index_mapping_before_remote_fetchers(self):
        manager = DataFetcherManager.__new__(DataFetcherManager)
        remote_fetcher = MagicMock()
        remote_fetcher.name = "RemoteFetcher"
        remote_fetcher.get_stock_name.return_value = "远程名称"
        manager._fetchers = [remote_fetcher]
        manager.get_realtime_quote = MagicMock()

        with patch("ai_stock.stock_data.base.get_index_stock_name", return_value="索引名称"):
            name = DataFetcherManager.get_stock_name(manager, "123456", allow_realtime=False)

        self.assertEqual(name, "索引名称")
        manager.get_realtime_quote.assert_not_called()
        remote_fetcher.get_stock_name.assert_not_called()
        self.assertEqual(manager._stock_name_cache["123456"], "索引名称")

    def test_get_stock_name_prefers_static_mapping_before_index_hits(self):
        manager = DataFetcherManager.__new__(DataFetcherManager)
        manager._fetchers = []
        manager.get_realtime_quote = MagicMock()

        with patch.dict("ai_stock.stock_data.base.STOCK_NAME_MAP", {"AAPL": "苹果"}, clear=True):
            with patch("ai_stock.stock_data.base.get_index_stock_name", return_value="APPLE"):
                name = DataFetcherManager.get_stock_name(manager, "AAPL")

        self.assertEqual(name, "苹果")
        manager.get_realtime_quote.assert_not_called()
        self.assertEqual(manager._stock_name_cache["AAPL"], "苹果")

    def test_get_stock_name_prefers_index_mapping_before_realtime_quote(self):
        manager = DataFetcherManager.__new__(DataFetcherManager)
        manager._fetchers = []
        manager.get_realtime_quote = MagicMock(return_value=SimpleNamespace(name="实时名称"))

        with patch.dict("ai_stock.stock_data.base.STOCK_NAME_MAP", {}, clear=True):
            with patch("ai_stock.stock_data.base.get_index_stock_name", return_value="索引名称"):
                name = DataFetcherManager.get_stock_name(manager, "123456", allow_realtime=True)

        self.assertEqual(name, "索引名称")
        manager.get_realtime_quote.assert_not_called()
        self.assertEqual(manager._stock_name_cache["123456"], "索引名称")

    def test_fetch_and_save_stock_data_uses_lightweight_name_lookup(self):
        pipeline = StockAnalysisPipeline.__new__(StockAnalysisPipeline)
        pipeline.fetcher_manager = MagicMock()
        pipeline.db = MagicMock()
        pipeline.fetcher_manager.get_stock_name.return_value = "贵州茅台"
        pipeline.db.has_today_data.return_value = False
        pipeline.fetcher_manager.get_daily_data.return_value = (
            pd.DataFrame(
                [
                    {
                        "date": "2026-03-27",
                        "open": 1.0,
                        "high": 1.0,
                        "low": 1.0,
                        "close": 1.0,
                        "volume": 1,
                        "amount": 1.0,
                        "pct_chg": 0.0,
                    }
                ]
            ),
            "dummy",
        )
        pipeline.db.save_daily_data.return_value = 1

        success, error = StockAnalysisPipeline.fetch_and_save_stock_data(pipeline, "600519")

        self.assertTrue(success)
        self.assertIsNone(error)
        pipeline.fetcher_manager.get_stock_name.assert_called_once_with(
            "600519", allow_realtime=False
        )



if __name__ == "__main__":
    unittest.main()
