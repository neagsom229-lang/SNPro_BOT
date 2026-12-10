from __future__ import annotations

from pathlib import Path

import qrcode

MAX_QR_TEXT_LENGTH = 2000


def generate_qr_png(text: str, out_dir: Path) -> Path:
    text = (text or "").strip()
    if not text:
        raise ValueError("Text is required")
    if len(text) > MAX_QR_TEXT_LENGTH:
        raise ValueError(f"Text is too long (max {MAX_QR_TEXT_LENGTH} characters)")

    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "qrcode.png"

    qr = qrcode.QRCode(
        version=None,  # fit to content
        box_size=12,
        border=4,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
    )
    qr.add_data(text)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    img.save(out_file)
    return out_file
