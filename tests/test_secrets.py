import pytest

from telegram_alert_bus.errors import SecretStorageError
from telegram_alert_bus.secrets import (
    SystemKeyringSecretStore,
    validate_bot_token,
)

VALID_TOKEN = "123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghi"


def test_valid_bot_token_is_accepted() -> None:
    assert validate_bot_token(f"  {VALID_TOKEN}\n") == VALID_TOKEN


def test_ctrl_v_character_is_rejected_with_paste_hint() -> None:
    with pytest.raises(SecretStorageError, match="right-click"):
        validate_bot_token("\x16")


def test_invalid_token_already_in_keyring_is_rejected(monkeypatch) -> None:
    monkeypatch.setattr("telegram_alert_bus.secrets.keyring.get_password", lambda *_: "\x16")

    with pytest.raises(SecretStorageError, match="control character"):
        SystemKeyringSecretStore().get_bot_token()


@pytest.mark.parametrize(
    "token",
    [
        "not-a-token",
        "123456789:too-short",
        "bot123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "123456789:invalid value with spaces",
    ],
)
def test_invalid_bot_token_format_is_rejected(token: str) -> None:
    with pytest.raises(SecretStorageError, match="invalid format"):
        validate_bot_token(token)
