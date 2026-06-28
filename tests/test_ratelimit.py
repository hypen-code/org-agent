import asyncio

from app.ratelimit import InMemoryTokenBucket


async def test_burst_then_deny_then_refill():
    bucket = InMemoryTokenBucket(capacity=3, refill_per_sec=1000)
    # capacity allows 3 immediate
    results = [await bucket.consume("u1") for _ in range(3)]
    assert all(r.allowed for r in results)

    # 4th denied (refill negligible within the same instant)
    slow = InMemoryTokenBucket(capacity=2, refill_per_sec=0.0001)
    assert (await slow.consume("u2")).allowed
    assert (await slow.consume("u2")).allowed
    denied = await slow.consume("u2")
    assert not denied.allowed
    assert denied.retry_after > 0


async def test_refill_restores_tokens():
    bucket = InMemoryTokenBucket(capacity=1, refill_per_sec=100)
    assert (await bucket.consume("k")).allowed
    assert not (await bucket.consume("k")).allowed
    await asyncio.sleep(0.05)  # ~5 tokens refilled, capped at 1
    assert (await bucket.consume("k")).allowed


async def test_per_user_isolation():
    bucket = InMemoryTokenBucket(capacity=1, refill_per_sec=0.0001)
    assert (await bucket.consume("a")).allowed
    assert (await bucket.consume("b")).allowed  # different key, own bucket
