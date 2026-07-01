"""Machine-local, non-secret configuration storage."""

from __future__ import annotations

import json
import os
from pathlib import Path

from telegram_alert_bus.errors import ConfigurationError, ValidationError
from telegram_alert_bus.models import MachineConfig

APP_NAME = "telegram-alert-bus"


def default_config_path() -> Path:
    override = os.environ.get("TELEGRAM_ALERT_CONFIG")
    if override:
        return Path(override).expanduser()

    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / APP_NAME / "config.json"


class ConfigRepository:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_config_path()

    def load(self) -> MachineConfig:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return MachineConfig.from_dict(raw)
        except FileNotFoundError as exc:
            raise ConfigurationError(
                f"Configuration not found at {self.path}. Run 'telegram-alert configure'."
            ) from exc
        except json.JSONDecodeError as exc:
            raise ConfigurationError(f"Invalid JSON in configuration: {self.path}") from exc
        except ValidationError as exc:
            raise ConfigurationError(f"Invalid configuration: {exc}") from exc
        except OSError as exc:
            raise ConfigurationError(f"Cannot read configuration: {exc}") from exc

    def save(self, config: MachineConfig) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(config.to_dict(), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            temporary.replace(self.path)
        except OSError as exc:
            raise ConfigurationError(f"Cannot write configuration: {exc}") from exc

