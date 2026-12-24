"""Command-line adapter for configuration and one-shot alert delivery."""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from pathlib import Path
from typing import TextIO

from telegram_alert_bus.config import ConfigRepository
from telegram_alert_bus.errors import (
    EXIT_CONFIGURATION,
    EXIT_INTERNAL,
    EXIT_INVALID_INPUT,
    EXIT_OK,
    EXIT_TELEGRAM_PERMANENT,
    EXIT_TELEGRAM_TEMPORARY,
    ConfigurationError,
    SecretStorageError,
    TelegramPermanentError,
    TelegramTemporaryError,
    ValidationError,
)
from telegram_alert_bus.models import Alert, MachineConfig
from telegram_alert_bus.secrets import SystemKeyringSecretStore, validate_bot_token
from telegram_alert_bus.service import AlertSender


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="telegram-alert")
    subparsers = parser.add_subparsers(dest="command", required=True)

    configure = subparsers.add_parser("configure", help="Configure this device")
    configure.add_argument("--device", required=True, help="Device label shown in alerts")
    configure.add_argument("--chat-id", required=True, help="Telegram destination chat ID")

    send = subparsers.add_parser("send", help="Read one JSON alert and send it")
    send.add_argument(
        "--file",
        type=Path,
        help="Read alert JSON from this file instead of standard input",
    )
    send.add_argument(
        "--bot-token",
        metavar="TOKEN",
        help="Use this Telegram bot token instead of the system keyring value",
    )
    send.add_argument(
        "--compact",
        action="store_true",
        help="Send headerless message and allow optional links array in stdin JSON",
    )

    subparsers.add_parser("show-config", help="Show non-secret device configuration")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "configure":
            return _configure(args.device, args.chat_id)
        if args.command == "show-config":
            return _show_config()
        if args.command == "send":
            return _send(args.file, args.bot_token, compact=args.compact)
    except ValidationError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return EXIT_INVALID_INPUT
    except (ConfigurationError, SecretStorageError) as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return EXIT_CONFIGURATION
    except TelegramPermanentError as exc:
        print(f"Telegram rejected the alert: {exc}", file=sys.stderr)
        return EXIT_TELEGRAM_PERMANENT
    except TelegramTemporaryError as exc:
        print(f"Telegram is temporarily unavailable: {exc}", file=sys.stderr)
        return EXIT_TELEGRAM_TEMPORARY
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Cannot read alert JSON: {exc}", file=sys.stderr)
        return EXIT_INVALID_INPUT
    except Exception as exc:  # Defensive CLI boundary; never expose secrets.
        print(f"Unexpected sender error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_INTERNAL
    return EXIT_INTERNAL


def _configure(device: str, chat_id: str) -> int:
    config = MachineConfig.from_dict({"device": device, "chat_id": chat_id})
    print(
        "Paste the token with right-click or Shift+Insert. "
        "In some Windows consoles Ctrl+V is captured as a control character."
    )
    token = getpass.getpass("Telegram bot token (stored in the system keyring): ")
    token = validate_bot_token(token)
    ConfigRepository().save(config)
    SystemKeyringSecretStore().set_bot_token(token)
    print("Device configuration and bot token saved.")
    return EXIT_OK


def _show_config() -> int:
    repository = ConfigRepository()
    config = repository.load()
    print(json.dumps(config.to_dict(), ensure_ascii=False, indent=2))
    print(f"Config path: {repository.path}", file=sys.stderr)
    return EXIT_OK


def _send(path: Path | None, bot_token: str | None = None, *, compact: bool = False) -> int:
    stream: TextIO
    if path is None:
        if sys.stdin.isatty():
            raise ValidationError("Pass JSON through standard input or use --file")
        stream = sys.stdin
        payload = json.load(stream)
    else:
        with path.open(encoding="utf-8") as file:
            payload = json.load(file)

    alert = Alert.from_dict(payload, compact=compact)
    part_count = AlertSender().send(alert, bot_token=bot_token)
    print(f"Alert sent successfully ({part_count} Telegram message(s)).")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
