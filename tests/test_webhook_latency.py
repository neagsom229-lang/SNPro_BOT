from __future__ import annotations

import asyncio
import time

from aiogram import Bot, Dispatcher
from aiohttp.test_utils import TestClient, TestServer

from app.config import Settings
from app.db.base import init_db
from app.web.server import create_web_app


class DummyDispatcher(Dispatcher):
    def __init__(self):
        super().__init__()

    async def feed_update(self, bot, update, **kwargs):  # noqa: ANN001
        return None


def test_webhook_latency_mocked(db_path):
    async def _run():
        settings = Settings(
            bot_token="123456:TEST",
            webhook_secret="secret123",
            public_base_url="https://example.com",
            port=8080,
            bot_mode="webhook",
            allowed_user_ids=set(),
            data_dir=db_path.parent,
            tmp_dir=db_path.parent / "tmp",
        )
        init_db(settings.db_path)
        bot = Bot(token="123456:TEST")
        dp = DummyDispatcher()
        app = create_web_app(settings, bot, dp)
        server = TestServer(app)
        client = TestClient(server)
        await client.start_server()
        try:
            payload = {
                "update_id": 999,
                "message": {
                    "message_id": 1,
                    "date": 0,
                    "chat": {"id": 1, "type": "private"},
                    "from": {"id": 1, "is_bot": False, "first_name": "T"},
                    "text": "/start",
                },
            }
            headers = {"X-Telegram-Bot-Api-Secret-Token": "secret123"}
            # warmup
            await client.post(settings.webhook_path, json=payload, headers=headers)

            samples = []
            for i in range(30):
                p = dict(payload)
                p["update_id"] = 1000 + i
                t0 = time.perf_counter()
                resp = await client.post(settings.webhook_path, json=p, headers=headers)
                dt = (time.perf_counter() - t0) * 1000
                assert resp.status == 200
                samples.append(dt)

            samples.sort()
            p95 = samples[int(len(samples) * 0.95) - 1]
            avg = sum(samples) / len(samples)
            # Local mocked test should be fast.
            assert p95 < 500, f"p95 too high: {p95:.2f}ms avg={avg:.2f}ms"
            print(f"WEBHOOK_LATENCY avg_ms={avg:.2f} p95_ms={p95:.2f} n={len(samples)}")
        finally:
            await client.close()
            await bot.session.close()

    asyncio.run(_run())
