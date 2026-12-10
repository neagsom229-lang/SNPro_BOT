from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.handlers.wake import maybe_auto_wake
from app.db import repo
from app.i18n.loader import t

router = Router()


def _lang(db_path, user_id: int) -> str:
    return repo.get_user_language(db_path, user_id)


def _start_keyboard(lang: str, settings) -> InlineKeyboardMarkup:  # noqa: ANN001
    url = (getattr(settings, "snpro_web_url", "") or "").strip()
    rows = []
    if url:
        rows.append([InlineKeyboardButton(text=t(lang, "btn_open_website"), url=url)])
    rows.append([InlineKeyboardButton(text=t(lang, "btn_wake"), callback_data="wake:start")])
    rows.append([InlineKeyboardButton(text=t(lang, "btn_tools"), callback_data="menu:tools")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(CommandStart())
async def cmd_start(message: Message, db_path, settings, state: FSMContext, wake_service=None) -> None:  # noqa: ANN001
    user = message.from_user
    if user is None:
        return
    await state.clear()
    repo.upsert_user(db_path, user.id, user.username, user.first_name)
    lang = _lang(db_path, user.id)
    await message.answer(t(lang, "start"), reply_markup=_start_keyboard(lang, settings))
    # Quiet wake at most once every 10 minutes.
    if wake_service is not None:
        await maybe_auto_wake(wake_service)


@router.message(Command("help"))
async def cmd_help(message: Message, db_path) -> None:  # noqa: ANN001
    user = message.from_user
    if user is None:
        return
    repo.upsert_user(db_path, user.id, user.username, user.first_name)
    await message.answer(t(_lang(db_path, user.id), "help"))
