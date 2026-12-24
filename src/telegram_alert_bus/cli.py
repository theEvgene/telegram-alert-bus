"""Command-line adapter for configuration and one-shot alert delivery."""

from __future__ import annotations

import argparse
import getpass
import json
import re
import sys
from pathlib import Path
from typing import NoReturn, TextIO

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

_TOKEN_RE = re.compile(r"(?<!\d)(?:bot)?\d+(?::[A-Za-z0-9_-]+)+")


class _ArgparseError(Exception):
    """Raised by _CliArgumentParser instead of calling sys.exit(2)."""


class _CliArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _ArgparseError(message)


class _HelpJsonExit(Exception):
    """Raised when --help-json is triggered during argument parsing."""

    def __init__(self, command: str | None = None) -> None:
        super().__init__(command or "")
        self.command = command


def _make_help_json_action(command: str | None) -> type[argparse.Action]:
    class _HelpJsonAction(argparse.Action):
        def __init__(self, option_strings: list[str], dest: str, **kwargs: object) -> None:
            super().__init__(option_strings, dest, nargs=0, default=argparse.SUPPRESS, **kwargs)

        def __call__(
            self,
            parser: argparse.ArgumentParser,
            namespace: argparse.Namespace,
            values: object,
            option_string: str | None = None,
        ) -> None:
            raise _HelpJsonExit(command)

    return _HelpJsonAction


def build_parser() -> argparse.ArgumentParser:
    parser = _CliArgumentParser(
        prog="telegram-alert",
        description="One-shot Telegram alert bus CLI",
    )
    parser.add_argument(
        "--help-json",
        action=_make_help_json_action(None),
        help="Print machine-readable CLI schema as JSON and exit",
    )
    subparsers = parser.add_subparsers(
        dest="command", required=False, parser_class=_CliArgumentParser
    )

    configure = subparsers.add_parser("configure", help="Configure this device")
    configure.add_argument("--device", required=True, help="Device label shown in alerts")
    configure.add_argument("--chat-id", required=True, help="Telegram destination chat ID")
    configure.add_argument(
        "--help-json",
        action=_make_help_json_action("configure"),
        help="Print machine-readable schema for configure",
    )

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
    send.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate configuration, secret presence, and alert JSON without sending to Telegram",
    )
    send.add_argument(
        "--json",
        action="store_true",
        help="Emit structured JSON output on stdout/stderr",
    )
    send.add_argument(
        "--help-json",
        action=_make_help_json_action("send"),
        help="Print machine-readable schema for send",
    )

    show_cfg = subparsers.add_parser("show-config", help="Show non-secret device configuration")
    show_cfg.add_argument("--json", action="store_true", help="Emit structured JSON output")
    show_cfg.add_argument(
        "--help-json",
        action=_make_help_json_action("show-config"),
        help="Print machine-readable schema for show-config",
    )
    return parser


def _parser_to_help_json(
    parser: argparse.ArgumentParser, command: str | None = None
) -> dict[str, object]:
    """Build single-source machine-readable help from argparse parser."""
    intents = {
        "configure": "Persist device label, chat_id, and keyring bot token",
        "send": "Validate and deliver one JSON alert (supports --compact, --dry-run, --json)",
        "show-config": "Inspect non-secret persisted device configuration",
    }
    subparsers_action = next(
        (a for a in parser._actions if isinstance(a, argparse._SubParsersAction)),
        None,
    )
    if command and subparsers_action and command in subparsers_action.choices:
        sub = subparsers_action.choices[command]
        return {
            "schema": "telegram-alert-help/1",
            "command": command,
            "intent": intents.get(command, ""),
            "options": [
                {
                    "flags": list(a.option_strings),
                    "dest": a.dest,
                    "required": bool(getattr(a, "required", False)),
                    "help": a.help or "",
                }
                for a in sub._actions
                if a.option_strings and a.dest != "help"
            ],
        }
    commands = {}
    if subparsers_action:
        for name, sub in subparsers_action.choices.items():
            commands[name] = {
                "intent": intents.get(name, ""),
                "options": [
                    list(a.option_strings)
                    for a in sub._actions
                    if a.option_strings and a.dest != "help"
                ],
            }
    return {
        "schema": "telegram-alert-help/1",
        "prog": parser.prog,
        "description": parser.description or "",
        "commands": commands,
        "exit_codes": {
            str(EXIT_OK): "ok",
            str(EXIT_INVALID_INPUT): "invalid_input",
            str(EXIT_CONFIGURATION): "configuration_error",
            str(EXIT_TELEGRAM_PERMANENT): "telegram_permanent_error",
            str(EXIT_TELEGRAM_TEMPORARY): "telegram_temporary_error",
            str(EXIT_INTERNAL): "internal_error",
        },
    }


def _redact_tokens(message: str, bot_token: str | None = None) -> str:
    spans: list[tuple[int, int]] = [(m.start(), m.end()) for m in _TOKEN_RE.finditer(message)]
    if bot_token:
        start = 0
        while True:
            idx = message.find(bot_token, start)
            if idx == -1:
                break
            spans.append((idx, idx + len(bot_token)))
            start = idx + 1
    if not spans:
        return message
    spans.sort()
    merged: list[tuple[int, int]] = [spans[0]]
    for s, e in spans[1:]:
        prev_s, prev_e = merged[-1]
        if s <= prev_e:
            merged[-1] = (prev_s, max(prev_e, e))
        else:
            merged.append((s, e))
    out: list[str] = []
    last = 0
    for s, e in merged:
        out.append(message[last:s])
        out.append("<REDACTED>")
        last = e
    out.append(message[last:])
    return "".join(out)


