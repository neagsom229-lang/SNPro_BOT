from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.db.base import connect, get_lock

ALLOWED_STATUSES = {"pending", "running", "success", "failure", "cancelled"}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def upsert_user(db_path: Path, telegram_user_id: int, username: str | None, first_name: str | None) -> None:
    with get_lock():
        conn = connect(db_path)
        try:
            conn.execute(
                """
                INSERT INTO users (telegram_user_id, username, first_name)
                VALUES (?, ?, ?)
                ON CONFLICT(telegram_user_id) DO UPDATE SET
                    username=excluded.username,
                    first_name=excluded.first_name,
                    updated_at=datetime('now')
                """,
                (telegram_user_id, username, first_name),
            )
            conn.commit()
        finally:
            conn.close()


def get_user_language(db_path: Path, telegram_user_id: int) -> str:
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT language FROM users WHERE telegram_user_id = ?",
            (telegram_user_id,),
        ).fetchone()
        return row["language"] if row else "en"
    finally:
        conn.close()


def set_user_language(db_path: Path, telegram_user_id: int, language: str) -> None:
    with get_lock():
        conn = connect(db_path)
        try:
            conn.execute(
                "UPDATE users SET language = ?, updated_at=datetime('now') WHERE telegram_user_id = ?",
                (language, telegram_user_id),
            )
            conn.commit()
        finally:
            conn.close()


def claim_update(db_path: Path, update_id: int) -> bool:
    """Return True if this update_id is new (claimed). False if duplicate."""
    with get_lock():
        conn = connect(db_path)
        try:
            conn.execute(
                "INSERT OR IGNORE INTO processed_updates (update_id) VALUES (?)",
                (update_id,),
            )
            changed = conn.execute("SELECT changes() AS c").fetchone()["c"]
            conn.commit()
            return changed == 1
        finally:
            conn.close()


def cleanup_old_updates(db_path: Path, keep_hours: int = 48) -> None:
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=keep_hours)).strftime("%Y-%m-%d %H:%M:%S")
    with get_lock():
        conn = connect(db_path)
        try:
            conn.execute("DELETE FROM processed_updates WHERE created_at < ?", (cutoff,))
            conn.commit()
        finally:
            conn.close()


def count_active_jobs(db_path: Path, telegram_user_id: int) -> int:
    conn = connect(db_path)
    try:
        row = conn.execute(
            """
            SELECT COUNT(*) AS c FROM jobs
            WHERE telegram_user_id = ? AND status IN ('pending', 'running')
            """,
            (telegram_user_id,),
        ).fetchone()
        return int(row["c"])
    finally:
        conn.close()


def create_job(db_path: Path, telegram_user_id: int, chat_id: int, tool: str, input_label: str = "") -> int:
    with get_lock():
        conn = connect(db_path)
        try:
            cur = conn.execute(
                """
                INSERT INTO jobs (telegram_user_id, chat_id, tool, status, input_label)
                VALUES (?, ?, ?, 'pending', ?)
                """,
                (telegram_user_id, chat_id, tool, input_label),
            )
            conn.commit()
            return int(cur.lastrowid)
        finally:
            conn.close()


def update_job(db_path: Path, job_id: int, **fields: Any) -> None:
    if not fields:
        return
    bad = set(fields) - {"status", "progress", "message", "result_path", "error_message"}
    if bad:
        raise ValueError(f"Unsupported job fields: {sorted(bad)}")
    if "status" in fields and fields["status"] not in ALLOWED_STATUSES:
        raise ValueError("Invalid status")
    sets = ", ".join(f"{k} = ?" for k in fields) + ", updated_at=datetime('now')"
    values = list(fields.values()) + [job_id]
    with get_lock():
        conn = connect(db_path)
        try:
            conn.execute(f"UPDATE jobs SET {sets} WHERE id = ?", values)
            conn.commit()
        finally:
            conn.close()


def get_job(db_path: Path, job_id: int) -> sqlite3.Row | None:
    conn = connect(db_path)
    try:
        return conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    finally:
        conn.close()


def get_job_for_user(db_path: Path, job_id: int, telegram_user_id: int) -> sqlite3.Row | None:
    conn = connect(db_path)
    try:
        return conn.execute(
            "SELECT * FROM jobs WHERE id = ? AND telegram_user_id = ?",
            (job_id, telegram_user_id),
        ).fetchone()
    finally:
        conn.close()


def list_jobs_for_user(db_path: Path, telegram_user_id: int, limit: int = 10) -> list[sqlite3.Row]:
    conn = connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT * FROM jobs WHERE telegram_user_id = ?
            ORDER BY created_at DESC, id DESC LIMIT ?
            """,
            (telegram_user_id, limit),
        ).fetchall()
        return list(rows)
    finally:
        conn.close()


def cancel_job(db_path: Path, job_id: int, telegram_user_id: int) -> bool:
    """Cancel a pending/running job owned by user. Returns True if a row was changed."""
    with get_lock():
        conn = connect(db_path)
        try:
            conn.execute(
                """
                UPDATE jobs SET status='cancelled', message='Cancelled by user', updated_at=datetime('now')
                WHERE id = ? AND telegram_user_id = ? AND status IN ('pending','running')
                """,
                (job_id, telegram_user_id),
            )
            changed = conn.execute("SELECT changes() AS c").fetchone()["c"]
            conn.commit()
            return changed == 1
        finally:
            conn.close()
