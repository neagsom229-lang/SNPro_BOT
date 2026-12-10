from __future__ import annotations

import asyncio
import time
from pathlib import Path

from app.bot.middlewares.rate_limit import RateLimitMiddleware
from app.jobs.cleanup import cleanup_stale_dirs


class FakeMsg:
    def __init__(self):
        self.answers = []

    async def answer(self, text, **kwargs):
        self.answers.append(text)


class FakeUser:
    id = 1


class FakeChat:
    type = "private"


def test_rate_limit_blocks_after_limit():
    mw = RateLimitMiddleware(max_per_minute=2)
    msg = FakeMsg()
    data = {"event_from_user": FakeUser(), "event_chat": FakeChat(), "lang": "en"}
    called = {"n": 0}

    async def handler(event, data):
        called["n"] += 1

    asyncio.run(mw(handler, msg, data))
    asyncio.run(mw(handler, msg, data))
    asyncio.run(mw(handler, msg, data))  # should be blocked
    assert called["n"] == 2
    assert len(msg.answers) == 1


def test_cleanup_stale_dirs(tmp_path: Path):
    root = tmp_path / "jobs"
    old = root / "old"
    fresh = root / "fresh"
    old.mkdir(parents=True)
    fresh.mkdir(parents=True)
    # make old dir look old
    import os
    old_time = time.time() - (25 * 3600)
    os.utime(old, (old_time, old_time))
    removed = cleanup_stale_dirs(root, max_age_hours=24)
    assert removed == 1
    assert not old.exists()
    assert fresh.exists()
