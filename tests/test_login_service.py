"""Unit tests for Phase 3 EPFO login service and HTML token extraction."""

from datetime import datetime

from epfo_assistant.application.login_service import LoginService
from epfo_assistant.domain.models import EpfoConfig, SessionTokens
from epfo_assistant.infrastructure.epfo.playwright_login import (
    extract_hdiv_tokens_from_html,
    is_post_login_html,
)
from epfo_assistant.infrastructure.logging.masked_logger import MaskedLogger
from epfo_assistant.infrastructure.security.session_store import InMemorySessionStore


class _FakeLoginAdapter:
    def __init__(self) -> None:
        self.closed = False
        self.called_url = ""

    def launch_and_wait_for_login(
        self,
        login_url: str,
        timeout_seconds: int = 300,
    ) -> SessionTokens:
        self.called_url = login_url
        return SessionTokens(
            jsessionid="FAKE_JSESSIONID_999",
            hdiv_state="10-10-6F01424C3880AC4FF6C0A486168A6EAE",
            modify_hdiv_state="MOD_123",
            captured_at=datetime.now(),
        )

    def is_browser_open(self) -> bool:
        return not self.closed

    def close(self) -> None:
        self.closed = True


def test_post_login_html_detection_and_hdiv_extraction() -> None:
    sample_home_html = """
    <script>
        var logoutUrl = "/epfo/restoreSession/logout?_HDIV_STATE_=10-1-6F01424C3880AC4FF6C0A486168A6EAE";
        var validateSessionUrl = "/epfo/restoreSession/validateActivity?_HDIV_STATE_=10-2-6F01424C3880AC4FF6C0A486168A6EAE";
    </script>
    <span class="header-username-color">EMPLOYER</span>
    """
    assert is_post_login_html(sample_home_html) is True
    hdiv, modify = extract_hdiv_tokens_from_html(sample_home_html)
    assert hdiv == "10-1-6F01424C3880AC4FF6C0A486168A6EAE"
    assert modify is None

    sample_form_html = """
    <form id="bulkMemberRegistration">
        <input type="hidden" name="_HDIV_STATE_" value="13-76-F1460435709DFAFD1551D2F7AEE7EB63" autocomplete="off">
    </form>
    """
    hdiv2, _ = extract_hdiv_tokens_from_html(sample_form_html)
    assert hdiv2 == "13-76-F1460435709DFAFD1551D2F7AEE7EB63"


def test_login_service_stores_tokens_in_memory_and_clears_on_logout(tmp_path) -> None:
    adapter = _FakeLoginAdapter()
    store = InMemorySessionStore()
    logger = MaskedLogger(log_dir=tmp_path, name="test_login_logger")
    config = EpfoConfig(login_url="https://unifiedportal-emp.epfindia.gov.in/epfo/")

    service = LoginService(
        login_adapter=adapter,
        session_store=store,
        logger=logger,
        epfo_config=config,
    )

    tokens = service.login()
    assert adapter.called_url == "https://unifiedportal-emp.epfindia.gov.in/epfo/"
    assert service.is_logged_in() is True
    assert store.get_tokens().jsessionid == "FAKE_JSESSIONID_999"
    assert tokens.hdiv_state == "10-10-6F01424C3880AC4FF6C0A486168A6EAE"

    service.logout()
    assert service.is_logged_in() is False
    assert adapter.closed is True

    log_content = (tmp_path / "epfo_assistant.log").read_text(encoding="utf-8")
    assert "FAKE_JSESSIONID_999" not in log_content
    assert "6F01424C3880AC4FF6C0A486168A6EAE" not in log_content
