"""Bot token storage backed by the operating system keyring."""

from __future__ import annotations

from typing import Protocol

import keyring
from keyring.errors import KeyringError

from telegram_alert_bus.errors import SecretStorageError

SERVICE_NAME = "telegram-alert-bus"
TOKEN_KEY = "telegram-bot-token"


class SecretStore(Protocol):
    def get_bot_token(self) -> str: ...

    def set_bot_token(self, token: str) -> None: ...


class SystemKeyringSecretStore:
    def get_bot_token(self) -> str:
        try:
            token = keyring.get_password(SERVICE_NAME, TOKEN_KEY)
        except KeyringError as exc:
            raise SecretStorageError(f"Cannot read bot token from system keyring: {exc}") from exc
        if not token:
            raise SecretStorageError(
                "Bot token is not configured. Run 'telegram-alert configure'."
            )
        return token

    def set_bot_token(self, token: str) -> None:
        token = token.strip()
        if not token:
            raise SecretStorageError("Bot token must not be empty")
        try:
            keyring.set_password(SERVICE_NAME, TOKEN_KEY, token)
        except KeyringError as exc:
            raise SecretStorageError(f"Cannot save bot token to system keyring: {exc}") from exc

