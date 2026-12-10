from __future__ import annotations

from pathlib import Path


def convert_pdf_to_docx(pdf_path: str | Path, out_dir: str | Path) -> Path:
    from pdf2docx import Converter  # lazy import

    pdf_path = Path(pdf_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not pdf_path.exists():
        raise ValueError("PDF file not found")
    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError("Input must be a PDF")

    out_file = out_dir / (pdf_path.stem[:120] + ".docx")
    cv = Converter(str(pdf_path))
    try:
        cv.convert(str(out_file), start=0, end=None)
    finally:
        cv.close()

    if not out_file.exists() or out_file.stat().st_size == 0:
        raise RuntimeError("Conversion produced no output")
    return out_file
