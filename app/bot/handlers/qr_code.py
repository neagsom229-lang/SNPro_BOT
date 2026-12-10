from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.states import QRFlow
from app.config import Settings
from app.db import repo
from app.i18n.loader import t
from app.jobs.queue import JobQueue, JobRequest
from app.jobs.service import JobLimitError, cleanup_job_dir, ensure_job_allowed, job_work_dir
from app.tools.qr_code import MAX_QR_TEXT_LENGTH, generate_qr_png
from app.utils.telegram import safe_html

logger = logging.getLogger(__name__)
router = Router()


def _confirm_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Confirm" if lang == "en" else "✅ បញ្ជាក់", callback_data="qr:confirm"),
                InlineKeyboardButton(text="❌ Cancel" if lang == "en" else "❌ បោះបង់", callback_data="qr:cancel"),
            ]
        ]
    )


def _cancel_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="❌ Cancel" if lang == "en" else "❌ បោះបង់", callback_data="qr:cancel")]]
    )


@router.callback_query(F.data == "tool:qr_code")
async def start_qr(callback: CallbackQuery, state: FSMContext, db_path) -> None:  # noqa: ANN001
    user = callback.from_user
    lang = repo.get_user_language(db_path, user.id)
    await state.clear()
    await state.set_state(QRFlow.waiting_for_text)
    await callback.message.answer(t(lang, "qr_prompt"), reply_markup=_cancel_keyboard(lang))
    await callback.answer()


@router.callback_query(F.data.startswith("tool:soon:"))
async def tool_soon(callback: CallbackQuery, db_path) -> None:  # noqa: ANN001
    lang = repo.get_user_language(db_path, callback.from_user.id)
    await callback.answer(t(lang, "tools_coming"), show_alert=True)


@router.callback_query(F.data == "qr:cancel")
async def qr_cancel(callback: CallbackQuery, state: FSMContext, db_path) -> None:  # noqa: ANN001
    lang = repo.get_user_language(db_path, callback.from_user.id)
    await state.clear()
    await callback.message.answer(t(lang, "flow_cancelled"))
    await callback.answer()


@router.message(QRFlow.waiting_for_text)
async def qr_receive_text(message: Message, state: FSMContext, db_path) -> None:  # noqa: ANN001
    user = message.from_user
    if user is None:
        return
    lang = repo.get_user_language(db_path, user.id)
    text = (message.text or "").strip()
    if not text:
        await message.answer(t(lang, "send_text_only"), reply_markup=_cancel_keyboard(lang))
        return
    if len(text) > MAX_QR_TEXT_LENGTH:
        await message.answer(t(lang, "text_too_long", max=MAX_QR_TEXT_LENGTH), reply_markup=_cancel_keyboard(lang))
        return

    await state.update_data(qr_text=text)
    await state.set_state(QRFlow.confirming)
    preview = safe_html(text if len(text) <= 200 else text[:200] + "...")
    prompt = t(lang, "qr_confirm", preview=preview)
    await message.answer(prompt, reply_markup=_confirm_keyboard(lang))


@router.callback_query(QRFlow.confirming, F.data == "qr:confirm")
async def qr_confirm(callback: CallbackQuery, state: FSMContext, db_path, settings: Settings, job_queue: JobQueue) -> None:  # noqa: ANN001
    user = callback.from_user
    lang = repo.get_user_language(db_path, user.id)
    data = await state.get_data()
    text = (data.get("qr_text") or "").strip()
    if not text:
        await state.clear()
        await callback.message.answer(t(lang, "session_expired"))
        await callback.answer()
        return

    try:
        ensure_job_allowed(settings, user.id)
    except JobLimitError:
        await callback.answer(t(lang, "job_limit"), show_alert=True)
        return

    job_id = repo.create_job(settings.db_path, user.id, callback.message.chat.id, "qr_code", text[:120])
    work_dir = job_work_dir(settings, job_id)

    def runner(out_dir):
        return generate_qr_png(text, out_dir)

    try:
        await job_queue.enqueue(
            JobRequest(
                job_id=job_id,
                chat_id=callback.message.chat.id,
                telegram_user_id=user.id,
                tool="qr_code",
                work_dir=work_dir,
                runner=runner,
                success_message=t(lang, "qr_ready"),
            )
        )
    except Exception:
        repo.update_job(settings.db_path, job_id, status="failure", message="Could not enqueue job")
        cleanup_job_dir(settings, job_id)
        logger.exception("Failed to enqueue QR job_id=%s", job_id)
        await callback.message.answer(t(lang, "job_failed"))
        await state.clear()
        await callback.answer()
        return

    await state.clear()
    await callback.message.answer(t(lang, "qr_queued", id=job_id))
    await callback.answer()
