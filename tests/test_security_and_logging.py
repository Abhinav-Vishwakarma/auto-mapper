"""Unit tests for in-memory session store and masked logger."""

from datetime import datetime

from epfo_assistant.domain.models import SessionTokens
from epfo_assistant.infrastructure.logging.masked_logger import (
    MaskedLogger,
    mask_sensitive_text,
)
from epfo_assistant.infrastructure.security.session_store import InMemorySessionStore


def test_session_store_lifecycle() -> None:
    store = InMemorySessionStore()
    assert store.is_active() is False

    store.set_tokens(
        SessionTokens(
            jsessionid="abc123",
            hdiv_state="h1",
            modify_hdiv_state="m1",
            captured_at=datetime.now(),
        )
    )
    assert store.is_active() is True
    assert store.get_tokens().jsessionid == "abc123"

    store.clear()
    assert store.is_active() is False
    assert store.get_tokens().jsessionid is None


def test_mask_sensitive_text_masks_uan_and_tokens() -> None:
    raw = "UAN: 100123454567 JSESSIONID=SECRET999 HDIV_STATE:XYZ"
    masked = mask_sensitive_text(raw)
    assert "100123454567" not in masked
    assert "******4567" in masked
    assert "SECRET999" not in masked
    assert "XYZ" not in masked


def test_masked_logger_writes_sanitized_log(tmp_path) -> None:
    logger = MaskedLogger(log_dir=tmp_path, name="test_masked_logger")
    logger.info("Processed file ECR.xlsx for UAN 100987654321 with JSESSIONID=TOK123")

    log_content = (tmp_path / "epfo_assistant.log").read_text(encoding="utf-8")
    assert "100987654321" not in log_content
    assert "TOK123" not in log_content
    assert "******4321" in log_content
