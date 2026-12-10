from __future__ import annotations

import asyncio
from pathlib import Path

from app.config import Settings
from app.db import repo
from app.db.base import init_db
from app.jobs.queue import JobQueue, JobRequest
from app.jobs.service import job_work_dir


class FakeBot:
    def __init__(self):
        self.messages = []
        self.documents = []

    async def send_message(self, chat_id, text, **kwargs):
        self.messages.append((chat_id, text))

    async def send_document(self, chat_id, document, caption=None, **kwargs):
        # document is FSInputFile
        self.documents.append((chat_id, document.path, caption))


def test_job_queue_runs_qr_job(tmp_path: Path):
    async def _run():
        db_path = tmp_path / "bot.sqlite3"
        init_db(db_path)
        settings = Settings(
            bot_token="123:TEST",
            webhook_secret="s",
            public_base_url="https://example.com",
            port=8080,
            bot_mode="polling",
            data_dir=tmp_path,
            tmp_dir=tmp_path / "tmp",
        )
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        settings.tmp_dir.mkdir(parents=True, exist_ok=True)

        repo.upsert_user(db_path, 1, "u", "U")
        job_id = repo.create_job(db_path, 1, 100, "qr_code", "hello")
        work_dir = job_work_dir(settings, job_id)

        def runner(out_dir: Path) -> Path:
            p = out_dir / "qrcode.png"
            p.write_bytes(b"\x89PNG\r\n\x1a\nfake")
            return p

        bot = FakeBot()
        q = JobQueue(settings, bot, max_workers=1)
        q.start()
        await q.enqueue(JobRequest(job_id=job_id, chat_id=100, telegram_user_id=1, tool="qr_code", work_dir=work_dir, runner=runner, success_message="ok"))
        await asyncio.sleep(0.2)
        await q.stop()

        job = repo.get_job(db_path, job_id)
        assert job["status"] == "success"
        assert len(bot.documents) == 1
        assert bot.documents[0][0] == 100
        # temp dir cleaned
        assert not work_dir.exists()

    asyncio.run(_run())
