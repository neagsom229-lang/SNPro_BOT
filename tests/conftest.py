from __future__ import annotations

from pathlib import Path

import pytest

from app.db.base import init_db


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "test.sqlite3"
    init_db(path)
    return path
