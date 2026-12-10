from __future__ import annotations

import re
from pathlib import Path

from aiogram import Bot

TELEGRAM_MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024  # 20 MB bot download limit


def safe_filename(name: str, fallback: str = "file") -> str:
    name = (name or "").strip().replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return name[:120] or fallback


def ensure_size_ok(size: int | None, max_bytes: int = TELEGRAM_MAX_DOWNLOAD_BYTES) -> None:
    if size is None:
        return
    if size > max_bytes:
        raise ValueError(f"File is too large for Telegram bot download ({max_bytes // (1024*1024)} MB limit).")


async def download_telegram_file(bot: Bot, file_id: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    await bot.download(file_id, destination=dest)
    return dest
