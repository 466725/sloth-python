# -*- coding: utf-8 -*-
"""Tests for health check endpoints: /health, /api/health and /api/v1/health."""

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from uvicorn.importer import import_from_string

from ai_stock_api.app import app, create_app


def _make_client():
    temp_dir = tempfile.TemporaryDirectory()
    return temp_dir, TestClient(create_app(static_dir=Path(temp_dir.name)))


class HealthEndpointTestCase(unittest.TestCase):
    """Health endpoints should return 200 with valid payload."""

    @classmethod
    def setUpClass(cls):
        cls._temp_dir, cls.client = _make_client()

    @classmethod
    def tearDownClass(cls):
        cls._temp_dir.cleanup()

    def test_uvicorn_entrypoint_resolves_renamed_package(self):
        self.assertIs(import_from_string("ai_stock_api.app:app"), app)

    def test_api_health_returns_200(self):
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "ok")
        self.assertIn("timestamp", body)

    def test_root_health_returns_200(self):
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "ok")
        self.assertIn("timestamp", body)

    def test_api_v1_health_returns_200(self):
        resp = self.client.get("/api/v1/health")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "ok")
        self.assertIn("timestamp", body)

    def test_root_health_is_not_handled_by_spa_fallback(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            static_dir = Path(temp_dir)
            (static_dir / "assets").mkdir()
            (static_dir / "index.html").write_text(
                '<!doctype html><div id="root"></div>', encoding="utf-8"
            )

            client = TestClient(create_app(static_dir=static_dir))
            resp = client.get("/health")

        self.assertEqual(resp.status_code, 200)
        self.assertIn("application/json", resp.headers["content-type"])
        self.assertEqual(resp.json()["status"], "ok")


if __name__ == "__main__":
    unittest.main()
