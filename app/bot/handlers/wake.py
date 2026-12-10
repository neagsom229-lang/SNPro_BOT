from __future__ import annotations

import asyncio
import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.db import repo
from app.i18n.loader import t
from app.services.wake import WakeService

logger = logging.getLogger(__name__)
router = Router()


def wake_button(lang: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=t(lang, "btn_wake"), callback_data="wake:start")


def retry_wake_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t(lang, "btn_retry"), callback_data="wake:start")],
            [InlineKeyboardButton(text=t(lang, "btn_main_menu"), callback_data="menu:main")],
        ]
    )


async def _run_wake(message: Message, wake_service: WakeService, lang: str) -> None:
    result = await wake_service.wake()
    if result.error == "already_running":
        await message.edit_text(t(lang, "wake_already_running"))
        return
    if result.ok:
        await message.edit_text(
            t(lang, "wake_success", seconds=f"{result.elapsed_seconds:.1f}")
        )
    else:
        await message.edit_text(t(lang, "wake_failed"), reply_markup=retry_wake_keyboard(lang))


@router.message(Command("wake"))
async def cmd_wake(message: Message, db_path, wake_service: WakeService) -> None:  # noqa: ANN001
    user = message.from_user
    if user is None:
        return
    lang = repo.get_user_language(db_path, user.id)
    status_msg = await message.answer(t(lang, "wake_waiting"))
    asyncio.create_task(_run_wake(status_msg, wake_service, lang))


@router.callback_query(F.data == "wake:start")
async def cb_wake(callback: CallbackQuery, db_path, wake_service: WakeService) -> None:  # noqa: ANN001
    lang = repo.get_user_language(db_path, callback.from_user.id)
    # Reply immediately, then edit in background.
    status_msg = await callback.message.answer(t(lang, "wake_waiting"))
    await callback.answer()
    asyncio.create_task(_run_wake(status_msg, wake_service, lang))


async def maybe_auto_wake(wake_service: WakeService) -> None:
    """Quiet background wake at most once every 10 minutes."""
    if not wake_service.can_auto_wake(600):
        return
    wake_service.mark_auto_wake()

    async def _quiet():
        try:
            await wake_service.wake()
        except Exception:
            logger.debug("Auto wake failed", exc_info=True)

    asyncio.create_task(_quiet())
