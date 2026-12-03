# -*- coding: utf-8 -*-
"""
===================================
A股自选股智能分析系统 - 通知层
===================================

职责：
1. 汇总分析结果生成日报
2. 支持 Markdown 格式输出
3. 通过 SMTP 邮件发送报告和提醒
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple, TYPE_CHECKING
from enum import Enum

from ai_stock.config import Config, get_config
from ai_stock.enums import ReportType
from ai_stock.market_phase_summary import (
    format_public_market_status_line,
    format_public_phase_pack_excerpt,
)
from ai_stock.services.decision_signal_summary import format_decision_signal_excerpt
from ai_stock.report.notification_routing import (
    get_notification_route_config,
    split_notification_route_channels,
)
from ai_stock.report.notification_noise import (
    NotificationNoiseDecision,
    evaluate_notification_noise,
    record_notification_noise,
    release_notification_noise,
)
from ai_stock.report.report_language import (
    get_localized_stock_name,
    get_report_labels,
    get_signal_level,
    get_chip_unavailable_reason,
    is_chip_structure_unavailable,
    localize_chip_health,
    localize_operation_advice,
    localize_trend_prediction,
    normalize_report_language,
)
from ai_stock.utils.sanitize import sanitize_diagnostic_text
from ai_stock.utils.data_processing import normalize_model_used
from ai_stock.report import EmailSender

logger = logging.getLogger(__name__)


def _safe_float(value: Any) -> Optional[float]:
    """Best-effort float conversion; handles `"3.2%"` and `"1,234"` shapes."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return float(value)
        except TypeError, ValueError:
            return None
    text = str(value).strip().replace(",", "")
    if text.endswith("%"):
        text = text[:-1].strip()
    if not text:
        return None
    try:
        return float(text)
    except TypeError, ValueError:
        return None


if TYPE_CHECKING:
    from ai_stock.analyzer import AnalysisResult


class NotificationChannel(Enum):
    """Supported delivery channel and unknown-record fallback."""

    EMAIL = "email"
    UNKNOWN = "unknown"


@dataclass
class ChannelAttemptResult:
    """One static notification channel send attempt."""

    channel: str
    success: bool
    error_code: Optional[str] = None
    retryable: bool = False
    latency_ms: Optional[int] = None
    diagnostics: Optional[str] = None


@dataclass
class NotificationDispatchResult:
    """Structured result for notification dispatch diagnostics."""

    dispatched: bool
    success: bool
    status: str
    channel_results: List[ChannelAttemptResult] = field(default_factory=list)
    message: Optional[str] = None


class ChannelDetector:
    """
    渠道检测器 - 简化版

    根据配置直接判断渠道类型（不再需要 URL 解析）
    """

    @staticmethod
    def get_channel_name(channel: NotificationChannel) -> str:
        """Return a user-facing name for the email channel."""

        return "邮件" if channel == NotificationChannel.EMAIL else "未知渠道"


