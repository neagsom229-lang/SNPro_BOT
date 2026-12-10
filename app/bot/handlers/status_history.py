from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.db import repo
from app.i18n.loader import t
from app.utils.telegram import safe_html

router = Router()

STATUS_ICONS = {
    "pending": "⏳",
    "running": "⏳",
    "success": "✅",
    "failure": "❌",
    "cancelled": "⚠️",
}

TOOL_NAMES = {
    "qr_code": "QR Code",
    "text_to_speech": "Text to Speech",
    "combine_pdf": "Combine to PDF",
    "pdf_to_word": "PDF to Word",
}


def _tool_name(tool: str) -> str:
    return TOOL_NAMES.get(tool, tool.replace("_", " ").title())


def _status_icon(status: str) -> str:
    return STATUS_ICONS.get(status, "ℹ️")


def _fmt_time(value) -> str:
    if not value:
        return "-"
    # SQLite stores UTC strings like "2026-12-10 12:34:56"
    s = str(value)
    return s.replace("T", " ")[:16] + " UTC"


def _job_keyboard(lang: str, job_id: int, status: str) -> InlineKeyboardMarkup:
    rows = []
    if status in {"pending", "running"}:
        rows.append([InlineKeyboardButton(text=t(lang, "btn_cancel"), callback_data=f"job:cancel:{job_id}")])
    rows.append([InlineKeyboardButton(text=t(lang, "btn_main_menu"), callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _parse_job_id(text: str | None) -> int | None:
    parts = (text or "").split()
    if len(parts) < 2:
        return None
    try:
        return int(parts[1])
    except ValueError:
        return None


def _render_status(lang: str, job) -> str:
    msg = safe_html(job["message"] or "-")
    return t(
        lang,
        "status_line",
        id=job["id"],
        tool=_tool_name(job["tool"]),
        status_icon=_status_icon(job["status"]),
        status=job["status"],
        time=_fmt_time(job["created_at"]),
        message=msg,
    )


@router.message(Command("status"))
async def cmd_status(message: Message, db_path) -> None:  # noqa: ANN001
    user = message.from_user
    if user is None:
        return
    lang = repo.get_user_language(db_path, user.id)
    job_id = _parse_job_id(message.text)
    if job_id is None:
        # Show recent jobs as tappable buttons
        jobs = repo.list_jobs_for_user(db_path, user.id, limit=5)
        if not jobs:
            await message.answer(t(lang, "history_empty"))
            return
        rows = []
        for job in jobs:
            label = f"{_status_icon(job['status'])} #{job['id']} {_tool_name(job['tool'])}"
            rows.append([InlineKeyboardButton(text=label, callback_data=f"job:view:{job['id']}")])
        rows.append([InlineKeyboardButton(text=t(lang, "btn_main_menu"), callback_data="menu:main")])
        await message.answer(t(lang, "status_prompt"), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        return
    job = repo.get_job_for_user(db_path, job_id, user.id)
    if job is None:
        await message.answer(t(lang, "status_not_found"))
        return
    await message.answer(_render_status(lang, job), reply_markup=_job_keyboard(lang, job["id"], job["status"]))


@router.callback_query(F.data.startswith("job:view:"))
async def cb_job_view(callback: CallbackQuery, db_path) -> None:  # noqa: ANN001
    lang = repo.get_user_language(db_path, callback.from_user.id)
    try:
        job_id = int((callback.data or "").split(":")[-1])
    except ValueError:
        await callback.answer()
        return
    job = repo.get_job_for_user(db_path, job_id, callback.from_user.id)
    if job is None:
        await callback.answer(t(lang, "status_not_found"), show_alert=True)
        return
    await callback.message.answer(_render_status(lang, job), reply_markup=_job_keyboard(lang, job["id"], job["status"]))
    await callback.answer()


@router.message(Command("history"))
async def cmd_history(message: Message, db_path) -> None:  # noqa: ANN001
    user = message.from_user
    if user is None:
        return
    lang = repo.get_user_language(db_path, user.id)
    jobs = repo.list_jobs_for_user(db_path, user.id, limit=10)
    if not jobs:
        await message.answer(t(lang, "history_empty"))
        return
    rows = []
    for job in jobs:
        label = f"{_status_icon(job['status'])} #{job['id']} {_tool_name(job['tool'])} · {_fmt_time(job['created_at'])}"
        rows.append([InlineKeyboardButton(text=label[:64], callback_data=f"job:view:{job['id']}")])
    rows.append([InlineKeyboardButton(text=t(lang, "btn_main_menu"), callback_data="menu:main")])
    await message.answer(t(lang, "history_header"), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, db_path) -> None:  # noqa: ANN001
    user = message.from_user
    if user is None:
        return
    lang = repo.get_user_language(db_path, user.id)
    job_id = _parse_job_id(message.text)
    if job_id is None:
        await message.answer(t(lang, "cancel_prompt"))
        return
    ok = repo.cancel_job(db_path, job_id, user.id)
    if not ok:
        await message.answer(t(lang, "cancel_not_found"))
        return
    await message.answer(t(lang, "cancel_ok", id=job_id))


@router.callback_query(F.data.startswith("job:cancel:"))
async def cb_job_cancel(callback: CallbackQuery, db_path) -> None:  # noqa: ANN001
    lang = repo.get_user_language(db_path, callback.from_user.id)
    try:
        job_id = int((callback.data or "").split(":")[-1])
    except ValueError:
        await callback.answer()
        return
    ok = repo.cancel_job(db_path, job_id, callback.from_user.id)
    if not ok:
        await callback.answer(t(lang, "cancel_not_found"), show_alert=True)
        return
    await callback.message.answer(t(lang, "cancel_ok", id=job_id))
    await callback.answer()
