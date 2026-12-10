from __future__ import annotations

import io
import json
import os
import shutil
import subprocess

from PIL import Image
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4, LEGAL, LETTER, landscape, portrait
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

PAGE_SIZES = {"A4": A4, "Letter": LETTER, "Legal": LEGAL}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv"}
TEXT_EXTS = {".txt", ".md", ".csv", ".json"}
PDF_EXTS = {".pdf"}
ALLOWED_COMBINE_EXTS = IMAGE_EXTS | VIDEO_EXTS | TEXT_EXTS | PDF_EXTS

_FONT_REGISTERED = False
_FONT_NAME = "Helvetica"
_FONT_NAME_BOLD = "Helvetica-Bold"


def _ensure_font() -> tuple[str, str]:
    global _FONT_REGISTERED, _FONT_NAME, _FONT_NAME_BOLD
    if _FONT_REGISTERED:
        return _FONT_NAME, _FONT_NAME_BOLD
    _FONT_REGISTERED = True
    candidates = [
        "/usr/share/fonts/truetype/khmeros/KhmrOSsys.ttf",
        "/usr/share/fonts/truetype/khmeros/KhmrOS.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansKhmer-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSerifKhmer-Regular.ttf",
        "C:/Windows/Fonts/LeelawUI.ttf",
        "C:/Windows/Fonts/leelawui.ttf",
        "C:/Windows/Fonts/NotoSansKhmer-Regular.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            try:
                pdfmetrics.registerFont(TTFont("KhmerUI", p))
                _FONT_NAME = "KhmerUI"
                _FONT_NAME_BOLD = "KhmerUI"
                return _FONT_NAME, _FONT_NAME_BOLD
            except Exception:
                continue
    return _FONT_NAME, _FONT_NAME_BOLD


def resolve_page_size(page_size_name: str, orientation: str, custom_size=None):
    if page_size_name == "Custom":
        if not custom_size:
            raise ValueError("custom_size is required when page_size_name is 'Custom'.")
        base = tuple(custom_size)
    else:
        base = PAGE_SIZES.get(page_size_name, A4)
    return landscape(base) if orientation == "landscape" else portrait(base)


def get_file_type(path: str) -> str | None:
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in VIDEO_EXTS:
        return "video"
    if ext in TEXT_EXTS:
        return "text"
    if ext in PDF_EXTS:
        return "pdf"
    return None


def image_to_pdf(image_path: str, page_size, output_path: str) -> str:
    width_pt, height_pt = page_size
    margin = 18
    with Image.open(image_path) as im:
        if getattr(im, "is_animated", False):
            im.seek(0)
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        tmp_img = output_path + "._img.jpg"
        im.save(tmp_img, "JPEG", quality=92)
        img_w, img_h = im.size

    try:
        avail_w = width_pt - 2 * margin
        avail_h = height_pt - 2 * margin
        scale = min(avail_w / img_w, avail_h / img_h)
        draw_w, draw_h = img_w * scale, img_h * scale
        x = (width_pt - draw_w) / 2
        y = (height_pt - draw_h) / 2
        c = canvas.Canvas(output_path, pagesize=page_size)
        c.drawImage(tmp_img, x, y, width=draw_w, height=draw_h, preserveAspectRatio=True)
        c.showPage()
        c.save()
    finally:
        if os.path.exists(tmp_img):
            os.remove(tmp_img)
    return output_path


def _run_ffmpeg(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=60)


def extract_video_frame(video_path: str, out_jpg_path: str, timestamp: float = 1.0) -> str:
    def _run(ts: float) -> None:
        _run_ffmpeg([
            "ffmpeg", "-y", "-ss", str(ts), "-i", video_path,
            "-frames:v", "1", "-qscale:v", "2", out_jpg_path,
        ])

    try:
        _run(timestamp)
        if not os.path.exists(out_jpg_path):
            raise RuntimeError("ffmpeg produced no frame.")
    except Exception:
        _run(0)
        if not os.path.exists(out_jpg_path):
            raise RuntimeError(f"Could not extract a frame from {os.path.basename(video_path)}.")
    return out_jpg_path


def video_to_pdf_thumbnail(video_path: str, page_size, output_path: str, tmp_dir: str, timestamp: float = 1.0) -> str:
    frame_path = os.path.join(tmp_dir, f"_frame_{os.path.basename(video_path)}.jpg")
    extract_video_frame(video_path, frame_path, timestamp=timestamp)
    try:
        width_pt, height_pt = page_size
        c = canvas.Canvas(output_path, pagesize=page_size)
        with Image.open(frame_path) as im:
            img_w, img_h = im.size
        margin = 36
        caption_h = 20
        avail_w = width_pt - 2 * margin
        avail_h = height_pt - 2 * margin - caption_h
        scale = min(avail_w / img_w, avail_h / img_h)
        draw_w, draw_h = img_w * scale, img_h * scale
        x = (width_pt - draw_w) / 2
        y = margin + caption_h + (avail_h - draw_h) / 2
        c.drawImage(frame_path, x, y, width=draw_w, height=draw_h, preserveAspectRatio=True)
        c.setFont("Helvetica-Oblique", 8)
        c.drawCentredString(width_pt / 2, margin / 2, f"Video: {os.path.basename(video_path)}")
        c.showPage()
        c.save()
        return output_path
    finally:
        if os.path.exists(frame_path):
            os.remove(frame_path)


def _read_text_content(text_path: str) -> str:
    ext = os.path.splitext(text_path)[1].lower()
    with open(text_path, "r", encoding="utf-8", errors="replace") as f:
        raw = f.read()
    if ext == ".json":
        try:
            raw = json.dumps(json.loads(raw), indent=2, ensure_ascii=False)
        except (ValueError, TypeError):
            pass
    return raw


def text_to_pdf(text_path: str, page_size, output_path: str, font_size: int = 10, title: str | None = None) -> str:
    content = _read_text_content(text_path)
    width_pt, height_pt = page_size
    margin = 40
    c = canvas.Canvas(output_path, pagesize=page_size)
    ui_font, ui_font_bold = _ensure_font()
    body_font = "Courier" if ui_font == "Helvetica" else ui_font
    line_height = font_size * 1.25
    max_width = width_pt - 2 * margin
    chars_per_line = max(10, int(max_width / (font_size * 0.6)))
    y = height_pt - margin

    if title:
        c.setFont(ui_font_bold, font_size + 2)
        c.drawString(margin, y, title[:120])
        y -= line_height * 1.5
    c.setFont(body_font, font_size)

    def new_page():
        nonlocal y
        c.showPage()
        c.setFont(body_font, font_size)
        y = height_pt - margin

    for raw_line in content.splitlines() or [""]:
        segments = [raw_line[i:i + chars_per_line] for i in range(0, len(raw_line), chars_per_line)] or [""]
        for seg in segments:
            if y < margin:
                new_page()
            c.drawString(margin, y, seg)
            y -= line_height
    c.save()
    return output_path


def merge_pdfs(pdf_list: list[str], output_path: str) -> str:
    writer = PdfWriter()
    for pdf_path in pdf_list:
        reader = PdfReader(pdf_path)
        for page in reader.pages:
            writer.add_page(page)
    with open(output_path, "wb") as f:
        writer.write(f)
    return output_path


def create_header_footer(pdf_path: str, output_path: str, header_text=None, footer_text=None,
                         page_numbers: bool = True, date_text=None) -> str:
    ui_font, ui_font_bold = _ensure_font()
    reader = PdfReader(pdf_path)
    writer = PdfWriter(clone_from=reader)
    total_pages = len(writer.pages)
    for i, page in enumerate(writer.pages, start=1):
        page_w = float(page.mediabox.width)
        page_h = float(page.mediabox.height)
        overlay_buf = io.BytesIO()
        c = canvas.Canvas(overlay_buf, pagesize=(page_w, page_h))
        if header_text:
            c.setFont(ui_font_bold, 10)
            c.drawString(36, page_h - 28, str(header_text)[:120])
            if date_text:
                c.setFont(ui_font, 8)
                c.drawRightString(page_w - 36, page_h - 28, str(date_text)[:60])
            c.setLineWidth(0.5)
            c.line(36, page_h - 34, page_w - 36, page_h - 34)
        if footer_text or page_numbers:
            c.setFont(ui_font, 8)
            c.line(36, 30, page_w - 36, 30)
            if footer_text:
                c.drawString(36, 18, str(footer_text)[:120])
            if page_numbers:
                c.drawRightString(page_w - 36, 18, f"Page {i} of {total_pages}")
        c.save()
        overlay_buf.seek(0)
        overlay_reader = PdfReader(overlay_buf)
        page.merge_page(overlay_reader.pages[0])
    with open(output_path, "wb") as f:
        writer.write(f)
    return output_path


def combine_files_to_pdf(ordered_file_paths: list[str], options: dict, work_dir: str, output_path: str, progress_cb=None):
    os.makedirs(work_dir, exist_ok=True)
    page_size = resolve_page_size(options.get("page_size", "A4"), options.get("orientation", "portrait"), options.get("custom_size"))
    intermediate_pdfs: list[str] = []
    total = len(ordered_file_paths)
    skipped: list[str] = []

    for idx, file_path in enumerate(ordered_file_paths, start=1):
        file_type = get_file_type(file_path)
        base = os.path.splitext(os.path.basename(file_path))[0]
        intermediate_path = os.path.join(work_dir, f"_part_{idx:03d}_{base}.pdf")
        try:
            if file_type == "image":
                image_to_pdf(file_path, page_size, intermediate_path)
            elif file_type == "video":
                video_to_pdf_thumbnail(file_path, page_size, intermediate_path, work_dir)
            elif file_type == "text":
                text_to_pdf(file_path, page_size, intermediate_path, title=os.path.basename(file_path))
            elif file_type == "pdf":
                intermediate_path = file_path
            else:
                skipped.append(os.path.basename(file_path))
                continue
            intermediate_pdfs.append(intermediate_path)
        except Exception as e:
            skipped.append(f"{os.path.basename(file_path)} ({e})")
        if progress_cb:
            progress_cb(idx, total)

    if not intermediate_pdfs:
        raise RuntimeError("None of the uploaded files could be converted." + (" Skipped: " + "; ".join(skipped) if skipped else ""))

    merged_path = os.path.join(work_dir, "_merged.pdf")
    merge_pdfs(intermediate_pdfs, merged_path)
    header_text = options.get("header_text")
    footer_text = options.get("footer_text")
    page_numbers = options.get("page_numbers", True)
    date_text = options.get("date_text")
    if header_text or footer_text or page_numbers:
        create_header_footer(merged_path, output_path, header_text=header_text, footer_text=footer_text, page_numbers=page_numbers, date_text=date_text)
    else:
        shutil.move(merged_path, output_path)
    return output_path, skipped
