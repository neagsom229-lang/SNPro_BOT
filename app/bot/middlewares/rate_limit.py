from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware

from app.i18n.loader import t


class RateLimitMiddleware(BaseMiddleware):
    def __init__(self, max_per_minute: int) -> None:
        self.max_per_minute = max(1, max_per_minute)
        self._events: dict[int, deque[float]] = defaultdict(deque)

    def _allow(self, user_id: int) -> bool:
        now = time.monotonic()
        window_start = now - 60.0
        q = self._events[user_id]
        while q and q[0] < window_start:
            q.popleft()
        if len(q) >= self.max_per_minute:
            return False
        q.append(now)
        return True

    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        user_id = getattr(user, "id", None)
        if user_id is not None and not self._allow(int(user_id)):
            lang = data.get("lang", "en")
            answer = getattr(event, "answer", None)
            if callable(answer):
                try:
                    await answer(t(lang, "rate_limited"), show_alert=True)
                except TypeError:
                    await answer(t(lang, "rate_limited"))
            return None
        return await handler(event, data)
