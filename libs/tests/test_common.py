from libs.common.config import Settings, get_settings
from libs.common.errors import AuthorizationError, TenantIsolationError
from libs.common.ids import content_hash, deterministic_uuid
from libs.common.retry import AsyncRateLimiter


def test_settings_defaults_are_local_safe():
    s = Settings()
    assert s.llm_provider == "stub"
    assert "not investment advice" in s.disclaimer.lower()
    assert s.edgar_max_rps < 10
    assert s.postgres_dsn.startswith("postgresql+psycopg://")


def test_settings_singleton():
    assert get_settings() is get_settings()


def test_ids_are_deterministic():
    a = deterministic_uuid("AAPL", "0000320193-24-000123", "0")
    b = deterministic_uuid("AAPL", "0000320193-24-000123", "0")
    c = deterministic_uuid("AAPL", "0000320193-24-000123", "1")
    assert a == b
    assert a != c
    assert content_hash("abc") == content_hash("abc")
    assert content_hash("abc") != content_hash("abd")


async def test_rate_limiter_spaces_calls():
    now = [0.0]
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        now[0] += seconds

    limiter = AsyncRateLimiter(10, clock=lambda: now[0])
    import libs.common.retry as retry_mod

    original = retry_mod.asyncio.sleep
    retry_mod.asyncio.sleep = fake_sleep
    try:
        await limiter.acquire()
        await limiter.acquire()
    finally:
        retry_mod.asyncio.sleep = original
    assert sleeps and sleeps[0] >= 0.09


def test_error_hierarchy():
    assert issubclass(TenantIsolationError, AuthorizationError)
    assert AuthorizationError("no").http_status == 403
