"""Tests for serving the bundled stock autocomplete catalog."""

import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from ai_stock.stock_data import stock_index_loader
from ai_stock_api.app import create_app


@pytest.mark.parametrize("use_static_catalog", [True, False])
def test_catalog_requests_use_local_files_only(tmp_path, use_static_catalog):
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    bundled_path = tmp_path / "bundled.json"
    bundled = [["AAPL", "AAPL", "Apple", "", "", [], "US", "stock", True, 100]]
    built = [["MSFT", "MSFT", "Microsoft", "", "", [], "US", "stock", True, 100]]
    bundled_path.write_text(json.dumps(bundled), encoding="utf-8")
    if use_static_catalog:
        (static_dir / "stocks.index.json").write_text(json.dumps(built), encoding="utf-8")

    with (
        patch("ai_stock_api.app._bundled_stock_index_path", return_value=bundled_path),
        patch("ai_stock_api.app.SystemConfigService"),
        patch("requests.get", side_effect=AssertionError("Unexpected network access")) as download,
        TestClient(create_app(static_dir=static_dir)) as client,
    ):
        response = client.get("/stocks.index.json")
        assert response.status_code == 200
        assert response.json() == (built if use_static_catalog else bundled)
        assert response.headers["content-type"] == "application/json"
        assert response.headers["cache-control"] == "no-cache"
        head = client.head("/stocks.index.json")
        assert head.status_code == 200
        assert head.content == b""
        download.assert_not_called()


def test_missing_catalog_returns_404(tmp_path):
    with patch("ai_stock_api.app._bundled_stock_index_path", return_value=tmp_path / "missing.json"):
        response = TestClient(create_app(static_dir=tmp_path)).get("/stocks.index.json")
    assert response.status_code == 404
    assert response.text == "stock index not found"


def test_bundled_catalog_preserves_backend_lookups(tmp_path, monkeypatch):
    catalog = tmp_path / "stocks.index.json"
    catalog.write_text(
        json.dumps(
            [
                ["AAPL", "AAPL", "Apple", "", "", [], "US", "stock", True, 100],
                ["7203.T", "7203", "Toyota", "", "", [], "JP", "stock", True, 100],
                ["005930.KS", "005930", "Samsung", "", "", [], "KR", "stock", True, 100],
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(stock_index_loader, "get_stock_index_candidate_paths", lambda: (catalog,))
    stock_index_loader.clear_stock_index_cache()
    try:
        assert stock_index_loader.get_index_stock_name("aapl") == "Apple"
        assert stock_index_loader.resolve_index_stock_code("7203") == "7203.T"
        assert stock_index_loader.resolve_index_stock_code("005930") == "005930.KS"
    finally:
        stock_index_loader.clear_stock_index_cache()
