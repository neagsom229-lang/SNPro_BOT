from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


def _parse_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if value < 0:
        raise ValueError(f"{name} must be >= 0")
    return value


def _parse_id_set(raw: str) -> set[int]:
    ids: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        if not part.lstrip("-").isdigit():
            raise ValueError("ALLOWED_USER_IDS must be comma-separated integers")
        ids.add(int(part))
    return ids


@dataclass(slots=True)
class Settings:
    bot_token: str
    webhook_secret: str
    public_base_url: str
    port: int
    bot_mode: str
    allowed_user_ids: set[int] = field(default_factory=set)
    max_active_jobs_per_user: int = 2
    rate_limit_per_minute: int = 10
    data_dir: Path = field(default_factory=lambda: Path("./data"))
    tmp_dir: Path = field(default_factory=lambda: Path("./tmp"))
    log_level: str = "INFO"
    snpro_web_url: str = "https://snpro-tool.onrender.com"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "bot.sqlite3"

    @property
    def webhook_path(self) -> str:
        return "/telegram/webhook"

    @property
    def webhook_url(self) -> str:
        base = self.public_base_url.rstrip("/")
        return f"{base}{self.webhook_path}"

    def validate_for_mode(self) -> None:
        if not self.bot_token:
            raise ValueError("TELEGRAM_BOT_TOKEN is required")
        if self.bot_mode not in {"polling", "webhook"}:
            raise ValueError("BOT_MODE must be 'polling' or 'webhook'")
        if self.bot_mode == "webhook":
            if not self.webhook_secret:
                raise ValueError("TELEGRAM_WEBHOOK_SECRET is required in webhook mode")
            if not self.public_base_url:
                raise ValueError("PUBLIC_BASE_URL is required in webhook mode")
            if not self.public_base_url.startswith("https://"):
                raise ValueError("PUBLIC_BASE_URL must start with https://")


def load_settings() -> Settings:
    load_dotenv()
    settings = Settings(
        bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        webhook_secret=os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip(),
        public_base_url=os.getenv("PUBLIC_BASE_URL", "").strip(),
        port=_parse_int("PORT", 8080),
        bot_mode=os.getenv("BOT_MODE", "polling").strip().lower(),
        allowed_user_ids=_parse_id_set(os.getenv("ALLOWED_USER_IDS", "")),
        max_active_jobs_per_user=_parse_int("MAX_ACTIVE_JOBS_PER_USER", 2),
        rate_limit_per_minute=_parse_int("RATE_LIMIT_PER_MINUTE", 10),
        data_dir=Path(os.getenv("DATA_DIR", "./data")),
        tmp_dir=Path(os.getenv("TMP_DIR", "./tmp")),
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
        snpro_web_url=os.getenv("SNPRO_WEB_URL", "https://snpro-tool.onrender.com").strip(),
    )
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.tmp_dir.mkdir(parents=True, exist_ok=True)
    return settings
