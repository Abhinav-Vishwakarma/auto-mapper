"""Module 6 & 7: Two-Pass Error Analysis & UBR Excel Update tab."""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from epfo_assistant.application.error_analysis_service import ErrorAnalysisService
from epfo_assistant.domain.models import ErrorFileSummary
from epfo_assistant.ui.widgets.common import (
    PrimaryActionButton,
    SecondaryActionButton,
    show_friendly_error,
)


class _NumericTableItem(QTableWidgetItem):
    """QTableWidgetItem that sorts numerically when text is an integer."""

    def __lt__(self, other: QTableWidgetItem) -> bool:
        try:
            return int(self.text()) < int(other.text())
        except ValueError:
            return super().__lt__(other)


class ErrorAnalysisTab(QWidget):
    """Tab 6: Pass 1 UAN extraction into UBR Excel & Pass 2 'Error Records' sheet creation."""

    errors_updated = Signal()
    ubr_updated_for_reupload = Signal(str)
    error_records_ready = Signal(str)
    status_changed = Signal(str, bool)

    def __init__(self, service: ErrorAnalysisService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._service = service
        self._ubr_path = ""
        self._error_txt_path = ""
        self._summary: Optional[ErrorFileSummary] = None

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

        heading = QLabel("Step 6: Error Analysis & UBR Excel Update")
        heading.setObjectName("PageHeading")
        layout.addWidget(heading)

        subtitle = QLabel(
            "Pass 1: Extract mapped UANs from the first error file into your UBR Excel and regenerate TXT.  "
            "Pass 2: Extract error reasons from the second error file into a new 'Error Records' sheet."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        # File pickers grid
        file_grid = QGridLayout()
        file_grid.setSpacing(8)

        self.ubr_btn = SecondaryActionButton("Select UBR Excel")
        self.ubr_btn.clicked.connect(self._on_select_ubr)
        self.ubr_label = QLabel("No UBR Excel selected (auto-loaded from Step 2)")
        self.ubr_label.setStyleSheet("color: #605E5C;")
        self.sheet_combo = QComboBox()
        self.sheet_combo.setMinimumWidth(160)
        self.header_spin = QSpinBox()
        self.header_spin.setRange(1, 20)
        self.header_spin.setPrefix("Header Row: ")
        self.header_spin.setValue(1)

        self.err_btn = SecondaryActionButton("Select Error TXT")
        self.err_btn.clicked.connect(self._on_select_error_txt)
        self.err_label = QLabel("No Error TXT selected (auto-loaded from Step 4/5)")
        self.err_label.setStyleSheet("color: #605E5C;")
        self.analyze_btn = SecondaryActionButton("Analyze File")
        self.analyze_btn.clicked.connect(self._on_analyze_clicked)

        file_grid.addWidget(self.ubr_btn, 0, 0)
        file_grid.addWidget(self.ubr_label, 0, 1)
        file_grid.addWidget(self.sheet_combo, 0, 2)
        file_grid.addWidget(self.header_spin, 0, 3)

        file_grid.addWidget(self.err_btn, 1, 0)
        file_grid.addWidget(self.err_label, 1, 1)
        file_grid.addWidget(self.analyze_btn, 1, 2, 1, 2)
        file_grid.setColumnStretch(1, 1)
        layout.addLayout(file_grid)

        # Summary strip
        self.summary_label = QLabel("Select an Error TXT file to view extracted UANs and error reasons.")
        self.summary_label.setStyleSheet(
            "background-color: #FAF9F8; border: 1px solid #EDEBE9; "
            "border-radius: 6px; padding: 10px 14px; font-weight: 600;"
        )
        self.summary_label.setWordWrap(True)
        layout.addWidget(self.summary_label)

        # Sortable table
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(
            ["Line No", "Extracted UAN", "Aadhaar Last 4", "Error Category", "Error Description"]
        )
        self.table.setSortingEnabled(True)
        self.table.setAlternatingRowColors(True)
        self.table.setMinimumHeight(280)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.setStyleSheet(
            "QTableWidget { background-color: #FFFFFF; gridline-color: #D2D0CE; font-size: 11pt; }"
            "QHeaderView::section { background-color: #F3F2F1; font-weight: 700; padding: 6px; border: 1px solid #D2D0CE; }"
        )
        layout.addWidget(self.table, stretch=1)

        # Action buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)

        self.pass1_btn = PrimaryActionButton("Pass 1: Update UANs in UBR && Regenerate TXT")
        self.pass1_btn.clicked.connect(self._on_pass1_update_uans)
        btn_row.addWidget(self.pass1_btn)

        self.pass2_btn = PrimaryActionButton("Pass 2: Create 'Error Records' Sheet in UBR")
        self.pass2_btn.clicked.connect(self._on_pass2_create_sheet)
        btn_row.addWidget(self.pass2_btn)

        self.export_btn = SecondaryActionButton("Export Errors.xlsx")
        self.export_btn.clicked.connect(self._on_export_errors)
        btn_row.addWidget(self.export_btn)

        btn_row.addStretch()
        layout.addLayout(btn_row)

        page_scroll.setWidget(card)
        outer.addWidget(page_scroll)

    def load_ubr_excel(self, path: str) -> None:
        self._ubr_path = path
        self.ubr_label.setText(Path(path).name)
        self.ubr_label.setStyleSheet("color: #201F1E; font-weight: 600;")
        try:
            sheets = self._service.get_ubr_sheets(path)
            self.sheet_combo.clear()
            self.sheet_combo.addItems(sheets)
        except Exception as exc:
            show_friendly_error(self, "Could Not Read UBR Excel", exc)

    def load_error_txt(self, path: str) -> None:
        self._error_txt_path = path
        self.err_label.setText(Path(path).name)
        self.err_label.setStyleSheet("color: #201F1E; font-weight: 600;")
        self._on_analyze_clicked()

    def _on_select_ubr(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select UBR Excel File", "", "Excel Files (*.xlsx *.xlsm)"
        )
        if path:
            self.load_ubr_excel(path)

    def _on_select_error_txt(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select EPFO Error TXT File", "", "Text Files (*.txt)"
        )
        if path:
            self.load_error_txt(path)

    def _on_analyze_clicked(self) -> None:
        if not self._error_txt_path:
            show_friendly_error(self, "Error File Required", "Please select an EPFO Error TXT file first.")
            return
        self.status_changed.emit(f"Analyzing {Path(self._error_txt_path).name}...", True)
        try:
            summary = self._service.analyze_error_file(self._error_txt_path)
        except Exception as exc:
            self.status_changed.emit("Ready", False)
            show_friendly_error(self, "Analysis Failed", exc)
            return

        self._summary = summary
        self._render_summary(summary)
        self.errors_updated.emit()
        self.status_changed.emit("Ready", False)

    def _render_summary(self, summary: ErrorFileSummary) -> None:
        cats = ", ".join(f"{k}: {v}" for k, v in summary.category_counts.items())
        footer_info = (
            f" | Portal Total: {summary.total_records}, Processed: {summary.processed_count}, Failed: {summary.failed_count}"
            if summary.total_records > 0
            else ""
        )
        self.summary_label.setText(
            f"Parsed Error Lines: {len(summary.records)} | UANs Extracted: {summary.uan_extracted_count}"
            f"{footer_info}\nCategories: {cats or 'None'}"
        )

        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(summary.records))
        for r_idx, rec in enumerate(summary.records):
            self.table.setItem(r_idx, 0, _NumericTableItem(str(rec.line_number)))
            self.table.setItem(r_idx, 1, QTableWidgetItem(rec.extracted_uan))
            self.table.setItem(r_idx, 2, QTableWidgetItem(rec.aadhaar_last4))
            self.table.setItem(r_idx, 3, QTableWidgetItem(rec.error_category))
            self.table.setItem(r_idx, 4, QTableWidgetItem(rec.error_reason))
        self.table.resizeColumnsToContents()
        self.table.setSortingEnabled(True)

    def _on_pass1_update_uans(self) -> None:
        if not self._ubr_path or self._summary is None:
            show_friendly_error(
                self,
                "Files Required",
                "Please select both the UBR Excel file and an analyzed Error TXT file first.",
            )
            return
        sheet = self.sheet_combo.currentText()
        if not sheet:
            show_friendly_error(self, "Sheet Required", "Please select the UBR sheet name.")
            return

        self.status_changed.emit("Updating UANs in UBR Excel...", True)
        try:
            result = self._service.apply_uans_to_ubr(
                ubr_excel_path=self._ubr_path,
                sheet_name=sheet,
                summary=self._summary,
                header_row=self.header_spin.value(),
            )
        except Exception as exc:
            self.status_changed.emit("Ready", False)
            show_friendly_error(self, "UAN Update Failed", exc)
            return

        self.status_changed.emit("Ready", False)
        mismatch_note = (
            f"\nWarning: {result.aadhaar_mismatch_count} row(s) had a different Aadhaar last-4 than expected."
            if result.aadhaar_mismatch_count > 0
            else "\nAadhaar last-4 verification matched for all checked rows."
        )
        QMessageBox.information(
            self,
            "UANs Updated in UBR",
            f"Updated {result.updated_count} UAN(s) in {Path(result.ubr_excel_path).name}.{mismatch_note}\n\n"
            "Moving to Step 3 (TXT Processor) to regenerate the #~# TXT file for re-upload.",
        )
        self.ubr_updated_for_reupload.emit(result.ubr_excel_path)

    def _on_pass2_create_sheet(self) -> None:
        if not self._ubr_path or self._summary is None:
            show_friendly_error(
                self,
                "Files Required",
                "Please select both the UBR Excel file and an analyzed Error TXT file first.",
            )
            return
        sheet = self.sheet_combo.currentText()
        if not sheet:
            show_friendly_error(self, "Sheet Required", "Please select the UBR sheet name.")
            return

        self.status_changed.emit("Creating 'Error Records' sheet in UBR Excel...", True)
        try:
            result = self._service.create_error_records_sheet(
                ubr_excel_path=self._ubr_path,
                source_sheet=sheet,
                summary=self._summary,
                header_row=self.header_spin.value(),
                target_sheet="Error Records",
            )
        except Exception as exc:
            self.status_changed.emit("Ready", False)
            show_friendly_error(self, "Sheet Creation Failed", exc)
            return

        self.status_changed.emit("Ready", False)
        QMessageBox.information(
            self,
            "Error Records Sheet Created",
            f"Created sheet '{result.sheet_created}' in {Path(result.ubr_excel_path).name} "
            f"with {result.updated_count} error reason(s) mapped by line number.\n\n"
            "Ready for Step 7 (UAN Validation).",
        )
        self.error_records_ready.emit(result.ubr_excel_path)

    def _on_export_errors(self) -> None:
        if self._summary is None:
            show_friendly_error(self, "No Data", "Please analyze an Error TXT file first.")
            return
        default_out = str(Path(self._error_txt_path).with_name("Errors.xlsx"))
        save_path, _ = QFileDialog.getSaveFileName(
            self, "Export Errors.xlsx", default_out, "Excel Files (*.xlsx)"
        )
        if not save_path:
            return
        try:
            self._service.export_errors_xlsx(save_path, self._summary)
            QMessageBox.information(self, "Export Successful", f"Saved {Path(save_path).name}")
        except Exception as exc:
            show_friendly_error(self, "Export Failed", exc)
