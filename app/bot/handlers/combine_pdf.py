from __future__ import annotations

import logging
import shutil
from pathlib import Path

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.states import CombinePDFFlow
from app.config import Settings
from app.db import repo
from app.i18n.loader import t
from app.jobs.queue import JobQueue, JobRequest
from app.jobs.service import JobLimitError, cleanup_job_dir, ensure_job_allowed, job_work_dir
from app.tools.combine_pdf import ALLOWED_COMBINE_EXTS, combine_files_to_pdf
from app.utils.files import (
    TELEGRAM_MAX_DOWNLOAD_BYTES,
    download_telegram_file,
    ensure_size_ok,
    safe_filename,
)

logger = logging.getLogger(__name__)
router = Router()
MAX_FILES = 20


def _kb(lang: str) -> InlineKeyboardMarkup:
    done = "✅ Done" if lang == "en" else "✅ រួចរាល់"
    cancel = "❌ Cancel" if lang == "en" else "❌ បោះបង់"
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=done, callback_data="cpdf:done"), InlineKeyboardButton(text=cancel, callback_data="cpdf:cancel")]])


def _confirm_kb(lang: str) -> InlineKeyboardMarkup:
    confirm = "✅ Confirm" if lang == "en" else "✅ បញ្ជាក់"
    cancel = "❌ Cancel" if lang == "en" else "❌ បោះបង់"
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=confirm, callback_data="cpdf:confirm"), InlineKeyboardButton(text=cancel, callback_data="cpdf:cancel")]])


def _work_dir(settings: Settings, user_id: int) -> Path:
    p = settings.tmp_dir / "collect" / f"combine_pdf_{user_id}"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _cleanup_collect(settings: Settings, user_id: int) -> None:
    p = settings.tmp_dir / "collect" / f"combine_pdf_{user_id}"
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)


@router.callback_query(F.data == "tool:combine_pdf")
async def start_cpdf(callback: CallbackQuery, state: FSMContext, db_path, settings: Settings) -> None:  # noqa: ANN001
    user = callback.from_user
    lang = repo.get_user_language(db_path, user.id)
    await state.clear()
    _cleanup_collect(settings, user.id)
    _work_dir(settings, user.id)
    await state.set_state(CombinePDFFlow.waiting_for_files)
    await state.update_data(files=[])
    msg = (
        "Send the files you want to combine into one PDF (images, PDF, text, or video).\n"
        "Send them one by one, then press Done.\n"
        f"Max {MAX_FILES} files, 20 MB each."
    ) if lang == "en" else (
        "សូមផ្ញើឯកសារដែលអ្នកចង់បញ្ចូលគ្នាជា PDF មួយ (រូបភាព, PDF, អត្ថបទ, ឬវីដេអូ)។\n"
        "ផ្ញើម្តងមួយៗ រួចចុច រួចរាល់។\n"
        f"អតិបរមា {MAX_FILES} ឯកសារ, 20 MB មួយ។"
    )
    await callback.message.answer(msg, reply_markup=_kb(lang))
    await callback.answer()


@router.callback_query(F.data == "cpdf:cancel")
async def cpdf_cancel(callback: CallbackQuery, state: FSMContext, db_path, settings: Settings) -> None:  # noqa: ANN001
    user = callback.from_user
    lang = repo.get_user_language(db_path, user.id)
    _cleanup_collect(settings, user.id)
    await state.clear()
    await callback.message.answer(t(lang, "flow_cancelled"))
    await callback.answer()


@router.message(CombinePDFFlow.waiting_for_files, F.document)
async def cpdf_receive_document(message: Message, state: FSMContext, db_path, settings: Settings) -> None:  # noqa: ANN001
    user = message.from_user
    if user is None or message.document is None:
        return
    lang = repo.get_user_language(db_path, user.id)
    data = await state.get_data()
    files: list[str] = list(data.get("files", []))
    if len(files) >= MAX_FILES:
        await message.answer(f"Max {MAX_FILES} files reached. Press Done." if lang == "en" else f"ដល់ចំនួនអតិបរមា {MAX_FILES} ឯកសារ។ ចុច រួចរាល់។")
        return

    doc = message.document
    name = safe_filename(doc.file_name or "document")
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_COMBINE_EXTS:
        await message.answer("Unsupported file type. Send image/PDF/text/video files." if lang == "en" else "ប្រភេទឯកសារមិនគាំទ្រ។ សូមផ្ញើរូបភាព/PDF/អត្ថបទ/វីដេអូ។")
        return
    try:
        ensure_size_ok(doc.file_size, TELEGRAM_MAX_DOWNLOAD_BYTES)
    except ValueError as e:
        await message.answer(str(e))
        return

    dest = _work_dir(settings, user.id) / f"{len(files)+1:03d}_{name}"
    try:
        await download_telegram_file(message.bot, doc.file_id, dest)
    except Exception:
        logger.exception("Failed to download file for combine_pdf user_id=%s", user.id)
        await message.answer("Could not download this file. Please try again." if lang == "en" else "មិនអាចទាញយកឯកសារនេះបាន។ សូមព្យាយាមម្តងទៀត។")
        return

    files.append(str(dest))
    await state.update_data(files=files)
    await message.answer((f"Added ({len(files)} file(s)). Send more or press Done." if lang == "en" else f"បានបន្ថែម ({len(files)} ឯកសារ)។ ផ្ញើបន្ថែម ឬចុច រួចរាល់។"), reply_markup=_kb(lang))


