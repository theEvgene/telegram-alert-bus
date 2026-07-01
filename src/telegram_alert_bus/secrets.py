"""Bot token storage backed by the operating system keyring."""

from __future__ import annotations

import re
from typing import Protocol

import keyring
from keyring.errors import KeyringError

from telegram_alert_bus.errors import SecretStorageError

SERVICE_NAME = "telegram-alert-bus"
TOKEN_KEY = "telegram-bot-token"
BOT_TOKEN_PATTERN = re.compile(r"^[0-9]+:[A-Za-z0-9_-]{20,}$")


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
        return validate_bot_token(token)

    def set_bot_token(self, token: str) -> None:
        token = validate_bot_token(token)
        try:
            keyring.set_password(SERVICE_NAME, TOKEN_KEY, token)
        except KeyringError as exc:
            raise SecretStorageError(f"Cannot save bot token to system keyring: {exc}") from exc


def validate_bot_token(token: str) -> str:
    """Validate and normalize a Telegram bot token before it reaches storage or a URL."""
    token = token.strip()
    if not token:
        raise SecretStorageError("Bot token must not be empty")
    if any(ord(character) < 32 or ord(character) == 127 for character in token):
        raise SecretStorageError(
            "Bot token contains a control character. On Windows, paste it with right-click "
            "or Shift+Insert instead of Ctrl+V."
        )
    if not BOT_TOKEN_PATTERN.fullmatch(token):
        raise SecretStorageError(
            "Bot token has an invalid format. Expected a value like '123456789:AA...'."
        )
    return token
