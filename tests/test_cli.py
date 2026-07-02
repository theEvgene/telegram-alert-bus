import pytest

from telegram_alert_bus import cli
from telegram_alert_bus.errors import SecretStorageError


class WriteMustNotHappen:
    def save(self, value) -> None:
        pytest.fail("Configuration was changed before token validation")

    def set_bot_token(self, value) -> None:
        pytest.fail("Token was changed before token validation")


def test_invalid_token_does_not_change_configuration(monkeypatch) -> None:
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: "\x16")
    monkeypatch.setattr(cli, "ConfigRepository", lambda: WriteMustNotHappen())
    monkeypatch.setattr(cli, "SystemKeyringSecretStore", lambda: WriteMustNotHappen())

    with pytest.raises(SecretStorageError, match="control character"):
        cli._configure("home-pc", "123456789")


def test_send_parser_accepts_explicit_bot_token() -> None:
    args = cli.build_parser().parse_args(
        ["send", "--file", "alert.json", "--bot-token", "123:token"]
    )

    assert args.bot_token == "123:token"
