"""Validated data structures shared by input adapters and transports."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from urllib.parse import urlparse

from telegram_alert_bus.errors import ValidationError

ALLOWED_LINK_SCHEMES = frozenset({"http", "https"})


@dataclass(frozen=True, slots=True)
class LinkSpec:
    label: str
    url: str

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> LinkSpec:
        if not isinstance(value, dict):
            raise ValidationError("Each link must be a JSON object")
        unknown = sorted(value.keys() - {"label", "url"})
        if unknown:
            raise ValidationError(f"Unknown link fields are not allowed (count={len(unknown)})")
        label = _non_empty_string(value.get("label"), "links[].label", max_length=500)
        url = _non_empty_string(
            value.get("url"),
            "links[].url",
            max_length=2048,
            preserve_whitespace=True,
        )
        if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in url):
            raise ValidationError("links[].url must not contain whitespace or control characters")
        try:
            parsed = urlparse(url)
            _ = parsed.port
        except ValueError as exc:
            raise ValidationError("links[].url must be an http:// or https:// URL") from exc
        if parsed.scheme.lower() not in ALLOWED_LINK_SCHEMES or not parsed.hostname:
            raise ValidationError("links[].url must be an http:// or https:// URL")
        return cls(label=label, url=url)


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
    links: tuple[LinkSpec, ...] = ()
    compact: bool = False

    @classmethod
    def from_dict(cls, value: dict[str, Any], *, compact: bool = False) -> Alert:
        if not isinstance(value, dict):
            raise ValidationError("Alert must be a JSON object")

        expected = {"monitor_id", "status", "observed_at", "message"}
        optional = {"links"} if compact else set()
        missing = sorted(expected - value.keys())
        unknown = sorted(value.keys() - (expected | optional))
        if missing:
            raise ValidationError(f"Missing fields: {', '.join(missing)}")
        if unknown:
            raise ValidationError(f"Unknown fields are not allowed (count={len(unknown)})")

        monitor_id = _non_empty_string(value["monitor_id"], "monitor_id", max_length=100)
        message = _non_empty_string(
            value["message"],
            "message",
            max_length=100_000,
            preserve_whitespace=compact,
        )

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

        links: tuple[LinkSpec, ...] = ()
        if "links" in value:
            raw_links = value["links"]
            if not isinstance(raw_links, list):
                raise ValidationError("links must be a JSON array")
            links = tuple(LinkSpec.from_dict(item) for item in raw_links)

        return cls(
            monitor_id=monitor_id,
            status=status,
            observed_at=observed_at,
            message=message,
            links=links,
            compact=compact,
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
            raise ValidationError(
                f"Unknown configuration fields are not allowed (count={len(unknown)})"
            )
        return cls(
            device=_non_empty_string(value.get("device"), "device", max_length=100),
            chat_id=_non_empty_string(value.get("chat_id"), "chat_id", max_length=100),
        )

    def to_dict(self) -> dict[str, str]:
        return {"device": self.device, "chat_id": self.chat_id}


def _non_empty_string(
    value: Any,
    field: str,
    max_length: int,
    *,
    preserve_whitespace: bool = False,
) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} must be a non-empty string")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValidationError(f"{field} contains invalid Unicode surrogate") from exc
    result = value if preserve_whitespace else value.strip()
    if len(result) > max_length:
        raise ValidationError(f"{field} must not exceed {max_length} characters")
    return result
