from __future__ import annotations

from app.config import Settings
from app.tools.combine_pdf import _ensure_font


def test_settings_has_snpro_web_url():
    s = Settings(
        bot_token="t",
        webhook_secret="s",
        public_base_url="https://bot.example.com",
        port=8080,
        bot_mode="webhook",
    )
    assert s.snpro_web_url == "https://snpro-tool.onrender.com"


def test_ensure_font_returns_tuple():
    a, b = _ensure_font()
    assert isinstance(a, str) and isinstance(b, str)
