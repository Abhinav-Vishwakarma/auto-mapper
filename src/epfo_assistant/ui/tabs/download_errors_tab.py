"""Module 5: Download Error File tab (view Downloads/ErrorFiles or download manually)."""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QThread, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from epfo_assistant.application.bulk_portal_service import BulkPortalService
from epfo_assistant.ui.widgets.common import (
    PrimaryActionButton,
    SecondaryActionButton,
    show_friendly_error,
)


class _DownloadWorker(QObject):
    finished_ok = Signal(object)
    failed = Signal(object)

    def __init__(self, service: BulkPortalService) -> None:
        super().__init__()
        self._service = service

    def run(self) -> None:
        try:
            self.finished_ok.emit(self._service.download_latest_error(auto_delete=True))
        except Exception as exc:
            self.failed.emit(exc)


class DownloadErrorsTab(QWidget):
    """Tab 5: Lists downloaded error files in Downloads/ErrorFiles and supports manual download."""

    error_file_selected = Signal(str)
    status_changed = Signal(str, bool)

    def __init__(self, service: BulkPortalService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._service = service
        self._thread: Optional[QThread] = None
        self._worker: Optional[_DownloadWorker] = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setObjectName("ContentCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        heading = QLabel("Step 5: Download Error File")
        heading.setObjectName("PageHeading")
        layout.addWidget(heading)

        subtitle = QLabel(
            "Error files downloaded from EPFO are stored in Downloads/ErrorFiles. "
            "You can download the latest error file from the portal or select an existing file for Step 6."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.download_btn = PrimaryActionButton("Download Latest Error File")
        self.download_btn.clicked.connect(self._on_download_clicked)
        btn_row.addWidget(self.download_btn)

        self.refresh_btn = SecondaryActionButton("Refresh List")
        self.refresh_btn.clicked.connect(self.refresh_files)
        btn_row.addWidget(self.refresh_btn)

        self.analyze_btn = SecondaryActionButton("Use Selected for Error Analysis →")
        self.analyze_btn.clicked.connect(self._on_use_selected)
        btn_row.addWidget(self.analyze_btn)

        btn_row.addStretch()
        layout.addLayout(btn_row)

        self.files_list = QListWidget()
        self.files_list.setMinimumHeight(240)
        self.files_list.setStyleSheet(
            "QListWidget { background-color: #FFFFFF; border: 1px solid #D2D0CE; border-radius: 6px; padding: 6px; font-size: 11.5pt; }"
        )
        layout.addWidget(self.files_list, stretch=1)

        outer.addWidget(card)
        self.refresh_files()

    def refresh_files(self) -> None:
        self.files_list.clear()
        for fpath in self._service.list_downloaded_error_files():
            self.files_list.addItem(fpath)
        if self.files_list.count() > 0:
            self.files_list.setCurrentRow(0)

    def _on_download_clicked(self) -> None:
        self.download_btn.setEnabled(False)
        self.status_changed.emit("Downloading error file from EPFO...", True)

        thread = QThread()
        worker = _DownloadWorker(self._service)
        worker.moveToThread(thread)
        self._thread = thread
        self._worker = worker

        thread.started.connect(worker.run)
        worker.finished_ok.connect(self._on_download_done, Qt.ConnectionType.QueuedConnection)
        worker.failed.connect(self._on_download_failed, Qt.ConnectionType.QueuedConnection)
        worker.finished_ok.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(self._cleanup_worker, Qt.ConnectionType.QueuedConnection)
        thread.start()

    def _on_download_done(self, path: Optional[str]) -> None:
        self.download_btn.setEnabled(True)
        self.status_changed.emit("Ready", False)
        self.refresh_files()
        if path:
            QMessageBox.information(
                self,
                "Download Successful",
                f"Downloaded error file:\n{Path(path).name}",
            )
            self.error_file_selected.emit(path)
        else:
            QMessageBox.information(
                self,
                "No Error File Found",
                "No downloadable error file was found in the first row on the EPFO portal.",
            )

    def _on_download_failed(self, exc: Exception) -> None:
        self.download_btn.setEnabled(True)
        self.status_changed.emit("Ready", False)
        show_friendly_error(self, "Download Failed", exc)

    def _on_use_selected(self) -> None:
        item = self.files_list.currentItem()
        if item is None:
            show_friendly_error(self, "No File Selected", "Please select an error file from the list.")
            return
        self.error_file_selected.emit(item.text())

    def _cleanup_worker(self) -> None:
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None
        if self._thread is not None:
            self._thread.deleteLater()
            self._thread = None
