"""Main application window with left sidebar navigation and persistent dashboard."""

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QProgressBar,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from epfo_assistant.application.bulk_portal_service import BulkPortalService
from epfo_assistant.application.dashboard_service import DashboardService
from epfo_assistant.application.error_analysis_service import ErrorAnalysisService
from epfo_assistant.application.excel_mapping_service import ExcelMappingService
from epfo_assistant.application.login_service import LoginService
from epfo_assistant.application.txt_processor_service import TxtProcessorService
from epfo_assistant.application.uan_validation_service import UanValidationService
from epfo_assistant.domain.protocols import LoggerProtocol, SessionStoreProtocol
from epfo_assistant.ui.tabs.download_errors_tab import DownloadErrorsTab
from epfo_assistant.ui.tabs.error_analysis_tab import ErrorAnalysisTab
from epfo_assistant.ui.tabs.excel_mapping_tab import ExcelMappingTab
from epfo_assistant.ui.tabs.final_export_tab import FinalExportTab
from epfo_assistant.ui.tabs.login_tab import LoginTab
from epfo_assistant.ui.tabs.placeholder_tab import WorkflowTabShell
from epfo_assistant.ui.tabs.txt_processor_tab import TxtProcessorTab
from epfo_assistant.ui.tabs.uan_validation_tab import UanValidationTab
from epfo_assistant.ui.tabs.upload_file_tab import UploadFileTab
from epfo_assistant.ui.widgets.dashboard_bar import DashboardBar


@dataclass(frozen=True, slots=True)
class TabSpec:
    """Definition of a sidebar navigation entry and its tab shell."""

    nav_label: str
    title: str
    description: str
    action_label: str


DEFAULT_TABS: tuple[TabSpec, ...] = (
    TabSpec(
        nav_label="1. Login",
        title="Step 1: Login to EPFO Portal",
        description="Click Login to open the EPFO portal. Enter your username, password, captcha, and OTP in the browser window.",
        action_label="Login",
    ),
    TabSpec(
        nav_label="2. Excel Mapping",
        title="Step 2: Excel Mapping",
        description="Select your Source Excel and Target Excel files, map columns, and generate Mapped_Output.xlsx.",
        action_label="Select File",
    ),
    TabSpec(
        nav_label="3. TXT Processor",
        title="Step 3: TXT / CSV Processor",
        description="Upload your CSV or TXT file, remove header lines, convert separators to #~#, and preview before saving.",
        action_label="Process",
    ),
    TabSpec(
        nav_label="4. Upload File",
        title="Step 4: Upload File to EPFO",
        description="Upload Processed_File.txt to the EPFO portal using your active session.",
        action_label="Upload",
    ),
    TabSpec(
        nav_label="5. Download Errors",
        title="Step 5: Download Error File",
        description="Automatically download the error TXT file from the EPFO portal into Downloads/ErrorFiles.",
        action_label="Download",
    ),
    TabSpec(
        nav_label="6. Error Analysis",
        title="Step 6: Error Analysis & Merge",
        description="Analyze downloaded error TXT files, generate Errors.xlsx, and merge with Master Excel into Error_Review.xlsx.",
        action_label="Process",
    ),
    TabSpec(
        nav_label="7. UAN Validation",
        title="Step 7: UAN Validation & Correction",
        description="Validate UAN records using your active EPFO session, review differences side-by-side, and revalidate.",
        action_label="Validate",
    ),
    TabSpec(
        nav_label="8. Final Export",
        title="Step 8: Final Export",
        description="Export the verified and validated records to Final_Validated.xlsx.",
        action_label="Export",
    ),
)


