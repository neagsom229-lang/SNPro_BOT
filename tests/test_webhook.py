from __future__ import annotations

import asyncio

from aiogram import Bot, Dispatcher
from aiohttp.test_utils import TestClient, TestServer

from app.config import Settings
from app.db.base import init_db
from app.web.server import create_web_app


def make_settings(db_path, webhook_secret="secret123"):
    settings = Settings(
        bot_token="123456:TEST",
        webhook_secret=webhook_secret,
        public_base_url="https://example.com",
        port=8080,
        bot_mode="webhook",
        allowed_user_ids=set(),
        data_dir=db_path.parent,
        tmp_dir=db_path.parent / "tmp",
    )
    # Ensure the DB the server will use is initialized.
    init_db(settings.db_path)
    return settings


class DummyDispatcher(Dispatcher):
    def __init__(self):
        super().__init__()
        self.updates = []

    async def feed_update(self, bot, update, **kwargs):  # noqa: ANN001
        self.updates.append(update.update_id)


async def _make_client(db_path, secret="secret123"):
    settings = make_settings(db_path, webhook_secret=secret)
    bot = Bot(token="123456:TEST")
    dp = DummyDispatcher()
    app = create_web_app(settings, bot, dp)
    server = TestServer(app)
    client = TestClient(server)
    await client.start_server()
    return settings, bot, dp, client


def test_healthz(db_path):
    async def _run():
        _settings, bot, _dp, client = await _make_client(db_path)
        try:
            resp = await client.get("/healthz")
            assert resp.status == 200
            data = await resp.json()
            assert data["status"] == "ok"
        finally:
            await client.close()
            await bot.session.close()

    asyncio.run(_run())


def test_webhook_rejects_wrong_secret(db_path):
    async def _run():
        settings, bot, dp, client = await _make_client(db_path, secret="right")
        try:
            resp = await client.post(
                settings.webhook_path,
                json={"update_id": 1, "message": {"message_id": 1, "date": 0, "chat": {"id": 1, "type": "private"}, "text": "/start"}},
                headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"},
            )
            assert resp.status == 401
            assert dp.updates == []
        finally:
            await client.close()
            await bot.session.close()

    asyncio.run(_run())


def test_webhook_accepts_valid_secret_and_dedupes(db_path):
    async def _run():
        settings, bot, dp, client = await _make_client(db_path, secret="right")
        try:
            payload = {
                "update_id": 100,
                "message": {
                    "message_id": 1,
                    "date": 0,
                    "chat": {"id": 1, "type": "private"},
                    "from": {"id": 1, "is_bot": False, "first_name": "T"},
                    "text": "/start",
                },
            }
            headers = {"X-Telegram-Bot-Api-Secret-Token": "right"}
            resp1 = await client.post(settings.webhook_path, json=payload, headers=headers)
            assert resp1.status == 200
            # Give background task time to run.
            await asyncio.sleep(0.05)

            resp2 = await client.post(settings.webhook_path, json=payload, headers=headers)
            assert resp2.status == 200
            body2 = await resp2.json()
            assert body2.get("duplicate") is True
            await asyncio.sleep(0.05)

            assert dp.updates.count(100) == 1
        finally:
            await client.close()
            await bot.session.close()

    asyncio.run(_run())
