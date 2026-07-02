"""Application service coordinating configuration, formatting and transport."""

from __future__ import annotations

from collections.abc import Callable

from telegram_alert_bus.config import ConfigRepository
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

    def send(self, alert: Alert, *, bot_token: str | None = None) -> int:
        config = self._config_repository.load()
        resolved_bot_token = (
            bot_token if bot_token is not None else self._secret_store.get_bot_token()
        )
        resolved_bot_token = validate_bot_token(resolved_bot_token)
        client = self._client_factory(resolved_bot_token)

        text = self._formatter.format(alert, config)
        # Reserve enough room for a multipart prefix such as "[12/12] ".
        parts = self._formatter.split(text, limit=TELEGRAM_TEXT_LIMIT - 16)
        for index, part in enumerate(parts, start=1):
            if len(parts) > 1:
                prefix = f"[{index}/{len(parts)}] "
                part = prefix + part
            client.send_text(config.chat_id, part)
        return len(parts)