class NotificationService(EmailSender):
    """
    通知服务

    Generates Markdown reports and sends them through the configured email sender.
    Reports can also be saved locally without sending.
    """

    def __init__(self):
        """
        Initialize the report and email notification service.
        """
        config = get_config()
        self._config = config

        # Markdown 转图片（Issue #289）
        self._markdown_to_image_channels = set(
            getattr(config, "markdown_to_image_channels", []) or []
        )
        self._markdown_to_image_max_chars = getattr(config, "markdown_to_image_max_chars", 15000)

        # 仅分析结果摘要（Issue #262）：true 时只推送汇总，不含个股详情
        self._report_summary_only = getattr(config, "report_summary_only", False)
        self._report_show_llm_model = getattr(config, "report_show_llm_model", True)
        self._history_compare_cache: Dict[
            Tuple[int, Tuple[Tuple[str, str], ...]], Dict[str, List[Dict[str, Any]]]
        ] = {}

        EmailSender.__init__(self, config)

        # Email is the only supported notification transport.
        self._available_channels = self._detect_all_channels()
        if not self._available_channels:
            logger.warning("未配置邮件通知，将不发送推送通知")
        else:
            logger.info("已配置邮件通知")

    def _normalize_report_type(self, report_type: Any) -> ReportType:
        """Normalize string/enum input into ReportType."""
        if isinstance(report_type, ReportType):
            return report_type
        return ReportType.from_str(report_type)

    def _get_report_language(self, payload: Optional[Any] = None) -> str:
        """Resolve report language from result payload or global config."""
        if isinstance(payload, list):
            for item in payload:
                language = getattr(item, "report_language", None)
                if language:
                    return normalize_report_language(language)
        elif payload is not None:
            language = getattr(payload, "report_language", None)
            if language:
                return normalize_report_language(language)

        return normalize_report_language(getattr(get_config(), "report_language", "zh"))

    def _get_labels(self, payload: Optional[Any] = None) -> Dict[str, str]:
        return get_report_labels(self._get_report_language(payload))

    def _get_display_name(self, result: AnalysisResult, language: Optional[str] = None) -> str:
        report_language = normalize_report_language(language or self._get_report_language(result))
        return self._escape_md(get_localized_stock_name(result.name, result.code, report_language))

    def _get_history_compare_context(self, results: List[AnalysisResult]) -> Dict[str, Any]:
        """Fetch and cache history comparison data for markdown rendering."""
        config = get_config()
        history_compare_n = getattr(config, "report_history_compare_n", 0)
        if history_compare_n <= 0 or not results:
            return {"history_by_code": {}}

        cache_key = (
            history_compare_n,
            tuple(sorted((r.code, getattr(r, "query_id", "") or "") for r in results)),
        )
        if cache_key in self._history_compare_cache:
            return {"history_by_code": self._history_compare_cache[cache_key]}

        try:
            from ai_stock.services.history_comparison_service import get_signal_changes_batch

            exclude_ids = {r.code: r.query_id for r in results if getattr(r, "query_id", None)}
            codes = list(dict.fromkeys(r.code for r in results))
            history_by_code = get_signal_changes_batch(
                codes,
                limit=history_compare_n,
                exclude_query_ids=exclude_ids,
            )
        except Exception as e:
            logger.debug("History comparison skipped: %s", e)
            history_by_code = {}

        self._history_compare_cache[cache_key] = history_by_code
        return {"history_by_code": history_by_code}

    def generate_aggregate_report(
        self,
        results: List[AnalysisResult],
        report_type: Any,
        report_date: Optional[str] = None,
    ) -> str:
        """Generate the aggregate report content used by merge/save/push paths."""
        normalized_type = self._normalize_report_type(report_type)
        if normalized_type == ReportType.BRIEF:
            return self.generate_brief_report(results, report_date=report_date)
        return self.generate_dashboard_report(results, report_date=report_date)

    def _collect_models_used(self, results: List[AnalysisResult]) -> List[str]:
        if not self._should_show_llm_model():
            return []
        models: List[str] = []
        for result in results:
            model = normalize_model_used(getattr(result, "model_used", None))
            if model:
                models.append(model)
        return list(dict.fromkeys(models))

    def _public_phase_pack_excerpt(self, result: AnalysisResult, report_language: str) -> str:
        return format_public_phase_pack_excerpt(
            getattr(result, "market_phase_summary", None),
            getattr(result, "analysis_context_pack_overview", None),
            source=getattr(result, "analysis_visibility_source", None) or "evaluator_snapshot",
            report_language=report_language,
        )

    def _decision_signal_excerpt(self, result: AnalysisResult, report_language: str) -> str:
        return format_decision_signal_excerpt(
            getattr(result, "decision_signal_summary", None),
            report_language=report_language,
        )

    def _public_market_status_line(
        self, results: List[AnalysisResult], report_language: str
    ) -> str:
        for result in results or []:
            line = format_public_market_status_line(
                getattr(result, "market_phase_summary", None),
                report_language=report_language,
            )
            if line:
                return line
        return ""

    def _append_market_status_line(
        self,
        lines: List[str],
        results: List[AnalysisResult],
        report_language: str,
    ) -> None:
        status_line = self._public_market_status_line(results, report_language)
        if status_line:
            lines.extend([status_line, ""])
        elif lines and lines[-1] != "":
            lines.append("")

    def _should_show_llm_model(self) -> bool:
        return bool(getattr(self._config, "report_show_llm_model", self._report_show_llm_model))

    @staticmethod
    def detect_configured_channels(config: Config) -> List[NotificationChannel]:
        """Return EMAIL only when SMTP credentials are configured."""
        if getattr(config, "email_sender", None) and getattr(config, "email_password", None):
            return [NotificationChannel.EMAIL]
        return []

    def _detect_all_channels(self) -> List[NotificationChannel]:
        """Detect whether the email sender is configured."""
        return self.detect_configured_channels(self._config)

    def is_available(self) -> bool:
        """Return whether SMTP notification is configured."""
        return bool(self._available_channels)

    def get_available_channels(self) -> List[NotificationChannel]:
        """Return configured supported channels (email only)."""
        return [
            channel for channel in self._available_channels if channel == NotificationChannel.EMAIL
        ]

    def get_channels_for_route(
        self,
        route_type: Optional[str],
        channels: Optional[List[NotificationChannel]] = None,
    ) -> List[NotificationChannel]:
        """Return email if it is enabled for this route."""
        configured_channels = channels if channels is not None else self._available_channels
        target_channels = [
            channel for channel in configured_channels if channel == NotificationChannel.EMAIL
        ]
        if route_type is None:
            return target_channels

        route_config = get_notification_route_config(route_type)
        if route_config is None:
            if str(route_type).strip().lower() != "alert":
                logger.warning("未知通知路由类型 %s，沿用全部已配置渠道", route_type)
            return target_channels

        configured_route_channels = getattr(self._config, route_config["config_attr"], []) or []
        if not configured_route_channels:
            return target_channels

        valid_channels, invalid_channels = split_notification_route_channels(
            configured_route_channels
        )
        if invalid_channels:
            logger.warning(
                "%s 包含未知通知渠道，将忽略: %s",
                route_config["env_key"],
                ", ".join(invalid_channels),
            )

        allowed = set(valid_channels)
        return [channel for channel in target_channels if channel.value in allowed]

    def get_channel_names(self) -> str:
        """Return the configured email notification channel name."""
        return ", ".join(ChannelDetector.get_channel_name(ch) for ch in self._available_channels)

    def evaluate_noise_control(
        self,
        content: str,
        *,
        route_type: Optional[str] = None,
        severity: Optional[str] = None,
        dedup_key: Optional[str] = None,
        cooldown_key: Optional[str] = None,
    ) -> NotificationNoiseDecision:
        """Evaluate static-channel notification noise controls."""
        return evaluate_notification_noise(
            self._config,
            content=content,
            route_type=route_type,
            severity=severity,
            dedup_key=dedup_key,
            cooldown_key=cooldown_key,
        )

    @staticmethod
    def record_noise_control(decision: NotificationNoiseDecision) -> None:
        """Record static-channel notification noise state after a successful send."""
        record_notification_noise(decision)

    @staticmethod
    def release_noise_control(decision: NotificationNoiseDecision) -> None:
        """Release static-channel in-flight noise reservation after send failure."""
        release_notification_noise(decision)

    def generate_daily_report(
        self, results: List[AnalysisResult], report_date: Optional[str] = None
    ) -> str:
        """Generate the detailed Markdown daily report."""
        if report_date is None:
            report_date = datetime.now().strftime("%Y-%m-%d")
        report_language = self._get_report_language(results)
        labels = get_report_labels(report_language)

        # 标题
        report_lines = [
            f"# 📅 {report_date} {labels['report_title']}",
            "",
            f"> {labels['analyzed_prefix']} **{len(results)}** {labels['stock_unit']} | "
            f"{labels['generated_at_label']}：{datetime.now().strftime('%H:%M:%S')}",
        ]
        self._append_market_status_line(report_lines, results, report_language)
        report_lines.extend(["---", ""])

        # 按评分排序（高分在前）
        sorted_results = sorted(results, key=lambda x: x.sentiment_score, reverse=True)

        # 统计信息 - 使用 decision_type 字段准确统计
        buy_count = sum(1 for r in results if getattr(r, "decision_type", "") == "buy")
        sell_count = sum(1 for r in results if getattr(r, "decision_type", "") == "sell")
        hold_count = sum(1 for r in results if getattr(r, "decision_type", "") in ("hold", ""))
        avg_score = sum(r.sentiment_score for r in results) / len(results) if results else 0

        report_lines.extend(
            [
                f"## 📊 {labels['summary_heading']}",
                "",
                "| 指标 | 数值 |",
                "|------|------|",
                f"| 🟢 {labels['buy_label']} | **{buy_count}** {labels['stock_unit_compact']} |",
                f"| 🟡 {labels['watch_label']} | **{hold_count}** {labels['stock_unit_compact']} |",
                f"| 🔴 {labels['sell_label']} | **{sell_count}** {labels['stock_unit_compact']} |",
                f"| 📈 {labels['avg_score_label']} | **{avg_score:.1f}** |",
                "",
                "---",
                "",
            ]
        )

        # Issue #262: summary_only 时仅输出摘要，跳过个股详情
        if self._report_summary_only:
            report_lines.extend([f"## 📊 {labels['summary_heading']}", ""])
            for r in sorted_results:
                _, emoji, _ = self._get_signal_level(r)
                report_lines.append(
                    f"{emoji} **{self._get_display_name(r, report_language)}({r.code})**: "
                    f"{localize_operation_advice(r.operation_advice, report_language)} | "
                    f"{labels['score_label']} {r.sentiment_score} | "
                    f"{localize_trend_prediction(r.trend_prediction, report_language)}"
                )
                signal_excerpt = self._decision_signal_excerpt(r, report_language)
                if signal_excerpt:
                    report_lines.append(signal_excerpt)
        else:
            report_lines.extend([f"## 📈 {labels['report_title']}", ""])
            # 逐个股票的详细分析
            for result in sorted_results:
                _, emoji, _ = self._get_signal_level(result)
                confidence_stars = (
                    result.get_confidence_stars()
                    if hasattr(result, "get_confidence_stars")
                    else "⭐⭐"
                )

                report_lines.extend(
                    [
                        f"### {emoji} {self._get_display_name(result, report_language)} ({result.code})",
                        "",
                        f"**{labels['action_advice_label']}：{localize_operation_advice(result.operation_advice, report_language)}** | "
                        f"**{labels['score_label']}：{result.sentiment_score}** | "
                        f"**{labels['trend_label']}：{localize_trend_prediction(result.trend_prediction, report_language)}** | "
                        f"**Confidence：{confidence_stars}**",
                        "",
                    ]
                )
                signal_excerpt = self._decision_signal_excerpt(result, report_language)
                if signal_excerpt:
                    report_lines.extend([signal_excerpt, ""])
                self._append_market_snapshot(report_lines, result)

                # 核心看点
                if hasattr(result, "key_points") and result.key_points:
                    report_lines.extend(
                        [
                            f"**🎯 核心看点**：{result.key_points}",
                            "",
                        ]
                    )

                # 买入/卖出理由
                if hasattr(result, "buy_reason") and result.buy_reason:
                    report_lines.extend(
                        [
                            f"**💡 操作理由**：{result.buy_reason}",
                            "",
                        ]
                    )

                # 走势分析
                if hasattr(result, "trend_analysis") and result.trend_analysis:
                    report_lines.extend(
                        [
                            "#### 📉 走势分析",
                            f"{result.trend_analysis}",
                            "",
                        ]
                    )

                # 短期/中期展望
                outlook_lines = []
                if hasattr(result, "short_term_outlook") and result.short_term_outlook:
                    outlook_lines.append(f"- **短期（1-3日）**：{result.short_term_outlook}")
                if hasattr(result, "medium_term_outlook") and result.medium_term_outlook:
                    outlook_lines.append(f"- **中期（1-2周）**：{result.medium_term_outlook}")
                if outlook_lines:
                    report_lines.extend(
                        [
                            "#### 🔮 市场展望",
                            *outlook_lines,
                            "",
                        ]
                    )

                # 技术面分析
                tech_lines = []
                if result.technical_analysis:
                    tech_lines.append(f"**综合**：{result.technical_analysis}")
                if hasattr(result, "ma_analysis") and result.ma_analysis:
                    tech_lines.append(f"**均线**：{result.ma_analysis}")
                if hasattr(result, "volume_analysis") and result.volume_analysis:
                    tech_lines.append(f"**量能**：{result.volume_analysis}")
                if hasattr(result, "pattern_analysis") and result.pattern_analysis:
                    tech_lines.append(f"**形态**：{result.pattern_analysis}")
                if tech_lines:
                    report_lines.extend(
                        [
                            "#### 📊 技术面分析",
                            *tech_lines,
                            "",
                        ]
                    )

                # 基本面分析
                fund_lines = []
                if hasattr(result, "fundamental_analysis") and result.fundamental_analysis:
                    fund_lines.append(result.fundamental_analysis)
                if hasattr(result, "sector_position") and result.sector_position:
                    fund_lines.append(f"**板块地位**：{result.sector_position}")
                if hasattr(result, "company_highlights") and result.company_highlights:
                    fund_lines.append(f"**公司亮点**：{result.company_highlights}")
                if fund_lines:
                    report_lines.extend(
                        [
                            "#### 🏢 基本面分析",
                            *fund_lines,
                            "",
                        ]
                    )

                # 消息面/情绪面
                news_lines = []
                if result.news_summary:
                    news_lines.append(f"**新闻摘要**：{result.news_summary}")
                if hasattr(result, "market_sentiment") and result.market_sentiment:
                    news_lines.append(f"**市场情绪**：{result.market_sentiment}")
                if hasattr(result, "hot_topics") and result.hot_topics:
                    news_lines.append(f"**相关热点**：{result.hot_topics}")
                if news_lines:
                    report_lines.extend(
                        [
                            "#### 📰 消息面/情绪面",
                            *news_lines,
                            "",
                        ]
                    )

                # 综合分析
                if result.analysis_summary:
                    report_lines.extend(
                        [
                            "#### 📝 综合分析",
                            result.analysis_summary,
                            "",
                        ]
                    )

                # 风险提示
                if hasattr(result, "risk_warning") and result.risk_warning:
                    report_lines.extend(
                        [
                            f"⚠️ **风险提示**：{result.risk_warning}",
                            "",
                        ]
                    )

                # 数据来源说明
                if hasattr(result, "search_performed") and result.search_performed:
                    report_lines.append("*🔍 已执行联网搜索*")
                if hasattr(result, "data_sources") and result.data_sources:
                    report_lines.append(f"*📋 数据来源：{result.data_sources}*")

                # 错误信息（如果有）
                if not result.success and result.error_message:
                    report_lines.extend(
                        [
                            "",
                            f"❌ **分析异常**：{result.error_message[:100]}",
                        ]
                    )

                report_lines.extend(
                    [
                        "",
                        "---",
                        "",
                    ]
                )

        # 底部信息（去除免责声明）
        report_lines.extend(
            [
                "",
                f"*{labels['generated_at_label']}：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*",
            ]
        )

        return "\n".join(report_lines)

    @staticmethod
    def _escape_md(name: str) -> str:
        """Escape markdown special characters in stock names (e.g. *ST → \\*ST)."""
        return name.replace("*", r"\*") if name else name

    @staticmethod
    def _clean_sniper_value(value: Any) -> str:
        """Normalize sniper point values and remove redundant label prefixes."""
        if value is None:
            return "N/A"
        if isinstance(value, (int, float)):
            return str(value)
        if not isinstance(value, str):
            return str(value)
        if not value or value == "N/A":
            return value
        prefixes = [
            "理想买入点：",
            "次优买入点：",
            "止损位：",
            "目标位：",
            "理想买入点:",
            "次优买入点:",
            "止损位:",
            "目标位:",
            "Ideal Entry:",
            "Secondary Entry:",
            "Stop Loss:",
            "Target:",
        ]
        for prefix in prefixes:
            if value.startswith(prefix):
                return value[len(prefix) :]
        return value

    def _get_signal_level(self, result: AnalysisResult) -> tuple:
        """Get localized signal level and color based on operation advice."""
        return get_signal_level(
            result.operation_advice,
            result.sentiment_score,
            self._get_report_language(result),
        )

    def generate_dashboard_report(
        self, results: List[AnalysisResult], report_date: Optional[str] = None
    ) -> str:
        """
        生成决策仪表盘格式的日报（详细版）

        格式：市场概览 + 重要信息 + 核心结论 + 数据透视 + 作战计划

        Args:
            results: 分析结果列表
            report_date: 报告日期（默认今天）

        Returns:
            Markdown 格式的决策仪表盘日报
        """
        config = get_config()
        report_language = self._get_report_language(results)
        labels = get_report_labels(report_language)
        reason_label = "Rationale" if report_language == "en" else "操作理由"
        risk_warning_label = "Risk Warning" if report_language == "en" else "风险提示"
        technical_heading = "Technicals" if report_language == "en" else "技术面"
        ma_label = "Moving Averages" if report_language == "en" else "均线"
        volume_analysis_label = "Volume" if report_language == "en" else "量能"
        news_heading = "News Flow" if report_language == "en" else "消息面"
        if getattr(config, "report_renderer_enabled", False) and results:
            from ai_stock.services.report_renderer import render

            out = render(
                platform="markdown",
                results=results,
                report_date=report_date,
                summary_only=self._report_summary_only,
                extra_context={
                    **self._get_history_compare_context(results),
                    "report_language": report_language,
                },
            )
            if out:
                return out

        if report_date is None:
            report_date = datetime.now().strftime("%Y-%m-%d")

        # 按评分排序（高分在前）
        sorted_results = sorted(results, key=lambda x: x.sentiment_score, reverse=True)

        # 统计信息 - 使用 decision_type 字段准确统计
        buy_count = sum(1 for r in results if getattr(r, "decision_type", "") == "buy")
        sell_count = sum(1 for r in results if getattr(r, "decision_type", "") == "sell")
        hold_count = sum(1 for r in results if getattr(r, "decision_type", "") in ("hold", ""))

        report_lines = [
            f"# 🎯 {report_date} {labels['dashboard_title']}",
            "",
            f"> {labels['analyzed_prefix']} **{len(results)}** {labels['stock_unit']} | "
            f"🟢{labels['buy_label']}:{buy_count} 🟡{labels['watch_label']}:{hold_count} 🔴{labels['sell_label']}:{sell_count}",
        ]
        self._append_market_status_line(report_lines, results, report_language)

        # === 新增：分析结果摘要 (Issue #112) ===
        if results:
            report_lines.extend(
                [
                    f"## 📊 {labels['summary_heading']}",
                    "",
                ]
            )
            for r in sorted_results:
                _, signal_emoji, _ = self._get_signal_level(r)
                display_name = self._get_display_name(r, report_language)
                report_lines.append(
                    f"{signal_emoji} **{display_name}({r.code})**: "
                    f"{localize_operation_advice(r.operation_advice, report_language)} | "
                    f"{labels['score_label']} {r.sentiment_score} | "
                    f"{localize_trend_prediction(r.trend_prediction, report_language)}"
                )
                signal_excerpt = self._decision_signal_excerpt(r, report_language)
                if signal_excerpt:
                    report_lines.append(signal_excerpt)
            report_lines.extend(
                [
                    "",
                    "---",
                    "",
                ]
            )

        # 逐个股票的决策仪表盘（Issue #262: summary_only 时跳过详情）
        if not self._report_summary_only:
            for result in sorted_results:
                signal_text, signal_emoji, signal_tag = self._get_signal_level(result)
                dashboard = (
                    result.dashboard if hasattr(result, "dashboard") and result.dashboard else {}
                )

                # 股票名称（优先使用 dashboard 或 result 中的名称，转义 *ST 等特殊字符）
                stock_name = self._get_display_name(result, report_language)

                report_lines.extend(
                    [
                        f"## {signal_emoji} {stock_name} ({result.code})",
                        "",
                    ]
                )

                # ========== 舆情与基本面概览（放在最前面）==========
                intel = dashboard.get("intelligence", {}) if dashboard else {}
                if intel:
                    report_lines.extend(
                        [
                            f"### 📰 {labels['info_heading']}",
                            "",
                        ]
                    )
                    # 舆情情绪总结
                    if intel.get("sentiment_summary"):
                        report_lines.append(
                            f"**💭 {labels['sentiment_summary_label']}**: {intel['sentiment_summary']}"
                        )
                    # 业绩预期
                    if intel.get("earnings_outlook"):
                        report_lines.append(
                            f"**📊 {labels['earnings_outlook_label']}**: {intel['earnings_outlook']}"
                        )
                    # 风险警报（醒目显示）
                    risk_alerts = intel.get("risk_alerts", [])
                    if risk_alerts:
                        report_lines.append("")
                        report_lines.append(f"**🚨 {labels['risk_alerts_label']}**:")
                        for alert in risk_alerts:
                            report_lines.append(f"- {alert}")
                    # 利好催化
                    catalysts = intel.get("positive_catalysts", [])
                    if catalysts:
                        report_lines.append("")
                        report_lines.append(f"**✨ {labels['positive_catalysts_label']}**:")
                        for cat in catalysts:
                            report_lines.append(f"- {cat}")
                    # 最新消息
                    if intel.get("latest_news"):
                        report_lines.append("")
                        report_lines.append(
                            f"**📢 {labels['latest_news_label']}**: {intel['latest_news']}"
                        )
                    report_lines.append("")

                # ========== 核心结论 ==========
                core = dashboard.get("core_conclusion", {}) if dashboard else {}
                one_sentence = core.get("one_sentence", result.analysis_summary)
                time_sense = core.get("time_sensitivity", labels["default_time_sensitivity"])
                pos_advice = core.get("position_advice", {})

                report_lines.extend(
                    [
                        f"### 📌 {labels['core_conclusion_heading']}",
                        "",
                        f"**{signal_emoji} {signal_text}** | {localize_trend_prediction(result.trend_prediction, report_language)}",
                        "",
                        f"> **{labels['one_sentence_label']}**: {one_sentence}",
                        "",
                        f"⏰ **{labels['time_sensitivity_label']}**: {time_sense}",
                        "",
                    ]
                )
                # 持仓分类建议
                if pos_advice:
                    report_lines.extend(
                        [
                            f"| {labels['position_status_label']} | {labels['action_advice_label']} |",
                            "|---------|---------|",
                            f"| 🆕 **{labels['no_position_label']}** | {pos_advice.get('no_position', localize_operation_advice(result.operation_advice, report_language))} |",
                            f"| 💼 **{labels['has_position_label']}** | {pos_advice.get('has_position', labels['continue_holding'])} |",
                            "",
                        ]
                    )

                self._append_market_snapshot(report_lines, result)

                # ========== 数据透视 ==========
                data_persp = dashboard.get("data_perspective", {}) if dashboard else {}
                if data_persp:
                    trend_data = data_persp.get("trend_status", {})
                    price_data = data_persp.get("price_position", {})
                    vol_data = data_persp.get("volume_analysis", {})
                    chip_data = data_persp.get("chip_structure", {})

                    report_lines.extend(
                        [
                            f"### 📊 {labels['data_perspective_heading']}",
                            "",
                        ]
                    )
                    # 趋势状态
                    if trend_data:
                        is_bullish = (
                            f"✅ {labels['yes_label']}"
                            if trend_data.get("is_bullish", False)
                            else f"❌ {labels['no_label']}"
                        )
                        report_lines.extend(
                            [
                                f"**{labels['ma_alignment_label']}**: {trend_data.get('ma_alignment', 'N/A')} | "
                                f"{labels['bullish_alignment_label']}: {is_bullish} | "
                                f"{labels['trend_strength_label']}: {trend_data.get('trend_score', 'N/A')}/100",
                                "",
                            ]
                        )
                    # 价格位置
                    if price_data:
                        bias_status = price_data.get("bias_status", "N/A")
                        report_lines.extend(
                            [
                                f"| {labels['price_metrics_label']} | {labels['current_price_label']} |",
                                "|---------|------|",
                                f"| {labels['current_price_label']} | {price_data.get('current_price', 'N/A')} |",
                                f"| {labels['ma5_label']} | {price_data.get('ma5', 'N/A')} |",
                                f"| {labels['ma10_label']} | {price_data.get('ma10', 'N/A')} |",
                                f"| {labels['ma20_label']} | {price_data.get('ma20', 'N/A')} |",
                                f"| {labels['bias_ma5_label']} | {price_data.get('bias_ma5', 'N/A')}% {bias_status} |",
                                f"| {labels['support_level_label']} | {price_data.get('support_level', 'N/A')} |",
                                f"| {labels['resistance_level_label']} | {price_data.get('resistance_level', 'N/A')} |",
                                "",
                            ]
                        )
                    # 量能分析
                    if vol_data:
                        report_lines.extend(
                            [
                                f"**{labels['volume_label']}**: {labels['volume_ratio_label']} {vol_data.get('volume_ratio', 'N/A')} ({vol_data.get('volume_status', '')}) | "
                                f"{labels['turnover_rate_label']} {vol_data.get('turnover_rate', 'N/A')}%",
                                f"💡 *{vol_data.get('volume_meaning', '')}*",
                                "",
                            ]
                        )
                    # 筹码结构
                    if chip_data:
                        if is_chip_structure_unavailable(chip_data):
                            report_lines.extend(
                                [
                                    f"**{labels['chip_label']}**: {get_chip_unavailable_reason(chip_data, report_language)}",
                                    "",
                                ]
                            )
                        else:
                            chip_health = localize_chip_health(
                                chip_data.get("chip_health", "N/A"), report_language
                            )
                            report_lines.extend(
                                [
                                    f"**{labels['chip_label']}**: {chip_data.get('profit_ratio', 'N/A')} | {chip_data.get('avg_cost', 'N/A')} | "
                                    f"{chip_data.get('concentration', 'N/A')} {chip_health}",
                                    "",
                                ]
                            )
                    else:
                        chip_unavailable_reason = get_chip_unavailable_reason(
                            data_persp, report_language
                        )
                        if chip_unavailable_reason:
                            report_lines.extend(
                                [
                                    f"**{labels['chip_label']}**: {chip_unavailable_reason}",
                                    "",
                                ]
                            )

                # ========== 作战计划 ==========
                battle = dashboard.get("battle_plan", {}) if dashboard else {}
                if battle:
                    report_lines.extend(
                        [
                            f"### 🎯 {labels['battle_plan_heading']}",
                            "",
                        ]
                    )
                    # 狙击点位
                    sniper = battle.get("sniper_points", {})
                    if sniper:
                        report_lines.extend(
                            [
                                f"**📍 {labels['action_points_heading']}**",
                                "",
                                f"| {labels['action_points_heading']} | {labels['current_price_label']} |",
                                "|---------|------|",
                                f"| 🎯 {labels['ideal_buy_label']} | {self._clean_sniper_value(sniper.get('ideal_buy', 'N/A'))} |",
                                f"| 🔵 {labels['secondary_buy_label']} | {self._clean_sniper_value(sniper.get('secondary_buy', 'N/A'))} |",
                                f"| 🛑 {labels['stop_loss_label']} | {self._clean_sniper_value(sniper.get('stop_loss', 'N/A'))} |",
                                f"| 🎊 {labels['take_profit_label']} | {self._clean_sniper_value(sniper.get('take_profit', 'N/A'))} |",
                                "",
                            ]
                        )
                    # 仓位策略
                    position = battle.get("position_strategy", {})
                    if position:
                        report_lines.extend(
                            [
                                f"**💰 {labels['suggested_position_label']}**: {position.get('suggested_position', 'N/A')}",
                                f"- {labels['entry_plan_label']}: {position.get('entry_plan', 'N/A')}",
                                f"- {labels['risk_control_label']}: {position.get('risk_control', 'N/A')}",
                                "",
                            ]
                        )
                    # 检查清单
                    checklist = battle.get("action_checklist", []) if battle else []
                    if checklist:
                        report_lines.extend(
                            [
                                f"**✅ {labels['checklist_heading']}**",
                                "",
                            ]
                        )
                        for item in checklist:
                            report_lines.append(f"- {item}")
                        report_lines.append("")

                # 财务摘要 / 股东回报 / 关联板块（数据缺失时自动隐藏对应小节）
                self._append_fundamental_blocks(report_lines, result)

                # 如果没有 dashboard，显示传统格式
                if not dashboard:
                    # 操作理由
                    if result.buy_reason:
                        report_lines.extend(
                            [
                                f"**💡 {reason_label}**: {result.buy_reason}",
                                "",
                            ]
                        )
                    # 风险提示
                    if result.risk_warning:
                        report_lines.extend(
                            [
                                f"**⚠️ {risk_warning_label}**: {result.risk_warning}",
                                "",
                            ]
                        )
                    # 技术面分析
                    if result.ma_analysis or result.volume_analysis:
                        report_lines.extend(
                            [
                                f"### 📊 {technical_heading}",
                                "",
                            ]
                        )
                        if result.ma_analysis:
                            report_lines.append(f"**{ma_label}**: {result.ma_analysis}")
                        if result.volume_analysis:
                            report_lines.append(
                                f"**{volume_analysis_label}**: {result.volume_analysis}"
                            )
                        report_lines.append("")
                    # 消息面
                    if result.news_summary:
                        report_lines.extend(
                            [
                                f"### 📰 {news_heading}",
                                f"{result.news_summary}",
                                "",
                            ]
                        )

                report_lines.extend(
                    [
                        "---",
                        "",
                    ]
                )

        # 底部（去除免责声明）
        report_lines.extend(
            [
                "",
                f"*{labels['generated_at_label']}：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*",
            ]
        )
        models = self._collect_models_used(results)
        if models:
            report_lines.append(f"*{labels['analysis_model_label']}：{', '.join(models)}*")

        return "\n".join(report_lines)

    def generate_wechat_dashboard(self, results: List[AnalysisResult]) -> str:
        """
        生成企业微信决策仪表盘精简版（控制在4000字符内）

        只保留核心结论和狙击点位

        Args:
            results: 分析结果列表

        Returns:
            精简版决策仪表盘
        """
        config = get_config()
        report_language = self._get_report_language(results)
        labels = get_report_labels(report_language)
        if getattr(config, "report_renderer_enabled", False) and results:
            from ai_stock.services.report_renderer import render

            out = render(
                platform="wechat",
                results=results,
                report_date=datetime.now().strftime("%Y-%m-%d"),
                summary_only=self._report_summary_only,
                extra_context={"report_language": report_language},
            )
            if out:
                return out

        report_date = datetime.now().strftime("%Y-%m-%d")

        # 按评分排序
        sorted_results = sorted(results, key=lambda x: x.sentiment_score, reverse=True)

        # 统计 - 使用 decision_type 字段准确统计
        buy_count = sum(1 for r in results if getattr(r, "decision_type", "") == "buy")
        sell_count = sum(1 for r in results if getattr(r, "decision_type", "") == "sell")
        hold_count = sum(1 for r in results if getattr(r, "decision_type", "") in ("hold", ""))

        lines = [
            f"## 🎯 {report_date} {labels['dashboard_title']}",
            "",
            f"> {len(results)} {labels['stock_unit']} | "
            f"🟢{labels['buy_label']}:{buy_count} 🟡{labels['watch_label']}:{hold_count} 🔴{labels['sell_label']}:{sell_count}",
        ]
        self._append_market_status_line(lines, results, report_language)

        # Issue #262: summary_only 时仅输出摘要列表
        if self._report_summary_only:
            lines.append(f"**📊 {labels['summary_heading']}**")
            lines.append("")
            for r in sorted_results:
                _, signal_emoji, _ = self._get_signal_level(r)
                stock_name = self._get_display_name(r, report_language)
                lines.append(
                    f"{signal_emoji} **{stock_name}({r.code})**: "
                    f"{localize_operation_advice(r.operation_advice, report_language)} | "
                    f"{labels['score_label']} {r.sentiment_score} | "
                    f"{localize_trend_prediction(r.trend_prediction, report_language)}"
                )
                signal_excerpt = self._decision_signal_excerpt(r, report_language)
                if signal_excerpt:
                    lines.append(signal_excerpt)
        else:
            for result in sorted_results:
                signal_text, signal_emoji, _ = self._get_signal_level(result)
                dashboard = (
                    result.dashboard if hasattr(result, "dashboard") and result.dashboard else {}
                )
                core = dashboard.get("core_conclusion", {}) if dashboard else {}
                battle = dashboard.get("battle_plan", {}) if dashboard else {}
                intel = dashboard.get("intelligence", {}) if dashboard else {}

                # 股票名称
                stock_name = self._get_display_name(result, report_language)

                # 标题行：信号等级 + 股票名称
                lines.append(f"### {signal_emoji} **{signal_text}** | {stock_name}({result.code})")
                lines.append("")

                # 核心决策（一句话）
                one_sentence = (
                    core.get("one_sentence", result.analysis_summary)
                    if core
                    else result.analysis_summary
                )
                if one_sentence:
                    lines.append(f"📌 **{one_sentence[:80]}**")
                    lines.append("")
                signal_excerpt = self._decision_signal_excerpt(result, report_language)
                if signal_excerpt:
                    lines.append(signal_excerpt)
                    lines.append("")

                # 重要信息区（舆情+基本面）
                info_lines = []

                # 业绩预期
                if intel.get("earnings_outlook"):
                    outlook = str(intel["earnings_outlook"])[:60]
                    info_lines.append(f"📊 {labels['earnings_outlook_label']}: {outlook}")
                if intel.get("sentiment_summary"):
                    sentiment = str(intel["sentiment_summary"])[:50]
                    info_lines.append(f"💭 {labels['sentiment_summary_label']}: {sentiment}")
                if info_lines:
                    lines.extend(info_lines)
                    lines.append("")

                # 风险警报（最重要，醒目显示）
                risks = intel.get("risk_alerts", []) if intel else []
                if risks:
                    lines.append(f"🚨 **{labels['risk_alerts_label']}**:")
                    for risk in risks[:2]:  # 最多显示2条
                        risk_str = str(risk)
                        risk_text = risk_str[:50] + "..." if len(risk_str) > 50 else risk_str
                        lines.append(f"   • {risk_text}")
                    lines.append("")

                # 利好催化
                catalysts = intel.get("positive_catalysts", []) if intel else []
                if catalysts:
                    lines.append(f"✨ **{labels['positive_catalysts_label']}**:")
                    for cat in catalysts[:2]:  # 最多显示2条
                        cat_str = str(cat)
                        cat_text = cat_str[:50] + "..." if len(cat_str) > 50 else cat_str
                        lines.append(f"   • {cat_text}")
                    lines.append("")

                # 狙击点位
                sniper = battle.get("sniper_points", {}) if battle else {}
                if sniper:
                    ideal_buy = str(sniper.get("ideal_buy", ""))
                    stop_loss = str(sniper.get("stop_loss", ""))
                    take_profit = str(sniper.get("take_profit", ""))
                    points = []
                    if ideal_buy:
                        points.append(f"🎯{labels['ideal_buy_label']}:{ideal_buy[:15]}")
                    if stop_loss:
                        points.append(f"🛑{labels['stop_loss_label']}:{stop_loss[:15]}")
                    if take_profit:
                        points.append(f"🎊{labels['take_profit_label']}:{take_profit[:15]}")
                    if points:
                        lines.append(" | ".join(points))
                        lines.append("")

                # 持仓建议
                pos_advice = core.get("position_advice", {}) if core else {}
                if pos_advice:
                    no_pos = str(pos_advice.get("no_position", ""))
                    has_pos = str(pos_advice.get("has_position", ""))
                    if no_pos:
                        lines.append(f"🆕 {labels['no_position_label']}: {no_pos[:50]}")
                    if has_pos:
                        lines.append(f"💼 {labels['has_position_label']}: {has_pos[:50]}")
                    lines.append("")

                # 检查清单简化版
                checklist = battle.get("action_checklist", []) if battle else []
                if checklist:
                    # 只显示不通过的项目
                    failed_checks = [
                        str(c)
                        for c in checklist
                        if str(c).startswith("❌") or str(c).startswith("⚠️")
                    ]
                    if failed_checks:
                        lines.append(f"**{labels['failed_checks_heading']}**:")
                        for check in failed_checks[:3]:
                            lines.append(f"   {check[:40]}")
                        lines.append("")

                lines.append("---")
                lines.append("")

        # 底部
        lines.append(f"*{labels['report_time_label']}: {datetime.now().strftime('%H:%M')}*")
        models = self._collect_models_used(results)
        if models:
            lines.append(f"*{labels['analysis_model_label']}: {', '.join(models)}*")

        content = "\n".join(lines)

        return content

    def generate_wechat_summary(self, results: List[AnalysisResult]) -> str:
        """
        生成企业微信精简版日报（控制在4000字符内）

        Args:
            results: 分析结果列表

        Returns:
            精简版 Markdown 内容
        """
        report_date = datetime.now().strftime("%Y-%m-%d")
        report_language = self._get_report_language(results)
        labels = get_report_labels(report_language)

        # 按评分排序
        sorted_results = sorted(results, key=lambda x: x.sentiment_score, reverse=True)

        # 统计 - 使用 decision_type 字段准确统计
        buy_count = sum(1 for r in results if getattr(r, "decision_type", "") == "buy")
        sell_count = sum(1 for r in results if getattr(r, "decision_type", "") == "sell")
        hold_count = sum(1 for r in results if getattr(r, "decision_type", "") in ("hold", ""))
        avg_score = sum(r.sentiment_score for r in results) / len(results) if results else 0

        lines = [
            f"## 📅 {report_date} {labels['report_title']}",
            "",
            f"> {labels['analyzed_prefix']} **{len(results)}** {labels['stock_unit_compact']} | "
            f"🟢{labels['buy_label']}:{buy_count} 🟡{labels['watch_label']}:{hold_count} 🔴{labels['sell_label']}:{sell_count} | "
            f"{labels['avg_score_label']}:{avg_score:.0f}",
        ]
        self._append_market_status_line(lines, results, report_language)

        # 每只股票精简信息（控制长度）
        for result in sorted_results:
            _, emoji, _ = self._get_signal_level(result)

            # 核心信息行
            lines.append(
                f"### {emoji} {self._get_display_name(result, report_language)}({result.code})"
            )
            lines.append(
                f"**{localize_operation_advice(result.operation_advice, report_language)}** | "
                f"{labels['score_label']}:{result.sentiment_score} | "
                f"{localize_trend_prediction(result.trend_prediction, report_language)}"
            )
            signal_excerpt = self._decision_signal_excerpt(result, report_language)
            if signal_excerpt:
                lines.append(signal_excerpt)

            # 操作理由（截断）
            if hasattr(result, "buy_reason") and result.buy_reason:
                reason = (
                    result.buy_reason[:80] + "..."
                    if len(result.buy_reason) > 80
                    else result.buy_reason
                )
                lines.append(f"💡 {reason}")

            # 核心看点
            if hasattr(result, "key_points") and result.key_points:
                points = (
                    result.key_points[:60] + "..."
                    if len(result.key_points) > 60
                    else result.key_points
                )
                lines.append(f"🎯 {points}")

            # 风险提示（截断）
            if hasattr(result, "risk_warning") and result.risk_warning:
                risk = (
                    result.risk_warning[:50] + "..."
                    if len(result.risk_warning) > 50
                    else result.risk_warning
                )
                lines.append(f"⚠️ {risk}")

            lines.append("")

        # 底部（模型行在 --- 之前，Issue #528）
        models = self._collect_models_used(results)
        if models:
            lines.append(f"*{labels['analysis_model_label']}: {', '.join(models)}*")
        lines.extend(
            [
                "---",
                f"*{labels['not_investment_advice']}*",
                f"*{labels['details_report_hint']} reports/report_{report_date.replace('-', '')}.md*",
            ]
        )

        content = "\n".join(lines)

        return content

    def generate_brief_report(
        self,
        results: List[AnalysisResult],
        report_date: Optional[str] = None,
    ) -> str:
        """
        Generate brief report (3-5 sentences per stock) for mobile/push.

        Args:
            results: Analysis results list (use [result] for single stock).
            report_date: Report date (default: today).

        Returns:
            Brief markdown content.
        """
        if report_date is None:
            report_date = datetime.now().strftime("%Y-%m-%d")
        report_language = self._get_report_language(results)
        labels = get_report_labels(report_language)
        config = get_config()
        if getattr(config, "report_renderer_enabled", False) and results:
            from ai_stock.services.report_renderer import render

            out = render(
                platform="brief",
                results=results,
                report_date=report_date,
                summary_only=False,
                extra_context={"report_language": report_language},
            )
            if out:
                return out
        # Fallback: brief summary from dashboard report
        if not results:
            return f"# {report_date} {labels['brief_title']}\n\n{labels['no_results']}"
        sorted_results = sorted(results, key=lambda x: x.sentiment_score, reverse=True)
        buy_count = sum(1 for r in results if getattr(r, "decision_type", "") == "buy")
        sell_count = sum(1 for r in results if getattr(r, "decision_type", "") == "sell")
        hold_count = sum(1 for r in results if getattr(r, "decision_type", "") in ("hold", ""))
        lines = [
            f"# {report_date} {labels['brief_title']}",
            "",
            f"> {len(results)} {labels['stock_unit_compact']} | 🟢{buy_count} 🟡{hold_count} 🔴{sell_count}",
        ]
        self._append_market_status_line(lines, results, report_language)
        for r in sorted_results:
            _, emoji, _ = self._get_signal_level(r)
            name = self._get_display_name(r, report_language)
            dash = r.dashboard or {}
            core = dash.get("core_conclusion", {}) or {}
            one = (core.get("one_sentence") or r.analysis_summary or "")[:60]
            lines.append(
                f"**{name}({r.code})** {emoji} "
                f"{localize_operation_advice(r.operation_advice, report_language)} | "
                f"{labels['score_label']} {r.sentiment_score} | {one}"
            )
            signal_excerpt = self._decision_signal_excerpt(r, report_language)
            if signal_excerpt:
                lines.append(signal_excerpt)
        lines.append("")
        lines.append(f"*{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*")
        models = self._collect_models_used(results)
        if models:
            lines.append(f"*{labels['analysis_model_label']}: {', '.join(models)}*")
        return "\n".join(lines)

    def generate_single_stock_report(self, result: AnalysisResult) -> str:
        """
        生成单只股票的分析报告（用于单股推送模式 #55）

        格式精简但信息完整，适合每分析完一只股票立即推送

        Args:
            result: 单只股票的分析结果

        Returns:
            Markdown 格式的单股报告
        """
        report_date = datetime.now().strftime("%Y-%m-%d %H:%M")
        report_language = self._get_report_language(result)
        labels = get_report_labels(report_language)
        signal_text, signal_emoji, _ = self._get_signal_level(result)
        dashboard = result.dashboard if hasattr(result, "dashboard") and result.dashboard else {}
        core = dashboard.get("core_conclusion", {}) if dashboard else {}
        battle = dashboard.get("battle_plan", {}) if dashboard else {}
        intel = dashboard.get("intelligence", {}) if dashboard else {}

        # 股票名称（转义 *ST 等特殊字符）
        stock_name = self._get_display_name(result, report_language)

        lines = [
            f"## {signal_emoji} {stock_name} ({result.code})",
            "",
            f"> {report_date} | {labels['score_label']}: **{result.sentiment_score}** | {localize_trend_prediction(result.trend_prediction, report_language)}",
            "",
        ]

        excerpt = self._public_phase_pack_excerpt(result, report_language)
        if excerpt:
            lines.extend([excerpt, ""])

        signal_excerpt = self._decision_signal_excerpt(result, report_language)
        if signal_excerpt:
            lines.extend([signal_excerpt, ""])

        self._append_market_snapshot(lines, result)

        # 核心决策（一句话）
        one_sentence = (
            core.get("one_sentence", result.analysis_summary) if core else result.analysis_summary
        )
        if one_sentence:
            lines.extend(
                [
                    f"### 📌 {labels['core_conclusion_heading']}",
                    "",
                    f"**{signal_text}**: {one_sentence}",
                    "",
                ]
            )

        # 重要信息（舆情+基本面）
        info_added = False
        if intel:
            if intel.get("earnings_outlook"):
                if not info_added:
                    lines.append(f"### 📰 {labels['info_heading']}")
                    lines.append("")
                    info_added = True
                lines.append(
                    f"📊 **{labels['earnings_outlook_label']}**: {str(intel['earnings_outlook'])[:100]}"
                )

            if intel.get("sentiment_summary"):
                if not info_added:
                    lines.append(f"### 📰 {labels['info_heading']}")
                    lines.append("")
                    info_added = True
                lines.append(
                    f"💭 **{labels['sentiment_summary_label']}**: {str(intel['sentiment_summary'])[:80]}"
                )

            # 风险警报
            risks = intel.get("risk_alerts", [])
            if risks:
                if not info_added:
                    lines.append(f"### 📰 {labels['info_heading']}")
                    lines.append("")
                    info_added = True
                lines.append("")
                lines.append(f"🚨 **{labels['risk_alerts_label']}**:")
                for risk in risks[:3]:
                    lines.append(f"- {str(risk)[:60]}")

            # 利好催化
            catalysts = intel.get("positive_catalysts", [])
            if catalysts:
                lines.append("")
                lines.append(f"✨ **{labels['positive_catalysts_label']}**:")
                for cat in catalysts[:3]:
                    lines.append(f"- {str(cat)[:60]}")

        if info_added:
            lines.append("")

        # 狙击点位
        sniper = battle.get("sniper_points", {}) if battle else {}
        if sniper:
            lines.extend(
                [
                    f"### 🎯 {labels['action_points_heading']}",
                    "",
                    f"| {labels['ideal_buy_label']} | {labels['stop_loss_label']} | {labels['take_profit_label']} |",
                    "|------|------|------|",
                ]
            )
            ideal_buy = sniper.get("ideal_buy", "-")
            stop_loss = sniper.get("stop_loss", "-")
            take_profit = sniper.get("take_profit", "-")
            lines.append(f"| {ideal_buy} | {stop_loss} | {take_profit} |")
            lines.append("")

        # 持仓建议
        pos_advice = core.get("position_advice", {}) if core else {}
        if pos_advice:
            lines.extend(
                [
                    f"### 💼 {labels['position_advice_heading']}",
                    "",
                    f"- 🆕 **{labels['no_position_label']}**: {pos_advice.get('no_position', localize_operation_advice(result.operation_advice, report_language))}",
                    f"- 💼 **{labels['has_position_label']}**: {pos_advice.get('has_position', labels['continue_holding'])}",
                    "",
                ]
            )

        # 财务摘要 / 股东回报 / 关联板块（数据缺失时自动隐藏对应小节）
        self._append_fundamental_blocks(lines, result)

        lines.append("---")
        if self._should_show_llm_model():
            model_used = normalize_model_used(getattr(result, "model_used", None))
            if model_used:
                lines.append(f"*{labels['analysis_model_label']}: {model_used}*")
        lines.append(f"*{labels['not_investment_advice']}*")

        return "\n".join(lines)

    # Display name mapping for realtime data sources
    _SOURCE_DISPLAY_NAMES = {
        "tencent": {"zh": "腾讯财经", "en": "Tencent Finance"},
        "akshare_em": {"zh": "东方财富", "en": "Eastmoney"},
        "akshare_sina": {"zh": "新浪财经", "en": "Sina Finance"},
        "akshare_qq": {"zh": "腾讯财经", "en": "Tencent Finance"},
        "efinance": {"zh": "东方财富(efinance)", "en": "Eastmoney (efinance)"},
        "sina": {"zh": "新浪财经", "en": "Sina Finance"},
        "stooq": {"zh": "Stooq", "en": "Stooq"},
        "longbridge": {"zh": "长桥", "en": "Longbridge"},
        "fallback": {"zh": "降级兜底", "en": "Fallback"},
    }

    def _get_source_display_name(self, source: Any, language: Optional[str]) -> str:
        raw_source = str(source or "N/A")
        mapping = self._SOURCE_DISPLAY_NAMES.get(raw_source)
        if not mapping:
            return raw_source
        return mapping[normalize_report_language(language)]

    def _append_market_snapshot(self, lines: List[str], result: AnalysisResult) -> None:
        snapshot = getattr(result, "market_snapshot", None)
        if not snapshot:
            return

        report_language = self._get_report_language(result)
        labels = get_report_labels(report_language)

        lines.extend(
            [
                f"### 📈 {labels['market_snapshot_heading']}",
                "",
                f"| {labels['close_label']} | {labels['prev_close_label']} | {labels['open_label']} | {labels['high_label']} | {labels['low_label']} | {labels['change_pct_label']} | {labels['change_amount_label']} | {labels['amplitude_label']} | {labels['volume_label']} | {labels['amount_label']} |",
                "|------|------|------|------|------|-------|-------|------|--------|--------|",
                f"| {snapshot.get('close', 'N/A')} | {snapshot.get('prev_close', 'N/A')} | "
                f"{snapshot.get('open', 'N/A')} | {snapshot.get('high', 'N/A')} | "
                f"{snapshot.get('low', 'N/A')} | {snapshot.get('pct_chg', 'N/A')} | "
                f"{snapshot.get('change_amount', 'N/A')} | {snapshot.get('amplitude', 'N/A')} | "
                f"{snapshot.get('volume', 'N/A')} | {snapshot.get('amount', 'N/A')} |",
            ]
        )

        if "price" in snapshot:
            display_source = self._get_source_display_name(
                snapshot.get("source", "N/A"), report_language
            )
            lines.extend(
                [
                    "",
                    f"| {labels['current_price_label']} | {labels['volume_ratio_label']} | {labels['turnover_rate_label']} | {labels['source_label']} |",
                    "|-------|------|--------|----------|",
                    f"| {snapshot.get('price', 'N/A')} | {snapshot.get('volume_ratio', 'N/A')} | "
                    f"{snapshot.get('turnover_rate', 'N/A')} | {display_source} |",
                ]
            )

        lines.append("")

    _CURRENCY_SUFFIX = {
        "USD": "美元",
        "HKD": "港元",
        "CNY": "元",
        "RMB": "元",
        "CNH": "元",
    }

    @classmethod
    def _format_amount_cn(cls, value: Any, currency: Optional[str] = None) -> str:
        """Format absolute amounts in 亿/万 + currency suffix; returns N/A on non-numeric.

        ``currency`` accepts ``USD``/``HKD``/``CNY``; unknown values fall back to 元.
        """
        try:
            amount = float(value)
        except TypeError, ValueError:
            return "N/A"
        if amount != amount:  # NaN
            return "N/A"
        sign = "-" if amount < 0 else ""
        abs_amount = abs(amount)
        suffix = cls._CURRENCY_SUFFIX.get((currency or "").upper(), "元")
        if abs_amount >= 1e8:
            return f"{sign}{abs_amount / 1e8:.2f} 亿{suffix}"
        if abs_amount >= 1e4:
            return f"{sign}{abs_amount / 1e4:.2f} 万{suffix}"
        return f"{sign}{abs_amount:.0f} {suffix}"

    @staticmethod
    def _format_percent(value: Any) -> str:
        try:
            return f"{float(value):.2f}%"
        except TypeError, ValueError:
            return "N/A"

    @classmethod
    def _format_per_share(cls, value: Any, currency: Optional[str] = None) -> str:
        try:
            amount = float(value)
        except TypeError, ValueError:
            return "N/A"
        if amount != amount:  # NaN
            return "N/A"
        suffix = cls._CURRENCY_SUFFIX.get((currency or "").upper(), "元")
        return f"{amount:.4f} {suffix}"

    @staticmethod
    def _format_text(value: Any) -> str:
        if value is None:
            return "N/A"
        text = str(value).strip()
        return text if text else "N/A"

    def _get_fundamental_blocks(self, result: AnalysisResult) -> Dict[str, Any]:
        """Extract financial_report / dividend / belong_boards / sector_rankings.

        Falls back to empty containers when fundamental_context is missing or partial,
        so callers can rely on dict shape without re-checking types.
        """
        ctx = getattr(result, "fundamental_context", None)
        if not isinstance(ctx, dict):
            return {
                "financial_report": {},
                "growth": {},
                "dividend": {},
                "belong_boards": [],
                "sector_top": [],
                "sector_bottom": [],
            }

        earnings_block = ctx.get("earnings") if isinstance(ctx.get("earnings"), dict) else {}
        earnings_data = (
            earnings_block.get("data") if isinstance(earnings_block.get("data"), dict) else {}
        )
        financial_report = (
            earnings_data.get("financial_report")
            if isinstance(earnings_data.get("financial_report"), dict)
            else {}
        )
        dividend = (
            earnings_data.get("dividend") if isinstance(earnings_data.get("dividend"), dict) else {}
        )

        growth_block = ctx.get("growth") if isinstance(ctx.get("growth"), dict) else {}
        growth_data = growth_block.get("data") if isinstance(growth_block.get("data"), dict) else {}

        boards_block = ctx.get("boards") if isinstance(ctx.get("boards"), dict) else {}
        boards_data = boards_block.get("data") if isinstance(boards_block.get("data"), dict) else {}
        sector_top = boards_data.get("top") if isinstance(boards_data.get("top"), list) else []
        sector_bottom = (
            boards_data.get("bottom") if isinstance(boards_data.get("bottom"), list) else []
        )

        belong_boards = (
            ctx.get("belong_boards") if isinstance(ctx.get("belong_boards"), list) else []
        )

        return {
            "financial_report": financial_report,
            "growth": growth_data,
            "dividend": dividend,
            "belong_boards": belong_boards,
            "sector_top": sector_top,
            "sector_bottom": sector_bottom,
        }

    def _append_fundamental_blocks(self, lines: List[str], result: AnalysisResult) -> None:
        """Append financial, shareholder return, and related board sections."""
        blocks = self._get_fundamental_blocks(result)
        labels = get_report_labels(self._get_report_language(result))
        self._append_financial_summary(lines, blocks, labels)
        self._append_shareholder_return(lines, blocks, labels)
        self._append_related_boards(lines, blocks, labels)

    def _append_financial_summary(
        self,
        lines: List[str],
        blocks: Dict[str, Any],
        labels: Dict[str, str],
    ) -> None:
        report = blocks.get("financial_report") or {}
        growth = blocks.get("growth") or {}
        currency = report.get("currency") if isinstance(report.get("currency"), str) else None
        cells = {
            "report_date": self._format_text(report.get("report_date")),
            "revenue": self._format_amount_cn(report.get("revenue"), currency),
            "net_profit": self._format_amount_cn(report.get("net_profit_parent"), currency),
            "operating_cash_flow": self._format_amount_cn(
                report.get("operating_cash_flow"), currency
            ),
            "roe": self._format_percent(
                report.get("roe") if report.get("roe") is not None else growth.get("roe")
            ),
            "revenue_yoy": self._format_percent(growth.get("revenue_yoy")),
            "net_profit_yoy": self._format_percent(growth.get("net_profit_yoy")),
            "gross_margin": self._format_percent(growth.get("gross_margin")),
        }
        if all(value == "N/A" for value in cells.values()):
            return

        lines.extend(
            [
                f"### 💼 {labels['financial_summary_heading']}",
                "",
                (
                    f"| {labels['report_date_label']} | {labels['revenue_label']} | "
                    f"{labels['net_profit_label']} | {labels['operating_cash_flow_label']} | "
                    f"{labels['roe_label']} | {labels['revenue_yoy_label']} | "
                    f"{labels['net_profit_yoy_label']} | {labels['gross_margin_label']} |"
                ),
                "|:------:|-------:|-------:|-------:|------:|------:|------:|------:|",
                (
                    f"| {cells['report_date']} | {cells['revenue']} | {cells['net_profit']} | "
                    f"{cells['operating_cash_flow']} | {cells['roe']} | {cells['revenue_yoy']} | "
                    f"{cells['net_profit_yoy']} | {cells['gross_margin']} |"
                ),
                "",
            ]
        )

    def _append_shareholder_return(
        self,
        lines: List[str],
        blocks: Dict[str, Any],
        labels: Dict[str, str],
    ) -> None:
        dividend = blocks.get("dividend") or {}
        report = blocks.get("financial_report") or {}
        currency = dividend.get("currency") if isinstance(dividend.get("currency"), str) else None
        if not currency:
            currency = report.get("currency") if isinstance(report.get("currency"), str) else None
        events = dividend.get("events") if isinstance(dividend.get("events"), list) else []
        latest_event = events[0] if events and isinstance(events[0], dict) else {}
        event_count = dividend.get("ttm_event_count")
        cells = {
            "ttm_cash": self._format_per_share(
                dividend.get("ttm_cash_dividend_per_share"), currency
            ),
            "ttm_count": str(event_count) if isinstance(event_count, int) else "N/A",
            "ttm_yield": self._format_percent(dividend.get("ttm_dividend_yield_pct")),
            "latest_ex": self._format_text(
                latest_event.get("ex_dividend_date") or latest_event.get("event_date")
            ),
        }
        if all(value == "N/A" for value in cells.values()):
            return

        lines.extend(
            [
                f"### 💵 {labels['shareholder_return_heading']}",
                "",
                (
                    f"| {labels['ttm_cash_dividend_label']} | {labels['ttm_event_count_label']} | "
                    f"{labels['ttm_dividend_yield_label']} | {labels['latest_ex_dividend_label']} |"
                ),
                "|---------------------:|----------:|--------:|:--------:|",
                f"| {cells['ttm_cash']} | {cells['ttm_count']} | {cells['ttm_yield']} | {cells['latest_ex']} |",
                "",
            ]
        )

    def _append_related_boards(
        self,
        lines: List[str],
        blocks: Dict[str, Any],
        labels: Dict[str, str],
    ) -> None:
        belong_boards = blocks.get("belong_boards") or []
        if not belong_boards:
            return

        sector_signals: Dict[str, Tuple[str, Optional[float]]] = {}
        for item in blocks.get("sector_top") or []:
            if isinstance(item, dict) and str(item.get("name") or "").strip():
                sector_signals[str(item["name"]).strip()] = (
                    labels["leading_board_label"],
                    _safe_float(item.get("change_pct")),
                )
        for item in blocks.get("sector_bottom") or []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            if name and name not in sector_signals:
                sector_signals[name] = (
                    labels["lagging_board_label"],
                    _safe_float(item.get("change_pct")),
                )

        prepared = []
        for raw in belong_boards[:5]:
            if not isinstance(raw, dict):
                continue
            name = str(raw.get("name") or "").strip()
            if name:
                status, change = sector_signals.get(name, (None, None))
                prepared.append((name, self._format_text(raw.get("type")), status, change))
        if not prepared:
            return

        has_sector_signal = any(status is not None for _, _, status, _ in prepared)
        lines.extend([f"### 🧩 {labels['related_boards_heading']}", ""])
        if has_sector_signal:
            lines.extend(
                [
                    f"| {labels['board_name_label']} | {labels['board_type_label']} | {labels['board_status_label']} | {labels['board_change_pct_label']} |",
                    "|:-----|:----:|:------:|------:|",
                ]
            )
            for name, board_type, status, change in prepared:
                lines.append(
                    f"| {name} | {board_type} | {status or '--'} | {'--' if change is None else f'{change:+.2f}%'} |"
                )
        else:
            if all(board_type == "N/A" for _, board_type, _, _ in prepared):
                lines.append(" / ".join(name for name, _, _, _ in prepared))
            else:
                lines.extend(
                    [
                        f"| {labels['board_name_label']} | {labels['board_type_label']} |",
                        "|:-----|:----:|",
                    ]
                )
                lines.extend(f"| {name} | {board_type} |" for name, board_type, _, _ in prepared)
        lines.append("")

    def _should_use_image_for_channel(
        self, channel: NotificationChannel, image_bytes: Optional[bytes]
    ) -> bool:
        return bool(
            channel == NotificationChannel.EMAIL
            and channel.value in self._markdown_to_image_channels
            and image_bytes is not None
        )

    @staticmethod
    def _sanitize_notification_diagnostics(text: Any) -> str:
        return sanitize_diagnostic_text(text)

    def _send_to_static_channel(
        self,
        channel: NotificationChannel,
        content: str,
        *,
        image_bytes: Optional[bytes],
        email_stock_codes: Optional[List[str]],
        email_send_to_all: bool,
    ) -> bool:
        if channel != NotificationChannel.EMAIL:
            return False
        receivers = None
        if email_send_to_all and self._stock_email_groups:
            receivers = self.get_all_email_receivers()
        elif email_stock_codes and self._stock_email_groups:
            receivers = self.get_receivers_for_stocks(email_stock_codes)
        if self._should_use_image_for_channel(channel, image_bytes):
            return self._send_email_with_inline_image(image_bytes, receivers=receivers)
        return self.send_to_email(content, receivers=receivers)

    def send_with_results(
        self,
        content: str,
        email_stock_codes: Optional[List[str]] = None,
        email_send_to_all: bool = False,
        route_type: Optional[str] = None,
        severity: Optional[str] = None,
        dedup_key: Optional[str] = None,
        cooldown_key: Optional[str] = None,
    ) -> NotificationDispatchResult:
        """Send an email notification and return delivery diagnostics.

        ``send()`` preserves the historical boolean API. Email image conversion
        falls back to regular email content when conversion is unavailable.

        Args:
            content: 消息内容（Markdown 格式）
            email_stock_codes: 股票代码列表（可选，用于邮件渠道路由到对应分组邮箱，Issue #268）
            email_send_to_all: 邮件是否发往所有配置邮箱（用于大盘复盘等无股票归属的内容）
            route_type: Notification route; supported channel selection is email only.
            severity: 通知严重级别；未设置时按路由类型推断
            dedup_key: 可选稳定去重 key；未设置时使用内容 hash
            cooldown_key: 可选冷却 key；未设置时使用路由/级别默认 key

        Returns:
            Structured dispatch diagnostics.
        """
        if not self._available_channels:
            logger.warning("通知服务不可用，跳过推送")
            return NotificationDispatchResult(
                dispatched=False,
                success=False,
                status="no_channel",
                message="notification service unavailable",
            )

        target_channels = self.get_channels_for_route(route_type)
        if not target_channels:
            logger.warning("通知路由 %s 未命中任何已配置渠道，跳过静态通知渠道", route_type)
            return NotificationDispatchResult(
                dispatched=False,
                success=False,
                status="no_channel",
                message=f"notification route {route_type} has no configured channel",
            )

        noise_decision = self.evaluate_noise_control(
            content,
            route_type=route_type,
            severity=severity,
            dedup_key=dedup_key,
            cooldown_key=cooldown_key,
        )
        if not noise_decision.should_send:
            logger.info(noise_decision.message)
            return NotificationDispatchResult(
                dispatched=False,
                success=False,
                status="noise_suppressed",
                channel_results=[],
                message=noise_decision.message,
            )

        # Markdown to image (Issue #289): convert once if any channel needs it.
        # Per-channel decision via _should_use_image_for_channel (see send() docstring for fallback rules).
        image_bytes = None
        channels_needing_image = {
            ch for ch in target_channels if ch.value in self._markdown_to_image_channels
        }
        if channels_needing_image:
            from ai_stock.md2img import markdown_to_image

            image_bytes = markdown_to_image(content, max_chars=self._markdown_to_image_max_chars)
            if image_bytes:
                logger.info(
                    "Markdown 已转换为图片，将向 %s 发送图片",
                    [ch.value for ch in channels_needing_image],
                )
            elif channels_needing_image:
                try:
                    from ai_stock.config import get_config

                    engine = getattr(get_config(), "md2img_engine", "wkhtmltoimage")
                except Exception:
                    engine = "wkhtmltoimage"
                hint = (
                    "npm i -g markdown-to-file"
                    if engine == "markdown-to-file"
                    else "wkhtmltopdf (apt install wkhtmltopdf / brew install wkhtmltopdf)"
                )
                logger.warning(
                    "Markdown 转图片失败，将回退为文本发送。请检查 MARKDOWN_TO_IMAGE_CHANNELS 配置并安装 %s",
                    hint,
                )

        channel_names = ", ".join(ChannelDetector.get_channel_name(ch) for ch in target_channels)
        logger.info(f"正在向 {len(target_channels)} 个渠道发送通知：{channel_names}")

        success_count = 0
        fail_count = 0
        channel_results: List[ChannelAttemptResult] = []

        for channel in target_channels:
            channel_name = ChannelDetector.get_channel_name(channel)
            started_at = time.monotonic()
            try:
                result = self._send_to_static_channel(
                    channel,
                    content,
                    image_bytes=image_bytes,
                    email_stock_codes=email_stock_codes,
                    email_send_to_all=email_send_to_all,
                )
                latency_ms = int((time.monotonic() - started_at) * 1000)

                if result:
                    success_count += 1
                else:
                    fail_count += 1
                channel_results.append(
                    ChannelAttemptResult(
                        channel=channel.value,
                        success=bool(result),
                        error_code=None if result else "send_failed",
                        retryable=not bool(result),
                        latency_ms=latency_ms,
                    )
                )

            except Exception as e:
                logger.error(f"{channel_name} 发送失败: {e}")
                fail_count += 1
                channel_results.append(
                    ChannelAttemptResult(
                        channel=channel.value,
                        success=False,
                        error_code="exception",
                        retryable=True,
                        latency_ms=int((time.monotonic() - started_at) * 1000),
                        diagnostics=self._sanitize_notification_diagnostics(str(e)),
                    )
                )

        logger.info(f"通知发送完成：成功 {success_count} 个，失败 {fail_count} 个")
        if success_count > 0:
            self.record_noise_control(noise_decision)
        else:
            self.release_noise_control(noise_decision)
        success = success_count > 0
        if success_count > 0 and fail_count > 0:
            status = "partial_failed"
        elif success_count > 0:
            status = "sent"
        else:
            status = "all_failed"
        return NotificationDispatchResult(
            dispatched=True,
            success=success,
            status=status,
            channel_results=channel_results,
        )

    def send(
        self,
        content: str,
        email_stock_codes: Optional[List[str]] = None,
        email_send_to_all: bool = False,
        route_type: Optional[str] = None,
        severity: Optional[str] = None,
        dedup_key: Optional[str] = None,
        cooldown_key: Optional[str] = None,
    ) -> bool:
        """
        Send a report by email when email delivery is configured.

        Returns:
            Whether the email was sent successfully.
        """
        result = self.send_with_results(
            content,
            email_stock_codes=email_stock_codes,
            email_send_to_all=email_send_to_all,
            route_type=route_type,
            severity=severity,
            dedup_key=dedup_key,
            cooldown_key=cooldown_key,
        )
        return bool(result.success)

    def save_report_to_file(
        self,
        content: str,
        filename: Optional[str] = None,
    ) -> str:
        """
        保存日报到本地文件

        Args:
            content: 日报内容
            filename: 文件名（可选，默认按日期生成）

        Returns:
            保存的文件路径
        """
        from pathlib import Path

        if filename is None:
            date_str = datetime.now().strftime("%Y%m%d")
            filename = f"report_{date_str}.md"

        project_root = Path(__file__).resolve().parents[2]
        reports_dir = project_root / "temps" / "ai_stock_reports"
        reports_dir.mkdir(parents=True, exist_ok=True)

        filepath = reports_dir / filename

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

        logger.info(f"日报已保存到: {filepath}")
        return str(filepath)


