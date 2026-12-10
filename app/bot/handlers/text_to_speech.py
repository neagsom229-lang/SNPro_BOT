from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.states import TTSFlow
from app.config import Settings
from app.db import repo
from app.i18n.loader import t
from app.jobs.queue import JobQueue, JobRequest
from app.jobs.service import JobLimitError, cleanup_job_dir, ensure_job_allowed, job_work_dir
from app.tools.text_to_speech import MAX_TTS_CHARS, SUPPORTED_LANGUAGES, generate_tts_mp3
from app.utils.telegram import safe_html

logger = logging.getLogger(__name__)
router = Router()


def _cancel_kb(lang: str) -> InlineKeyboardMarkup:
    label = "❌ Cancel" if lang == "en" else "❌ បោះបង់"
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=label, callback_data="tts:cancel")]])


def _lang_keyboard() -> InlineKeyboardMarkup:
    # Compact selection of common languages.
    rows = [
        [InlineKeyboardButton(text="English", callback_data="tts:lang:en"),
         InlineKeyboardButton(text="Khmer", callback_data="tts:lang:km")],
        [InlineKeyboardButton(text="Chinese", callback_data="tts:lang:zh"),
         InlineKeyboardButton(text="Japanese", callback_data="tts:lang:ja")],
        [InlineKeyboardButton(text="Korean", callback_data="tts:lang:ko"),
         InlineKeyboardButton(text="Vietnamese", callback_data="tts:lang:vi")],
        [InlineKeyboardButton(text="French", callback_data="tts:lang:fr"),
         InlineKeyboardButton(text="Spanish", callback_data="tts:lang:es")],
        [InlineKeyboardButton(text="❌ Cancel", callback_data="tts:cancel")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _confirm_kb(lang: str, slow: bool) -> InlineKeyboardMarkup:
    slow_label = ("Slow: ON" if slow else "Slow: OFF") if lang == "en" else ("យឺត: បើក" if slow else "យឺត: បិទ")
    confirm = "✅ Confirm" if lang == "en" else "✅ បញ្ជាក់"
    cancel = "❌ Cancel" if lang == "en" else "❌ បោះបង់"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=slow_label, callback_data="tts:toggle_slow")],
            [
                InlineKeyboardButton(text=confirm, callback_data="tts:confirm"),
                InlineKeyboardButton(text=cancel, callback_data="tts:cancel"),
            ],
        ]
    )


@router.callback_query(F.data == "tool:text_to_speech")
async def start_tts(callback: CallbackQuery, state: FSMContext, db_path) -> None:  # noqa: ANN001
    user = callback.from_user
    lang = repo.get_user_language(db_path, user.id)
    await state.clear()
    await state.set_state(TTSFlow.waiting_for_text)
    msg = t(lang, "tts_prompt")
    await callback.message.answer(msg, reply_markup=_cancel_kb(lang))
    await callback.answer()


@router.callback_query(F.data == "tts:cancel")
async def tts_cancel(callback: CallbackQuery, state: FSMContext, db_path) -> None:  # noqa: ANN001
    lang = repo.get_user_language(db_path, callback.from_user.id)
    await state.clear()
    await callback.message.answer(t(lang, "flow_cancelled"))
    await callback.answer()


@router.message(TTSFlow.waiting_for_text)
async def tts_receive_text(message: Message, state: FSMContext, db_path) -> None:  # noqa: ANN001
    user = message.from_user
    if user is None:
        return
    lang = repo.get_user_language(db_path, user.id)
    text = (message.text or "").strip()
    if not text:
        await message.answer(t(lang, "send_text_only"), reply_markup=_cancel_kb(lang))
        return
    if len(text) > MAX_TTS_CHARS:
        await message.answer(t(lang, "text_too_long", max=MAX_TTS_CHARS), reply_markup=_cancel_kb(lang))
        return
    await state.update_data(tts_text=text, tts_lang="en", tts_slow=False)
    await state.set_state(TTSFlow.choosing_language)
    await message.answer(t(lang, "tts_choose_lang"), reply_markup=_lang_keyboard())


@router.callback_query(TTSFlow.choosing_language, F.data.startswith("tts:lang:"))
async def tts_choose_lang(callback: CallbackQuery, state: FSMContext, db_path) -> None:  # noqa: ANN001
    user = callback.from_user
    lang = repo.get_user_language(db_path, user.id)
    code = (callback.data or "").split(":")[-1]
    if code not in SUPPORTED_LANGUAGES:
        code = "en"
    await state.update_data(tts_lang=code, tts_slow=False)
    await state.set_state(TTSFlow.confirming)
    await _show_confirm(callback.message, state, lang)
    await callback.answer()


