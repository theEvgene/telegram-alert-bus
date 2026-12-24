"""Unit tests for --compact, safe clickable links, and chunk reply chaining."""

from __future__ import annotations

import contextlib
import io
import json
import unittest
from unittest.mock import MagicMock

from telegram_alert_bus.cli import main
from telegram_alert_bus.errors import ValidationError
from telegram_alert_bus.formatter import PlainTextFormatter
from telegram_alert_bus.models import Alert, MachineConfig
from telegram_alert_bus.service import AlertSender


class TestCompactAndLinks(unittest.TestCase):
    def test_compact_headerless_and_safe_links(self):
        raw = {
            "monitor_id": "time-telegram-monitor",
            "status": "warning",
            "observed_at": "2026-12-24T15:00:00+03:00",
            "message": "Открыть в Time\nText with <tags> & ampersand",
            "links": [{"label": "Открыть в Time", "url": "https://time.example/p/1"}],
        }
        alert = Alert.from_dict(raw, compact=True)
        cfg = MachineConfig(device="dev", chat_id="123")
        text, mode = PlainTextFormatter().format_with_mode(alert, cfg)
        self.assertEqual(mode, "HTML")
        self.assertFalse(text.startswith("🟠"))
        self.assertIn('<a href="https://time.example/p/1">Открыть в Time</a>', text)
        self.assertIn("Text with &lt;tags&gt; &amp; ampersand", text)

    def test_rejects_unsafe_link_scheme(self):
        raw = {
            "monitor_id": "m1",
            "status": "info",
            "observed_at": "2026-12-24T15:00:00+03:00",
            "message": "Click",
            "links": [{"label": "Click", "url": "javascript:alert(1)"}],
        }
        with self.assertRaises(ValidationError):
            Alert.from_dict(raw, compact=True)

    def test_chunk_reply_chaining(self):
        raw = {
            "monitor_id": "m1",
            "status": "info",
            "observed_at": "2026-12-24T15:00:00+03:00",
            "message": "A" * 5000,
        }
        alert = Alert.from_dict(raw, compact=True)
        cfg = MachineConfig(device="dev", chat_id="123")
        repo = MagicMock()
        repo.load.return_value = cfg
        store = MagicMock()
        store.get_bot_token.return_value = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"
        client = MagicMock()
        client.send_text.side_effect = [101, 102]

        sender = AlertSender(
            config_repository=repo,
            secret_store=store,
            client_factory=lambda _t: client,
        )
        parts = sender.send(alert)
        self.assertEqual(parts, 2)
        self.assertEqual(client.send_text.call_count, 2)
        self.assertNotIn("reply_to_message_id", client.send_text.call_args_list[0].kwargs)
        self.assertEqual(client.send_text.call_args_list[1].kwargs["reply_to_message_id"], 101)

    def test_help_json_root_and_subcommand(self):
        import contextlib
        import io

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["--help-json"])
        self.assertEqual(rc, 0)
        root = json.loads(buf.getvalue())
        self.assertEqual(root["schema"], "telegram-alert-help/1")
        self.assertIn("send", root["commands"])

        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            rc2 = main(["send", "--help-json"])
        self.assertEqual(rc2, 0)
        sub = json.loads(buf2.getvalue())
        self.assertEqual(sub["command"], "send")
        self.assertTrue(any("--compact" in opt["flags"] for opt in sub["options"]))

    def test_send_json_error_has_recovery(self):
        import contextlib
        import io
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text('{"monitor_id": "m1"}', encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = main(["send", "--file", str(bad), "--json"])
            self.assertNotEqual(rc, 0)
            payload = json.loads(err.getvalue())
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error_code"], "invalid_input")
            self.assertTrue(payload["recovery"])

    def test_minimal_affected_selector(self):
        from scripts.select_affected_tests import select_tests

        self.assertEqual(
            select_tests(["src/telegram_alert_bus/formatter.py"]),
            ["tests/test_compact_links.py", "tests/test_formatter.py", "tests/test_service.py"],
        )
        self.assertEqual(
            select_tests(["src/telegram_alert_bus/secrets.py"]),
            ["tests/test_cli.py", "tests/test_secrets.py"],
        )
        self.assertEqual(select_tests(["docs/agent-first.md"]), [])

    def test_single_pass_link_rendering_no_html_rewrite(self):
        from datetime import UTC, datetime

        from telegram_alert_bus.formatter import PlainTextFormatter
        from telegram_alert_bus.models import Alert, AlertStatus, LinkSpec, MachineConfig

        formatter = PlainTextFormatter()
        alert = Alert(
            monitor_id="m1",
            status=AlertStatus.INFO,
            message="Go to example",
            observed_at=datetime(2026, 1, 1, tzinfo=UTC),
            compact=True,
            links=(
                LinkSpec("Go", "https://example.com"),
                LinkSpec("example", "https://other.com"),
            ),
        )
        parts, mode = formatter.format_parts(alert, MachineConfig(device="dev", chat_id="1"))
        self.assertEqual(mode, "HTML")
        self.assertEqual(
            parts,
            ['<a href="https://example.com">Go</a> to <a href="https://other.com">example</a>'],
        )

    def test_unicode_split_before_links_4075x_go(self):
        from datetime import UTC, datetime

        from telegram_alert_bus.formatter import PlainTextFormatter
        from telegram_alert_bus.models import Alert, AlertStatus, LinkSpec, MachineConfig

        formatter = PlainTextFormatter()
        alert = Alert(
            monitor_id="m1",
            status=AlertStatus.INFO,
            message=("x" * 4075) + " Go",
            observed_at=datetime(2026, 1, 1, tzinfo=UTC),
            compact=True,
            links=(LinkSpec("Go", "https://example.com"),),
        )
        parts, mode = formatter.format_parts(
            alert, MachineConfig(device="dev", chat_id="1"), limit=4076
        )
        self.assertEqual(mode, "HTML")
        self.assertEqual(len(parts), 2)
        self.assertEqual(parts[0], "x" * 4075)
        self.assertEqual(parts[1], ' <a href="https://example.com">Go</a>')

    def test_root_help_json_send_never_sends(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = main(["--help-json", "send"])
        self.assertEqual(rc, 0)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["schema"], "telegram-alert-help/1")

    def test_configure_help_json_without_args(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = main(["configure", "--help-json"])
        self.assertEqual(rc, 0)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["command"], "configure")

    def test_json_argparse_error(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = main(["send", "--unknown-flag", "--json"])
        self.assertEqual(rc, 2)
        payload = json.loads(err.getvalue())
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error_code"], "invalid_input")

    def test_exception_token_redaction(self):
        from telegram_alert_bus.cli import _emit_error

        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            _emit_error(
                RuntimeError(
                    "POST https://api.telegram.org/bot123456:ABC-DEF_ghi/sendMessage failed"
                ),
                code="internal_error",
                recovery="retry",
                as_json=True,
                bot_token="123456:ABC-DEF_ghi",
            )
        self.assertNotIn("123456:ABC-DEF_ghi", err.getvalue())
        self.assertIn("REDACTED", err.getvalue())

    def test_argparse_token_redaction(self):
        for argv in (
            ["--bot-token", "123456:FAKE_SECRET", "send", "--json"],
            ["send", "--json", "--bot-tokenn", "123456:FAKE_SECRET"],
        ):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = main(argv)
            self.assertEqual(rc, 2)
            self.assertNotIn("123456:FAKE_SECRET", err.getvalue())

    def test_subclass_format_override_respected(self):
        from datetime import UTC, datetime

        from telegram_alert_bus.models import AlertStatus

        class RedactingFormatter(PlainTextFormatter):
            def format(self, alert, config):
                return "REDACTED_BODY"

        fake_repo = MagicMock()
        fake_repo.load.return_value = MachineConfig(device="dev", chat_id="1")
        fake_secrets = MagicMock()
        fake_secrets.get_bot_token.return_value = "123456789:AAABCDEFGHIJKLMNOPQRSTUVWXYZ123456"
        fake_client = MagicMock()
        sender = AlertSender(
            config_repository=fake_repo,
            secret_store=fake_secrets,
            formatter=RedactingFormatter(),
            client_factory=lambda _: fake_client,
        )
        alert = Alert(
            monitor_id="m1",
            status=AlertStatus.INFO,
            message="secret",
            observed_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
        sender.send(alert)
        fake_client.send_text.assert_called_once_with("1", "REDACTED_BODY")

    def test_duck_typed_formatter_with_format_and_split_only(self):
        from datetime import UTC, datetime

        from telegram_alert_bus.models import AlertStatus

        class DuckFormatter:
            def format(self, alert, config):
                return f"DUCK:{alert.message}"

            def split(self, text, limit=4096):
                return [text]

        fake_repo = MagicMock()
        fake_repo.load.return_value = MachineConfig(device="dev", chat_id="1")
        fake_secrets = MagicMock()
        fake_secrets.get_bot_token.return_value = "123456789:AAABCDEFGHIJKLMNOPQRSTUVWXYZ123456"
        fake_client = MagicMock()
        sender = AlertSender(
            config_repository=fake_repo,
            secret_store=fake_secrets,
            formatter=DuckFormatter(),
            client_factory=lambda _: fake_client,
        )
        alert = Alert(
            monitor_id="m1",
            status=AlertStatus.INFO,
            message="hello",
            observed_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
        sender.send(alert)
        fake_client.send_text.assert_called_once_with("1", "DUCK:hello")

    def test_unpaired_surrogate_rejected(self):
        with self.assertRaises(ValidationError):
            Alert.from_dict(
                {
                    "monitor_id": "m1",
                    "status": "info",
                    "message": "bad \ud800 surrogate",
                    "observed_at": "2026-01-01T00:00:00Z",
                }
            )

    def test_invalid_utf8_file_maps_to_invalid_input_without_leak(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.bin"
            bad.write_bytes(b"\xff\xfeSECRET_BYTES")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = main(["send", "--file", str(bad), "--json"])
            self.assertEqual(rc, 2)
            payload = json.loads(err.getvalue())
            self.assertEqual(payload["error_code"], "invalid_input")
            self.assertNotIn("SECRET_BYTES", err.getvalue())

    def test_compact_preserves_surrounding_whitespace_and_rejects_blank(self):
        alert = Alert.from_dict(
            {
                "monitor_id": "m1",
                "status": "info",
                "message": "  hello\n",
                "observed_at": "2026-01-01T00:00:00Z",
            },
            compact=True,
        )
        self.assertEqual(alert.message, "  hello\n")
        with self.assertRaises(ValidationError):
            Alert.from_dict(
                {
                    "monitor_id": "m1",
                    "status": "info",
                    "message": "   \n\t ",
                    "observed_at": "2026-01-01T00:00:00Z",
                },
                compact=True,
            )

    def test_stdin_buffer_strict_utf8_on_cp1252_and_invalid_utf8(self):
        import sys
        from unittest.mock import patch

        class FakeStdin:
            def __init__(self, data: bytes) -> None:
                self.buffer = io.BytesIO(data)

            def isatty(self) -> bool:
                return False

        bad_stdin = FakeStdin(b"\xff\xfe")
        err = io.StringIO()
        with patch.object(sys, "stdin", bad_stdin), contextlib.redirect_stderr(err):
            rc = main(["send", "--json"])
        self.assertEqual(rc, 2)
        payload = json.loads(err.getvalue())
        self.assertEqual(payload["error_code"], "invalid_input")

    def test_show_config_json_on_cp1252_strict_console(self):
        from unittest.mock import patch

        raw_buf = io.BytesIO()
        cp1252_stdout = io.TextIOWrapper(raw_buf, encoding="cp1252", errors="strict")
        with (
            patch("telegram_alert_bus.cli.ConfigRepository") as mock_repo,
            contextlib.redirect_stdout(cp1252_stdout),
        ):
            mock_repo.return_value.load.return_value = MachineConfig(device="DellЖ", chat_id="1")
            mock_repo.return_value.path = "config.json"
            rc = main(["show-config", "--json"])
            cp1252_stdout.flush()
        self.assertEqual(rc, 0)
        payload = json.loads(raw_buf.getvalue().decode("cp1252"))
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["config"]["device"], "DellЖ")

    def test_rejects_hostless_invalid_port_and_whitespace_urls(self):
        for bad_url in (
            "https://:443",
            "https://example.com:99999",
            "https://example.com/a b",
            "https://example.com/\n",
        ):
            with self.assertRaises(ValidationError):
                Alert.from_dict(
                    {
                        "monitor_id": "m1",
                        "status": "info",
                        "message": "hi",
                        "observed_at": "2026-01-01T00:00:00Z",
                        "links": [{"label": "bad", "url": bad_url}],
                    },
                    compact=True,
                )

    def test_selector_json_on_cp1252_strict_console(self):
        from scripts.select_affected_tests import main as selector_main

        raw_buf = io.BytesIO()
        cp1252_stdout = io.TextIOWrapper(raw_buf, encoding="cp1252", errors="strict")
        with contextlib.redirect_stdout(cp1252_stdout):
            rc = selector_main(["--files", "docs/Ж.md"])
            cp1252_stdout.flush()
        self.assertEqual(rc, 0)
        payload = json.loads(raw_buf.getvalue().decode("cp1252"))
        self.assertEqual(payload["changed"], ["docs/Ж.md"])
        self.assertEqual(payload["targets"], [])

    def test_redacts_42_prefixed_and_nested_tokens(self):
        from telegram_alert_bus.cli import _redact_tokens

        self.assertNotIn(
            "SECRET", _redact_tokens("err 42:123456:SECRET", bot_token="123456:SECRET")
        )
        self.assertNotIn("SECRET", _redact_tokens("err 42:123456:SECRET"))

    def test_explicit_links_null_rejected(self):
        with self.assertRaises(ValidationError):
            Alert.from_dict(
                {
                    "monitor_id": "m1",
                    "status": "info",
                    "message": "hi",
                    "observed_at": "2026-01-01T00:00:00Z",
                    "links": None,
                },
                compact=True,
            )

    def test_overlapping_explicit_and_regex_token_union_redacted(self):
        from telegram_alert_bus.cli import _redact_tokens

        redacted = _redact_tokens(
            "42:123456:SECRET_ABCDEFGHIJKLMNOPQRST",
            bot_token="123456",
        )
        self.assertEqual(redacted, "<REDACTED>")

    def test_unknown_keys_not_echoed_in_validation_error(self):
        with self.assertRaises(ValidationError) as ctx:
            Alert.from_dict(
                {
                    "monitor_id": "m1",
                    "status": "info",
                    "message": "hi",
                    "observed_at": "2026-01-01T00:00:00Z",
                    "secret_key_123456": "x",
                }
            )
        self.assertNotIn("secret_key_123456", str(ctx.exception))

    def test_multipart_aborts_on_invalid_message_id_without_retry(self):
        from datetime import UTC, datetime

        from telegram_alert_bus.errors import TelegramPermanentError
        from telegram_alert_bus.models import AlertStatus

        for bad_id in (None, 0, True):
            fake_repo = MagicMock()
            fake_repo.load.return_value = MachineConfig(device="dev", chat_id="1")
            fake_secrets = MagicMock()
            fake_secrets.get_bot_token.return_value = "123456789:AAABCDEFGHIJKLMNOPQRSTUVWXYZ123456"
            fake_client = MagicMock()
            fake_client.send_text.return_value = bad_id
            sender = AlertSender(
                config_repository=fake_repo,
                secret_store=fake_secrets,
                client_factory=lambda _, c=fake_client: c,
            )
            alert = Alert(
                monitor_id="m1",
                status=AlertStatus.INFO,
                message="x" * 5000,
                observed_at=datetime(2026, 1, 1, tzinfo=UTC),
                compact=True,
            )
            with self.assertRaises(TelegramPermanentError):
                sender.send(alert)
            self.assertEqual(fake_client.send_text.call_count, 1)

    def test_argparse_does_not_reflect_misplaced_value(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = main(["--bot-token", "FAKE_PRIVATE_VALUE", "send", "--json"])
        self.assertEqual(rc, 2)
        self.assertNotIn("FAKE_PRIVATE_VALUE", err.getvalue())

    def test_json_5000_digit_int_maps_to_invalid_input(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "big.json"
            bad.write_text('{"n": ' + ("9" * 5000) + "}", encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = main(["send", "--file", str(bad), "--json"])
            self.assertEqual(rc, 2)
            payload = json.loads(err.getvalue())
            self.assertEqual(payload["error_code"], "invalid_input")

    def test_redaction_linear_on_long_digit_run(self):
        from telegram_alert_bus.cli import _redact_tokens

        text = "9" * 50000
        self.assertEqual(_redact_tokens(text), text)

    def test_compact_4079_go_keeps_link(self):
        from datetime import UTC, datetime

        from telegram_alert_bus.models import AlertStatus, LinkSpec

        formatter = PlainTextFormatter()
        alert = Alert(
            monitor_id="m1",
            status=AlertStatus.INFO,
            message=("x" * 4079) + "Go",
            observed_at=datetime(2026, 1, 1, tzinfo=UTC),
            compact=True,
            links=(LinkSpec("Go", "https://example.com"),),
        )
        parts, mode = formatter.format_parts(alert, MachineConfig(device="dev", chat_id="1"))
        self.assertEqual(mode, "HTML")
        self.assertEqual(len(parts), 2)
        self.assertEqual(parts[1], '<a href="https://example.com">Go</a>')

    def test_invalid_ipv6_url_raises_validation_error(self):
        with self.assertRaises(ValidationError):
            Alert.from_dict(
                {
                    "monitor_id": "m1",
                    "status": "info",
                    "message": "hi",
                    "observed_at": "2026-01-01T00:00:00Z",
                    "links": [{"label": "bad", "url": "https://["}],
                },
                compact=True,
            )