class NotificationBuilder:
    """
    通知消息构建器

    提供便捷的消息构建方法
    """

    @staticmethod
    def build_simple_alert(title: str, content: str, alert_type: str = "info") -> str:
        """
        构建简单的提醒消息

        Args:
            title: 标题
            content: 内容
            alert_type: 类型（info, warning, error, success）
        """
        emoji_map = {
            "info": "ℹ️",
            "warning": "⚠️",
            "error": "❌",
            "success": "✅",
        }
        emoji = emoji_map.get(alert_type, "📢")

        return f"{emoji} **{title}**\n\n{content}"

    @staticmethod
    def build_stock_summary(results: List[AnalysisResult]) -> str:
        """
        构建股票摘要（简短版）

        适用于快速通知
        """
        report_language = normalize_report_language(
            next(
                (
                    getattr(result, "report_language", None)
                    for result in results
                    if getattr(result, "report_language", None)
                ),
                None,
            )
        )
        labels = get_report_labels(report_language)
        lines = [f"📊 **{labels['summary_heading']}**", ""]

        for r in sorted(results, key=lambda x: x.sentiment_score, reverse=True):
            _, emoji, _ = get_signal_level(r.operation_advice, r.sentiment_score, report_language)
            name = get_localized_stock_name(r.name, r.code, report_language)
            lines.append(
                f"{emoji} {name}({r.code}): {localize_operation_advice(r.operation_advice, report_language)} | "
                f"{labels['score_label']} {r.sentiment_score}"
            )

        return "\n".join(lines)


