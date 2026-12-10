from __future__ import annotations

import asyncio
import hmac
import logging
from typing import Any

from aiogram import Bot, Dispatcher
from aiogram.types import Update
from aiohttp import web

from app.config import Settings
from app.db import repo

logger = logging.getLogger(__name__)

SETTINGS_KEY: web.AppKey[Settings] = web.AppKey("settings")
BOT_KEY: web.AppKey[Bot] = web.AppKey("bot")
DISPATCHER_KEY: web.AppKey[Dispatcher] = web.AppKey("dispatcher")


async def healthz(_request: web.Request) -> web.Response:
    return web.json_response({"status": "ok"})


def create_web_app(settings: Settings, bot: Bot, dispatcher: Dispatcher, wake_service=None) -> web.Application:
    async def _process_update(update: Update) -> None:
        try:
            await dispatcher.feed_update(bot, update, db_path=settings.db_path, settings=settings, wake_service=wake_service)
        except Exception:
            logger.exception("Failed to process update_id=%s", update.update_id)

    async def telegram_webhook(request: web.Request) -> web.Response:
        # Verify secret header (constant-time compare).
        secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        expected = settings.webhook_secret
        if not expected or not hmac.compare_digest(secret, expected):
            return web.json_response({"ok": False, "error": "unauthorized"}, status=401)

        try:
            payload: dict[str, Any] = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "invalid_json"}, status=400)

        update_id = payload.get("update_id")
        if isinstance(update_id, int):
            # Ignore duplicate updates (Telegram may retry).
            if not repo.claim_update(settings.db_path, update_id):
                return web.json_response({"ok": True, "duplicate": True})

        try:
            update = Update.model_validate(payload)
        except Exception:
            logger.warning("Invalid Telegram update payload received")
            return web.json_response({"ok": False, "error": "invalid_update"}, status=400)

        # Answer webhook quickly; never process files inside the request.
        asyncio.create_task(_process_update(update))
        return web.json_response({"ok": True})

    app = web.Application()
    app[SETTINGS_KEY] = settings
    app[BOT_KEY] = bot
    app[DISPATCHER_KEY] = dispatcher
    app.router.add_get("/healthz", healthz)
    app.router.add_post(settings.webhook_path, telegram_webhook)
    return app
