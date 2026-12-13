"""Email-only notification contracts, configuration, and dispatch regression tests."""
# ruff: noqa: E402 -- The LiteLLM stub must be installed before application imports.

from dataclasses import fields
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from tests.unit.llm.litellm_stub import ensure_litellm_stub

ensure_litellm_stub()

from ai_stock.analyzer import AnalysisResult
from ai_stock.config import Config
from ai_stock.core.config_manager import ConfigManager
from ai_stock.core.config_registry import build_schema_response, get_registered_field_keys
from ai_stock.report.notification import NotificationChannel, NotificationService
from ai_stock.report.notification_contracts import is_retired_notification_key
from ai_stock.report.notification_noise import (
    P4_NOISE_ENV_KEYS,
    evaluate_notification_noise,
    record_notification_noise,
    reset_notification_noise_state,
)
from ai_stock.services.system_config_service import ConfigValidationError, SystemConfigService

RETIRED_KEYS = (
    "WECHAT_WEBHOOK_URL",
    "FEISHU_APP_ID",
    "FEISHU_WEBHOOK_URL",
    "DINGTALK_APP_SECRET",
    "TELEGRAM_BOT_TOKEN",
    "PUSHOVER_USER_KEY",
    "NTFY_URL",
    "GOTIFY_TOKEN",
    "PUSHPLUS_TOKEN",
    "SERVERCHAN3_SENDKEY",
    "CUSTOM_WEBHOOK_URLS",
    "WEBHOOK_VERIFY_SSL",
    "DISCORD_CHANNEL_ID",
    "SLACK_BOT_TOKEN",
    "ASTRBOT_URL",
    "BOT_ENABLED",
    "AGENT_NL_ROUTING",
)


@pytest.fixture
def service(tmp_path):
    env_path = tmp_path / ".env"
    env_path.write_text(
        "EMAIL_SENDER=sender@example.com\nEMAIL_PASSWORD=app-password\n"
        + "\n".join(f"{key}=old-value" for key in RETIRED_KEYS)
        + "\n",
        encoding="utf-8",
    )
    return SystemConfigService(manager=ConfigManager(env_path=env_path))


@pytest.mark.parametrize("include_schema", [True, False])
def test_config_values_do_not_resurrect_retired_keys(service, include_schema):
    with patch.dict("os.environ", {key: "runtime-value" for key in RETIRED_KEYS}):
        payload = service.get_config(include_schema=include_schema)
    keys = {item["key"] for item in payload["items"]}
    assert keys.isdisjoint(RETIRED_KEYS)
    assert {"EMAIL_SENDER", "EMAIL_PASSWORD", "EMAIL_RECEIVERS", "EMAIL_SENDER_NAME"} <= keys


def test_registry_and_schema_contain_no_retired_channels():
    keys = get_registered_field_keys()
    assert not any(is_retired_notification_key(key) for key in keys)
    assert not any(is_retired_notification_key(field.name) for field in fields(Config))
    schema = build_schema_response()
    notification = next(c for c in schema["categories"] if c["category"] == "notification")
    assert not any(is_retired_notification_key(f["key"]) for f in notification["fields"])
    for field in notification["fields"]:
        if field["key"].endswith("_CHANNELS"):
            assert field["validation"]["allowed_values"] == ["email"]


