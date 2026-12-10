from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.db import repo
from app.i18n.loader import t

router = Router()


def _keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="English", callback_data="lang:en"),
                InlineKeyboardButton(text="ខ្មែរ", callback_data="lang:km"),
            ]
        ]
    )


@router.message(Command("language"))
async def cmd_language(message: Message, db_path) -> None:  # noqa: ANN001
    user = message.from_user
    if user is None:
        return
    repo.upsert_user(db_path, user.id, user.username, user.first_name)
    lang = repo.get_user_language(db_path, user.id)
    await message.answer(t(lang, "language_prompt"), reply_markup=_keyboard())


@router.callback_query(F.data.startswith("lang:"))
async def cb_language(callback: CallbackQuery, db_path) -> None:  # noqa: ANN001
    user = callback.from_user
    if user is None:
        return
    lang = (callback.data or "").split(":", 1)[1]
    if lang not in {"en", "km"}:
        await callback.answer()
        return
    repo.upsert_user(db_path, user.id, user.username, user.first_name)
    repo.set_user_language(db_path, user.id, lang)
    await callback.message.answer(t(lang, f"language_set_{lang}"))
    await callback.answer()
