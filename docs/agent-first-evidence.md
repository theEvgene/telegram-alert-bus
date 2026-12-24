# Agent-First Practices Evidence (`feat/6`)

Verified against the 13 agent-first practices:

1. **Thin core reuse**: `AlertSender` reuses `PlainTextFormatter`, `ConfigRepository`, `SecretStore`, and `TelegramClient` without duplicating transport or validation.
2. **Deterministic intent workflows**: `send --compact` deterministically validates legacy 4 fields + optional `links` array via `Alert.from_dict(..., compact=True)`.
3. **Single-source machine help**: `build_parser()` in `cli.py` is the single source of CLI flags (`--compact`, `--file`, `--bot-token`).
4. **Help as prompt**: `--compact` help string documents headerless mode and optional `links` array.
5. **Semantic discovery**: Subcommands (`configure`, `send`, `show-config`) and flags are self-describing.
6. **Stable structured IO**: Stdin JSON input with explicit `ValidationError` on missing/unknown/unsafe fields; structured exit codes (`EXIT_OK`, `EXIT_INVALID_INPUT`, etc.).
7. **Passive context**: `show-config` exposes non-secret device/chat config; `telegram-alert` never logs tokens.
8. **Workflow docs**: Documented in this evidence note and CLI help.
9. **Noninteractive safety**: `send` reads stdin/file non-interactively; fails closed on TTY stdin without `--file`.
10. **Recovery**: `TelegramClient` retries transient HTTP 429/5xx and network errors with `RetryPolicy`.
11. **Verified persistent state**: `ConfigRepository` and `SystemKeyringSecretStore` persist validated config and token.
12. **Observability**: `AlertSender.send()` returns part count; CLI prints message count; errors are redacted.
13. **Lightweight evals**: Fast fake-based unit tests in `tests/` cover legacy, `--compact`, `links`, HTML escaping, and chunk chaining.
