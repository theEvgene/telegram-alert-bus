"""Telegram-independent alert rendering and message splitting."""

from __future__ import annotations

import html
import re
from datetime import timedelta, timezone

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

    def format_parts(
        self, alert: Alert, config: MachineConfig, limit: int = TELEGRAM_TEXT_LIMIT - 16
    ) -> tuple[list[str], str | None]:
        """Split plain text before rendering HTML links so entities are never torn."""
        parse_mode: str | None = "HTML" if alert.links else None
        plain_text = alert.message
        if not alert.compact:
            icon = STATUS_ICONS[alert.status]
            timestamp = alert.observed_at.astimezone(MOSCOW_TIMEZONE).strftime("%H:%M %d.%m.%Y")
            header = f"{icon} {alert.monitor_id} · {config.device}\n{timestamp}\n\n"
            plain_text = f"{header}{alert.message}"

        if parse_mode == "HTML":
            spans = _match_link_spans(plain_text, alert.links)
            plain_parts = self.split(plain_text, limit=limit, protected_spans=spans)
            return [_render_html_links(part, alert.links) for part in plain_parts], parse_mode
        return self.split(plain_text, limit=limit), parse_mode

    def split(
        self,
        text: str,
        limit: int = TELEGRAM_TEXT_LIMIT,
        *,
        protected_spans: tuple[tuple[int, int], ...] = (),
    ) -> list[str]:
        if limit < 32:
            raise ValueError("Message limit is too small")
        if len(text) <= limit:
            return [text]

        parts: list[str] = []
        offset = 0
        text_len = len(text)
        while offset < text_len:
            if text_len - offset <= limit:
                parts.append(text[offset:])
                break
            window_end = offset + limit
            split_at = text.rfind("\n", offset, window_end + 1)
            if split_at < offset + limit // 2:
                split_at = text.rfind(" ", offset, window_end + 1)
            if split_at < offset + limit // 2 or split_at == offset:
                split_at = window_end
            for span_start, span_end in protected_spans:
                if span_start < split_at < span_end and span_start > offset:
                    split_at = span_start
                    break
            parts.append(text[offset:split_at])
            offset = split_at
        return parts


def _match_link_spans(text: str, links: tuple[LinkSpec, ...]) -> tuple[tuple[int, int], ...]:
    if not links:
        return ()
    seen: list[str] = []
    for link in links:
        if link.label not in seen:
            seen.append(link.label)
    pattern = re.compile("|".join(re.escape(label) for label in seen))
    return tuple((m.start(), m.end()) for m in pattern.finditer(text))


def _render_html_links(text: str, links: tuple[LinkSpec, ...]) -> str:
    """Escape plain text for Telegram HTML and replace labels in a single pass."""
    if not links:
        return html.escape(text, quote=False)

    label_to_anchor: dict[str, str] = {}
    for link in links:
        if link.label not in label_to_anchor:
            escaped_label = html.escape(link.label, quote=False)
            escaped_url = html.escape(link.url, quote=True)
            label_to_anchor[link.label] = f'<a href="{escaped_url}">{escaped_label}</a>'

    pattern = re.compile("|".join(re.escape(label) for label in label_to_anchor))
    out: list[str] = []
    last_end = 0
    for match in pattern.finditer(text):
        if match.start() > last_end:
            out.append(html.escape(text[last_end : match.start()], quote=False))
        out.append(label_to_anchor[match.group(0)])
        last_end = match.end()
    if last_end < len(text):
        out.append(html.escape(text[last_end:], quote=False))
    return "".join(out)
