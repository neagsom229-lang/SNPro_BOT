from __future__ import annotations

from app.db import repo


def test_claim_update_dedupe(db_path):
    assert repo.claim_update(db_path, 100) is True
    assert repo.claim_update(db_path, 100) is False
    assert repo.claim_update(db_path, 101) is True


def test_user_language(db_path):
    repo.upsert_user(db_path, 1, "u", "U")
    assert repo.get_user_language(db_path, 1) == "en"
    repo.set_user_language(db_path, 1, "km")
    assert repo.get_user_language(db_path, 1) == "km"


def test_job_ownership_and_cancel(db_path):
    repo.upsert_user(db_path, 1, "u1", "U1")
    repo.upsert_user(db_path, 2, "u2", "U2")
    job_id = repo.create_job(db_path, telegram_user_id=1, chat_id=1, tool="qr_code", input_label="hi")

    assert repo.get_job_for_user(db_path, job_id, 1) is not None
    assert repo.get_job_for_user(db_path, job_id, 2) is None

    assert repo.cancel_job(db_path, job_id, 2) is False
    assert repo.cancel_job(db_path, job_id, 1) is True
    job = repo.get_job(db_path, job_id)
    assert job["status"] == "cancelled"
