from __future__ import annotations

from pathlib import Path

import pytest

from app.tools import text_to_speech as tts


class FakeGTTs:
    def __init__(self, text, lang="en", slow=False, tld="com"):
        self.text = text
        self.lang = lang
        self.slow = slow
        self.tld = tld

    def save(self, path):
        Path(path).write_bytes(b"ID3fake-mp3")


def test_generate_tts_mp3_creates_file(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(tts, "gTTS", FakeGTTs)
    out = tts.generate_tts_mp3("Hello world", "en", tmp_path)
    assert out.exists()
    assert out.name == "speech.mp3"
    assert out.stat().st_size > 0


def test_generate_tts_rejects_empty(tmp_path: Path):
    with pytest.raises(ValueError):
        tts.generate_tts_mp3("   ", "en", tmp_path)


def test_generate_tts_rejects_too_long(tmp_path: Path):
    with pytest.raises(ValueError):
        tts.generate_tts_mp3("a" * (tts.MAX_TTS_CHARS + 1), "en", tmp_path)


def test_generate_tts_falls_back_to_defaults(tmp_path: Path, monkeypatch):
    captured = {}

    class CaptureGTTs(FakeGTTs):
        def __init__(self, text, lang="en", slow=False, tld="com"):
            super().__init__(text, lang=lang, slow=slow, tld=tld)
            captured["lang"] = lang
            captured["tld"] = tld

    monkeypatch.setattr(tts, "gTTS", CaptureGTTs)
    out = tts.generate_tts_mp3("Hello", "xx-not-real", tmp_path, tld="nope")
    assert out.exists()
    assert captured["lang"] == "en"
    assert captured["tld"] == "com"
