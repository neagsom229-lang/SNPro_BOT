from __future__ import annotations

import shutil
from pathlib import Path

from app.config import Settings
from app.db import repo


class JobLimitError(Exception):
    pass


def ensure_job_allowed(settings: Settings, telegram_user_id: int) -> None:
    active = repo.count_active_jobs(settings.db_path, telegram_user_id)
    if active >= settings.max_active_jobs_per_user:
        raise JobLimitError("max_active_jobs")


def job_work_dir(settings: Settings, job_id: int) -> Path:
    path = settings.tmp_dir / "jobs" / str(job_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def cleanup_job_dir(settings: Settings, job_id: int) -> None:
    path = settings.tmp_dir / "jobs" / str(job_id)
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
