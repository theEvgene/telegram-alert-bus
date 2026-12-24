# telegram-alert-bus Agent Context

- **CLI**: `telegram-alert --help-json` (root and per-command: `send`, `configure`, `show-config`).
- **Compact & Links**: `telegram-alert send --compact` accepts the 4 legacy fields (`monitor_id`, `status`, `observed_at`, `message`) plus optional `links: [{"label", "url"}]` (`http://` / `https://` only).
- **Dry-run & JSON**: Use `send --dry-run --json` to validate config, keyring token, and payload without sending.
- **Tests**: Run `.venv\Scripts\python.exe -m pytest -q` or `python scripts/select_affected_tests.py --base main`.
- **Safety**: Never log or print bot tokens; never run live Telegram sends in automated tests.
