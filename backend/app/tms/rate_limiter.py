"""Per-API-key async Token Bucket rate limiter with interactive headroom protection.

Why this exists:
    Dellivery Mock TMS enforces a strict 30 requests/minute limit per API key.
    If background polling (`/internal/tick`) bursts 30 requests, live customer chats
    or `/api/eval/*` requests sharing that key would get hit with HTTP 429s.

Design:
    - Buckets are keyed by `sha256(api_key)[:16]` (never storing raw keys) inside a
      bounded LRU `OrderedDict` (`max_keys=1000`) to prevent unbounded memory growth.
    - Every key has a master bucket capped at 26 req/min (burst 5) so combined
      interactive + background traffic stays safely below the 30 req/min ceiling.
    - Background traffic (`is_background=True`) ALSO passes through a stricter
      20 req/min (burst 3) soft-cap bucket, preserving headroom for interactive turns.
    - Uses a reservation (debt) token bucket + `time.monotonic()` so the `asyncio.Lock`
      is NEVER held while sleeping, eliminating thundering herds and head-of-line blocking.
    - Cancelling mid-wait cleanly refunds both master and background tokens.
"""

from __future__ import annotations

import asyncio
import hashlib
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field


def tenant_hash_for_key(api_key: str) -> str:
    """Return the deterministic 16-char SHA-256 tenant hash for an API key."""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]


@dataclass
class _TokenBucket:
    """Async token bucket using monotonic time and lock-free sleep reservations."""

    rate_per_second: float
    capacity: float
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    _tokens: float = field(init=False)
    _last_refill: float = field(init=False)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.rate_per_second <= 0:
            raise ValueError("rate_per_second must be > 0")
        if self.capacity < 1.0:
            raise ValueError("capacity must be >= 1.0")
        self._tokens = float(self.capacity)
        self._last_refill = self.clock()

    async def acquire(self) -> float:
        """Reserve 1 token, sleeping outside the lock if needed. Returns seconds waited."""
        async with self._lock:
            now = self.clock()
            elapsed = max(0.0, now - self._last_refill)
            self._tokens = min(self.capacity, self._tokens + elapsed * self.rate_per_second)
            self._last_refill = now

            # Deduct 1 token immediately to reserve our exact future slot.
            # If tokens drops below 0, we owe (-tokens / rate_per_second) seconds.
            self._tokens -= 1.0
            wait_seconds = 0.0 if self._tokens >= 0.0 else (-self._tokens) / self.rate_per_second

        if wait_seconds > 0.0:
            try:
                await self.sleep(wait_seconds)
            except asyncio.CancelledError:
                await self.refund()
                raise

        return wait_seconds

    async def refund(self) -> None:
        """Refund 1 reserved token (clamped to capacity) after cancellation."""
        async with self._lock:
            self._tokens = min(self.capacity, self._tokens + 1.0)

    def available_tokens(self) -> float:
        """Non-mutating snapshot of currently available tokens (for diagnostics/tests)."""
        now = self.clock()
        elapsed = max(0.0, now - self._last_refill)
        return min(self.capacity, self._tokens + elapsed * self.rate_per_second)


@dataclass
class _KeyBuckets:
    master: _TokenBucket
    background: _TokenBucket


class PerKeyRateLimiter:
    """Manages isolated rate-limit buckets per TMS API key (bounded LRU by SHA-256 hash)."""

    def __init__(
        self,
        *,
        interactive_rpm: float = 26.0,
        interactive_burst: float = 5.0,
        background_rpm: float = 20.0,
        background_burst: float = 3.0,
        max_keys: int = 1000,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if max_keys < 1:
            raise ValueError("max_keys must be >= 1")
        self._interactive_rate = interactive_rpm / 60.0
        self._interactive_burst = interactive_burst
        self._background_rate = background_rpm / 60.0
        self._background_burst = background_burst
        self._max_keys = max_keys
        self._clock = clock
        self._sleep = sleep
        self._buckets: OrderedDict[str, _KeyBuckets] = OrderedDict()

    def _get_or_create(self, key_hash: str) -> _KeyBuckets:
        pair = self._buckets.get(key_hash)
        if pair is not None:
            self._buckets.move_to_end(key_hash)
            return pair

        pair = _KeyBuckets(
            master=_TokenBucket(
                rate_per_second=self._interactive_rate,
                capacity=self._interactive_burst,
                clock=self._clock,
                sleep=self._sleep,
            ),
            background=_TokenBucket(
                rate_per_second=self._background_rate,
                capacity=self._background_burst,
                clock=self._clock,
                sleep=self._sleep,
            ),
        )
        self._buckets[key_hash] = pair
        while len(self._buckets) > self._max_keys:
            self._buckets.popitem(last=False)
        return pair

    async def acquire(self, api_key: str, *, is_background: bool = False) -> float:
        """Acquire permission for one TMS request under `api_key`.

        Returns total seconds waited across applicable buckets.
        """
        key_hash = tenant_hash_for_key(api_key)
        buckets = self._get_or_create(key_hash)

        waited = 0.0
        if is_background:
            # Fixed acquisition order (background -> master) prevents deadlocks while
            # capping background polling at 20 RPM and total key usage at 26 RPM.
            waited += await buckets.background.acquire()
            try:
                waited += await buckets.master.acquire()
            except asyncio.CancelledError:
                await buckets.background.refund()
                raise
            return waited

        waited += await buckets.master.acquire()
        return waited

    def tracked_key_hashes(self) -> list[str]:
        """Return currently tracked tenant hashes (safe for diagnostics; never raw keys)."""
        return list(self._buckets.keys())
