"""Module 2: Excel Mapping tab with dropdown partial mapping, filtering, profiles, and Excel preview."""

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
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from epfo_assistant.application.excel_mapping_service import ExcelMappingService
from epfo_assistant.domain.models import (
    ColumnMappingRule,
    ExcelMappingPreview,
    MappingProfile,
    RowFilterMode,
    RowFilterRule,
)
from epfo_assistant.ui.widgets.common import (
    PrimaryActionButton,
    SecondaryActionButton,
    show_friendly_error,
)


class _MappingRowWidget(QWidget):
    """One Left (From) -> Right (To) column dropdown mapping row."""

    removed = Signal(object)

    def __init__(
        self,
        source_headers: list[str],
        target_headers: list[str],
        selected_source: str = "",
        selected_target: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(10)

        self.source_combo = QComboBox()
        self.source_combo.setMinimumHeight(34)
        self.source_combo.addItem("-- Select From Column --", "")
        for h in source_headers:
            self.source_combo.addItem(h, h)
        if selected_source:
            idx = self.source_combo.findData(selected_source)
            if idx >= 0:
                self.source_combo.setCurrentIndex(idx)

        arrow = QLabel("→")
        arrow.setAlignment(Qt.AlignmentFlag.AlignCenter)
        arrow.setFixedWidth(28)
        arrow.setStyleSheet("font-size: 14pt; font-weight: 700; color: #0F6CBD;")

        self.target_combo = QComboBox()
        self.target_combo.setMinimumHeight(34)
        self.target_combo.addItem("-- Select To Column --", "")
        for h in target_headers:
            self.target_combo.addItem(h, h)
        if selected_target:
            idx = self.target_combo.findData(selected_target)
            if idx >= 0:
                self.target_combo.setCurrentIndex(idx)

        remove_btn = QPushButton("Remove")
        remove_btn.setObjectName("SecondaryButton")
        remove_btn.setFixedWidth(96)
        remove_btn.clicked.connect(lambda: self.removed.emit(self))

        layout.addWidget(self.source_combo, stretch=1)
        layout.addWidget(arrow)
        layout.addWidget(self.target_combo, stretch=1)
        layout.addWidget(remove_btn)

    def set_headers(self, source_headers: list[str], target_headers: list[str]) -> None:
        prev_src = self.source_combo.currentData() or ""
        prev_tgt = self.target_combo.currentData() or ""

        self.source_combo.clear()
        self.source_combo.addItem("-- Select From Column --", "")
        for h in source_headers:
            self.source_combo.addItem(h, h)
        if prev_src:
            idx = self.source_combo.findData(prev_src)
            if idx >= 0:
                self.source_combo.setCurrentIndex(idx)

        self.target_combo.clear()
        self.target_combo.addItem("-- Select To Column --", "")
        for h in target_headers:
            self.target_combo.addItem(h, h)
        if prev_tgt:
            idx = self.target_combo.findData(prev_tgt)
            if idx >= 0:
                self.target_combo.setCurrentIndex(idx)

    def get_rule(self) -> Optional[ColumnMappingRule]:
        src = str(self.source_combo.currentData() or "")
        tgt = str(self.target_combo.currentData() or "")
        if src and tgt:
            return ColumnMappingRule(source_column=src, target_column=tgt)
        return None


class ExcelMappingTab(QWidget):
    """Tab 2: Partial Excel column mapping, PF filtering, profiles, and Excel-style preview."""

    records_updated = Signal()
    mapping_completed = Signal(str)

    def __init__(self, service: ExcelMappingService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._service = service
        self._source_path = ""
        self._target_path = ""
        self._source_headers: list[str] = []
        self._target_headers: list[str] = []
        self._mapping_rows: list[_MappingRowWidget] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)

        card = QFrame()
        card.setObjectName("ContentCard")
        main_layout = QVBoxLayout(card)
        main_layout.setContentsMargins(20, 18, 20, 18)
        main_layout.setSpacing(12)

        heading = QLabel("Step 2: Excel Mapping & Filtering")
        heading.setObjectName("PageHeading")
        main_layout.addWidget(heading)

        # File pickers grid
        file_grid = QGridLayout()
        file_grid.setSpacing(8)

        self.from_btn = SecondaryActionButton("Select From File")
        self.from_btn.clicked.connect(self._select_source_file)
        self.from_label = QLabel("No From file selected")
        self.from_sheet_combo = QComboBox()
        self.from_sheet_combo.currentTextChanged.connect(self._on_source_sheet_changed)
        self.from_header_spin = QSpinBox()
        self.from_header_spin.setRange(1, 50)
        self.from_header_spin.setPrefix("Header Row: ")
        self.from_header_spin.valueChanged.connect(self._reload_source_headers)

        self.to_btn = SecondaryActionButton("Select To File")
        self.to_btn.clicked.connect(self._select_target_file)
        self.to_label = QLabel("No To file selected")
        self.to_sheet_combo = QComboBox()
        self.to_sheet_combo.currentTextChanged.connect(self._on_target_sheet_changed)
        self.to_header_spin = QSpinBox()
        self.to_header_spin.setRange(1, 50)
        self.to_header_spin.setPrefix("Header Row: ")
        self.to_header_spin.valueChanged.connect(self._reload_target_headers)

        file_grid.addWidget(self.from_btn, 0, 0)
        file_grid.addWidget(self.from_label, 0, 1)
        file_grid.addWidget(self.from_sheet_combo, 0, 2)
        file_grid.addWidget(self.from_header_spin, 0, 3)

        file_grid.addWidget(self.to_btn, 1, 0)
        file_grid.addWidget(self.to_label, 1, 1)
        file_grid.addWidget(self.to_sheet_combo, 1, 2)
        file_grid.addWidget(self.to_header_spin, 1, 3)
        file_grid.setColumnStretch(1, 1)
        main_layout.addLayout(file_grid)

        # Saved Mapping Profile + Filter row
        controls_row = QHBoxLayout()
        controls_row.setSpacing(10)

        controls_row.addWidget(QLabel("Saved Mapping:"))
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(180)
        controls_row.addWidget(self.profile_combo)

        self.load_profile_btn = SecondaryActionButton("Load")
        self.load_profile_btn.clicked.connect(self._on_load_profile)
        controls_row.addWidget(self.load_profile_btn)

        self.save_profile_btn = SecondaryActionButton("Save Mapping")
        self.save_profile_btn.clicked.connect(self._on_save_profile)
        controls_row.addWidget(self.save_profile_btn)

        controls_row.addSpacing(16)
        controls_row.addWidget(QLabel("Filter Column:"))
        self.filter_col_combo = QComboBox()
        self.filter_col_combo.setMinimumWidth(170)
        controls_row.addWidget(self.filter_col_combo)

        self.filter_mode_combo = QComboBox()
        self.filter_mode_combo.addItem("Discard 0 & Blank", RowFilterMode.EXCLUDE_ZERO_AND_BLANK)
        self.filter_mode_combo.addItem("Discard <= 0 & Blank", RowFilterMode.EXCLUDE_LE_ZERO)
        self.filter_mode_combo.addItem("No Filter", RowFilterMode.NONE)
        controls_row.addWidget(self.filter_mode_combo)

        controls_row.addStretch()
        main_layout.addLayout(controls_row)

        # Column Mapping Rows (Left <-> Right)
        map_header = QHBoxLayout()
        map_title = QLabel("Column Mapping (From Column → To Column)")
        map_title.setStyleSheet("font-weight: 700; font-size: 12pt;")
        map_header.addWidget(map_title)
        map_header.addStretch()
        self.add_mapping_btn = SecondaryActionButton("+ Add Column")
        self.add_mapping_btn.clicked.connect(lambda: self._add_mapping_row())
        map_header.addWidget(self.add_mapping_btn)
        main_layout.addLayout(map_header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumHeight(150)
        scroll.setMaximumHeight(210)
        scroll_content = QWidget()
        self.mappings_layout = QVBoxLayout(scroll_content)
        self.mappings_layout.setContentsMargins(4, 4, 4, 4)
        self.mappings_layout.setSpacing(4)
        self.mappings_layout.addStretch()
        scroll.setWidget(scroll_content)
        main_layout.addWidget(scroll)

        # Preview Bar & Excel-Style Table
        preview_bar = QHBoxLayout()
        self.preview_btn = SecondaryActionButton("Preview Data")
        self.preview_btn.clicked.connect(self._on_preview_clicked)
        preview_bar.addWidget(self.preview_btn)

        self.summary_label = QLabel("Select From and To files, map columns, and click Preview Data.")
        self.summary_label.setStyleSheet("color: #605E5C; font-weight: 600;")
        preview_bar.addWidget(self.summary_label)
        preview_bar.addStretch()

        self.copy_btn = PrimaryActionButton("Copy & Save (UBR)")
        self.copy_btn.clicked.connect(self._on_copy_clicked)
        preview_bar.addWidget(self.copy_btn)
        main_layout.addLayout(preview_bar)

        self.preview_table = QTableWidget()
        self.preview_table.setAlternatingRowColors(True)
        self.preview_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.preview_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.preview_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.preview_table.setStyleSheet(
            "QTableWidget { background-color: #FFFFFF; gridline-color: #D2D0CE; font-size: 11pt; }"
            "QHeaderView::section { background-color: #F3F2F1; font-weight: 700; padding: 6px; border: 1px solid #D2D0CE; }"
        )
        main_layout.addWidget(self.preview_table, stretch=1)

        outer.addWidget(card)

        self._refresh_profiles_dropdown()
        for _ in range(3):
            self._add_mapping_row()

    def _select_source_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select From Excel File", "", "Excel Files (*.xlsx *.xlsm)"
        )
        if not path:
            return
        try:
            info = self._service.load_sheet_info(path)
        except Exception as exc:
            show_friendly_error(self, "Could Not Open From File", exc)
            return

        self._source_path = path
        self.from_label.setText(Path(path).name)
        self.from_sheet_combo.blockSignals(True)
        self.from_sheet_combo.clear()
        self.from_sheet_combo.addItems(info.sheet_names)
        self.from_sheet_combo.setCurrentText(info.selected_sheet)
        self.from_sheet_combo.blockSignals(False)

        self.from_header_spin.blockSignals(True)
        self.from_header_spin.setValue(info.header_row)
        self.from_header_spin.blockSignals(False)

        self._apply_source_headers(info.headers)

    def _select_target_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select To Excel File", "", "Excel Files (*.xlsx *.xlsm)"
        )
        if not path:
            return
        try:
            info = self._service.load_sheet_info(path)
        except Exception as exc:
            show_friendly_error(self, "Could Not Open To File", exc)
            return

        self._target_path = path
        self.to_label.setText(Path(path).name)
        self.to_sheet_combo.blockSignals(True)
        self.to_sheet_combo.clear()
        self.to_sheet_combo.addItems(info.sheet_names)
        self.to_sheet_combo.setCurrentText(info.selected_sheet)
        self.to_sheet_combo.blockSignals(False)

        self.to_header_spin.blockSignals(True)
        self.to_header_spin.setValue(info.header_row)
        self.to_header_spin.blockSignals(False)

        self._apply_target_headers(info.headers)

    def _on_source_sheet_changed(self, sheet: str) -> None:
        if not self._source_path or not sheet:
            return
        try:
            info = self._service.load_sheet_info(self._source_path, sheet_name=sheet)
            self.from_header_spin.blockSignals(True)
            self.from_header_spin.setValue(info.header_row)
            self.from_header_spin.blockSignals(False)
            self._apply_source_headers(info.headers)
        except Exception as exc:
            show_friendly_error(self, "Could Not Read Sheet", exc)

    def _on_target_sheet_changed(self, sheet: str) -> None:
        if not self._target_path or not sheet:
            return
        try:
            info = self._service.load_sheet_info(self._target_path, sheet_name=sheet)
            self.to_header_spin.blockSignals(True)
            self.to_header_spin.setValue(info.header_row)
            self.to_header_spin.blockSignals(False)
            self._apply_target_headers(info.headers)
        except Exception as exc:
            show_friendly_error(self, "Could Not Read Sheet", exc)

    def _reload_source_headers(self) -> None:
        if not self._source_path:
            return
        try:
            info = self._service.load_sheet_info(
                self._source_path,
                sheet_name=self.from_sheet_combo.currentText(),
                header_row=self.from_header_spin.value(),
            )
            self._apply_source_headers(info.headers)
        except Exception as exc:
            show_friendly_error(self, "Could Not Read Headers", exc)

    def _reload_target_headers(self) -> None:
        if not self._target_path:
            return
        try:
            info = self._service.load_sheet_info(
                self._target_path,
                sheet_name=self.to_sheet_combo.currentText(),
                header_row=self.to_header_spin.value(),
            )
            self._apply_target_headers(info.headers)
        except Exception as exc:
            show_friendly_error(self, "Could Not Read Headers", exc)

    def _apply_source_headers(self, headers: list[str]) -> None:
        self._source_headers = headers
        self.filter_col_combo.clear()
        self.filter_col_combo.addItem("-- None --", "")
        for h in headers:
            self.filter_col_combo.addItem(h, h)

        suggested = self._service.suggest_default_filter_column(headers)
        if suggested:
            idx = self.filter_col_combo.findData(suggested)
            if idx >= 0:
                self.filter_col_combo.setCurrentIndex(idx)

        for row in self._mapping_rows:
            row.set_headers(self._source_headers, self._target_headers)

    def _apply_target_headers(self, headers: list[str]) -> None:
        self._target_headers = headers
        for row in self._mapping_rows:
            row.set_headers(self._source_headers, self._target_headers)

    def _add_mapping_row(self, selected_source: str = "", selected_target: str = "") -> None:
        row = _MappingRowWidget(
            source_headers=self._source_headers,
            target_headers=self._target_headers,
            selected_source=selected_source,
            selected_target=selected_target,
        )
        row.removed.connect(self._remove_mapping_row)
        self._mapping_rows.append(row)
        self.mappings_layout.insertWidget(self.mappings_layout.count() - 1, row)

    def _remove_mapping_row(self, row: _MappingRowWidget) -> None:
        if row in self._mapping_rows:
            self._mapping_rows.remove(row)
            self.mappings_layout.removeWidget(row)
            row.deleteLater()

    def _collect_mappings(self) -> list[ColumnMappingRule]:
        rules: list[ColumnMappingRule] = []
        for row in self._mapping_rows:
            rule = row.get_rule()
            if rule is not None:
                rules.append(rule)
        return rules

    def _collect_filter_rule(self) -> RowFilterRule:
        col = str(self.filter_col_combo.currentData() or "")
        mode = self.filter_mode_combo.currentData() or RowFilterMode.EXCLUDE_ZERO_AND_BLANK
        return RowFilterRule(column_name=col, mode=mode)

    def _on_preview_clicked(self) -> Optional[ExcelMappingPreview]:
        if not self._source_path or not self._target_path:
            show_friendly_error(self, "Files Required", "Please select both a From File and a To File first.")
            return None
        try:
            preview = self._service.build_preview(
                source_path=self._source_path,
                source_sheet=self.from_sheet_combo.currentText(),
                source_header_row=self.from_header_spin.value(),
                target_path=self._target_path,
                target_sheet=self.to_sheet_combo.currentText(),
                target_header_row=self.to_header_spin.value(),
                mappings=self._collect_mappings(),
                filter_rule=self._collect_filter_rule(),
            )
        except Exception as exc:
            show_friendly_error(self, "Preview Error", exc)
            return None

        self._render_preview_table(preview)
        return preview

    def _render_preview_table(self, preview: ExcelMappingPreview) -> None:
        self.preview_table.clear()
        self.preview_table.setColumnCount(len(preview.target_headers))
        self.preview_table.setHorizontalHeaderLabels(preview.target_headers)
        self.preview_table.setRowCount(len(preview.rows))

        for r_idx, row_vals in enumerate(preview.rows):
            for c_idx, val in enumerate(row_vals):
                self.preview_table.setItem(r_idx, c_idx, QTableWidgetItem(val))

        dup_note = (
            f" | Duplicate UANs: {preview.duplicate_uans_count}"
            if preview.duplicate_uans_count > 0
            else ""
        )
        self.summary_label.setText(
            f"Rows to Copy: {preview.matched_rows} | Discarded: {preview.discarded_rows}{dup_note}"
        )

    def _on_copy_clicked(self) -> None:
        preview = self._on_preview_clicked()
        if preview is None:
            return

        suggested_path = self._service.default_output_path(self._target_path)
        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Mapped UBR Excel File",
            suggested_path,
            "Excel Files (*.xlsx)",
        )
        if not save_path:
            return

        try:
            result = self._service.copy_and_save(
                source_path=self._source_path,
                source_sheet=self.from_sheet_combo.currentText(),
                source_header_row=self.from_header_spin.value(),
                target_path=self._target_path,
                target_sheet=self.to_sheet_combo.currentText(),
                target_header_row=self.to_header_spin.value(),
                output_path=save_path,
                mappings=self._collect_mappings(),
                filter_rule=self._collect_filter_rule(),
            )
        except Exception as exc:
            show_friendly_error(self, "Could Not Save File", exc)
            return

        self.records_updated.emit()
        self.mapping_completed.emit(result.output_path)

        dup_msg = (
            f"\nNote: {result.duplicate_uans_count} duplicate UAN(s) were detected."
            if result.duplicate_uans_count > 0
            else ""
        )
        QMessageBox.information(
            self,
            "Copy Successful",
            f"Saved {result.rows_written} rows to:\n{Path(result.output_path).name}\n"
            f"Discarded {result.discarded_rows} filtered rows.{dup_msg}\n\n"
            "File is ready for Step 3 (TXT Processor).",
        )

    def _refresh_profiles_dropdown(self) -> None:
        self.profile_combo.clear()
        self.profile_combo.addItem("-- Select Saved Mapping --", "")
        for profile in self._service.list_profiles():
            self.profile_combo.addItem(profile.name, profile.name)

    def _on_save_profile(self) -> None:
        rules = self._collect_mappings()
        if not rules:
            show_friendly_error(self, "No Mapping", "Please map at least one column before saving.")
            return
        name, ok = QInputDialog.getText(
            self, "Save Column Mapping", "Enter a name for this mapping (e.g. Monthly_PF_Mapping):"
        )
        if not ok or not name.strip():
            return
        filter_rule = self._collect_filter_rule()
        profile = MappingProfile(
            name=name.strip(),
            mappings=rules,
            filter_column=filter_rule.column_name,
            filter_mode=filter_rule.mode,
        )
        try:
            self._service.save_profile(profile)
            self._refresh_profiles_dropdown()
            idx = self.profile_combo.findData(profile.name)
            if idx >= 0:
                self.profile_combo.setCurrentIndex(idx)
        except Exception as exc:
            show_friendly_error(self, "Save Failed", exc)

    def _on_load_profile(self) -> None:
        selected_name = str(self.profile_combo.currentData() or "")
        if not selected_name:
            return
        profiles = {p.name: p for p in self._service.list_profiles()}
        profile = profiles.get(selected_name)
        if not profile:
            return

        for row in list(self._mapping_rows):
            self._remove_mapping_row(row)
        for rule in profile.mappings:
            self._add_mapping_row(
                selected_source=rule.source_column,
                selected_target=rule.target_column,
            )

        if profile.filter_column:
            idx = self.filter_col_combo.findData(profile.filter_column)
            if idx >= 0:
                self.filter_col_combo.setCurrentIndex(idx)
        mode_idx = self.filter_mode_combo.findData(profile.filter_mode)
        if mode_idx >= 0:
            self.filter_mode_combo.setCurrentIndex(mode_idx)
