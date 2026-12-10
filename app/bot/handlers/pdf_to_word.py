from __future__ import annotations

import logging
import shutil
from pathlib import Path

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.states import PDFToWordFlow
from app.config import Settings
from app.db import repo
from app.i18n.loader import t
from app.jobs.queue import JobQueue, JobRequest
from app.jobs.service import JobLimitError, cleanup_job_dir, ensure_job_allowed, job_work_dir
from app.tools.pdf_to_word import convert_pdf_to_docx
from app.utils.files import (
    TELEGRAM_MAX_DOWNLOAD_BYTES,
    download_telegram_file,
    ensure_size_ok,
    safe_filename,
)
from app.utils.telegram import safe_html

logger = logging.getLogger(__name__)
router = Router()


def _cancel_kb(lang: str) -> InlineKeyboardMarkup:
    label = "❌ Cancel" if lang == "en" else "❌ បោះបង់"
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=label, callback_data="p2w:cancel")]])


def _confirm_kb(lang: str) -> InlineKeyboardMarkup:
    confirm = "✅ Confirm" if lang == "en" else "✅ បញ្ជាក់"
    cancel = "❌ Cancel" if lang == "en" else "❌ បោះបង់"
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=confirm, callback_data="p2w:confirm"), InlineKeyboardButton(text=cancel, callback_data="p2w:cancel")]])


def _collect_dir(settings: Settings, user_id: int) -> Path:
    p = settings.tmp_dir / "collect" / f"pdf_to_word_{user_id}"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _cleanup_collect(settings: Settings, user_id: int) -> None:
    p = settings.tmp_dir / "collect" / f"pdf_to_word_{user_id}"
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)


@router.callback_query(F.data == "tool:pdf_to_word")
async def start_p2w(callback: CallbackQuery, state: FSMContext, db_path, settings: Settings) -> None:  # noqa: ANN001
    user = callback.from_user
    lang = repo.get_user_language(db_path, user.id)
    await state.clear()
    _cleanup_collect(settings, user.id)
    _collect_dir(settings, user.id)
    await state.set_state(PDFToWordFlow.waiting_for_file)
    msg = "Send the PDF file you want to convert to Word (.docx)." if lang == "en" else "សូមផ្ញើឯកសារ PDF ដែលអ្នកចង់បម្លែងទៅ Word (.docx)។"
    await callback.message.answer(msg, reply_markup=_cancel_kb(lang))
    await callback.answer()


@router.callback_query(F.data == "p2w:cancel")
async def p2w_cancel(callback: CallbackQuery, state: FSMContext, db_path, settings: Settings) -> None:  # noqa: ANN001
    lang = repo.get_user_language(db_path, callback.from_user.id)
    _cleanup_collect(settings, callback.from_user.id)
    await state.clear()
    await callback.message.answer(t(lang, "flow_cancelled"))
    await callback.answer()


@router.message(PDFToWordFlow.waiting_for_file, F.document)
async def p2w_receive(message: Message, state: FSMContext, db_path, settings: Settings) -> None:  # noqa: ANN001
    user = message.from_user
    if user is None or message.document is None:
        return
    lang = repo.get_user_language(db_path, user.id)
    doc = message.document
    name = safe_filename(doc.file_name or "document.pdf")
    if Path(name).suffix.lower() != ".pdf":
        await message.answer("Please send a PDF file." if lang == "en" else "សូមផ្ញើឯកសារ PDF។", reply_markup=_cancel_kb(lang))
        return
    try:
        ensure_size_ok(doc.file_size, TELEGRAM_MAX_DOWNLOAD_BYTES)
    except ValueError as e:
        await message.answer(str(e), reply_markup=_cancel_kb(lang))
        return

    dest = _collect_dir(settings, user.id) / name
    try:
        await download_telegram_file(message.bot, doc.file_id, dest)
    except Exception:
        logger.exception("Failed to download PDF for pdf_to_word user_id=%s", user.id)
        await message.answer("Could not download this file. Please try again." if lang == "en" else "មិនអាចទាញយកឯកសារនេះបាន។ សូមព្យាយាមម្តងទៀត។")
        return

    await state.update_data(pdf_path=str(dest), pdf_name=name)
    await state.set_state(PDFToWordFlow.confirming)
    prompt = (f"Convert to Word?\n\nFile: {safe_html(name)}" if lang == "en" else f"បម្លែងទៅ Word?\n\nឯកសារ: {safe_html(name)}")
    await message.answer(prompt, reply_markup=_confirm_kb(lang))


@router.message(PDFToWordFlow.waiting_for_file)
async def p2w_unexpected(message: Message, db_path) -> None:  # noqa: ANN001
    user = message.from_user
    if user is None:
        return
    lang = repo.get_user_language(db_path, user.id)
    await message.answer(t(lang, "send_pdf_only"))


@router.callback_query(PDFToWordFlow.confirming, F.data == "p2w:confirm")
async def p2w_confirm(callback: CallbackQuery, state: FSMContext, db_path, settings: Settings, job_queue: JobQueue) -> None:  # noqa: ANN001
    user = callback.from_user
    lang = repo.get_user_language(db_path, user.id)
    data = await state.get_data()
    pdf_path = data.get("pdf_path")
    pdf_name = data.get("pdf_name", "document.pdf")
    if not pdf_path or not Path(pdf_path).exists():
        await state.clear()
        await callback.message.answer(t(lang, "session_expired"))
        await callback.answer()
        return
    try:
        ensure_job_allowed(settings, user.id)
    except JobLimitError:
        await callback.answer(t(lang, "job_limit"), show_alert=True)
        return

    job_id = repo.create_job(settings.db_path, user.id, callback.message.chat.id, "pdf_to_word", pdf_name[:120])
    work_dir = job_work_dir(settings, job_id)
    input_dir = work_dir / "inputs"
    input_dir.mkdir(parents=True, exist_ok=True)
    src = Path(pdf_path)
    dst = input_dir / src.name
    shutil.move(str(src), str(dst))
    _cleanup_collect(settings, user.id)

    def runner(out_dir: Path) -> Path:
        return convert_pdf_to_docx(dst, out_dir)

    try:
        await job_queue.enqueue(
            JobRequest(
                job_id=job_id,
                chat_id=callback.message.chat.id,
                telegram_user_id=user.id,
                tool="pdf_to_word",
                work_dir=work_dir,
                runner=runner,
                success_message=t(lang, "p2w_ready"),
            )
        )
    except Exception:
        repo.update_job(settings.db_path, job_id, status="failure", message="Could not enqueue job")
        cleanup_job_dir(settings, job_id)
        logger.exception("Failed to enqueue pdf_to_word job_id=%s", job_id)
        await state.clear()
        await callback.message.answer(t(lang, "job_failed"))
        await callback.answer()
        return

    await state.clear()
    await callback.message.answer(
        t(lang, "p2w_queued", id=job_id)
    )
    await callback.answer()