@pytest.mark.parametrize(
    ("configured", "expected_hour", "expected_zone"),
    [
        ("", 8, "Asia/Shanghai"),
        ("America/New_York", 19, "America/New_York"),
    ],
)
def test_notification_timezone_resolves_default_and_override(
    configured, expected_hour, expected_zone
):
    decision = evaluate_notification_noise(
        Config(notification_timezone=configured),
        content="report",
        route_type="report",
        now=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    assert decision.should_send
    assert decision.evaluated_at.hour == expected_hour
    assert str(decision.evaluated_at.tzinfo) == expected_zone


@pytest.mark.parametrize("key", RETIRED_KEYS)
def test_retired_settings_are_rejected_without_persistence(service, key):
    version = service._manager.get_config_version()
    result = service.validate([{"key": key, "value": "new-value"}])
    assert not result["valid"]
    assert result["issues"][0]["code"] == "unsupported_notification_setting"
    with pytest.raises(ConfigValidationError):
        service.update(version, [{"key": key, "value": "new-value"}], reload_now=False)
    assert service._manager.get_config_version() == version


@pytest.mark.parametrize(
    "key",
    [
        "MARKDOWN_TO_IMAGE_CHANNELS",
    ],
)
def test_route_and_image_settings_accept_only_email(service, key):
    assert service.validate([{"key": key, "value": "email"}])["valid"]
    assert service.validate([{"key": key, "value": ""}])["valid"]
    assert not service.validate([{"key": key, "value": "telegram,email"}])["valid"]


def test_old_environment_settings_are_ignored_and_warn_without_values(caplog):
    with (
        patch("ai_stock.config.setup_env"),
        patch.dict(
            "os.environ",
            {
                "TELEGRAM_BOT_TOKEN": "private-token",
                "DISCORD_CHANNEL_ID": "private-channel",
                "MARKDOWN_TO_IMAGE_CHANNELS": "telegram,email",
                "NOTIFICATION_REPORT_CHANNELS": "email",
                "NOTIFICATION_ALERT_CHANNELS": "email",
                "NOTIFICATION_SYSTEM_ERROR_CHANNELS": "email",
                "EMAIL_SENDER": "sender@example.com",
                "EMAIL_PASSWORD": "app-password",
            },
            clear=True,
        ),
    ):
        config = Config._load_from_env()
    assert NotificationService.detect_configured_channels(config) == [NotificationChannel.EMAIL]
    assert config.markdown_to_image_channels == ["email"]
    assert not hasattr(config, "notification_report_channels")
    assert not hasattr(config, "notification_alert_channels")
    assert not hasattr(config, "notification_system_error_channels")
    assert not hasattr(config, "telegram_bot_token")
    assert "TELEGRAM_BOT_TOKEN" in caplog.text
    assert "private-token" not in caplog.text
    assert "private-channel" not in caplog.text


def test_removed_summary_setting_does_not_remove_report_details():
    with (
        patch("ai_stock.config.setup_env"),
        patch.dict("os.environ", {"REPORT_SUMMARY_ONLY": "true"}, clear=True),
    ):
        config = Config._load_from_env()
    assert not hasattr(config, "report_summary_only")
    result = AnalysisResult(
        code="AAPL",
        name="Apple",
        sentiment_score=72,
        operation_advice="Hold",
        trend_prediction="Up",
        analysis_summary="Distinct stock analysis",
        dashboard={"core_conclusion": {"one_sentence": "Distinct stock analysis"}},
        report_language="en",
    )
    with patch("ai_stock.report.notification.get_config", return_value=config):
        notifier = NotificationService()
        for report in (
            notifier.generate_daily_report([result]),
            notifier.generate_dashboard_report([result]),
            notifier.generate_wechat_dashboard([result]),
        ):
            assert "Distinct stock analysis" in report


@pytest.mark.parametrize("visible", [False, True])
@pytest.mark.parametrize(
    ("language", "temperature_label"),
    [("en", "Configured temperature"), ("zh", "当前配置温度")],
)
def test_report_footers_show_configured_temperature_with_model_visibility(
    visible, language, temperature_label
):
    config = Config(
        llm_temperature=0.0,
        report_show_llm_model=visible,
    )
    result = AnalysisResult(
        code="AAPL",
        name="Apple",
        sentiment_score=72,
        operation_advice="Hold",
        trend_prediction="Up",
        analysis_summary="Stock analysis",
        model_used="example/model",
        report_language=language,
    )
    with patch("ai_stock.report.notification.get_config", return_value=config):
        notifier = NotificationService()
        reports = [
            notifier.generate_daily_report([result]),
            notifier.generate_dashboard_report([result]),
            notifier.generate_wechat_dashboard([result]),
            notifier.generate_wechat_summary([result]),
            notifier.generate_brief_report([result]),
            notifier.generate_single_stock_report(result),
        ]
    for report in reports:
        assert (temperature_label in report) is visible
        assert ("example/model" in report) is visible
        if visible:
            assert "0.0" in report


def test_legacy_template_settings_do_not_change_built_in_reports(tmp_path):
    for name in ("report_markdown.j2", "report_brief.j2", "report_wechat.j2"):
        (tmp_path / name).write_text("CUSTOM TEMPLATE MARKER", encoding="utf-8")
    with (
        patch("ai_stock.config.setup_env"),
        patch.dict(
            "os.environ",
            {"REPORT_TEMPLATES_DIR": str(tmp_path), "REPORT_RENDERER_ENABLED": "true"},
            clear=True,
        ),
    ):
        config = Config._load_from_env()
    assert not hasattr(config, "report_templates_dir")
    assert not hasattr(config, "report_renderer_enabled")
    result = AnalysisResult(
        code="AAPL",
        name="Apple",
        sentiment_score=72,
        operation_advice="Hold",
        trend_prediction="Up",
        analysis_summary="Stock analysis",
        report_language="en",
    )
    with patch("ai_stock.report.notification.get_config", return_value=config):
        notifier = NotificationService()
        reports = [
            notifier.generate_dashboard_report([result]),
            notifier.generate_brief_report([result]),
            notifier.generate_wechat_dashboard([result]),
        ]
    assert all("Apple" in report and "CUSTOM TEMPLATE MARKER" not in report for report in reports)


@pytest.mark.parametrize(
    ("language", "heading"),
    [("en", "Historical Signal Comparison"), ("zh", "历史信号对比")],
)
def test_full_report_preserves_optional_history_comparison(language, heading):
    config = Config(report_history_compare_n=2)
    result = AnalysisResult(
        code="AAPL",
        name="Apple",
        sentiment_score=72,
        operation_advice="Hold",
        trend_prediction="Up",
        query_id="current-run",
        report_language=language,
    )
    other_result = AnalysisResult(
        code="MSFT",
        name="Microsoft",
        sentiment_score=40,
        operation_advice="Hold",
        trend_prediction="Up",
        report_language=language,
    )
    history = {
        "AAPL": [
            {
                "created_at": "2026-12-01T10:30:00",
                "sentiment_score": 0,
                "operation_advice": "Hold",
                "trend_prediction": "Up",
            }
        ]
    }
    with (
        patch("ai_stock.report.notification.get_config", return_value=config),
        patch(
            "ai_stock.services.history_comparison_service.get_signal_changes_batch",
            return_value=history,
        ) as fetch_history,
    ):
        notifier = NotificationService()
        report = notifier.generate_dashboard_report([result, other_result])
        notifier.generate_dashboard_report([result, other_result])
    fetch_history.assert_called_once_with(
        ["AAPL", "MSFT"], limit=2, exclude_query_ids={"AAPL": "current-run"}
    )
    assert heading in report
    assert "2026-12-01T10:30 | 0" in report
    assert report.index("Apple (AAPL)") < report.index(heading) < report.index("Microsoft (MSFT)")


def test_full_report_skips_history_lookup_when_disabled():
    config = Config(report_history_compare_n=0)
    result = AnalysisResult(
        code="AAPL",
        name="Apple",
        sentiment_score=72,
        operation_advice="Hold",
        trend_prediction="Up",
    )
    with (
        patch("ai_stock.report.notification.get_config", return_value=config),
        patch("ai_stock.services.history_comparison_service.get_signal_changes_batch") as fetch,
    ):
        NotificationService().generate_dashboard_report([result])
    fetch.assert_not_called()


@pytest.mark.parametrize("route_type", ["report", "alert"])
def test_routes_use_default_email_without_route_configuration(caplog, route_type):
    config = Config(email_sender="sender@example.com", email_password="app-password")
    with patch("ai_stock.report.notification.get_config", return_value=config):
        notifier = NotificationService()

    assert notifier.get_channels_for_route(route_type) == [NotificationChannel.EMAIL]
    assert f"未知通知路由类型 {route_type}" not in caplog.text


def test_email_send_keeps_recipient_groups():
    config = Config(
        email_sender="sender@example.com",
        email_password="app-password",
        stock_email_groups=[(["600519"], ["group@example.com"])],
    )
    with patch("ai_stock.report.notification.get_config", return_value=config):
        notifier = NotificationService()
    with patch.object(notifier, "send_to_email", return_value=True) as send:
        result = notifier.send_with_results(
            "report", email_stock_codes=["600519"], route_type="report"
        )
    assert result.success
    assert [attempt.channel for attempt in result.channel_results] == ["email"]
    send.assert_called_once_with("report", receivers=["group@example.com"])


@pytest.mark.parametrize("legacy_value", ["23:00-07:00", "invalid"])
def test_legacy_quiet_hours_do_not_suppress_email(legacy_value):
    with (
        patch("ai_stock.config.setup_env"),
        patch.dict(
            "os.environ",
            {
                "EMAIL_SENDER": "sender@example.com",
                "EMAIL_PASSWORD": "app-password",
                "NOTIFICATION_QUIET_HOURS": legacy_value,
                "NOTIFICATION_DAILY_DIGEST_ENABLED": "true",
            },
            clear=True,
        ),
    ):
        config = Config._load_from_env()
    with (
        patch("ai_stock.report.notification.get_config", return_value=config),
        patch(
            "ai_stock.report.notification_noise._resolve_now",
            return_value=datetime(2026, 1, 1, 23, 30),
        ),
    ):
        notifier = NotificationService()
        with patch.object(notifier, "send_to_email", return_value=True) as send:
            result = notifier.send_with_results("report", route_type="report")
    assert result.success
    send.assert_called_once()
    assert not hasattr(config, "notification_quiet_hours")
    assert not hasattr(config, "notification_daily_digest_enabled")
    assert "NOTIFICATION_QUIET_HOURS" not in P4_NOISE_ENV_KEYS
    assert "NOTIFICATION_DAILY_DIGEST_ENABLED" not in P4_NOISE_ENV_KEYS
    assert not any(
        issue.field == "NOTIFICATION_QUIET_HOURS" for issue in config.validate_structured()
    )


@pytest.mark.parametrize(
    ("config", "reason"),
    [
        (Config(notification_dedup_ttl_seconds=60), "dedup"),
        (Config(notification_cooldown_seconds=60), "cooldown"),
    ],
)
def test_other_notification_noise_controls_still_apply(config, reason):
    reset_notification_noise_state()
    now = datetime(2026, 1, 1, 23, 30, tzinfo=timezone.utc)
    try:
        first = evaluate_notification_noise(config, content="report", route_type="report", now=now)
        assert first.should_send
        record_notification_noise(first, now=now)
        second = evaluate_notification_noise(config, content="report", route_type="report", now=now)
        assert not second.should_send
        assert second.reason_code == reason
    finally:
        reset_notification_noise_state()


def test_email_failure_is_reported():
    config = Config(email_sender="sender@example.com", email_password="app-password")
    with patch("ai_stock.report.notification.get_config", return_value=config):
        notifier = NotificationService()
    with patch.object(notifier, "send_to_email", side_effect=RuntimeError("SMTP unavailable")):
        result = notifier.send_with_results("report")
    assert not result.success
    assert result.status == "all_failed"
    assert result.channel_results[0].channel == "email"


def test_no_email_credentials_do_not_enable_another_transport():
    assert NotificationService.detect_configured_channels(Config()) == []
    assert {channel.value for channel in NotificationChannel} == {"email", "unknown"}


def test_no_credentials_reports_no_channel_without_context_delivery():
    with patch("ai_stock.report.notification.get_config", return_value=Config()):
        notifier = NotificationService()
    result = notifier.send_with_results("report")
    assert not result.dispatched
    assert not result.success
    assert result.status == "no_channel"
    assert result.channel_results == []
    assert not hasattr(notifier, "send_to_context")
