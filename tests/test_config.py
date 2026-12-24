import json
from pathlib import Path

import pytest

from telegram_alert_bus.config import ConfigRepository
from telegram_alert_bus.errors import ConfigurationError
from telegram_alert_bus.models import MachineConfig


def test_config_round_trip(tmp_path: Path) -> None:
    repository = ConfigRepository(tmp_path / "nested" / "config.json")
    expected = MachineConfig(device="home-pc", chat_id="123456")

    repository.save(expected)

    assert repository.load() == expected


def test_config_does_not_contain_token(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    ConfigRepository(path).save(MachineConfig(device="home-pc", chat_id="123456"))

    assert json.loads(path.read_text(encoding="utf-8")) == {
        "device": "home-pc",
        "chat_id": "123456",
    }


def test_missing_config_has_setup_hint(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="configure"):
        ConfigRepository(tmp_path / "missing.json").load()


def test_config_rejects_accidentally_stored_token(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(
        '{"device":"home-pc","chat_id":"123","bot_token":"must-not-be-here"}',
        encoding="utf-8",
    )

    with pytest.raises(ConfigurationError, match="Unknown configuration fields are not allowed"):
        ConfigRepository(path).load()
