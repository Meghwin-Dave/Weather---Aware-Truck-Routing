"""Shared HTTP session with a polite User-Agent, timeouts, one retry and caching."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from typing import Any

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

_session = requests.Session()
_session.headers["User-Agent"] = settings.HTTP_USER_AGENT


class UpstreamError(Exception):
    """A third-party service failed or returned something unusable."""

    def __init__(self, service: str, message: str):
        super().__init__(f"{service}: {message}")
        self.service = service
        self.message = message


def get_json(
    service: str,
    url: str,
    params: dict[str, Any] | None = None,
    cache_seconds: int = 0,
    ok_statuses: tuple[int, ...] = (200,),
) -> Any:
    """GET a JSON document. Retries once on 429/5xx/network errors.

    ok_statuses lets callers accept e.g. OSRM's 400 "NoRoute" body and read it.
    """
    key = None
    if cache_seconds:
        raw = url + json.dumps(params or {}, sort_keys=True)
        key = "http:" + hashlib.sha256(raw.encode()).hexdigest()
        if (hit := cache.get(key)) is not None:
            return hit

    last_error = "no response"
    reason = ""
    for attempt in range(2):
        try:
            resp = _session.get(url, params=params, timeout=settings.HTTP_TIMEOUT_SECONDS)
        except requests.RequestException as exc:
            last_error = f"network error ({exc.__class__.__name__})"
        else:
            if resp.status_code in ok_statuses:
                try:
                    data = resp.json()
                except ValueError:
                    raise UpstreamError(service, "returned invalid JSON") from None
                if key:
                    cache.set(key, data, cache_seconds)
                return data
            last_error = f"HTTP {resp.status_code}"
            reason = _reason(resp)
            if resp.status_code != 429 and resp.status_code < 500:
                break
        if attempt == 0:
            time.sleep(1.0)
    logger.warning("%s request failed: %s %s", service, last_error, reason)
    if last_error == "HTTP 429":
        raise UpstreamError(service, f"rate limit reached ({reason or 'try again in a minute'})")
    raise UpstreamError(service, f"request failed ({last_error})")


def _reason(resp: requests.Response) -> str:
    """The upstream's own error text, e.g. Open-Meteo's which-limit-was-hit message."""
    try:
        body = resp.json()
    except ValueError:
        return ""
    if isinstance(body, dict):
        return str(body.get("reason") or body.get("message") or "")[:200]
    return ""
