"""Retry policy: exponential backoff, Retry-After handling, error classification."""
from __future__ import annotations

import random
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone

import httpx

from app.downloader.exceptions import NetworkError, PermanentHTTPError, RetryableHTTPError

RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}
PERMANENT_STATUS_CODES = {400, 401, 403, 404, 405, 406, 410, 451}


def parse_retry_after(value: str | None) -> float | None:
    """Parse a ``Retry-After`` header (delta-seconds or HTTP-date)."""
    if not value:
        return None
    value = value.strip()
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (dt - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError):
        return None


def backoff_delay(attempt: int, base: float = 2.0, maximum: float = 60.0,
                  jitter: float = 0.25) -> float:
    """Exponential backoff: base*2^(n-1) capped at *maximum*, ±jitter."""
    delay = min(maximum, base * (2 ** (max(1, attempt) - 1)))
    spread = delay * jitter
    return max(0.5, delay + random.uniform(-spread, spread))


def classify_http_error(response: httpx.Response) -> Exception:
    retry_after = parse_retry_after(response.headers.get("retry-after"))
    if response.status_code in RETRYABLE_STATUS_CODES:
        return RetryableHTTPError(
            response.status_code, response.reason_phrase, retry_after=retry_after
        )
    return PermanentHTTPError(response.status_code, response.reason_phrase)


def classify_network_error(exc: Exception) -> NetworkError:
    detail = f"{type(exc).__name__}: {exc}"
    return NetworkError(detail)
