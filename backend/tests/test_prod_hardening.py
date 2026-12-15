"""Production readiness tests for request-ID middleware and rate limiting."""

from fastapi.testclient import TestClient

from app.core.middleware import SlidingWindowRateLimiter


def test_request_id_header_propagated(client: TestClient) -> None:
    resp = client.get("/health", headers={"X-Request-ID": "req-trace-123"})
    assert resp.status_code == 200
    assert resp.headers.get("X-Request-ID") == "req-trace-123"

    auto_resp = client.get("/health")
    assert auto_resp.status_code == 200
    assert len(auto_resp.headers.get("X-Request-ID", "")) > 0


def test_sliding_window_rate_limiter_blocks_excess_requests() -> None:
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    assert limiter.is_allowed("1.2.3.4:/api/v1/auth/login", now=100.0) == (True, 0)
    assert limiter.is_allowed("1.2.3.4:/api/v1/auth/login", now=101.0) == (True, 0)
    allowed, retry_after = limiter.is_allowed("1.2.3.4:/api/v1/auth/login", now=102.0)
    assert allowed is False
    assert retry_after >= 1
    # Window expires after 60s
    assert limiter.is_allowed("1.2.3.4:/api/v1/auth/login", now=161.0) == (True, 0)
