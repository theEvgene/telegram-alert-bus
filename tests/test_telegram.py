import io
import json
from urllib.error import HTTPError, URLError

import pytest

from telegram_alert_bus.errors import TelegramPermanentError, TelegramTemporaryError
from telegram_alert_bus.telegram import RetryPolicy, TelegramClient


class FakeResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._body = json.dumps(payload).encode()

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return self._body


def test_send_success() -> None:
    requests = []

    def opener(request, timeout):
        requests.append((request, timeout))
        return FakeResponse({"ok": True, "result": {}})

    TelegramClient("secret", opener=opener).send_text("123", "hello")

    assert len(requests) == 1
    assert b"chat_id=123" in requests[0][0].data
    assert "secret" in requests[0][0].full_url


def test_temporary_network_error_is_retried() -> None:
    attempts = 0
    delays = []

    def opener(request, timeout):
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise URLError("offline")
        return FakeResponse({"ok": True})

    client = TelegramClient(
        "secret",
        retry_policy=RetryPolicy((0.1, 0.2)),
        opener=opener,
        sleeper=delays.append,
    )
    client.send_text("123", "hello")

    assert attempts == 3
    assert delays == [0.1, 0.2]


def test_permanent_error_is_not_retried() -> None:
    attempts = 0

    def opener(request, timeout):
        nonlocal attempts
        attempts += 1
        raise HTTPError(
            request.full_url,
            401,
            "Unauthorized",
            {},
            io.BytesIO(b'{"ok":false,"description":"Unauthorized"}'),
        )

    with pytest.raises(TelegramPermanentError, match="Unauthorized"):
        TelegramClient("bad", opener=opener).send_text("123", "hello")

    assert attempts == 1


def test_exhausted_retry_is_temporary_error() -> None:
    def opener(request, timeout):
        raise URLError("offline")

    with pytest.raises(TelegramTemporaryError, match="offline"):
        TelegramClient(
            "secret", retry_policy=RetryPolicy(()), opener=opener, sleeper=lambda _: None
        ).send_text("123", "hello")

