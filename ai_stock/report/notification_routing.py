# -*- coding: utf-8 -*-
"""Notification channel value helpers.

This module intentionally works with plain strings only. Importing
``NotificationChannel`` here would create a dependency cycle with the runtime
notification service.
"""

from __future__ import annotations

from typing import Iterable, List, Tuple

ROUTABLE_NOTIFICATION_CHANNELS: Tuple[str, ...] = ("email",)
ROUTABLE_NOTIFICATION_CHANNEL_SET = frozenset(ROUTABLE_NOTIFICATION_CHANNELS)
KNOWN_NOTIFICATION_ROUTE_TYPES = frozenset({"report", "alert"})


def parse_notification_route_channels(raw_value: object) -> List[str]:
    """Parse comma-separated notification channel strings without dropping invalid tokens."""
    if raw_value is None:
        return []
    if isinstance(raw_value, str):
        items: Iterable[object] = raw_value.split(",")
    elif isinstance(raw_value, (list, tuple, set)):
        items = raw_value
    else:
        items = [raw_value]

    channels: List[str] = []
    for item in items:
        token = str(item).strip().lower()
        if token:
            channels.append(token)
    return channels


def split_notification_route_channels(channels: Iterable[object]) -> Tuple[List[str], List[str]]:
    """Return unique valid and invalid notification channels while preserving input order."""
    valid: List[str] = []
    invalid: List[str] = []
    seen_valid = set()
    seen_invalid = set()

    for channel in parse_notification_route_channels(channels):
        if channel in ROUTABLE_NOTIFICATION_CHANNEL_SET:
            if channel not in seen_valid:
                valid.append(channel)
                seen_valid.add(channel)
        elif channel not in seen_invalid:
            invalid.append(channel)
            seen_invalid.add(channel)
    return valid, invalid
