from __future__ import annotations

from pathlib import Path

from PIL import Image
from pypdf import PdfReader

from app.tools.combine_pdf import combine_files_to_pdf, image_to_pdf, text_to_pdf


def _make_image(path: Path, color=(255, 0, 0)) -> Path:
    img = Image.new("RGB", (200, 100), color=color)
    img.save(path, "PNG")
    return path


def test_image_to_pdf(tmp_path: Path):
    img = _make_image(tmp_path / "a.png")
    out = tmp_path / "a.pdf"
    image_to_pdf(str(img), (595.27, 841.89), str(out))  # A4 portrait
    assert out.exists()
    reader = PdfReader(str(out))
    assert len(reader.pages) == 1


def test_text_to_pdf(tmp_path: Path):
    txt = tmp_path / "note.txt"
    txt.write_text("Hello\nWorld\n" + ("Line\n" * 200), encoding="utf-8")
    out = tmp_path / "note.pdf"
    text_to_pdf(str(txt), (595.27, 841.89), str(out), title="note.txt")
    assert out.exists()
    reader = PdfReader(str(out))
    assert len(reader.pages) >= 2


def test_combine_files_to_pdf_images_and_text(tmp_path: Path):
    img1 = _make_image(tmp_path / "1.png", (255, 0, 0))
    img2 = _make_image(tmp_path / "2.jpg", (0, 255, 0))
    txt = tmp_path / "t.txt"
    txt.write_text("hello", encoding="utf-8")
    out = tmp_path / "combined.pdf"
    result, skipped = combine_files_to_pdf(
        [str(img1), str(txt), str(img2)],
        {"page_size": "A4", "orientation": "portrait", "page_numbers": True},
        str(tmp_path / "work"),
        str(out),
    )
    assert Path(result).exists()
    assert skipped == []
    reader = PdfReader(result)
    assert len(reader.pages) == 3


def test_combine_skips_bad_file(tmp_path: Path):
    img1 = _make_image(tmp_path / "1.png")
    bad = tmp_path / "bad.xyz"
    bad.write_bytes(b"not supported")
    out = tmp_path / "combined.pdf"
    result, skipped = combine_files_to_pdf(
        [str(img1), str(bad)],
        {"page_size": "A4", "orientation": "portrait", "page_numbers": False},
        str(tmp_path / "work"),
        str(out),
    )
    assert Path(result).exists()
    assert len(skipped) == 1
