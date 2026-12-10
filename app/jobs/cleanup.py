from __future__ import annotations

import shutil
import time
from pathlib import Path


def cleanup_stale_dirs(root: Path, max_age_hours: int = 24) -> int:
    """Remove immediate child directories older than max_age_hours. Returns count removed."""
    if not root.exists():
        return 0
    cutoff = time.time() - (max_age_hours * 3600)
    removed = 0
    for child in root.iterdir():
        if not child.is_dir():
            continue
        try:
            mtime = child.stat().st_mtime
            if mtime < cutoff:
                shutil.rmtree(child, ignore_errors=True)
                removed += 1
        except Exception:
            continue
    return removed
