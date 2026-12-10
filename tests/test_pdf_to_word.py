from __future__ import annotations

from pathlib import Path

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.tools.pdf_to_word import convert_pdf_to_docx


def _make_pdf(path: Path) -> Path:
    c = canvas.Canvas(str(path), pagesize=A4)
    c.drawString(72, 800, "Hello SNPro BOT")
    c.drawString(72, 780, "This is a test PDF for conversion.")
    c.showPage()
    c.save()
    return path


def test_convert_pdf_to_docx(tmp_path: Path):
    pdf = _make_pdf(tmp_path / "sample.pdf")
    out = convert_pdf_to_docx(pdf, tmp_path / "out")
    assert out.exists()
    assert out.suffix == ".docx"
    assert out.stat().st_size > 0


def test_convert_pdf_to_docx_rejects_missing(tmp_path: Path):
    with pytest.raises(ValueError):
        convert_pdf_to_docx(tmp_path / "missing.pdf", tmp_path)
