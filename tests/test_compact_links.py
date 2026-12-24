"""Unit tests for --compact, safe clickable links, and chunk reply chaining."""

from __future__ import annotations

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
