from datetime import datetime

from telegram_alert_bus.models import Alert, AlertStatus, MachineConfig
from telegram_alert_bus.service import AlertSender


class FakeConfigRepository:
    def load(self) -> MachineConfig:
        return MachineConfig(device="home-pc", chat_id="123")


class FakeSecretStore:
    def get_bot_token(self) -> str:
        return "secret"


class FakeClient:
    def __init__(self) -> None:
        self.sent = []

    def send_text(self, chat_id: str, text: str) -> None:
        self.sent.append((chat_id, text))


def test_service_coordinates_dependencies() -> None:
    client = FakeClient()
    sender = AlertSender(
        config_repository=FakeConfigRepository(),
        secret_store=FakeSecretStore(),
        client_factory=lambda token: client,
    )
    alert = Alert(
        monitor_id="web",
        status=AlertStatus.SUCCESS,
        observed_at=datetime.fromisoformat("2026-07-02T18:30:00+03:00"),
        message="No changes",
    )

    count = sender.send(alert)

    assert count == 1
    assert client.sent[0][0] == "123"
    assert "home-pc" in client.sent[0][1]


def test_service_does_not_truncate_long_alerts() -> None:
    client = FakeClient()
    sender = AlertSender(
        config_repository=FakeConfigRepository(),
        secret_store=FakeSecretStore(),
        client_factory=lambda token: client,
    )
    message = "x" * 10_000
    alert = Alert(
        monitor_id="web",
        status=AlertStatus.WARNING,
        observed_at=datetime.fromisoformat("2026-07-02T18:30:00+03:00"),
        message=message,
    )

    count = sender.send(alert)

    combined = "".join(text.split(" ", 1)[1] for _, text in client.sent)
    assert count == len(client.sent)
    assert all(len(text) <= 4096 for _, text in client.sent)
    assert message in combined
