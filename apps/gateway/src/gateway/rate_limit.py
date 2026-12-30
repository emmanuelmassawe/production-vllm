"""Per-key token-bucket rate limiting.

Scope: single gateway replica, in-memory. Counters reset on restart. A shared
store (Redis) is the documented path if the gateway is ever scaled horizontally.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

from gateway.auth import KeyRecord
from gateway.config import Settings
from gateway.errors import RateLimitError


@dataclass
class _Bucket:
    capacity: float
    refill_per_second: float
    tokens: float
    last: float = field(default_factory=time.monotonic)

    @classmethod
    def full(cls, capacity: float, refill_per_second: float) -> _Bucket:
        """Create a bucket that starts completely full."""

        return cls(
            capacity=capacity,
            refill_per_second=refill_per_second,
            tokens=capacity,
        )

    def _refill(self, now: float) -> None:
        elapsed = max(0.0, now - self.last)
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_per_second)
        self.last = now

    def consume(self, amount: float) -> tuple[bool, float]:
        now = time.monotonic()
        self._refill(now)
        if self.tokens >= amount:
            self.tokens -= amount
            return True, 0.0
        missing = amount - self.tokens
        refill = self.refill_per_second
        retry_after = missing / refill if refill > 0 else self.capacity
        return False, retry_after


@dataclass
class _KeyState:
    rpm: _Bucket
    tpm: _Bucket


class RateLimiter:
    """Thread-safe token bucket limiter keyed by API key."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._lock = threading.Lock()
        self._states: dict[str, _KeyState] = {}

    def _state_for(self, key: KeyRecord) -> _KeyState:
        rpm_limit = key.rpm if key.rpm is not None else self._settings.rate_limit_rpm
        tpm_limit = key.tpm if key.tpm is not None else self._settings.rate_limit_tpm
        state = self._states.get(key.id)
        if state is None:
            state = _KeyState(
                rpm=_Bucket.full(float(rpm_limit), rpm_limit / 60.0),
                tpm=_Bucket.full(float(tpm_limit), tpm_limit / 60.0),
            )
            self._states[key.id] = state
        return state

    def check(self, key: KeyRecord, token_cost: int) -> None:
        """Consume rate-limit budget or raise :class:`RateLimitError`."""

        if not self._settings.rate_limit_enabled:
            return
        with self._lock:
            state = self._state_for(key)
            allowed_rpm, retry_rpm = state.rpm.consume(1.0)
            if not allowed_rpm:
                raise RateLimitError(
                    "Requests-per-minute limit exceeded",
                    retry_after=max(1.0, retry_rpm),
                )
            allowed_tpm, retry_tpm = state.tpm.consume(float(max(1, token_cost)))
            if not allowed_tpm:
                # Refund the RPM token so a TPM rejection is not double-charged.
                state.rpm.tokens = min(state.rpm.capacity, state.rpm.tokens + 1.0)
                raise RateLimitError(
                    "Tokens-per-minute limit exceeded",
                    retry_after=max(1.0, retry_tpm),
                )

    def reset(self) -> None:
        """Clear all buckets (used by tests)."""

        with self._lock:
            self._states.clear()
