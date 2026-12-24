"""Telegram-independent alert rendering and message splitting."""

from __future__ import annotations

from datetime import timedelta, timezone
import html

from telegram_alert_bus.models import Alert, AlertStatus, LinkSpec, MachineConfig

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
        text, _ = self.format_with_mode(alert, config)
        return text

    def format_with_mode(self, alert: Alert, config: MachineConfig) -> tuple[str, str | None]:
        body = alert.message
        parse_mode: str | None = None
        if alert.links:
            body = _render_html_links(body, alert.links)
            parse_mode = "HTML"

        if alert.compact:
            return body, parse_mode

        icon = STATUS_ICONS[alert.status]
        timestamp = alert.observed_at.astimezone(MOSCOW_TIMEZONE).strftime("%H:%M %d.%m.%Y")
        header = f"{icon} {alert.monitor_id} · {config.device}\n{timestamp}\n\n"
        if parse_mode == "HTML":
            header = html.escape(header, quote=False)
        return f"{header}{body}", parse_mode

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


def _render_html_links(text: str, links: tuple[LinkSpec, ...]) -> str:
    """Escape plain text for Telegram HTML and replace exact label occurrences with safe <a> tags."""
    escaped = html.escape(text, quote=False)
    for link in links:
        escaped_label = html.escape(link.label, quote=False)
        escaped_url = html.escape(link.url, quote=True)
        anchor = f'<a href="{escaped_url}">{escaped_label}</a>'
        escaped = escaped.replace(escaped_label, anchor)
    return escaped
