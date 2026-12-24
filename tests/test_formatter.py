from datetime import datetime

from telegram_alert_bus.formatter import PlainTextFormatter
from telegram_alert_bus.models import Alert, AlertStatus, MachineConfig


def test_formatter_adds_machine_data() -> None:
    alert = Alert(
        monitor_id="weather",
        status=AlertStatus.INFO,
        observed_at=datetime.fromisoformat("2026-07-02T18:30:00+03:00"),
        message="Rain is expected",
    )
    config = MachineConfig(device="home-pc", chat_id="123")

    text = PlainTextFormatter().format(alert, config)

    assert "weather · home-pc" in text
    assert "18:30 02.07.2026" in text
    assert "Rain is expected" in text


def test_formatter_converts_timestamp_to_moscow_time() -> None:
    alert = Alert(
        monitor_id="weather",
        status=AlertStatus.INFO,
        observed_at=datetime.fromisoformat("2026-07-02T15:30:00+00:00"),
        message="Rain is expected",
    )
    config = MachineConfig(device="home-pc", chat_id="123")

    text = PlainTextFormatter().format(alert, config)

    assert "18:30 02.07.2026" in text
    assert "15:30" not in text


def test_split_prefers_line_boundaries() -> None:
    formatter = PlainTextFormatter()
    first_line = "first line is longer"
    text = first_line + "\n" + "x" * 30

    parts = formatter.split(text, limit=32)

    assert parts == [first_line, "\n" + "x" * 30]


def test_split_keeps_every_part_within_limit() -> None:
    parts = PlainTextFormatter().split("word " * 100, limit=64)

    assert len(parts) > 1
    assert all(len(part) <= 64 for part in parts)
