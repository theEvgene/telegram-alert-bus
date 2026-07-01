"""Validated data structures shared by input adapters and transports."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

from telegram_alert_bus.errors import ValidationError


class AlertStatus(StrEnum):
    INFO = "info"
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class Alert:
    monitor_id: str
    status: AlertStatus
    observed_at: datetime
    message: str

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> Alert:
        if not isinstance(value, dict):
            raise ValidationError("Alert must be a JSON object")

        expected = {"monitor_id", "status", "observed_at", "message"}
        missing = sorted(expected - value.keys())
        unknown = sorted(value.keys() - expected)
        if missing:
            raise ValidationError(f"Missing fields: {', '.join(missing)}")
        if unknown:
            raise ValidationError(f"Unknown fields: {', '.join(unknown)}")

        monitor_id = _non_empty_string(value["monitor_id"], "monitor_id", max_length=100)
        message = _non_empty_string(value["message"], "message", max_length=100_000)

        try:
            status = AlertStatus(value["status"])
        except (TypeError, ValueError) as exc:
            allowed = ", ".join(item.value for item in AlertStatus)
            raise ValidationError(f"status must be one of: {allowed}") from exc

        observed_at_raw = _non_empty_string(value["observed_at"], "observed_at", 64)
        try:
            observed_at = datetime.fromisoformat(observed_at_raw.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValidationError("observed_at must be an ISO 8601 datetime") from exc
        if observed_at.tzinfo is None:
            raise ValidationError("observed_at must include a timezone offset")

        return cls(
            monitor_id=monitor_id,
            status=status,
            observed_at=observed_at,
            message=message,
        )


@dataclass(frozen=True, slots=True)
class MachineConfig:
    device: str
    chat_id: str

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> MachineConfig:
        if not isinstance(value, dict):
            raise ValidationError("Configuration must be a JSON object")
        unknown = sorted(value.keys() - {"device", "chat_id"})
        if unknown:
            raise ValidationError(f"Unknown configuration fields: {', '.join(unknown)}")
        return cls(
            device=_non_empty_string(value.get("device"), "device", max_length=100),
            chat_id=_non_empty_string(value.get("chat_id"), "chat_id", max_length=100),
        )

    def to_dict(self) -> dict[str, str]:
        return {"device": self.device, "chat_id": self.chat_id}


def _non_empty_string(value: Any, field: str, max_length: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} must be a non-empty string")
    result = value.strip()
    if len(result) > max_length:
        raise ValidationError(f"{field} must not exceed {max_length} characters")
    return result
