from __future__ import annotations

from app.i18n.loader import t
from app.utils.telegram import safe_html


def test_status_cancel_prompts_have_no_raw_angle_brackets():
    # Regression: Telegram HTML parse mode rejects <job_id> as unknown tag.
    for lang in ("en", "km"):
        assert "<job_id>" not in t(lang, "status_prompt")
        assert "<job_id>" not in t(lang, "cancel_prompt")


def test_safe_html_escapes_angle_brackets():
    assert safe_html("<b>x</b>") == "&lt;b&gt;x&lt;/b&gt;"
    assert safe_html("a & b") == "a &amp; b"