# 便捷函数
def get_notification_service() -> NotificationService:
    """获取通知服务实例"""
    return NotificationService()


def send_daily_report(results: List[AnalysisResult]) -> bool:
    """
    发送每日报告的快捷方式

    自动识别渠道并推送
    """
    service = get_notification_service()

    # 生成报告
    report = service.generate_daily_report(results)

    # 保存到本地
    service.save_report_to_file(report)

    # 推送到配置的渠道（自动识别）
    return service.send(report)


if __name__ == "__main__":
    # 测试代码
    logging.basicConfig(level=logging.DEBUG)
    from ai_stock.analyzer import AnalysisResult

    # 模拟分析结果
    test_results = [
        AnalysisResult(
            code="600519",
            name="贵州茅台",
            sentiment_score=75,
            trend_prediction="看多",
            analysis_summary="技术面强势，消息面利好",
            operation_advice="买入",
            technical_analysis="放量突破 MA20，MACD 金叉",
            news_summary="公司发布分红公告，业绩超预期",
        ),
        AnalysisResult(
            code="000001",
            name="平安银行",
            sentiment_score=45,
            trend_prediction="震荡",
            analysis_summary="横盘整理，等待方向",
            operation_advice="持有",
            technical_analysis="均线粘合，成交量萎缩",
            news_summary="近期无重大消息",
        ),
        AnalysisResult(
            code="300750",
            name="宁德时代",
            sentiment_score=35,
            trend_prediction="看空",
            analysis_summary="技术面走弱，注意风险",
            operation_advice="卖出",
            technical_analysis="跌破 MA10 支撑，量能不足",
            news_summary="行业竞争加剧，毛利率承压",
        ),
    ]

    service = NotificationService()

    # 显示检测到的渠道
    print("=== 通知渠道检测 ===")
    print(f"当前渠道: {service.get_channel_names()}")
    print(f"渠道列表: {service.get_available_channels()}")
    print(f"服务可用: {service.is_available()}")

    # 生成日报
    print("\n=== 生成日报测试 ===")
    report = service.generate_daily_report(test_results)
    print(report)

    # 保存到文件
    print("\n=== 保存日报 ===")
    filepath = service.save_report_to_file(report)
    print(f"保存成功: {filepath}")

    # 推送测试
    if service.is_available():
        print(f"\n=== 推送测试（{service.get_channel_names()}）===")
        success = service.send(report)
        print(f"推送结果: {'成功' if success else '失败'}")
    else:
        print("\n通知渠道未配置，跳过推送测试")
