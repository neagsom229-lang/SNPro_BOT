from __future__ import annotations

from pathlib import Path

import pytest

from app.tools.qr_code import MAX_QR_TEXT_LENGTH, generate_qr_png


def test_generate_qr_png_creates_file(tmp_path: Path):
    out = generate_qr_png("https://example.com", tmp_path)
    assert out.exists()
    assert out.name == "qrcode.png"
    assert out.stat().st_size > 0
    # PNG signature
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_generate_qr_png_rejects_empty(tmp_path: Path):
    with pytest.raises(ValueError):
        generate_qr_png("   ", tmp_path)


def test_generate_qr_png_rejects_too_long(tmp_path: Path):
    with pytest.raises(ValueError):
        generate_qr_png("a" * (MAX_QR_TEXT_LENGTH + 1), tmp_path)
