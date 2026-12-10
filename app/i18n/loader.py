from __future__ import annotations

import json
from pathlib import Path

_LOCALES_DIR = Path(__file__).resolve().parent
_CACHE: dict[str, dict[str, str]] = {}


def _load(lang: str) -> dict[str, str]:
    if lang in _CACHE:
        return _CACHE[lang]
    path = _LOCALES_DIR / f"{lang}.json"
    if not path.exists():
        path = _LOCALES_DIR / "en.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    _CACHE[lang] = data
    return data


def t(lang: str, key: str, **kwargs: object) -> str:
    data = _load(lang)
    text = data.get(key) or _load("en").get(key) or key
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text
