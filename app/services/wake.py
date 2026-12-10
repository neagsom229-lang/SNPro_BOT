from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

import aiohttp


@dataclass
class WakeResult:
    ok: bool
    elapsed_seconds: float
    error: str = ""


class WakeService:
    def __init__(self, base_url: str, timeout_seconds: int = 90) -> None:
        self.base_url = (base_url or "").rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._lock = asyncio.Lock()
        self._last_auto_wake: float = 0.0

    @property
    def url(self) -> str:
        return f"{self.base_url}/healthz"

    def can_auto_wake(self, interval_seconds: int = 600) -> bool:
        return (time.monotonic() - self._last_auto_wake) >= interval_seconds

    def mark_auto_wake(self) -> None:
        self._last_auto_wake = time.monotonic()

    async def wake(self) -> WakeResult:
        """Wake the website. Only one wake request at a time."""
        if self._lock.locked():
            return WakeResult(ok=False, elapsed_seconds=0.0, error="already_running")

        async with self._lock:
            start = time.monotonic()
            deadline = start + self.timeout_seconds
            attempt = 0
            last_error = ""
            timeout = aiohttp.ClientTimeout(total=15)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                while time.monotonic() < deadline:
                    attempt += 1
                    try:
                        async with session.get(self.url) as resp:
                            # any HTTP response means server is reachable
                            if 200 <= resp.status < 500:
                                elapsed = time.monotonic() - start
                                return WakeResult(ok=True, elapsed_seconds=elapsed)
                            last_error = f"http_{resp.status}"
                    except Exception:
                        last_error = "network"
                    # retry delay, but don't overshoot deadline
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    await asyncio.sleep(min(5.0, remaining))
            elapsed = time.monotonic() - start
            return WakeResult(ok=False, elapsed_seconds=elapsed, error=last_error or "timeout")
