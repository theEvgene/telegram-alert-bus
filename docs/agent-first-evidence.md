# Agent-First Practices Evidence (`feat/6`)

Concrete verification of all 13 agent-first practices in `telegram-alert-bus`:

1. **Thin core reuse**: `AlertSender.send()` in `src/telegram_alert_bus/service.py` reuses `PlainTextFormatter`, `ConfigRepository`, `SecretStore`, and `TelegramClient`.
2. **Deterministic intent workflows**: `Alert.from_dict(..., compact=True)` in `src/telegram_alert_bus/models.py` deterministically validates legacy 4 fields + optional `links` (`http://`/`https://` only).
3. **Single-source machine help**: `_parser_to_help_json()` in `src/telegram_alert_bus/cli.py` introspects `build_parser()` directly for `--help-json` at root and per subcommand (`send`, `configure`, `show-config`).
4. **Help as prompt**: Subcommand `--help-json` responses include `intent` and per-option `help` strings; root `--help-json` includes `commands`, `intent`, and `options` flags.
5. **Semantic discovery**: Root `--help-json` exposes `commands`, `intent`, and `exit_codes`.
6. **Stable structured IO**: `--json` on `send` and `show-config` emits `{"ok": true, ...}` on stdout and `{"ok": false, "error_code": ..., "message": ..., "recovery": ...}` on stderr.
7. **Passive context**: Root `AGENTS.md` documents CLI, `--compact`, `--dry-run`, and test commands.
8. **Workflow docs**: `README.md` documents `configure`, `send --compact`, `--dry-run`, and `show-config` workflows.
9. **Noninteractive safety**: `send --dry-run --json` validates config, token, and payload without sending; `send` fails closed on TTY stdin without `--file`.
10. **Recovery**: `_emit_error()` attaches actionable `recovery` guidance; `TelegramClient` retries 429/5xx via `RetryPolicy`.
11. **Verified persistent state**: `show-config --json` returns persisted `device`, `chat_id`, and `config_path`.
12. **Observability**: `AlertSender.send()` returns part count; `TelegramClient` never logs bot tokens.
13. **Lightweight evals**: `tests/test_compact_links.py` and `scripts/select_affected_tests.py` provide fast fake-based unit tests and minimal affected-test selection.
