from datetime import datetime

from telegram_alert_bus.models import Alert, AlertStatus, MachineConfig
from telegram_alert_bus.service import AlertSender

VALID_TOKEN = "123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghi"


class FakeConfigRepository:
    def load(self) -> MachineConfig:
        return MachineConfig(device="home-pc", chat_id="123")


class FakeSecretStore:
    def __init__(self) -> None:
        self.read_count = 0

    def get_bot_token(self) -> str:
        self.read_count += 1
        return VALID_TOKEN


class FakeClient:
    def __init__(self) -> None:
        self.sent = []

    def send_text(self, chat_id: str, text: str, **kwargs: object) -> int:
        self.sent.append((chat_id, text))
        return len(self.sent)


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


def test_explicit_token_takes_priority_over_secret_store() -> None:
    client = FakeClient()
    secret_store = FakeSecretStore()
    received_tokens = []

    def client_factory(token: str) -> FakeClient:
        received_tokens.append(token)
        return client

    sender = AlertSender(
        config_repository=FakeConfigRepository(),
        secret_store=secret_store,
        client_factory=client_factory,
    )
    alert = Alert(
        monitor_id="web",
        status=AlertStatus.SUCCESS,
        observed_at=datetime.fromisoformat("2026-07-02T18:30:00+03:00"),
        message="No changes",
    )

    sender.send(alert, bot_token=VALID_TOKEN)

    assert received_tokens == [VALID_TOKEN]
    assert secret_store.read_count == 0


def test_missing_explicit_token_falls_back_to_secret_store() -> None:
    client = FakeClient()
    secret_store = FakeSecretStore()
    received_tokens = []
    sender = AlertSender(
        config_repository=FakeConfigRepository(),
        secret_store=secret_store,
        client_factory=lambda token: received_tokens.append(token) or client,
    )
    alert = Alert(
        monitor_id="web",
        status=AlertStatus.SUCCESS,
        observed_at=datetime.fromisoformat("2026-07-02T18:30:00+03:00"),
        message="No changes",
    )

    sender.send(alert)

    assert received_tokens == [VALID_TOKEN]
    assert secret_store.read_count == 1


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
