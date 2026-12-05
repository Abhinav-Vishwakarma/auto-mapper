"""Module 4: Upload File tab (EPFO bulkMemberRegistration upload + download + delete)."""

from pathlib import Path
from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, QThread, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from epfo_assistant.application.bulk_portal_service import BulkPortalService
from epfo_assistant.domain.models import BulkUploadResult
from epfo_assistant.ui.widgets.common import (
    PrimaryActionButton,
    SecondaryActionButton,
    show_friendly_error,
)


class _PortalWorker(QObject):
    """Runs Playwright upload/download off the Qt UI thread."""

    finished_ok = Signal(object)
    failed = Signal(object)

    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self._fn = fn

    def run(self) -> None:
        try:
            self.finished_ok.emit(self._fn())
        except Exception as exc:
            self.failed.emit(exc)


class UploadFileTab(QWidget):
    """Tab 4: Uploads Processed_File.txt, downloads error file, and deletes portal activity."""

    error_file_downloaded = Signal(str)
    status_changed = Signal(str, bool)

    def __init__(self, service: BulkPortalService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._service = service
        self._txt_path = ""
        self._thread: Optional[QThread] = None
        self._worker: Optional[_PortalWorker] = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setObjectName("ContentCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        heading = QLabel("Step 4: Upload File to EPFO")
        heading.setObjectName("PageHeading")
        layout.addWidget(heading)

        subtitle = QLabel(
            "Using your active EPFO session, this step navigates to Member → Register Bulk, "
            "attaches your #~# TXT file, checks Aadhaar Consent, submits, downloads any error file, "
            "and immediately deletes the activity row on the portal."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        file_row = QHBoxLayout()
        file_row.setSpacing(10)
        self.select_btn = SecondaryActionButton("Select TXT File")
        self.select_btn.clicked.connect(self._on_select_file)
        file_row.addWidget(self.select_btn)

        self.file_label = QLabel("No TXT file selected (will auto-load from Step 3)")
        self.file_label.setStyleSheet("color: #605E5C;")
        file_row.addWidget(self.file_label, stretch=1)
        layout.addLayout(file_row)

        self.auto_delete_checkbox = QCheckBox(
            "Automatically download error file into Downloads/ErrorFiles and delete portal activity row"
        )
        self.auto_delete_checkbox.setChecked(True)
        layout.addWidget(self.auto_delete_checkbox)

        self.status_banner = QLabel("Status: Waiting to upload")
        self.status_banner.setStyleSheet(
            "background-color: #FAF9F8; border: 1px solid #EDEBE9; "
            "border-radius: 6px; padding: 12px 16px; font-size: 12pt; font-weight: 600;"
        )
        layout.addWidget(self.status_banner)

        btn_row = QHBoxLayout()
        self.upload_btn = PrimaryActionButton("Upload && Process")
        self.upload_btn.clicked.connect(self._on_upload_clicked)
        btn_row.addWidget(self.upload_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        layout.addStretch()
        outer.addWidget(card)

    def load_txt_file(self, file_path: str) -> None:
        self._txt_path = file_path
        self.file_label.setText(Path(file_path).name)
        self.file_label.setStyleSheet("color: #201F1E; font-weight: 600;")

    def _on_select_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Processed TXT File", "", "Text Files (*.txt)"
        )
        if path:
            self.load_txt_file(path)

    def _on_upload_clicked(self) -> None:
        if not self._txt_path:
            show_friendly_error(self, "File Required", "Please select a processed .txt file first.")
            return

        auto_del = self.auto_delete_checkbox.isChecked()
        self.upload_btn.setEnabled(False)
        self.select_btn.setEnabled(False)
        self.status_banner.setText("Status: Uploading to EPFO and waiting for processing...")
        self.status_banner.setStyleSheet(
            "background-color: #FFF4CE; border: 1px solid #F7E19C; color: #5C4300; "
            "border-radius: 6px; padding: 12px 16px; font-size: 12pt; font-weight: 600;"
        )
        self.status_changed.emit("Uploading file to EPFO portal...", True)

        thread = QThread()
        worker = _PortalWorker(lambda: self._service.upload_and_process(self._txt_path, auto_delete=auto_del))
        worker.moveToThread(thread)
        self._thread = thread
        self._worker = worker

        thread.started.connect(worker.run)
        worker.finished_ok.connect(self._on_upload_done, Qt.ConnectionType.QueuedConnection)
        worker.failed.connect(self._on_upload_failed, Qt.ConnectionType.QueuedConnection)
        worker.finished_ok.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(self._cleanup_worker, Qt.ConnectionType.QueuedConnection)
        thread.start()

    def _on_upload_done(self, result: BulkUploadResult) -> None:
        self.upload_btn.setEnabled(True)
        self.select_btn.setEnabled(True)
        self.status_changed.emit("Ready", False)

        is_ok = result.status == "completed"
        bg = "#DFF6DD" if is_ok else "#FFF4CE"
        fg = "#107C10" if is_ok else "#5C4300"
        if result.status == "failed":
            bg, fg = "#FDE7E9", "#A4262C"

        self.status_banner.setText(f"Status: {result.message}")
        self.status_banner.setStyleSheet(
            f"background-color: {bg}; border: 1px solid {fg}; color: {fg}; "
            "border-radius: 6px; padding: 12px 16px; font-size: 12pt; font-weight: 700;"
        )

        if result.error_file_path:
            self.error_file_downloaded.emit(result.error_file_path)

        del_note = "\nPortal activity row deleted." if result.deleted_on_portal else ""
        err_note = (
            f"\nError file saved: {Path(result.error_file_path).name}"
            if result.error_file_path
            else ""
        )
        QMessageBox.information(
            self,
            "EPFO Upload Status",
            f"{result.message}{err_note}{del_note}",
        )

    def _on_upload_failed(self, exc: Exception) -> None:
        self.upload_btn.setEnabled(True)
        self.select_btn.setEnabled(True)
        self.status_changed.emit("Ready", False)
        self.status_banner.setText("Status: Upload did not complete")
        self.status_banner.setStyleSheet(
            "background-color: #FDE7E9; border: 1px solid #A4262C; color: #A4262C; "
            "border-radius: 6px; padding: 12px 16px; font-size: 12pt; font-weight: 600;"
        )
        show_friendly_error(self, "Upload Failed", exc)

    def _cleanup_worker(self) -> None:
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None
        if self._thread is not None:
            self._thread.deleteLater()
            self._thread = None
