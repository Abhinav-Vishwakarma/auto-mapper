"""Module 3: TXT / CSV Processor tab (Excel -> CSV -> #~# TXT with preview)."""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from epfo_assistant.application.txt_processor_service import TxtProcessorService
from epfo_assistant.domain.models import TxtProcessOptions
from epfo_assistant.ui.widgets.common import (
    PrimaryActionButton,
    SecondaryActionButton,
    show_friendly_error,
)


class TxtProcessorTab(QWidget):
    """Tab 3: Converts UBR Excel / CSV / TXT into trailing-space-free #~# TXT."""

    txt_completed = Signal(str)
    status_changed = Signal(str, bool)

    def __init__(self, service: TxtProcessorService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._service = service
        self._input_path = ""

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        page_scroll = QScrollArea()
        page_scroll.setWidgetResizable(True)
        page_scroll.setFrameShape(QFrame.Shape.NoFrame)

        card = QFrame()
        card.setObjectName("ContentCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)

        heading = QLabel("Step 3: TXT / CSV Processor")
        heading.setObjectName("PageHeading")
        layout.addWidget(heading)

        subtitle = QLabel(
            "Convert your mapped Excel (or CSV/TXT) into an EPFO-ready #~# text file with no trailing spaces."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        # File selection row
        file_row = QHBoxLayout()
        file_row.setSpacing(10)

        self.select_file_btn = SecondaryActionButton("Select File")
        self.select_file_btn.clicked.connect(self._on_select_file)
        file_row.addWidget(self.select_file_btn)

        self.file_label = QLabel("No file selected (will auto-load from Step 2)")
        self.file_label.setStyleSheet("color: #605E5C;")
        file_row.addWidget(self.file_label, stretch=1)

        self.sheet_label = QLabel("Sheet:")
        self.sheet_combo = QComboBox()
        self.sheet_combo.setMinimumWidth(160)
        self.sheet_label.setVisible(False)
        self.sheet_combo.setVisible(False)
        file_row.addWidget(self.sheet_label)
        file_row.addWidget(self.sheet_combo)
        layout.addLayout(file_row)

        # Processing options row
        opts_row = QHBoxLayout()
        opts_row.setSpacing(10)

        opts_row.addWidget(QLabel("Header Removal:"))
        self.header_mode_combo = QComboBox()
        self.header_mode_combo.addItem("Auto-detect Header", "auto")
        self.header_mode_combo.addItem("Remove First N Lines", "count")
        self.header_mode_combo.currentIndexChanged.connect(self._on_header_mode_changed)
        opts_row.addWidget(self.header_mode_combo)

        self.header_lines_spin = QSpinBox()
        self.header_lines_spin.setRange(0, 50)
        self.header_lines_spin.setValue(1)
        self.header_lines_spin.setPrefix("Lines: ")
        self.header_lines_spin.setEnabled(False)
        opts_row.addWidget(self.header_lines_spin)

        opts_row.addSpacing(8)
        opts_row.addWidget(QLabel("Separator:"))
        self.separator_input = QLineEdit("#~#")
        self.separator_input.setFixedWidth(72)
        opts_row.addWidget(self.separator_input)

        opts_row.addSpacing(8)
        opts_row.addWidget(QLabel("Encoding:"))
        self.encoding_combo = QComboBox()
        self.encoding_combo.addItem("UTF-8", "utf-8")
        self.encoding_combo.addItem("ANSI (cp1252)", "cp1252")
        self.encoding_combo.addItem("ASCII", "ascii")
        opts_row.addWidget(self.encoding_combo)

        opts_row.addStretch()
        layout.addLayout(opts_row)

        self.save_csv_checkbox = QCheckBox("Also save intermediate .csv copy alongside the .txt file")
        self.save_csv_checkbox.setChecked(False)
        layout.addWidget(self.save_csv_checkbox)

        # Action & summary row
        action_row = QHBoxLayout()
        action_row.setSpacing(10)

        self.process_btn = SecondaryActionButton("Process && Preview")
        self.process_btn.clicked.connect(self._on_process_clicked)
        action_row.addWidget(self.process_btn)

        self.summary_label = QLabel("Click 'Process & Preview' to inspect the #~# output before saving.")
        self.summary_label.setStyleSheet("color: #605E5C; font-weight: 600;")
        action_row.addWidget(self.summary_label, stretch=1)

        self.save_btn = PrimaryActionButton("Save TXT && Continue")
        self.save_btn.clicked.connect(self._on_save_clicked)
        action_row.addWidget(self.save_btn)
        layout.addLayout(action_row)

        # Preview box
        self.preview_edit = QPlainTextEdit()
        self.preview_edit.setMinimumHeight(320)
        self.preview_edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.preview_edit.setPlaceholderText("Processed #~# lines will appear here...")
        self.preview_edit.setStyleSheet(
            "QPlainTextEdit { background-color: #FFFFFF; border: 1px solid #D2D0CE; "
            "border-radius: 6px; padding: 10px; font-family: Consolas, monospace; font-size: 11pt; }"
        )
        layout.addWidget(self.preview_edit, stretch=1)

        page_scroll.setWidget(card)
        outer.addWidget(page_scroll)

    def load_input_file(self, file_path: str) -> None:
        """Load an Excel, CSV, or TXT file into Tab 3 (called by Step 2 hand-off or file picker)."""
        self._input_path = file_path
        self.file_label.setText(Path(file_path).name)
        self.file_label.setStyleSheet("color: #201F1E; font-weight: 600;")

        is_excel = self._service.is_excel_file(file_path)
        self.sheet_label.setVisible(is_excel)
        self.sheet_combo.setVisible(is_excel)
        self.sheet_combo.clear()

        if is_excel:
            try:
                sheets = self._service.get_excel_sheets(file_path)
                self.sheet_combo.addItems(sheets)
            except Exception as exc:
                show_friendly_error(self, "Could Not Read Excel", exc)
                return

        self._on_process_clicked()

    def _on_select_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Excel, CSV, or TXT File",
            "",
            "Supported Files (*.xlsx *.xlsm *.csv *.txt)",
        )
        if path:
            self.load_input_file(path)

    def _on_header_mode_changed(self) -> None:
        mode = str(self.header_mode_combo.currentData() or "auto")
        self.header_lines_spin.setEnabled(mode == "count")

    def _collect_options(self) -> TxtProcessOptions:
        return TxtProcessOptions(
            remove_header_mode=str(self.header_mode_combo.currentData() or "auto"),
            header_lines_count=self.header_lines_spin.value(),
            separator=self.separator_input.text() or "#~#",
            encoding=str(self.encoding_combo.currentData() or "utf-8"),
            save_intermediate_csv=self.save_csv_checkbox.isChecked(),
        )

    def _selected_sheet(self) -> Optional[str]:
        if self.sheet_combo.isVisible() and self.sheet_combo.currentText():
            return self.sheet_combo.currentText()
        return None

    def _on_process_clicked(self) -> None:
        if not self._input_path:
            show_friendly_error(self, "File Required", "Please select an Excel, CSV, or TXT file first.")
            return
        self.status_changed.emit(f"Processing {Path(self._input_path).name}...", True)
        try:
            preview = self._service.build_preview(
                file_path=self._input_path,
                options=self._collect_options(),
                sheet_name=self._selected_sheet(),
            )
        except Exception as exc:
            self.status_changed.emit("Ready", False)
            show_friendly_error(self, "Processing Failed", exc)
            return

        self.preview_edit.setPlainText(preview.preview_text)
        self.summary_label.setText(
            f"Lines Ready: {len(preview.lines)} | Header Lines Removed: {preview.removed_header_lines} | Encoding: {preview.encoding.upper()}"
        )
        self.status_changed.emit("Ready", False)

    def _on_save_clicked(self) -> None:
        if not self._input_path:
            show_friendly_error(self, "File Required", "Please select a file and click Process & Preview first.")
            return

        suggested = self._service.default_output_path(self._input_path)
        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Processed EPFO TXT File",
            suggested,
            "Text Files (*.txt)",
        )
        if not save_path:
            return

        self.status_changed.emit(f"Saving {Path(save_path).name}...", True)
        try:
            result = self._service.save_txt(
                file_path=self._input_path,
                output_path=save_path,
                options=self._collect_options(),
                sheet_name=self._selected_sheet(),
                edited_text=self.preview_edit.toPlainText(),
            )
        except Exception as exc:
            self.status_changed.emit("Ready", False)
            show_friendly_error(self, "Save Failed", exc)
            return

        self.status_changed.emit("Ready", False)
        self.txt_completed.emit(result.output_path)

        csv_note = f"\nIntermediate CSV: {Path(result.csv_path).name}" if result.csv_path else ""
        QMessageBox.information(
            self,
            "TXT Saved Successfully",
            f"Saved {result.line_count} lines to:\n{Path(result.output_path).name}{csv_note}\n\n"
            "File is ready for Step 4 (Upload File).",
        )