async def _show_confirm(message: Message, state: FSMContext, ui_lang: str) -> None:
    data = await state.get_data()
    text = (data.get("tts_text") or "")
    tts_lang = data.get("tts_lang", "en")
    slow = bool(data.get("tts_slow", False))
    preview = safe_html(text if len(text) <= 200 else text[:200] + "...")
    lang_name = SUPPORTED_LANGUAGES.get(tts_lang, tts_lang)
    prompt = (
        f"Text to Speech\n\nLanguage: {lang_name}\nSlow: {'ON' if slow else 'OFF'}\nText: {preview}\n\nConfirm to generate?"
        if ui_lang == "en"
        else f"អត្ថបទទៅជាសំឡេង\n\nភាសា: {lang_name}\nយឺត: {'បើក' if slow else 'បិទ'}\nអត្ថបទ: {preview}\n\nបញ្ជាក់ដើម្បីបង្កើត?"
    )
    await message.answer(prompt, reply_markup=_confirm_kb(ui_lang, slow))


@router.callback_query(TTSFlow.confirming, F.data == "tts:toggle_slow")
async def tts_toggle_slow(callback: CallbackQuery, state: FSMContext, db_path) -> None:  # noqa: ANN001
    lang = repo.get_user_language(db_path, callback.from_user.id)
    data = await state.get_data()
    slow = not bool(data.get("tts_slow", False))
    await state.update_data(tts_slow=slow)
    # Edit message to reflect toggle
    tts_lang = data.get("tts_lang", "en")
    text = (data.get("tts_text") or "")
    preview = safe_html(text if len(text) <= 200 else text[:200] + "...")
    lang_name = SUPPORTED_LANGUAGES.get(tts_lang, tts_lang)
    prompt = (
        f"Text to Speech\n\nLanguage: {lang_name}\nSlow: {'ON' if slow else 'OFF'}\nText: {preview}\n\nConfirm to generate?"
        if lang == "en"
        else f"អត្ថបទទៅជាសំឡេង\n\nភាសា: {lang_name}\nយឺត: {'បើក' if slow else 'បិទ'}\nអត្ថបទ: {preview}\n\nបញ្ជាក់ដើម្បីបង្កើត?"
    )
    await callback.message.edit_text(prompt, reply_markup=_confirm_kb(lang, slow))
    await callback.answer()


@router.callback_query(TTSFlow.confirming, F.data == "tts:confirm")
async def tts_confirm(callback: CallbackQuery, state: FSMContext, db_path, settings: Settings, job_queue: JobQueue) -> None:  # noqa: ANN001
    user = callback.from_user
    ui_lang = repo.get_user_language(db_path, user.id)
    data = await state.get_data()
    text = (data.get("tts_text") or "").strip()
    tts_lang = data.get("tts_lang", "en")
    slow = bool(data.get("tts_slow", False))
    if not text:
        await state.clear()
        await callback.message.answer(t(ui_lang, "session_expired"))
        await callback.answer()
        return

    try:
        ensure_job_allowed(settings, user.id)
    except JobLimitError:
        await callback.answer(t(ui_lang, "job_limit"), show_alert=True)
        return

    job_id = repo.create_job(settings.db_path, user.id, callback.message.chat.id, "text_to_speech", text[:120])
    work_dir = job_work_dir(settings, job_id)

    def runner(out_dir):
        return generate_tts_mp3(text, tts_lang, out_dir, slow=slow)

    try:
        await job_queue.enqueue(
            JobRequest(
                job_id=job_id,
                chat_id=callback.message.chat.id,
                telegram_user_id=user.id,
                tool="text_to_speech",
                work_dir=work_dir,
                runner=runner,
                success_message=t(ui_lang, "tts_ready"),
            )
        )
    except Exception:
        repo.update_job(settings.db_path, job_id, status="failure", message="Could not enqueue job")
        cleanup_job_dir(settings, job_id)
        logger.exception("Failed to enqueue TTS job_id=%s", job_id)
        await callback.message.answer(t(ui_lang, "job_failed"))
        await state.clear()
        await callback.answer()
        return

    await state.clear()
    await callback.message.answer(t(ui_lang, "tts_queued", id=job_id))
    await callback.answer()
