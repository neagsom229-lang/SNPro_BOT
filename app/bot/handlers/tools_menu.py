from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.db import repo
from app.i18n.loader import t

router = Router()


def tools_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t(lang, "tool_qr"), callback_data="tool:qr_code")],
            [InlineKeyboardButton(text=t(lang, "tool_tts"), callback_data="tool:text_to_speech")],
            [InlineKeyboardButton(text=t(lang, "tool_combine"), callback_data="tool:combine_pdf")],
            [InlineKeyboardButton(text=t(lang, "tool_pdf2word"), callback_data="tool:pdf_to_word")],
            [InlineKeyboardButton(text=t(lang, "btn_main_menu"), callback_data="menu:main")],
        ]
    )


@router.message(Command("tools"))
async def cmd_tools(message: Message, db_path) -> None:  # noqa: ANN001
    user = message.from_user
    if user is None:
        return
    lang = repo.get_user_language(db_path, user.id)
    await message.answer(t(lang, "tools_menu"), reply_markup=tools_keyboard(lang))


@router.callback_query(F.data == "menu:tools")
async def cb_menu_tools(callback: CallbackQuery, db_path, state: FSMContext) -> None:  # noqa: ANN001
    lang = repo.get_user_language(db_path, callback.from_user.id)
    await state.clear()
    await callback.message.answer(t(lang, "tools_menu"), reply_markup=tools_keyboard(lang))
    await callback.answer()


@router.callback_query(F.data == "menu:main")
async def cb_menu_main(callback: CallbackQuery, db_path, state: FSMContext, settings) -> None:  # noqa: ANN001
    lang = repo.get_user_language(db_path, callback.from_user.id)
    await state.clear()
    # Reuse start keyboard
    url = (getattr(settings, "snpro_web_url", "") or "").strip()
    rows = []
    if url:
        rows.append([InlineKeyboardButton(text=t(lang, "btn_open_website"), url=url)])
    rows.append([InlineKeyboardButton(text=t(lang, "btn_wake"), callback_data="wake:start")])
    rows.append([InlineKeyboardButton(text=t(lang, "btn_tools"), callback_data="menu:tools")])
    await callback.message.answer(t(lang, "main_menu"), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await callback.answer()
