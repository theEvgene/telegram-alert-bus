"""Minimal Telegram Bot API transport using the Python standard library."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from http.client import HTTPResponse
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from telegram_alert_bus.errors import TelegramPermanentError, TelegramTemporaryError


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    delays: tuple[float, ...] = (1.0, 3.0)

    @property
    def max_attempts(self) -> int:
        return len(self.delays) + 1


class TelegramClient:
    def __init__(
        self,
        bot_token: str,
        *,
        retry_policy: RetryPolicy | None = None,
        timeout: float = 20.0,
        opener: Callable[..., HTTPResponse] = urlopen,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self._url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        self._retry_policy = retry_policy or RetryPolicy()
        self._timeout = timeout
        self._opener = opener
        self._sleeper = sleeper

    def send_text(
        self,
        chat_id: str,
        text: str,
        *,
        parse_mode: str | None = None,
        reply_to_message_id: int | None = None,
    ) -> int | None:
        params: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": "true",
        }
        if parse_mode is not None:
            params["parse_mode"] = parse_mode
        if reply_to_message_id is not None:
            params["reply_to_message_id"] = str(reply_to_message_id)
        payload = urlencode(params).encode("utf-8")
        request = Request(
            self._url,
            data=payload,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )

        last_error: TelegramTemporaryError | None = None
        for attempt in range(self._retry_policy.max_attempts):
            try:
                with self._opener(request, timeout=self._timeout) as response:
                    result = json.loads(response.read().decode("utf-8"))
                if not result.get("ok"):
                    raise TelegramPermanentError(
                        result.get("description", "Telegram returned an unsuccessful response")
                    )
                msg = result.get("result")
                if isinstance(msg, dict) and isinstance(msg.get("message_id"), int):
                    return msg["message_id"]
                return None
            except HTTPError as exc:
                description, retry_after = _parse_http_error(exc)
                if exc.code == 429 or 500 <= exc.code < 600:
                    last_error = TelegramTemporaryError(description)
                    delay = retry_after or self._delay_for(attempt)
                else:
                    raise TelegramPermanentError(description) from exc
            except (URLError, TimeoutError, OSError) as exc:
                last_error = TelegramTemporaryError(f"Telegram request failed: {exc}")
                delay = self._delay_for(attempt)
            except (json.JSONDecodeError, UnicodeDecodeError):
                last_error = TelegramTemporaryError("Telegram returned an invalid response")
                delay = self._delay_for(attempt)

            if attempt >= self._retry_policy.max_attempts - 1:
                break
            self._sleeper(delay)

        raise last_error or TelegramTemporaryError("Telegram request failed")

    def _delay_for(self, attempt: int) -> float:
        if attempt < len(self._retry_policy.delays):
            return self._retry_policy.delays[attempt]
        return self._retry_policy.delays[-1] if self._retry_policy.delays else 0.0


def _parse_http_error(error: HTTPError) -> tuple[str, float | None]:
    fallback = f"Telegram HTTP error {error.code}"
    try:
        raw = error.read().decode("utf-8")
        body = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return fallback, None

    description = body.get("description") or fallback
    retry_after = body.get("parameters", {}).get("retry_after")
    if isinstance(retry_after, (int, float)) and retry_after >= 0:
        return description, float(retry_after)
    return description, None
