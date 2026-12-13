# -*- coding: utf-8 -*-
"""
EventMonitor — lightweight event-driven alert system.

Monitors a set of stocks for threshold events and triggers
notifications when conditions are met.  Designed to run as a
background task managed by the Web application's alert monitor.

Currently supported runtime events:
- Price change percentage threshold (up / down)

Usage::

    from ai_stock.agent.events import EventMonitor, PriceChangeAlert
    monitor = EventMonitor()
    monitor.add_alert(PriceChangeAlert(stock_code="600519", direction="up", change_pct=3.0))
    triggered = await monitor.check_all()
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)


class AlertType(str, Enum):
    PRICE_CHANGE_PERCENT = "price_change_percent"


class AlertStatus(str, Enum):
    ACTIVE = "active"
    TRIGGERED = "triggered"
    EXPIRED = "expired"
    DISMISSED = "dismissed"


_RUNTIME_SUPPORTED_ALERT_TYPES = frozenset(
    {
        AlertType.PRICE_CHANGE_PERCENT,
    }
)


def _supported_alert_type_names() -> str:
    return ", ".join(sorted(alert_type.value for alert_type in _RUNTIME_SUPPORTED_ALERT_TYPES))


def _ensure_runtime_supported_alert_type(alert_type: AlertType) -> None:
    if alert_type not in _RUNTIME_SUPPORTED_ALERT_TYPES:
        raise ValueError(
            f"unsupported alert_type for current EventMonitor runtime: {alert_type.value} "
            f"(supported: {_supported_alert_type_names()})"
        )


def _read_quote_float(quote: Any, *field_names: str) -> Optional[float]:
    """Read a numeric field from quote objects or dict-like payloads."""
    if quote is None:
        return None

    for field_name in field_names:
        if isinstance(quote, dict):
            raw_value = quote.get(field_name)
        else:
            raw_value = getattr(quote, field_name, None)

        if raw_value is None and hasattr(quote, "to_dict"):
            try:
                raw_value = quote.to_dict().get(field_name)
            except Exception:
                raw_value = None

        if raw_value is None:
            continue

        if isinstance(raw_value, str):
            raw_value = raw_value.strip().replace(",", "")
            if raw_value.endswith("%"):
                raw_value = raw_value[:-1].strip()
            if not raw_value:
                continue

        try:
            return float(raw_value)
        except TypeError, ValueError:
            continue

    return None


@dataclass
class AlertRule:
    """Base alert rule definition."""

    stock_code: str
    alert_type: AlertType
    description: str = ""
    status: AlertStatus = AlertStatus.ACTIVE
    created_at: float = field(default_factory=time.time)
    triggered_at: Optional[float] = None
    ttl_hours: float = 24.0  # auto-expire after this many hours
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PriceChangeAlert(AlertRule):
    """Alert when intraday price change crosses a percentage threshold."""

    alert_type: AlertType = AlertType.PRICE_CHANGE_PERCENT
    direction: str = "up"  # "up" or "down"
    change_pct: float = 3.0

    def __post_init__(self):
        if not self.description:
            self.description = f"{self.stock_code} change {self.direction} {self.change_pct}%"


@dataclass
class TriggeredAlert:
    """An alert that was triggered, ready for notification."""

    rule: AlertRule
    triggered_at: float = field(default_factory=time.time)
    current_value: Any = None
    message: str = ""


class EventMonitor:
    """Monitor stocks for event-driven alerts.

    This class manages a list of :class:`AlertRule` objects and checks
    them against current market data.  Triggered alerts are collected
    and can be forwarded to the notification system.
    """

    def __init__(self):
        self.rules: List[AlertRule] = []
        self._callbacks: List[Callable[[TriggeredAlert], None]] = []

    def add_alert(self, rule: AlertRule) -> None:
        """Register a new alert rule."""
        _ensure_runtime_supported_alert_type(rule.alert_type)
        self.rules.append(rule)
        logger.info("[EventMonitor] Added alert: %s", rule.description)

    def remove_expired(self) -> int:
        """Remove alerts that have expired based on TTL.

        Returns:
            Number of expired alerts removed.
        """
        now = time.time()
        before = len(self.rules)
        self.rules = [
            r
            for r in self.rules
            if r.status != AlertStatus.EXPIRED and (now - r.created_at) < r.ttl_hours * 3600
        ]
        removed = before - len(self.rules)
        if removed:
            logger.info("[EventMonitor] Removed %d expired alerts", removed)
        return removed

    def on_trigger(self, callback: Callable[[TriggeredAlert], None]) -> None:
        """Register a callback for when an alert triggers."""
        self._callbacks.append(callback)

    async def check_all(self) -> List[TriggeredAlert]:
        """Check all active rules against current market data.

        Returns:
            List of triggered alerts.
        """
        self.remove_expired()
        triggered: List[TriggeredAlert] = []

        for rule in self.rules:
            if rule.status != AlertStatus.ACTIVE:
                continue

            try:
                result = await self._check_rule(rule)
                if result:
                    triggered.append(result)
                    rule.status = AlertStatus.TRIGGERED
                    rule.triggered_at = time.time()
                    # Notify callbacks (offload slow/sync ones to thread)
                    for cb in self._callbacks:
                        try:
                            if asyncio.iscoroutinefunction(cb):
                                await cb(result)
                            else:
                                await asyncio.to_thread(cb, result)
                        except Exception as exc:
                            logger.warning("[EventMonitor] Callback error: %s", exc)
            except Exception as exc:
                logger.debug("[EventMonitor] Check failed for %s: %s", rule.description, exc)

        return triggered

    async def _check_rule(self, rule: AlertRule) -> Optional[TriggeredAlert]:
        """Check a single rule.  Returns TriggeredAlert if condition met."""
        if isinstance(rule, PriceChangeAlert):
            return await self._check_price_change(rule)
        raise ValueError(f"unsupported runtime rule: {type(rule).__name__}")

    def _fetch_realtime_quote(self, stock_code: str) -> Any:
        from ai_stock.stock_data import DataFetcherManager

        return DataFetcherManager().get_realtime_quote(stock_code)

    async def _get_realtime_quote(self, stock_code: str) -> Any:
        return await asyncio.to_thread(self._fetch_realtime_quote, stock_code)

    async def _check_price_change(self, rule: PriceChangeAlert) -> Optional[TriggeredAlert]:
        """Check price-change percentage alert against realtime quote."""
        try:
            quote = await self._get_realtime_quote(rule.stock_code)
            if quote is None:
                return None

            current_change_pct = _read_quote_float(
                quote,
                "change_pct",
                "change_percent",
                "pct_chg",
                "change_rate",
            )
            if current_change_pct is None:
                return None

            threshold = abs(float(rule.change_pct))
            direction = rule.direction.lower()
            triggered = False
            if direction == "up" and current_change_pct >= threshold:
                triggered = True
            elif direction == "down" and current_change_pct <= -threshold:
                triggered = True

            if triggered:
                return TriggeredAlert(
                    rule=rule,
                    current_value=current_change_pct,
                    message=f"🔔 {rule.stock_code} change {direction} {threshold:.2f}%: "
                    f"current = {current_change_pct:+.2f}%",
                )
        except Exception as exc:
            logger.debug("[EventMonitor] _check_price_change error: %s", exc)
        return None

def validate_event_alert_rule(rule: Dict[str, Any]) -> None:
    """Validate one serialized EventMonitor rule."""
    if not isinstance(rule, dict):
        raise ValueError("Event alert rule must be an object")

    stock_code = str(rule.get("stock_code") or "").strip()
    if not stock_code:
        raise ValueError("stock_code is required")

    try:
        alert_type = AlertType(rule.get("alert_type", ""))
    except ValueError as exc:
        raise ValueError(f"invalid alert_type: {rule.get('alert_type')}") from exc
    _ensure_runtime_supported_alert_type(alert_type)

    status = rule.get("status")
    if status is not None:
        try:
            AlertStatus(status)
        except ValueError as exc:
            raise ValueError(f"invalid status: {status}") from exc

    ttl_hours = rule.get("ttl_hours")
    if ttl_hours is not None:
        try:
            ttl_value = float(ttl_hours)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"invalid ttl_hours: {ttl_hours}") from exc
        if ttl_value <= 0:
            raise ValueError("ttl_hours must be > 0")

    if alert_type == AlertType.PRICE_CHANGE_PERCENT:
        direction = str(rule.get("direction", "up")).lower()
        if direction not in {"up", "down"}:
            raise ValueError(f"invalid direction: {direction}")
        try:
            change_pct = float(rule.get("change_pct"))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"invalid change_pct: {rule.get('change_pct')}") from exc
        if not math.isfinite(change_pct) or change_pct <= 0:
            raise ValueError("change_pct must be finite and > 0")
