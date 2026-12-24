from datetime import timedelta

import pytest

from telegram_alert_bus.errors import ValidationError
from telegram_alert_bus.models import Alert, AlertStatus


def valid_payload() -> dict[str, str]:
    return {
        "monitor_id": "web-updates",
        "status": "warning",
        "observed_at": "2026-07-02T18:30:00+03:00",
        "message": "Something changed",
    }


def test_alert_parses_valid_payload() -> None:
    alert = Alert.from_dict(valid_payload())

    assert alert.status is AlertStatus.WARNING
    assert alert.observed_at.utcoffset() == timedelta(hours=3)


@pytest.mark.parametrize("field", ["monitor_id", "status", "observed_at", "message"])
def test_alert_rejects_missing_fields(field: str) -> None:
    payload = valid_payload()
    del payload[field]

    with pytest.raises(ValidationError, match="Missing fields"):
        Alert.from_dict(payload)


def test_alert_rejects_unknown_fields() -> None:
    payload = valid_payload()
    payload["device"] = "must-be-local"

    with pytest.raises(ValidationError, match="Unknown fields are not allowed"):
        Alert.from_dict(payload)


def test_alert_requires_timezone() -> None:
    payload = valid_payload()
    payload["observed_at"] = "2026-07-02T18:30:00"

    with pytest.raises(ValidationError, match="timezone"):
        Alert.from_dict(payload)
