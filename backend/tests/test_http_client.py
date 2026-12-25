import httpx
import pytest

from app.ingestion.http import RateLimiter, RetryingClient, SourceHTTPError


def make_client(handler, **kw) -> tuple[RetryingClient, list[float]]:
    sleeps: list[float] = []
    client = RetryingClient(
        "https://example.test",
        requests_per_second=0,  # no client-side rate limiting in unit tests
        transport=httpx.MockTransport(handler),
        sleep=sleeps.append,
        **kw,
    )
    return client, sleeps


def test_retries_5xx_then_succeeds() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(503) if calls["n"] < 3 else httpx.Response(200, json={"ok": True})

    client, sleeps = make_client(handler, max_retries=5)
    assert client.get_json("/x") == {"ok": True}
    assert calls["n"] == 3
    assert client.retry_count == 2
    assert len(sleeps) == 2


def test_honors_retry_after_on_429() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "7"})
        return httpx.Response(200, json=[])

    client, sleeps = make_client(handler)
    client.get_json("/x")
    assert sleeps == [7.0]


def test_does_not_retry_client_errors() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(400, text="bad token")

    client, _ = make_client(handler)
    with pytest.raises(SourceHTTPError) as exc:
        client.get_json("/x")
    assert exc.value.status_code == 400
    assert calls["n"] == 1


def test_gives_up_after_max_retries_on_transport_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    client, sleeps = make_client(handler, max_retries=3)
    with pytest.raises(SourceHTTPError):
        client.get_json("/x")
    assert len(sleeps) == 3


def test_backoff_is_bounded_by_cap() -> None:
    client, _ = make_client(lambda r: httpx.Response(200), backoff_base_s=1, backoff_cap_s=5)
    assert all(0 <= client._backoff(attempt, None) <= 5 for attempt in range(20))


def test_non_json_body_raises() -> None:
    client, _ = make_client(lambda r: httpx.Response(200, text="<html>"))
    with pytest.raises(SourceHTTPError):
        client.get_json("/x")


def test_rate_limiter_spaces_requests() -> None:
    now = {"t": 0.0}
    slept: list[float] = []

    def sleep(s: float) -> None:
        slept.append(s)
        now["t"] += s

    limiter = RateLimiter(2.0, clock=lambda: now["t"], sleep=sleep)
    for _ in range(3):
        limiter.acquire()
    assert slept == [0.5, 0.5]
