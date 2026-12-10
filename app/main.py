from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiohttp import web

from app.bot.commands import setup_bot_commands
from app.bot.handlers.combine_pdf import router as combine_pdf_router
from app.bot.handlers.language import router as language_router
from app.bot.handlers.pdf_to_word import router as pdf_to_word_router
from app.bot.handlers.qr_code import router as qr_router
from app.bot.handlers.start import router as start_router
from app.bot.handlers.status_history import router as status_history_router
from app.bot.handlers.text_to_speech import router as tts_router
from app.bot.handlers.tools_menu import router as tools_menu_router
from app.bot.handlers.wake import router as wake_router
from app.bot.middlewares.auth import AuthMiddleware
from app.bot.middlewares.rate_limit import RateLimitMiddleware
from app.config import load_settings
from app.db import repo
from app.db.base import init_db
from app.jobs.cleanup import cleanup_stale_dirs
from app.jobs.queue import JobQueue
from app.logging_setup import setup_logging
from app.services.wake import WakeService
from app.web.server import create_web_app

logger = logging.getLogger(__name__)


def build_dispatcher(settings) -> Dispatcher:  # noqa: ANN001
    dp = Dispatcher()
    dp.message.middleware(AuthMiddleware(settings.allowed_user_ids))
    dp.callback_query.middleware(AuthMiddleware(settings.allowed_user_ids))
    dp.message.middleware(RateLimitMiddleware(settings.rate_limit_per_minute))
    dp.callback_query.middleware(RateLimitMiddleware(settings.rate_limit_per_minute))
    dp.include_router(start_router)
    dp.include_router(tools_menu_router)
    dp.include_router(wake_router)
    dp.include_router(qr_router)
    dp.include_router(tts_router)
    dp.include_router(combine_pdf_router)
    dp.include_router(pdf_to_word_router)
    dp.include_router(status_history_router)
    dp.include_router(language_router)
    return dp


async def on_startup(bot: Bot, settings) -> None:  # noqa: ANN001
    await setup_bot_commands(bot)
    if settings.bot_mode == "webhook":
        # Set webhook (Telegram will call us). Secret is sent to Telegram but not logged.
        await bot.set_webhook(
            url=settings.webhook_url,
            secret_token=settings.webhook_secret,
            allowed_updates=["message", "callback_query"],
            drop_pending_updates=False,
        )
        logger.info("Webhook registered")
    else:
        # Polling mode cannot work while a webhook is active.
        await bot.delete_webhook(drop_pending_updates=False)
        logger.info("Webhook deleted for polling mode")


async def on_shutdown(bot: Bot) -> None:
    await bot.session.close()
    logger.info("Bot stopped")


async def run_polling(settings) -> None:  # noqa: ANN001
    bot = Bot(token=settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = build_dispatcher(settings)
    queue = JobQueue(settings, bot)
    wake_service = WakeService(settings.snpro_web_url)
    queue.start()
    await on_startup(bot, settings)
    logger.info("Starting polling mode")
    try:
        await dp.start_polling(bot, db_path=settings.db_path, settings=settings, job_queue=queue, wake_service=wake_service)
    finally:
        await queue.stop()
        await on_shutdown(bot)


async def run_webhook(settings) -> None:  # noqa: ANN001
    settings.validate_for_mode()
    bot = Bot(token=settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = build_dispatcher(settings)
    queue = JobQueue(settings, bot)
    wake_service = WakeService(settings.snpro_web_url)
    dp["job_queue"] = queue
    dp["wake_service"] = wake_service
    app = create_web_app(settings, bot, dp, wake_service=wake_service)

    async def _startup(_app: web.Application) -> None:
        queue.start()
        await on_startup(bot, settings)
        logger.info("Webhook server starting on port %s", settings.port)

    async def _cleanup(_app: web.Application) -> None:
        # Do not delete webhook on shutdown by default; Render restarts are normal.
        await queue.stop()
        await on_shutdown(bot)

    app.on_startup.append(_startup)
    app.on_cleanup.append(_cleanup)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host="0.0.0.0", port=settings.port)
    await site.start()
    # Run forever.
    await asyncio.Event().wait()


def main() -> None:
    settings = load_settings()
    setup_logging(settings.log_level, secrets=[settings.bot_token, settings.webhook_secret])
    settings.validate_for_mode()
    init_db(settings.db_path)
    removed_jobs = cleanup_stale_dirs(settings.tmp_dir / "jobs", max_age_hours=24)
    removed_collect = cleanup_stale_dirs(settings.tmp_dir / "collect", max_age_hours=24)
    repo.cleanup_old_updates(settings.db_path, keep_hours=48)
    if removed_jobs or removed_collect:
        logger.info("Startup cleanup removed stale dirs jobs=%s collect=%s", removed_jobs, removed_collect)
    logger.info("SNPro BOT starting (mode=%s)", settings.bot_mode)

    if settings.bot_mode == "webhook":
        asyncio.run(run_webhook(settings))
    else:
        asyncio.run(run_polling(settings))


if __name__ == "__main__":
    main()