class MainWindow(QMainWindow):
    """Primary desktop shell for EPFO Processing Assistant."""

    def __init__(
        self,
        dashboard_service: DashboardService,
        session_store: SessionStoreProtocol,
        logger: LoggerProtocol,
        login_service: LoginService | None = None,
        excel_mapping_service: ExcelMappingService | None = None,
        txt_processor_service: TxtProcessorService | None = None,
        bulk_portal_service: BulkPortalService | None = None,
        error_analysis_service: ErrorAnalysisService | None = None,
        uan_validation_service: UanValidationService | None = None,
        app_title: str = "EPFO Processing Assistant",
    ) -> None:
        super().__init__()
        self._dashboard_service = dashboard_service
        self._session_store = session_store
        self._logger = logger
        self._login_service = login_service
        self._excel_mapping_service = excel_mapping_service
        self._txt_processor_service = txt_processor_service
        self._bulk_portal_service = bulk_portal_service
        self._error_analysis_service = error_analysis_service
        self._uan_validation_service = uan_validation_service
        self.last_mapped_excel_path: str = ""
        self.last_processed_txt_path: str = ""
        self.last_error_file_path: str = ""

        self.setWindowTitle(app_title)
        self.resize(1280, 860)
        self.setMinimumSize(1024, 700)

        root = QWidget()
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Left Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(250)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(0)

        title_label = QLabel("EPFO Assistant")
        title_label.setObjectName("AppTitle")
        title_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        sidebar_layout.addWidget(title_label)

        self.nav_list = QListWidget()
        self.nav_list.setObjectName("NavList")
        sidebar_layout.addWidget(self.nav_list)
        root_layout.addWidget(sidebar)

        # Right Workspace (Dashboard + Stacked Tabs)
        workspace = QWidget()
        workspace_layout = QVBoxLayout(workspace)
        workspace_layout.setContentsMargins(18, 16, 18, 18)
        workspace_layout.setSpacing(16)

        self.dashboard_bar = DashboardBar()
        workspace_layout.addWidget(self.dashboard_bar)

        self.tab_stack = QStackedWidget()
        workspace_layout.addWidget(self.tab_stack, stretch=1)
        root_layout.addWidget(workspace, stretch=1)

        self._tabs: list[QWidget] = []
        for idx, spec in enumerate(DEFAULT_TABS):
            self.nav_list.addItem(spec.nav_label)
            if idx == 0 and self._login_service is not None:
                tab: QWidget = LoginTab(login_service=self._login_service)
                tab.session_changed.connect(self.refresh_dashboard)
            elif idx == 1 and self._excel_mapping_service is not None:
                tab = ExcelMappingTab(service=self._excel_mapping_service)
                tab.records_updated.connect(self.refresh_dashboard)
                tab.mapping_completed.connect(self._on_mapping_completed)
                tab.status_changed.connect(self.set_status)
            elif idx == 2 and self._txt_processor_service is not None:
                tab = TxtProcessorTab(service=self._txt_processor_service)
                tab.txt_completed.connect(self._on_txt_completed)
                tab.status_changed.connect(self.set_status)
            elif idx == 3 and self._bulk_portal_service is not None:
                tab = UploadFileTab(service=self._bulk_portal_service)
                tab.error_file_downloaded.connect(self._on_error_file_downloaded)
                tab.status_changed.connect(self.set_status)
            elif idx == 4 and self._bulk_portal_service is not None:
                tab = DownloadErrorsTab(service=self._bulk_portal_service)
                tab.error_file_selected.connect(self._on_error_file_downloaded)
                tab.status_changed.connect(self.set_status)
            elif idx == 5 and self._error_analysis_service is not None:
                tab = ErrorAnalysisTab(service=self._error_analysis_service)
                tab.errors_updated.connect(self.refresh_dashboard)
                tab.ubr_updated_for_reupload.connect(self._on_mapping_completed)
                tab.error_records_ready.connect(self._on_error_records_ready)
                tab.status_changed.connect(self.set_status)
            elif idx == 6 and self._uan_validation_service is not None:
                tab = UanValidationTab(
                    service=self._uan_validation_service,
                    error_analysis_service=self._error_analysis_service,
                )
                tab.dashboard_updated.connect(self.refresh_dashboard)
                tab.validation_completed.connect(self._on_validation_completed)
                tab.status_changed.connect(self.set_status)
            elif idx == 7 and self._uan_validation_service is not None:
                tab = FinalExportTab(service=self._uan_validation_service)
                tab.regenerate_txt_requested.connect(self._on_regenerate_final_txt)
            else:
                tab = WorkflowTabShell(
                    title=spec.title,
                    description=spec.description,
                    action_label=spec.action_label,
                )
            self._tabs.append(tab)
            self.tab_stack.addWidget(tab)

        # Persistent bottom status bar with loading progress indicator
        status_bar = QStatusBar()
        self._status_label = QLabel("Ready")
        self._status_progress = QProgressBar()
        self._status_progress.setFixedWidth(180)
        self._status_progress.setVisible(False)
        status_bar.addWidget(self._status_label, stretch=1)
        status_bar.addPermanentWidget(self._status_progress)
        self.setStatusBar(status_bar)

        self.nav_list.currentRowChanged.connect(self.tab_stack.setCurrentIndex)
        self.nav_list.setCurrentRow(0)
        self.refresh_dashboard()

    def set_status(self, message: str, busy: bool = False) -> None:
        """Update bottom status bar message and optional busy loading indicator."""
        self._status_label.setText(message)
        if busy:
            self._status_progress.setRange(0, 0)
            self._status_progress.setVisible(True)
        else:
            self._status_progress.setRange(0, 100)
            self._status_progress.setVisible(False)

    def _on_mapping_completed(self, output_path: str) -> None:
        """Store the UBR output path, pre-load Steps 3 & 6, and advance to Step 3."""
        self.last_mapped_excel_path = output_path
        txt_tab = self.tab_stack.widget(2)
        if isinstance(txt_tab, TxtProcessorTab):
            txt_tab.load_input_file(output_path)
        err_tab = self.tab_stack.widget(5)
        if isinstance(err_tab, ErrorAnalysisTab):
            err_tab.load_ubr_excel(output_path)
        self.nav_list.setCurrentRow(2)

    def _on_txt_completed(self, output_path: str) -> None:
        """Store Processed_File.txt path, pre-load Step 4, and advance to Step 4."""
        self.last_processed_txt_path = output_path
        upload_tab = self.tab_stack.widget(3)
        if isinstance(upload_tab, UploadFileTab):
            upload_tab.load_txt_file(output_path)
        self.nav_list.setCurrentRow(3)

    def _on_error_file_downloaded(self, error_path: str) -> None:
        """Refresh Step 5 file list, pre-load Step 6, and advance to Step 6."""
        self.last_error_file_path = error_path
        dl_tab = self.tab_stack.widget(4)
        if isinstance(dl_tab, DownloadErrorsTab):
            dl_tab.refresh_files()
        err_tab = self.tab_stack.widget(5)
        if isinstance(err_tab, ErrorAnalysisTab):
            err_tab.load_error_txt(error_path)
            self.nav_list.setCurrentRow(5)

    def _on_error_records_ready(self, ubr_path: str) -> None:
        """Store updated UBR Excel path, pre-load Step 7, and advance to Step 7."""
        self.last_mapped_excel_path = ubr_path
        val_tab = self.tab_stack.widget(6)
        if isinstance(val_tab, UanValidationTab):
            val_tab.load_ubr_excel(ubr_path)
        self.nav_list.setCurrentRow(6)

    def _on_validation_completed(self, results: object) -> None:
        """Forward validated results to Step 8 (Final Export)."""
        exp_tab = self.tab_stack.widget(7)
        if isinstance(exp_tab, FinalExportTab) and isinstance(results, list):
            exp_tab.set_results(results, ubr_path=self.last_mapped_excel_path)
        self.nav_list.setCurrentRow(7)

    def _on_regenerate_final_txt(self) -> None:
        """Send corrected UBR Excel back to Step 3 (TXT Processor) for final #~# TXT."""
        if self.last_mapped_excel_path:
            txt_tab = self.tab_stack.widget(2)
            if isinstance(txt_tab, TxtProcessorTab):
                txt_tab.load_input_file(self.last_mapped_excel_path)
        self.nav_list.setCurrentRow(2)

    def refresh_dashboard(self) -> None:
        """Sync the DashboardBar with the latest DashboardService state."""
        self.dashboard_bar.update_state(self._dashboard_service.get_state())

    def closeEvent(self, event: QCloseEvent) -> None:
        """Clear all in-memory session tokens and close browser on exit."""
        if self._login_service is not None:
            self._login_service.logout()
        else:
            self._session_store.clear()
        self._logger.info("Application closed; in-memory session cleared.")
        super().closeEvent(event)