@router.message(CombinePDFFlow.waiting_for_files, F.photo)
async def cpdf_receive_photo(message: Message, state: FSMContext, db_path, settings: Settings) -> None:  # noqa: ANN001
    user = message.from_user
    if user is None or not message.photo:
        return
    lang = repo.get_user_language(db_path, user.id)
    data = await state.get_data()
    files: list[str] = list(data.get("files", []))
    if len(files) >= MAX_FILES:
        await message.answer(f"Max {MAX_FILES} files reached. Press Done." if lang == "en" else f"ដល់ចំនួនអតិបរមា {MAX_FILES} ឯកសារ។ ចុច រួចរាល់។")
        return

    photo = message.photo[-1]
    try:
        ensure_size_ok(photo.file_size, TELEGRAM_MAX_DOWNLOAD_BYTES)
    except ValueError as e:
        await message.answer(str(e))
        return
    dest = _work_dir(settings, user.id) / f"{len(files)+1:03d}_photo.jpg"
    try:
        await download_telegram_file(message.bot, photo.file_id, dest)
    except Exception:
        logger.exception("Failed to download photo for combine_pdf user_id=%s", user.id)
        await message.answer("Could not download this photo. Please try again." if lang == "en" else "មិនអាចទាញយករូបភាពនេះបាន។ សូមព្យាយាមម្តងទៀត។")
        return
    files.append(str(dest))
    await state.update_data(files=files)
    await message.answer((f"Added ({len(files)} file(s)). Send more or press Done." if lang == "en" else f"បានបន្ថែម ({len(files)} ឯកសារ)។ ផ្ញើបន្ថែម ឬចុច រួចរាល់។"), reply_markup=_kb(lang))


@router.message(CombinePDFFlow.waiting_for_files)
async def cpdf_unexpected(message: Message, db_path) -> None:  # noqa: ANN001
    user = message.from_user
    if user is None:
        return
    lang = repo.get_user_language(db_path, user.id)
    await message.answer("Send a file/photo, or press Done/Cancel." if lang == "en" else "សូមផ្ញើឯកសារ/រូបភាព ឬចុច រួចរាល់/បោះបង់។")


@router.callback_query(CombinePDFFlow.waiting_for_files, F.data == "cpdf:done")
async def cpdf_done(callback: CallbackQuery, state: FSMContext, db_path) -> None:  # noqa: ANN001
    user = callback.from_user
    lang = repo.get_user_language(db_path, user.id)
    data = await state.get_data()
    files: list[str] = list(data.get("files", []))
    if not files:
        await callback.answer(t(lang, "combine_prompt"), show_alert=True)
        return
    await state.set_state(CombinePDFFlow.confirming)
    prompt = (f"Combine {len(files)} file(s) into one PDF?" if lang == "en" else f"បញ្ចូល {len(files)} ឯកសារជា PDF មួយ?")
    await callback.message.answer(prompt, reply_markup=_confirm_kb(lang))
    await callback.answer()


@router.callback_query(CombinePDFFlow.confirming, F.data == "cpdf:confirm")
async def cpdf_confirm(callback: CallbackQuery, state: FSMContext, db_path, settings: Settings, job_queue: JobQueue) -> None:  # noqa: ANN001
    user = callback.from_user
    lang = repo.get_user_language(db_path, user.id)
    data = await state.get_data()
    files: list[str] = list(data.get("files", []))
    if not files:
        await state.clear()
        await callback.message.answer(t(lang, "session_expired"))
        await callback.answer()
        return
    try:
        ensure_job_allowed(settings, user.id)
    except JobLimitError:
        await callback.answer(t(lang, "job_limit"), show_alert=True)
        return

    job_id = repo.create_job(settings.db_path, user.id, callback.message.chat.id, "combine_pdf", f"{len(files)} files")
    work_dir = job_work_dir(settings, job_id)
    # Move collected files into job work dir
    input_dir = work_dir / "inputs"
    input_dir.mkdir(parents=True, exist_ok=True)
    ordered = []
    for src in files:
        p = Path(src)
        if p.exists():
            dst = input_dir / p.name
            shutil.move(str(p), str(dst))
            ordered.append(str(dst))
    _cleanup_collect(settings, user.id)

    if not ordered:
        repo.update_job(settings.db_path, job_id, status="failure", message="No files found")
        cleanup_job_dir(settings, job_id)
        await state.clear()
        await callback.message.answer(t(lang, "download_failed"))
        await callback.answer()
        return

    def runner(out_dir: Path) -> Path:
        result = out_dir / "combined.pdf"
        combine_files_to_pdf(ordered, {"page_size": "A4", "orientation": "portrait", "page_numbers": True}, str(out_dir / "_work"), str(result))
        return result

    try:
        await job_queue.enqueue(
            JobRequest(
                job_id=job_id,
                chat_id=callback.message.chat.id,
                telegram_user_id=user.id,
                tool="combine_pdf",
                work_dir=work_dir,
                runner=runner,
                success_message=t(lang, "combine_ready"),
            )
        )
    except Exception:
        repo.update_job(settings.db_path, job_id, status="failure", message="Could not enqueue job")
        cleanup_job_dir(settings, job_id)
        logger.exception("Failed to enqueue combine_pdf job_id=%s", job_id)
        await state.clear()
        await callback.message.answer(t(lang, "job_failed"))
        await callback.answer()
        return

    await state.clear()
    await callback.message.answer(
        t(lang, "combine_queued", id=job_id)
    )
    await callback.answer()
