from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from aiogram import Bot
from aiogram.types import FSInputFile

from app.config import Settings
from app.db import repo
from app.i18n.loader import t
from app.jobs.service import cleanup_job_dir
from app.utils.telegram import call_with_retry

logger = logging.getLogger(__name__)

# tool handler returns (result_path, success_message)
ToolRunner = Callable[[Path], Path]


@dataclass
class JobRequest:
    job_id: int
    chat_id: int
    telegram_user_id: int
    tool: str
    work_dir: Path
    runner: ToolRunner
    success_message: str


class JobQueue:
    def __init__(self, settings: Settings, bot: Bot, max_workers: int = 2) -> None:
        self.settings = settings
        self.bot = bot
        self.max_workers = max_workers
        self._queue: asyncio.Queue[JobRequest] = asyncio.Queue()
        self._tasks: list[asyncio.Task] = []

    def start(self) -> None:
        if self._tasks:
            return
        for i in range(self.max_workers):
            self._tasks.append(asyncio.create_task(self._worker(i), name=f"job-worker-{i}"))

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._tasks.clear()

    async def enqueue(self, req: JobRequest) -> None:
        await self._queue.put(req)

    async def _worker(self, worker_id: int) -> None:
        while True:
            req = await self._queue.get()
            try:
                await self._run_one(req)
            except Exception:
                logger.exception("Worker %s crashed on job_id=%s", worker_id, req.job_id)
            finally:
                self._queue.task_done()

    async def _run_one(self, req: JobRequest) -> None:
        job = repo.get_job(self.settings.db_path, req.job_id)
        if job is None:
            return
        if job["status"] == "cancelled":
            cleanup_job_dir(self.settings, req.job_id)
            return

        repo.update_job(self.settings.db_path, req.job_id, status="running", progress=10, message="Processing")
        try:
            result_path = await asyncio.to_thread(req.runner, req.work_dir)
            # Re-check cancellation before sending result.
            job = repo.get_job(self.settings.db_path, req.job_id)
            if job is not None and job["status"] == "cancelled":
                cleanup_job_dir(self.settings, req.job_id)
                return
            if not result_path.exists():
                raise FileNotFoundError("Result file not found")
            size = result_path.stat().st_size
            if size > 50 * 1024 * 1024:
                lang = repo.get_user_language(self.settings.db_path, req.telegram_user_id)
                repo.update_job(
                    self.settings.db_path,
                    req.job_id,
                    status="failure",
                    progress=100,
                    message="Result too large",
                    error_message="Result exceeds Telegram 50 MB upload limit.",
                )
                await call_with_retry(
                    lambda: self.bot.send_message(req.chat_id, t(lang, "job_too_large_result")),
                    label="send_message_too_large",
                )
                return

            await call_with_retry(
                lambda: self.bot.send_document(
                    chat_id=req.chat_id,
                    document=FSInputFile(str(result_path)),
                    caption=req.success_message,
                ),
                label="send_document_result",
            )
            repo.update_job(
                self.settings.db_path,
                req.job_id,
                status="success",
                progress=100,
                message="Done",
                result_path=str(result_path),
            )
        except Exception as e:
            logger.exception("Job failed job_id=%s tool=%s", req.job_id, req.tool)
            repo.update_job(
                self.settings.db_path,
                req.job_id,
                status="failure",
                progress=100,
                message="Failed",
                error_message=str(e)[:400],
            )
            try:
                lang = repo.get_user_language(self.settings.db_path, req.telegram_user_id)
                await call_with_retry(
                    lambda: self.bot.send_message(req.chat_id, t(lang, "job_failed")),
                    label="send_message_failure",
                )
            except Exception:
                logger.exception("Failed to send failure message job_id=%s", req.job_id)
        finally:
            cleanup_job_dir(self.settings, req.job_id)
