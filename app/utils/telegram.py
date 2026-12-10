from __future__ import annotations

import asyncio
import html
import logging
from typing import Awaitable, Callable, TypeVar

from aiogram.exceptions import TelegramNetworkError, TelegramRetryAfter

logger = logging.getLogger(__name__)
T = TypeVar("T")


def safe_html(text: str) -> str:
    return html.escape(text or "", quote=False)


async def call_with_retry(fn: Callable[[], Awaitable[T]], *, attempts: int = 3, label: str = "telegram_call") -> T:
    last_exc: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return await fn()
        except TelegramRetryAfter as e:
            last_exc = e
            delay = float(getattr(e, "retry_after", 1)) + 0.5
            logger.warning("RetryAfter on %s attempt=%s delay=%.1fs", label, attempt, delay)
            await asyncio.sleep(delay)
        except TelegramNetworkError as e:
            last_exc = e
            if attempt >= attempts:
                break
            delay = min(2 * attempt, 5)
            logger.warning("Network error on %s attempt=%s delay=%ss", label, attempt, delay)
            await asyncio.sleep(delay)
    assert last_exc is not None
    raise last_exc
