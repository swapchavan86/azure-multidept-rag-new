import pytest

from backend.rate_limit import InMemoryRateLimiter


def test_sliding_window_allows_requests_until_limit():
    limiter = InMemoryRateLimiter(max_requests=2, window_seconds=10)
    assert limiter.allow("client", now=1.0) == (True, 0.0)
    assert limiter.allow("client", now=2.0) == (True, 0.0)
    allowed, retry_after = limiter.allow("client", now=3.0)
    assert allowed is False
    assert retry_after == 8.0


def test_sliding_window_expires_old_requests():
    limiter = InMemoryRateLimiter(max_requests=1, window_seconds=10)
    assert limiter.allow("client", now=1.0)[0] is True
    assert limiter.allow("client", now=10.0)[0] is False
    assert limiter.allow("client", now=11.0) == (True, 0.0)


def test_rate_limits_are_isolated_by_client_key():
    limiter = InMemoryRateLimiter(max_requests=1, window_seconds=10)
    assert limiter.allow("client-a", now=1.0)[0] is True
    assert limiter.allow("client-b", now=1.0)[0] is True


@pytest.mark.parametrize(("maximum", "window"), [(0, 1), (1, 0)])
def test_invalid_rate_limit_configuration_is_rejected(maximum, window):
    with pytest.raises(ValueError):
        InMemoryRateLimiter(maximum, window)



def test_rate_limiter_bounds_client_key_cardinality():
    limiter = InMemoryRateLimiter(max_requests=1, window_seconds=10, max_keys=2)
    assert limiter.allow("a", now=1.0)[0]
    assert limiter.allow("b", now=1.0)[0]
    assert limiter.allow("c", now=2.0)[0] is False
    assert limiter.allow("c", now=12.0)[0] is True
