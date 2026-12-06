"""Application composition root."""

import sys

from PySide6.QtWidgets import QApplication

from epfo_assistant.application.bulk_portal_service import BulkPortalService
from epfo_assistant.application.dashboard_service import DashboardService
from epfo_assistant.application.error_analysis_service import ErrorAnalysisService
from epfo_assistant.application.excel_mapping_service import ExcelMappingService
from epfo_assistant.application.login_service import LoginService
from epfo_assistant.application.txt_processor_service import TxtProcessorService
from epfo_assistant.application.uan_validation_service import UanValidationService
from epfo_assistant.infrastructure.config_loader import load_settings
from epfo_assistant.infrastructure.database.sqlite_repository import SqliteHistoryRepository
from epfo_assistant.infrastructure.epfo.epfo_validation_adapter import EpfoValidationAdapter
from epfo_assistant.infrastructure.epfo.playwright_bulk_portal import PlaywrightBulkPortalAdapter
from epfo_assistant.infrastructure.epfo.playwright_login import PlaywrightLoginAdapter
from epfo_assistant.infrastructure.files.error_analysis_adapter import ErrorAnalysisAdapter
from epfo_assistant.infrastructure.files.final_export_adapter import FinalExportAdapter
from epfo_assistant.infrastructure.files.openpyxl_excel_adapter import OpenPyxlExcelAdapter
from epfo_assistant.infrastructure.files.txt_processor_adapter import TxtProcessorAdapter
from epfo_assistant.infrastructure.logging.masked_logger import MaskedLogger
from epfo_assistant.infrastructure.security.session_store import InMemorySessionStore
from epfo_assistant.ui.main_window import MainWindow
from epfo_assistant.ui.theme.office_light import OFFICE_LIGHT_QSS


def main() -> int:
    """Initialize dependencies, launch the PySide6 desktop shell, and clean up on exit."""
    settings = load_settings()
    logger = MaskedLogger(log_dir=settings.log_dir)
    session_store = InMemorySessionStore()
    history_repo = SqliteHistoryRepository(db_path=settings.database_path)
    dashboard_service = DashboardService(session_store=session_store)

    login_adapter = PlaywrightLoginAdapter()
    login_service = LoginService(
        login_adapter=login_adapter,
        session_store=session_store,
        logger=logger,
        epfo_config=settings.epfo,
    )

    excel_adapter = OpenPyxlExcelAdapter()
    excel_mapping_service = ExcelMappingService(
        excel_adapter=excel_adapter,
        history_repo=history_repo,
        dashboard_service=dashboard_service,
        logger=logger,
    )

    txt_adapter = TxtProcessorAdapter()
    txt_processor_service = TxtProcessorService(
        excel_adapter=excel_adapter,
        txt_adapter=txt_adapter,
        history_repo=history_repo,
        logger=logger,
    )

    bulk_portal_adapter = PlaywrightBulkPortalAdapter(login_adapter=login_adapter)
    bulk_portal_service = BulkPortalService(
        portal_adapter=bulk_portal_adapter,
        session_store=session_store,
        history_repo=history_repo,
        logger=logger,
        downloads_dir=settings.downloads_dir,
    )

    error_adapter = ErrorAnalysisAdapter()
    error_analysis_service = ErrorAnalysisService(
        error_adapter=error_adapter,
        excel_adapter=excel_adapter,
        history_repo=history_repo,
        dashboard_service=dashboard_service,
        logger=logger,
    )

    validation_adapter = EpfoValidationAdapter(login_adapter=login_adapter)
    final_export_adapter = FinalExportAdapter()
    uan_validation_service = UanValidationService(
        validation_adapter=validation_adapter,
        export_adapter=final_export_adapter,
        excel_adapter=excel_adapter,
        session_store=session_store,
        history_repo=history_repo,
        dashboard_service=dashboard_service,
        logger=logger,
    )

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(OFFICE_LIGHT_QSS)

    window = MainWindow(
        dashboard_service=dashboard_service,
        session_store=session_store,
        logger=logger,
        login_service=login_service,
        excel_mapping_service=excel_mapping_service,
        txt_processor_service=txt_processor_service,
        bulk_portal_service=bulk_portal_service,
        error_analysis_service=error_analysis_service,
        uan_validation_service=uan_validation_service,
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
