"""Modules 8, 9 & 10: UAN Validation, Side-by-Side Correction & Revalidation tab."""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QThread, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from epfo_assistant.application.error_analysis_service import ErrorAnalysisService
from epfo_assistant.application.uan_validation_service import UanValidationService
from epfo_assistant.domain.models import UanRecordInput, UanValidationResult, ValidationStatus
from epfo_assistant.ui.widgets.common import (
    PrimaryActionButton,
    SecondaryActionButton,
    show_friendly_error,
)

_HIGHLIGHT_COLORS = {
    "green": QColor("#DFF6DD"),
    "yellow": QColor("#FFF4CE"),
    "red": QColor("#FDE7E9"),
}


class _ValidationWorker(QObject):
    progress = Signal(int, int, str)
    finished_ok = Signal(object)
    failed = Signal(object)

    def __init__(self, service: UanValidationService, records: list[UanRecordInput]) -> None:
        super().__init__()
        self._service = service
        self._records = records

    def run(self) -> None:
        try:
            results = self._service.validate_records(
                self._records,
                progress_cb=lambda cur, tot, msg: self.progress.emit(cur, tot, msg),
            )
            self.finished_ok.emit(results)
        except Exception as exc:
            self.failed.emit(exc)


class UanValidationTab(QWidget):
    """Tab 7: Validates UANs via getAadhaarInfo, shows Green/Yellow/Red comparison, and applies fixes."""

    validation_completed = Signal(object)  # emits list[UanValidationResult]
    dashboard_updated = Signal()
    status_changed = Signal(str, bool)

    def __init__(
        self,
        service: UanValidationService,
        error_analysis_service: ErrorAnalysisService | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._error_service = error_analysis_service
        self._ubr_path = ""
        self._manual_error_txt_path = ""
        self._error_line_numbers: set[int] = set()
        self._error_reasons_by_line: dict[int, str] = {}
        self._results: list[UanValidationResult] = []
        self._thread: Optional[QThread] = None
        self._worker: Optional[_ValidationWorker] = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        page_scroll = QScrollArea()
        page_scroll.setWidgetResizable(True)
        page_scroll.setFrameShape(QFrame.Shape.NoFrame)

        card = QFrame()
        card.setObjectName("ContentCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        heading = QLabel("Step 7: UAN Validation & Correction Workflow")
        heading.setObjectName("PageHeading")
        layout.addWidget(heading)

        subtitle = QLabel(
            "Verify error records against EPFO system details (getAadhaarInfo), compare side-by-side "
            "(Green = Match, Yellow = Possible Correction, Red = Failed), and apply one-click corrections."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        # File & sheet selection
        file_row = QHBoxLayout()
        file_row.setSpacing(10)

        self.select_btn = SecondaryActionButton("Select UBR Excel")
        self.select_btn.clicked.connect(self._on_select_file)
        file_row.addWidget(self.select_btn)

        self.file_label = QLabel("No UBR Excel selected (auto-loaded from Step 6)")
        self.file_label.setStyleSheet("color: #605E5C;")
        file_row.addWidget(self.file_label, stretch=1)

        file_row.addWidget(QLabel("Sheet:"))
        self.sheet_combo = QComboBox()
        self.sheet_combo.setMinimumWidth(160)
        file_row.addWidget(self.sheet_combo)

        self.error_only_chk = QCheckBox("Validate Error Rows Only")
        self.error_only_chk.setChecked(True)
        file_row.addWidget(self.error_only_chk)
        layout.addLayout(file_row)

        # Optional manual Error TXT attachment row
        txt_row = QHBoxLayout()
        txt_row.setSpacing(10)
        self.select_err_txt_btn = SecondaryActionButton("Select Error TXT (Optional)")
        self.select_err_txt_btn.clicked.connect(self._on_select_error_txt)
        txt_row.addWidget(self.select_err_txt_btn)

        self.err_txt_label = QLabel("No manual Error TXT attached (uses 'Error Records' sheet by default)")
        self.err_txt_label.setStyleSheet("color: #605E5C;")
        txt_row.addWidget(self.err_txt_label, stretch=1)

        self.clear_err_txt_btn = QPushButton("Clear")
        self.clear_err_txt_btn.setObjectName("CompactButton")
        self.clear_err_txt_btn.clicked.connect(self._on_clear_error_txt)
        self.clear_err_txt_btn.setVisible(False)
        txt_row.addWidget(self.clear_err_txt_btn)
        layout.addLayout(txt_row)

        # Action buttons & progress bar
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.validate_btn = PrimaryActionButton("Validate")
        self.validate_btn.clicked.connect(self._on_validate_all)
        btn_row.addWidget(self.validate_btn)

        self.apply_all_btn = SecondaryActionButton("Apply All Corrections")
        self.apply_all_btn.clicked.connect(self._on_apply_all_corrections)
        self.apply_all_btn.setEnabled(False)
        btn_row.addWidget(self.apply_all_btn)

        self.revalidate_btn = SecondaryActionButton("Validate Corrected Records")
        self.revalidate_btn.clicked.connect(self._on_revalidate_corrected)
        self.revalidate_btn.setEnabled(False)
        btn_row.addWidget(self.revalidate_btn)

        self.export_step_btn = SecondaryActionButton("Go to Final Export →")
        self.export_step_btn.clicked.connect(lambda: self.validation_completed.emit(self._results))
        btn_row.addWidget(self.export_step_btn)

        btn_row.addStretch()
        layout.addLayout(btn_row)

        # Progress bar + live status label
        prog_row = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        prog_row.addWidget(self.progress_bar, stretch=1)

        self.live_status_label = QLabel("Ready to validate")
        self.live_status_label.setStyleSheet("font-weight: 600; color: #323130;")
        prog_row.addWidget(self.live_status_label)
        layout.addLayout(prog_row)

        # Side-by-side comparison table
        self.table = QTableWidget()
        self.table.setColumnCount(11)
        self.table.setHorizontalHeaderLabels(
            [
                "Row",
                "UAN",
                "Excel Name",
                "System Name",
                "Excel DOB",
                "System DOB",
                "Excel Gender",
                "System Gender",
                "Error / Remarks",
                "Status",
                "Action",
            ]
        )
        self.table.setMinimumHeight(320)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setStyleSheet(
            "QTableWidget { background-color: #FFFFFF; gridline-color: #D2D0CE; font-size: 11pt; }"
            "QHeaderView::section { background-color: #F3F2F1; font-weight: 700; padding: 6px; border: 1px solid #D2D0CE; }"
        )
        layout.addWidget(self.table, stretch=1)

        page_scroll.setWidget(card)
        outer.addWidget(page_scroll)

    def load_ubr_excel(self, path: str) -> None:
        self._ubr_path = path
        self.file_label.setText(Path(path).name)
        self.file_label.setStyleSheet("color: #201F1E; font-weight: 600;")
        try:
            sheets = self._service.get_sheets(path)
            self.sheet_combo.clear()
            self.sheet_combo.addItems(sheets)
            if "Error Records" in sheets:
                self.sheet_combo.setCurrentText("Error Records")
        except Exception as exc:
            show_friendly_error(self, "Could Not Read Excel", exc)

    def _on_select_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select UBR Excel File", "", "Excel Files (*.xlsx *.xlsm)"
        )
        if path:
            self.load_ubr_excel(path)

    def _on_select_error_txt(self) -> None:
        if self._error_service is None:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Select EPFO Error TXT File", "", "Text Files (*.txt)"
        )
        if not path:
            return
        try:
            summary = self._error_service.analyze_error_file(path)
        except Exception as exc:
            show_friendly_error(self, "Could Not Read Error TXT", exc)
            return

        self._manual_error_txt_path = path
        self._error_line_numbers = {r.line_number for r in summary.records}
        self._error_reasons_by_line = {r.line_number: r.error_reason for r in summary.records}
        self.err_txt_label.setText(
            f"{Path(path).name} ({len(summary.records)} error line(s) loaded)"
        )
        self.err_txt_label.setStyleSheet("color: #201F1E; font-weight: 600;")
        self.clear_err_txt_btn.setVisible(True)

    def _on_clear_error_txt(self) -> None:
        self._manual_error_txt_path = ""
        self._error_line_numbers = set()
        self._error_reasons_by_line = {}
        self.err_txt_label.setText("No manual Error TXT attached (uses 'Error Records' sheet by default)")
        self.err_txt_label.setStyleSheet("color: #605E5C;")
        self.clear_err_txt_btn.setVisible(False)

    def _on_validate_all(self) -> None:
        if not self._ubr_path:
            show_friendly_error(self, "File Required", "Please select a UBR Excel file first.")
            return
        try:
            use_manual_txt = bool(self._error_line_numbers)
            records = self._service.load_records(
                self._ubr_path,
                sheet_name=self.sheet_combo.currentText(),
                header_row=1,
                error_rows_only=False if use_manual_txt else self.error_only_chk.isChecked(),
            )
            if use_manual_txt:
                filtered: list[UanRecordInput] = []
                for rec in records:
                    line_no = rec.row_number - 1
                    if line_no in self._error_line_numbers:
                        rec.error_reason = self._error_reasons_by_line.get(line_no, rec.error_reason)
                        filtered.append(rec)
                records = filtered
        except Exception as exc:
            show_friendly_error(self, "Could Not Load Records", exc)
            return

        if not records:
            show_friendly_error(self, "No Records", "No matching records were found in this sheet.")
            return
        self._start_validation(records)

    def _on_revalidate_corrected(self) -> None:
        corrected = [
            UanRecordInput(
                row_number=r.row_number,
                uan=r.uan,
                excel_name=r.excel_name,
                excel_dob=r.excel_dob,
                excel_gender=r.excel_gender,
                error_reason=r.error_reason,
            )
            for r in self._results
            if r.applied_correction or r.status == ValidationStatus.REQUIRES_REVIEW
        ]
        if not corrected:
            show_friendly_error(self, "Nothing to Revalidate", "No corrected or review-pending rows found.")
            return
        self._start_validation(corrected)

    def _start_validation(self, records: list[UanRecordInput]) -> None:
        self.validate_btn.setEnabled(False)
        self.revalidate_btn.setEnabled(False)
        self.apply_all_btn.setEnabled(False)
        self.progress_bar.setRange(0, len(records))
        self.progress_bar.setValue(0)
        self.live_status_label.setText(f"Starting validation of {len(records)} record(s)...")
        self.status_changed.emit("Validating UAN records...", True)

        thread = QThread()
        worker = _ValidationWorker(self._service, records)
        worker.moveToThread(thread)
        self._thread = thread
        self._worker = worker

        thread.started.connect(worker.run)
        worker.progress.connect(self._on_progress, Qt.ConnectionType.QueuedConnection)
        worker.finished_ok.connect(self._on_validation_done, Qt.ConnectionType.QueuedConnection)
        worker.failed.connect(self._on_validation_failed, Qt.ConnectionType.QueuedConnection)
        worker.finished_ok.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(self._cleanup_worker, Qt.ConnectionType.QueuedConnection)
        thread.start()

    def _on_progress(self, current: int, total: int, message: str) -> None:
        self.progress_bar.setMaximum(total)
        self.progress_bar.setValue(current)
        self.live_status_label.setText(message)

    def _on_validation_done(self, results: list[UanValidationResult]) -> None:
        self.validate_btn.setEnabled(True)
        self.revalidate_btn.setEnabled(True)
        self.apply_all_btn.setEnabled(True)
        self.status_changed.emit("Ready", False)
        self.live_status_label.setText(f"Completed validation for {len(results)} record(s).")

        self._results = results
        self._render_table()
        self.dashboard_updated.emit()
        self.validation_completed.emit(self._results)

    def _on_validation_failed(self, exc: Exception) -> None:
        self.validate_btn.setEnabled(True)
        self.revalidate_btn.setEnabled(bool(self._results))
        self.apply_all_btn.setEnabled(bool(self._results))
        self.status_changed.emit("Ready", False)
        self.live_status_label.setText("Validation interrupted")
        show_friendly_error(self, "Validation Failed", exc)

    def _render_table(self) -> None:
        self.table.setRowCount(len(self._results))
        for idx, res in enumerate(self._results):
            bg = _HIGHLIGHT_COLORS.get(res.highlight, QColor("#FFFFFF"))
            values = [
                str(res.row_number),
                res.uan,
                res.excel_name,
                res.system.system_name,
                res.excel_dob,
                res.system.system_dob,
                res.excel_gender,
                res.system.system_gender,
                res.remarks or res.error_reason,
                res.status.value,
            ]
            for c_idx, val in enumerate(values):
                item = QTableWidgetItem(val)
                item.setBackground(bg)
                self.table.setItem(idx, c_idx, item)

            if res.status == ValidationStatus.REQUIRES_REVIEW and (
                res.system.system_name or res.system.system_dob
            ):
                fix_btn = QPushButton("Apply Fix")
                fix_btn.setObjectName("CompactButton")
                fix_btn.clicked.connect(lambda _checked=False, row_idx=idx: self._apply_single(row_idx))
                self.table.setCellWidget(idx, 10, fix_btn)
            else:
                done_item = QTableWidgetItem("—" if res.status != ValidationStatus.READY else "Matched")
                done_item.setBackground(bg)
                self.table.setCellWidget(idx, 10, None)
                self.table.setItem(idx, 10, done_item)

        self.table.resizeColumnsToContents()

    def _apply_single(self, idx: int) -> None:
        if not self._ubr_path or idx >= len(self._results):
            return
        try:
            sheets = self._service.get_sheets(self._ubr_path)
            self._service.apply_correction(
                ubr_excel_path=self._ubr_path,
                sheet_names=sheets,
                header_row=1,
                result=self._results[idx],
            )
            self._render_table()
            self.dashboard_updated.emit()
        except Exception as exc:
            show_friendly_error(self, "Could Not Apply Fix", exc)

    def _on_apply_all_corrections(self) -> None:
        if not self._ubr_path or not self._results:
            return
        try:
            sheets = self._service.get_sheets(self._ubr_path)
            count = 0
            for res in self._results:
                if res.status == ValidationStatus.REQUIRES_REVIEW and (
                    res.system.system_name or res.system.system_dob
                ):
                    self._service.apply_correction(
                        ubr_excel_path=self._ubr_path,
                        sheet_names=sheets,
                        header_row=1,
                        result=res,
                    )
                    count += 1
            self._render_table()
            self.dashboard_updated.emit()
            QMessageBox.information(
                self,
                "Corrections Applied",
                f"Updated {count} record(s) in {Path(self._ubr_path).name} with system data.",
            )
        except Exception as exc:
            show_friendly_error(self, "Correction Failed", exc)

    def _cleanup_worker(self) -> None:
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None
        if self._thread is not None:
            self._thread.deleteLater()
            self._thread = None