def _emit_error(
    exc: Exception,
    *,
    code: str,
    recovery: str,
    as_json: bool,
    bot_token: str | None = None,
) -> None:
    safe_msg = _redact_tokens(str(exc), bot_token=bot_token)
    if as_json:
        print(
            json.dumps(
                {"ok": False, "error_code": code, "message": safe_msg, "recovery": recovery},
                ensure_ascii=True,
            ),
            file=sys.stderr,
        )
    else:
        print(f"{code}: {safe_msg} (recovery: {recovery})", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    raw_argv = argv if argv is not None else sys.argv[1:]
    as_json = "--json" in raw_argv
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except _HelpJsonExit as help_exc:
        print(
            json.dumps(_parser_to_help_json(parser, help_exc.command), ensure_ascii=True, indent=2)
        )
        return EXIT_OK
    except _ArgparseError:
        _emit_error(
            ValidationError("Invalid command-line arguments"),
            code="invalid_input",
            recovery="Run with --help or --help-json for valid options",
            as_json=as_json,
        )
        return EXIT_INVALID_INPUT

    if args.command is None:
        parser.print_help()
        return EXIT_INVALID_INPUT

    as_json = bool(getattr(args, "json", False))
    bot_token = getattr(args, "bot_token", None)
    try:
        if args.command == "configure":
            return _configure(args.device, args.chat_id)
        if args.command == "show-config":
            return _show_config(as_json=as_json)
        if args.command == "send":
            return _send(
                args.file,
                args.bot_token,
                compact=args.compact,
                dry_run=args.dry_run,
                as_json=as_json,
            )
    except ValidationError as exc:
        _emit_error(
            exc,
            code="invalid_input",
            recovery="Fix JSON fields or URL scheme and retry",
            as_json=as_json,
            bot_token=bot_token,
        )
        return EXIT_INVALID_INPUT
    except (ConfigurationError, SecretStorageError) as exc:
        _emit_error(
            exc,
            code="configuration_error",
            recovery="Run 'telegram-alert configure --device <name> --chat-id <id>'",
            as_json=as_json,
            bot_token=bot_token,
        )
        return EXIT_CONFIGURATION
    except TelegramPermanentError as exc:
        _emit_error(
            exc,
            code="telegram_permanent_error",
            recovery="Check chat_id and bot token permissions",
            as_json=as_json,
            bot_token=bot_token,
        )
        return EXIT_TELEGRAM_PERMANENT
    except TelegramTemporaryError as exc:
        _emit_error(
            exc,
            code="telegram_temporary_error",
            recovery="Retry after transient network or rate-limit delay",
            as_json=as_json,
            bot_token=bot_token,
        )
        return EXIT_TELEGRAM_TEMPORARY
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        safe_exc: Exception = (
            ValidationError("Input is not valid UTF-8 JSON")
            if isinstance(exc, (UnicodeDecodeError, ValueError, RecursionError))
            and not isinstance(exc, json.JSONDecodeError)
            else exc
        )
        _emit_error(
            safe_exc,
            code="invalid_input",
            recovery="Provide valid UTF-8 JSON via stdin or --file",
            as_json=as_json,
            bot_token=bot_token,
        )
        return EXIT_INVALID_INPUT
    except Exception as exc:  # Defensive CLI boundary; never expose secrets.
        _emit_error(
            exc,
            code="internal_error",
            recovery="Inspect redacted diagnostics and retry",
            as_json=as_json,
            bot_token=bot_token,
        )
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


def _show_config(*, as_json: bool = False) -> int:
    repository = ConfigRepository()
    config = repository.load()
    if as_json:
        print(
            json.dumps(
                {"ok": True, "config": config.to_dict(), "config_path": str(repository.path)},
                ensure_ascii=True,
            )
        )
    else:
        print(json.dumps(config.to_dict(), ensure_ascii=True, indent=2))
        print(f"Config path: {repository.path}", file=sys.stderr)
    return EXIT_OK


def _send(
    path: Path | None,
    bot_token: str | None = None,
    *,
    compact: bool = False,
    dry_run: bool = False,
    as_json: bool = False,
) -> int:
    stream: TextIO
    if path is None:
        if sys.stdin.isatty():
            raise ValidationError("Pass JSON through standard input or use --file")
        if hasattr(sys.stdin, "buffer") and sys.stdin.buffer is not None:
            raw_bytes = sys.stdin.buffer.read()
            payload = json.loads(raw_bytes.decode("utf-8"))
        else:
            stream = sys.stdin
            payload = json.load(stream)
    else:
        with path.open(encoding="utf-8") as file:
            payload = json.load(file)

    alert = Alert.from_dict(payload, compact=compact)
    if dry_run:
        token = bot_token if bot_token is not None else SystemKeyringSecretStore().get_bot_token()
        validate_bot_token(token)
        _, parts, _ = AlertSender().prepare_parts(alert)
        if as_json:
            print(
                json.dumps(
                    {"ok": True, "dry_run": True, "compact": compact, "parts": len(parts)},
                    ensure_ascii=True,
                )
            )
        else:
            print(f"Dry-run validation passed ({len(parts)} part(s), no message sent).")
        return EXIT_OK

    part_count = AlertSender().send(alert, bot_token=bot_token)
    if as_json:
        print(json.dumps({"ok": True, "dry_run": False, "parts": part_count}, ensure_ascii=True))
    else:
        print(f"Alert sent successfully ({part_count} Telegram message(s)).")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
