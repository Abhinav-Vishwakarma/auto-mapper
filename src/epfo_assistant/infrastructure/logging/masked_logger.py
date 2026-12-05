"""Masked logger that redacts UANs, Aadhaar numbers, and session tokens."""

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_TWELVE_DIGIT_RE = re.compile(r"\b(\d{8})(\d{4})\b")
_TOKEN_RE = re.compile(
    r"(JSESSIONID|HDIV_STATE|MODIFY_HDIV_STATE|password|otp)\s*[=:]\s*([^\s,;]+)",
    re.IGNORECASE,
)


def mask_sensitive_text(message: str) -> str:
    """Mask 12-digit numbers (UAN/Aadhaar) and auth/session tokens in log messages."""
    masked = _TOKEN_RE.sub(r"\1=***REDACTED***", message)
    masked = _TWELVE_DIGIT_RE.sub(r"******\2", masked)
    return masked


class _MaskingFilter(logging.Filter):
    """Logging filter that sanitizes log records before formatting."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = mask_sensitive_text(str(record.msg))
        if record.args:
            record.args = tuple(
                mask_sensitive_text(str(arg)) if isinstance(arg, str) else arg
                for arg in record.args
            )
        return True


class MaskedLogger:
    """Application logger writing masked entries to a rotating log file."""

    def __init__(self, log_dir: str | Path = "logs", name: str = "epfo_assistant") -> None:
        self._log_dir = Path(log_dir)
        self._log_dir.mkdir(parents=True, exist_ok=True)
        self._logger = logging.getLogger(name)
        self._logger.setLevel(logging.INFO)
        self._logger.propagate = False

        if not self._logger.handlers:
            log_file = self._log_dir / "epfo_assistant.log"
            handler = RotatingFileHandler(
                log_file, maxBytes=2 * 1024 * 1024, backupCount=5, encoding="utf-8"
            )
            formatter = logging.Formatter(
                "%(asctime)s | %(levelname)s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
            handler.setFormatter(formatter)
            handler.addFilter(_MaskingFilter())
            self._logger.addHandler(handler)

    def info(self, message: str) -> None:
        self._logger.info(mask_sensitive_text(message))

    def warning(self, message: str) -> None:
        self._logger.warning(mask_sensitive_text(message))

    def error(self, message: str) -> None:
        self._logger.error(mask_sensitive_text(message))
