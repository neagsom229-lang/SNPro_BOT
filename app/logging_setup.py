from __future__ import annotations

import logging

REDACTED = "[REDACTED]"


class SecretFilter(logging.Filter):
    """Redact known secrets from log records (defense in depth)."""

    def __init__(self, secrets: list[str] | None = None) -> None:
        super().__init__()
        self._secrets = [s for s in (secrets or []) if s]

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        redacted = msg
        for secret in self._secrets:
            if secret in redacted:
                redacted = redacted.replace(secret, REDACTED)
        if redacted != msg:
            record.msg = redacted
            record.args = ()
        return True


def setup_logging(level: str = "INFO", secrets: list[str] | None = None) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    root = logging.getLogger()
    secret_filter = SecretFilter(secrets)
    for handler in root.handlers:
        handler.addFilter(secret_filter)
    root.addFilter(secret_filter)
