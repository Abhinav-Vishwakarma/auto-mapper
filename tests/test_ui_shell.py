"""UI shell smoke tests using pytest-qt."""

from datetime import datetime

from epfo_assistant.application.dashboard_service import DashboardService
from epfo_assistant.application.login_service import LoginService
from epfo_assistant.domain.models import EpfoConfig, SessionTokens
from epfo_assistant.infrastructure.logging.masked_logger import MaskedLogger
from epfo_assistant.infrastructure.security.session_store import InMemorySessionStore
from epfo_assistant.ui.main_window import MainWindow
from epfo_assistant.ui.tabs.login_tab import LoginTab


class _DummyLoginAdapter:
    def __init__(self) -> None:
        self.closed = False

    def launch_and_wait_for_login(self, login_url: str, timeout_seconds: int = 300) -> SessionTokens:
        return SessionTokens(jsessionid="DUMMY_TOK", captured_at=datetime.now())

    def is_browser_open(self) -> bool:
        return not self.closed

    def close(self) -> None:
        self.closed = True


def test_main_window_sidebar_dashboard_and_exit_cleanup(qtbot, tmp_path) -> None:
    session_store = InMemorySessionStore()
    session_store.set_tokens(
        SessionTokens(jsessionid="TEST_TOK", captured_at=datetime.now())
    )
    dashboard_service = DashboardService(session_store=session_store)
    logger = MaskedLogger(log_dir=tmp_path, name="test_ui_logger")
    adapter = _DummyLoginAdapter()
    login_service = LoginService(
        login_adapter=adapter,
        session_store=session_store,
        logger=logger,
        epfo_config=EpfoConfig(),
    )

    window = MainWindow(
        dashboard_service=dashboard_service,
        session_store=session_store,
        logger=logger,
        login_service=login_service,
    )
    qtbot.addWidget(window)

    assert window.nav_list.count() == 8
    assert window.tab_stack.count() == 8
    assert isinstance(window.tab_stack.widget(0), LoginTab)
    assert window.dashboard_bar.logged_in_card._value_label.text() == "Yes"

    window.nav_list.setCurrentRow(3)
    assert window.tab_stack.currentIndex() == 3

    window.close()
    assert session_store.is_active() is False
    assert adapter.closed is True
