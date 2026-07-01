"""Telegram-independent alert rendering and message splitting."""

from __future__ import annotations

from datetime import timedelta, timezone

from telegram_alert_bus.models import Alert, AlertStatus, MachineConfig

TELEGRAM_TEXT_LIMIT = 4096
MOSCOW_TIMEZONE = timezone(timedelta(hours=3), name="MSK")

STATUS_ICONS = {
    AlertStatus.INFO: "ℹ️",
    AlertStatus.SUCCESS: "🟢",
    AlertStatus.WARNING: "🟠",
    AlertStatus.ERROR: "🔴",
}


class PlainTextFormatter:
    def format(self, alert: Alert, config: MachineConfig) -> str:
        icon = STATUS_ICONS[alert.status]
        timestamp = alert.observed_at.astimezone(MOSCOW_TIMEZONE).strftime("%H:%M %d.%m.%Y")
        return (
            f"{icon} {alert.monitor_id} · {config.device}\n"
            f"{timestamp}\n\n"
            f"{alert.message}"
        )

    def split(self, text: str, limit: int = TELEGRAM_TEXT_LIMIT) -> list[str]:
        if limit < 32:
            raise ValueError("Message limit is too small")
        if len(text) <= limit:
            return [text]

        parts: list[str] = []
        remaining = text
        while remaining:
            if len(remaining) <= limit:
                parts.append(remaining)
                break
            split_at = remaining.rfind("\n", 0, limit + 1)
            if split_at < limit // 2:
                split_at = remaining.rfind(" ", 0, limit + 1)
            if split_at < limit // 2:
                split_at = limit
            parts.append(remaining[:split_at].rstrip())
            remaining = remaining[split_at:].lstrip()
        return parts
