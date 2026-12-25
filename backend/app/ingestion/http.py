"""Polite, resilient HTTP client shared by all source integrations.

- Client-side rate limiting (minimum interval between requests, thread-safe).
- Retries on transport errors, 429 and 5xx with exponential backoff and full jitter
  (sleep = uniform(0, min(cap, base * 2**attempt))), honoring ``Retry-After`` when present.
- 4xx other than 429 are not retried: they indicate a bad request, and retrying would only
  hammer the source.
- URLs are logged with secrets redacted.
"""

import logging
import random
import threading
import time
from collections.abc import Callable, Mapping
from typing import Any

import httpx

from app.core.logging import redact_url

log = logging.getLogger(__name__)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class SourceHTTPError(Exception):
    def __init__(self, message: str, status_code: int | None = None, body: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class RateLimiter:
    """Enforces a minimum interval between request starts (simple, thread-safe)."""

    def __init__(
        self,
        requests_per_second: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.interval = 1.0 / requests_per_second if requests_per_second > 0 else 0.0
        self._clock = clock
        self._sleep = sleep
        self._next = 0.0
        self._lock = threading.Lock()

    def acquire(self) -> None:
        with self._lock:
            now = self._clock()
            wait = self._next - now
            if wait > 0:
                self._sleep(wait)
                now = self._clock()
            self._next = max(now, self._next) + self.interval


class RetryingClient:
    def __init__(
        self,
        base_url: str = "",
        *,
        requests_per_second: float = 3.0,
        max_retries: int = 6,
        backoff_base_s: float = 1.0,
        backoff_cap_s: float = 60.0,
        timeout_s: float = 60.0,
        headers: Mapping[str, str] | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self._client = httpx.Client(
            base_url=base_url,
            timeout=timeout_s,
            headers={"User-Agent": "TrialGraph/0.1 (research software)", **(headers or {})},
            transport=transport,
            follow_redirects=True,
        )
        self._limiter = RateLimiter(requests_per_second, sleep=sleep)
        self._sleep = sleep
        self.max_retries = max_retries
        self.backoff_base_s = backoff_base_s
        self.backoff_cap_s = backoff_cap_s
        self.request_count = 0
        self.retry_count = 0

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "RetryingClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _backoff(self, attempt: int, retry_after: str | None) -> float:
        if retry_after:
            try:
                return min(float(retry_after), self.backoff_cap_s)
            except ValueError:
                pass  # HTTP-date form: fall back to exponential backoff
        return random.uniform(0, min(self.backoff_cap_s, self.backoff_base_s * 2**attempt))  # noqa: S311

    def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        attempt = 0
        while True:
            self._limiter.acquire()
            self.request_count += 1
            try:
                resp = self._client.request(method, url, **kwargs)
            except (httpx.TransportError, httpx.TimeoutException) as exc:
                if attempt >= self.max_retries:
                    raise SourceHTTPError(f"{method} {url} failed after retries: {exc}") from exc
                delay = self._backoff(attempt, None)
                log.warning(
                    "http_transport_retry",
                    extra={
                        "fields": {
                            "url": redact_url(str(url)),
                            "attempt": attempt + 1,
                            "delay_s": round(delay, 2),
                            "error": type(exc).__name__,
                        }
                    },
                )
            else:
                if resp.status_code < 400:
                    return resp
                if resp.status_code not in RETRYABLE_STATUS or attempt >= self.max_retries:
                    raise SourceHTTPError(
                        f"{method} {redact_url(str(resp.request.url))} -> {resp.status_code}",
                        status_code=resp.status_code,
                        body=resp.text[:500],
                    )
                delay = self._backoff(attempt, resp.headers.get("retry-after"))
                log.warning(
                    "http_status_retry",
                    extra={
                        "fields": {
                            "url": redact_url(str(resp.request.url)),
                            "status": resp.status_code,
                            "attempt": attempt + 1,
                            "delay_s": round(delay, 2),
                        }
                    },
                )
            attempt += 1
            self.retry_count += 1
            self._sleep(delay)

    def get_json(self, url: str, params: Mapping[str, Any] | None = None) -> Any:
        resp = self.request("GET", url, params=params)
        try:
            return resp.json()
        except ValueError as exc:
            raise SourceHTTPError(
                f"non-JSON response from {redact_url(str(resp.request.url))}",
                status_code=resp.status_code,
                body=resp.text[:500],
            ) from exc

    def post_json(self, url: str, json_body: Any) -> Any:
        resp = self.request("POST", url, json=json_body)
        return resp.json()
