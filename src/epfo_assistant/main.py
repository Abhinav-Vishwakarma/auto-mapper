"""Application composition root."""

import sys

from PySide6.QtWidgets import QApplication

from epfo_assistant.application.dashboard_service import DashboardService
from epfo_assistant.application.login_service import LoginService
from epfo_assistant.infrastructure.config_loader import load_settings
from epfo_assistant.infrastructure.database.sqlite_repository import SqliteHistoryRepository
from epfo_assistant.infrastructure.epfo.playwright_login import PlaywrightLoginAdapter
from epfo_assistant.infrastructure.logging.masked_logger import MaskedLogger
from epfo_assistant.infrastructure.security.session_store import InMemorySessionStore
from epfo_assistant.ui.main_window import MainWindow
from epfo_assistant.ui.theme.office_light import OFFICE_LIGHT_QSS


def main() -> int:
    """Initialize dependencies, launch the PySide6 desktop shell, and clean up on exit."""
    settings = load_settings()
    logger = MaskedLogger(log_dir=settings.log_dir)
    session_store = InMemorySessionStore()
    _history_repo = SqliteHistoryRepository(db_path=settings.database_path)
    dashboard_service = DashboardService(session_store=session_store)
    login_adapter = PlaywrightLoginAdapter()
    login_service = LoginService(
        login_adapter=login_adapter,
        session_store=session_store,
        logger=logger,
        epfo_config=settings.epfo,
    )

    app = QApplication(sys.argv)
    app.setStyleSheet(OFFICE_LIGHT_QSS)

    window = MainWindow(
        dashboard_service=dashboard_service,
        session_store=session_store,
        logger=logger,
        login_service=login_service,
        app_title=settings.app_name,
    )
    window.show()
    logger.info("EPFO Processing Assistant started.")

    try:
        return app.exec()
    finally:
        login_service.logout()


if __name__ == "__main__":
    raise SystemExit(main())
