"""Regression tests for Web-only startup and retired CLI configuration."""

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from ai_stock import web_server
from ai_stock.config import Config


def _config(**overrides):
    values = {
        "log_level": "INFO",
        "log_dir": "unused",
        "webui_host": "127.0.0.1",
        "webui_port": 8000,
        "validate": lambda: [],
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_web_startup_runs_server_in_foreground_with_configured_address():
    with (
        patch.object(web_server, "_setup_bootstrap_logging"),
        patch.object(web_server, "get_config", return_value=_config(webui_port=18000)),
        patch.object(web_server, "setup_logging"),
        patch.object(web_server, "prepare_webui_frontend_assets", return_value=True) as prepare,
        patch.object(web_server.uvicorn, "run") as run,
    ):
        assert web_server.main([]) == 0
    prepare.assert_called_once_with()
    run.assert_called_once_with(
        "ai_stock_api.app:app",
        host="127.0.0.1",
        port=18000,
        log_level="info",
        log_config=None,
    )


@pytest.mark.parametrize("arguments", [["--stocks", "AAPL"], ["--schedule"], ["--serve-only"]])
def test_removed_cli_arguments_fail_without_starting_services(arguments):
    with (
        patch.object(web_server, "_setup_bootstrap_logging"),
        patch.object(web_server, "get_config") as get_config,
        patch.object(web_server.uvicorn, "run") as run,
    ):
        assert web_server.main(arguments) == 2
    get_config.assert_not_called()
    run.assert_not_called()


def test_web_server_module_invokes_startup_and_propagates_exit_status():
    result = subprocess.run(
        [sys.executable, "-m", "ai_stock.web_server", "--schedule"],
        cwd=Path(__file__).resolve().parents[3],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 2
    assert "Start python -m ai_stock.web_server without arguments" in result.stderr


def test_unwritable_logs_and_missing_assets_do_not_block_api_startup(caplog):
    with (
        patch.object(web_server, "_setup_bootstrap_logging"),
        patch.object(web_server, "get_config", return_value=_config()),
        patch.object(web_server, "setup_logging", side_effect=PermissionError("read only")),
        patch.object(web_server, "prepare_webui_frontend_assets", return_value=False),
        patch.object(web_server.uvicorn, "run") as run,
    ):
        assert web_server.main([]) == 0
    run.assert_called_once()
    assert "falling back to console logging" in caplog.text
    assert "Frontend static assets are not ready" in caplog.text


def test_failed_startup_returns_nonzero(caplog):
    with (
        patch.object(web_server, "_setup_bootstrap_logging"),
        patch.object(web_server, "get_config", side_effect=ValueError("invalid configuration")),
        patch.object(web_server.uvicorn, "run") as run,
    ):
        assert web_server.main([]) == 1
    run.assert_not_called()
    assert "invalid configuration" in caplog.text


def test_environment_and_web_port_compatibility_are_preserved(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text("WEBUI_HOST=127.0.0.1\nWEBUI_PORT=18001\nLOG_LEVEL=DEBUG\n")
    monkeypatch.setenv("ENV_FILE", str(path))
    monkeypatch.delenv("API_PORT", raising=False)
    monkeypatch.delenv("WEBUI_PORT", raising=False)
    Config.reset_instance()
    try:
        assert Config.get_instance().webui_port == 18001
        monkeypatch.setenv("API_PORT", "18002")
        Config.reset_instance()
        assert Config.get_instance().webui_port == 18002
    finally:
        Config.reset_instance()


def test_retired_cli_environment_does_not_affect_web_startup(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text(
        "WEBUI_ENABLED=false\nSCHEDULE_ENABLED=true\nSCHEDULE_TIME=invalid\n"
        "RUN_IMMEDIATELY=true\nSCHEDULE_RUN_IMMEDIATELY=true\nANALYSIS_DELAY=invalid\n"
        "MERGE_EMAIL_NOTIFICATION=true\nBACKTEST_ENABLED=false\n"
        "TRADING_DAY_CHECK_ENABLED=false\nPREFETCH_REALTIME_QUOTES=true\n"
        "SINGLE_STOCK_NOTIFY=false\nREPORT_TYPE=invalid\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("ENV_FILE", str(path))
    monkeypatch.setenv("STATE_DIR", str(tmp_path))
    monkeypatch.setenv("WEBUI_HOST", "127.0.0.1")
    monkeypatch.setenv("API_PORT", "18003")
    Config.reset_instance()
    try:
        with (
            patch.object(web_server, "_setup_bootstrap_logging"),
            patch.object(web_server, "setup_logging"),
            patch.object(web_server, "prepare_webui_frontend_assets", return_value=True),
            patch.object(web_server.uvicorn, "run") as run,
        ):
            assert web_server.main([]) == 0
        assert run.call_args.kwargs["host"] == "127.0.0.1"
        assert run.call_args.kwargs["port"] == 18003
        assert not hasattr(Config.get_instance(), "schedule_enabled")
    finally:
        Config.reset_instance()
