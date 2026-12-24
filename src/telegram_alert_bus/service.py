"""Application service coordinating configuration, formatting and transport."""

from __future__ import annotations

from collections.abc import Callable

from telegram_alert_bus.config import ConfigRepository
from telegram_alert_bus.errors import TelegramPermanentError
from telegram_alert_bus.formatter import TELEGRAM_TEXT_LIMIT, PlainTextFormatter
from telegram_alert_bus.models import Alert
from telegram_alert_bus.secrets import (
    SecretStore,
    SystemKeyringSecretStore,
    validate_bot_token,
)
from telegram_alert_bus.telegram import TelegramClient


class AlertSender:
    def __init__(
        self,
        config_repository: ConfigRepository | None = None,
        secret_store: SecretStore | None = None,
        formatter: PlainTextFormatter | None = None,
        client_factory: Callable[[str], TelegramClient] = TelegramClient,
    ) -> None:
        self._config_repository = config_repository or ConfigRepository()
        self._secret_store = secret_store or SystemKeyringSecretStore()
        self._formatter = formatter or PlainTextFormatter()
        self._client_factory = client_factory

    def prepare_parts(self, alert: Alert) -> tuple[str, list[str], str | None]:
        """Load config and render/split alert parts without sending."""
        config = self._config_repository.load()
        limit = TELEGRAM_TEXT_LIMIT - 16
        fmt_type = type(self._formatter)
        fmt_format = getattr(fmt_type, "format", None)
        fmt_with_mode = getattr(fmt_type, "format_with_mode", None)
        fmt_parts = getattr(fmt_type, "format_parts", None)
        overrides_format_only = (
            fmt_format is not PlainTextFormatter.format
            and fmt_with_mode in (None, PlainTextFormatter.format_with_mode)
            and fmt_parts in (None, PlainTextFormatter.format_parts)
        )
        overrides_with_mode = (
            fmt_with_mode is not None
            and fmt_with_mode is not PlainTextFormatter.format_with_mode
            and fmt_parts in (None, PlainTextFormatter.format_parts)
        )
        if overrides_format_only:
            text, parse_mode = self._formatter.format(alert, config), None
            parts = self._formatter.split(text, limit=limit)
        elif not overrides_with_mode and hasattr(self._formatter, "format_parts"):
            parts, parse_mode = self._formatter.format_parts(alert, config, limit=limit)
        elif hasattr(self._formatter, "format_with_mode"):
            text, parse_mode = self._formatter.format_with_mode(alert, config)
            parts = self._formatter.split(text, limit=limit)
        else:
            text, parse_mode = self._formatter.format(alert, config), None
            parts = self._formatter.split(text, limit=limit)
        return config.chat_id, parts, parse_mode

    def send(self, alert: Alert, *, bot_token: str | None = None) -> int:
        resolved_bot_token = (
            bot_token if bot_token is not None else self._secret_store.get_bot_token()
        )
        resolved_bot_token = validate_bot_token(resolved_bot_token)
        chat_id, parts, parse_mode = self.prepare_parts(alert)
        client = self._client_factory(resolved_bot_token)

        reply_to_message_id: int | None = None
        for index, part in enumerate(parts, start=1):
            if len(parts) > 1:
                prefix = f"[{index}/{len(parts)}] "
                part = prefix + part
            kwargs: dict[str, object] = {}
            if parse_mode is not None:
                kwargs["parse_mode"] = parse_mode
            if reply_to_message_id is not None:
                kwargs["reply_to_message_id"] = reply_to_message_id
            sent_id = client.send_text(chat_id, part, **kwargs)
            if (
                len(parts) > 1
                and index < len(parts)
                and (isinstance(sent_id, bool) or not isinstance(sent_id, int) or sent_id <= 0)
            ):
                raise TelegramPermanentError(
                    f"Telegram did not return a valid message_id for chunk {index}/{len(parts)}"
                )
            reply_to_message_id = sent_id
        return len(parts)
