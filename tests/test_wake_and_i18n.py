from __future__ import annotations

import asyncio
import json
from pathlib import Path

from app.i18n.loader import t
from app.services.wake import WakeService


class FakeResp:
    def __init__(self, status=200):
        self.status = status

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class FakeSession:
    def __init__(self, responses):
        self._responses = list(responses)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def get(self, url):
        item = self._responses.pop(0) if len(self._responses) > 1 else self._responses[0]
        if isinstance(item, Exception):
            raise item
        return item


def test_translation_keys_match_and_non_empty():
    base = Path(__file__).resolve().parents[1] / "app" / "i18n"
    en = json.loads((base / "en.json").read_text(encoding="utf-8"))
    km = json.loads((base / "km.json").read_text(encoding="utf-8"))
    assert set(en.keys()) == set(km.keys())
    for k in en:
        assert isinstance(en[k], str) and en[k].strip(), k
        assert isinstance(km[k], str) and km[k].strip(), k
        # every key should be renderable (format placeholders may remain if not passed)
        assert t("en", k)
        assert t("km", k)


def test_wake_success(monkeypatch):
    svc = WakeService("https://example.com", timeout_seconds=5)

    class _ClientTimeout:
        def __init__(self, total=None):
            self.total = total

    monkeypatch.setattr("app.services.wake.aiohttp.ClientTimeout", _ClientTimeout)
    monkeypatch.setattr("app.services.wake.aiohttp.ClientSession", lambda timeout=None: FakeSession([FakeResp(200)]))

    result = asyncio.run(svc.wake())
    assert result.ok is True
    assert result.elapsed_seconds >= 0


def test_wake_timeout(monkeypatch):
    svc = WakeService("https://example.com", timeout_seconds=1)

    class _ClientTimeout:
        def __init__(self, total=None):
            self.total = total

    # always fail quickly, but we need to avoid long sleep; patch sleep
    async def fake_sleep(_):
        return None

    monkeypatch.setattr("app.services.wake.aiohttp.ClientTimeout", _ClientTimeout)
    monkeypatch.setattr("app.services.wake.aiohttp.ClientSession", lambda timeout=None: FakeSession([Exception("boom"), Exception("boom"), Exception("boom")]))
    monkeypatch.setattr("app.services.wake.asyncio.sleep", fake_sleep)

    result = asyncio.run(svc.wake())
    assert result.ok is False


def test_wake_repeated_requests_blocked(monkeypatch):
    svc = WakeService("https://example.com", timeout_seconds=5)

    async def slow_wake():
        # simulate lock held
        await svc._lock.acquire()
        try:
            return await svc.wake()
        finally:
            svc._lock.release()

    result = asyncio.run(slow_wake())
    assert result.ok is False
    assert result.error == "already_running"
