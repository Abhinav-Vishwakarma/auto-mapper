"""Module 2: Excel Mapping tab with dropdown mapping, defaults, EPFO rules, and editable grid."""

from pathlib import Path
from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, QThread, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTabWidget,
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


class _TaskWorker(QObject):
    """Runs file I/O or preview generation off the Qt UI thread."""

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
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(10)

        self.source_combo = QComboBox()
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
        self.target_combo.addItem("-- Select To Column --", "")
        for h in target_headers:
            self.target_combo.addItem(h, h)
        if selected_target:
            idx = self.target_combo.findData(selected_target)
            if idx >= 0:
                self.target_combo.setCurrentIndex(idx)

        remove_btn = QPushButton("Remove")
        remove_btn.setObjectName("CompactButton")
        remove_btn.setFixedWidth(86)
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


class _DefaultValueRowWidget(QWidget):
    """One Target Column = Custom Default Value row."""

    removed = Signal(object)

    def __init__(
        self,
        target_headers: list[str],
        selected_target: str = "",
        default_value: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(10)

        self.target_combo = QComboBox()
        self.target_combo.addItem("-- Select To Column --", "")
        for h in target_headers:
            self.target_combo.addItem(h, h)
        if selected_target:
            idx = self.target_combo.findData(selected_target)
            if idx >= 0:
                self.target_combo.setCurrentIndex(idx)

        eq_label = QLabel("=")
        eq_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        eq_label.setFixedWidth(24)
        eq_label.setStyleSheet("font-size: 13pt; font-weight: 700; color: #0F6CBD;")

        self.value_input = QLineEdit(default_value)
        self.value_input.setPlaceholderText("Default value for all rows (e.g. INDIAN, N)")

        remove_btn = QPushButton("Remove")
        remove_btn.setObjectName("CompactButton")
        remove_btn.setFixedWidth(86)
        remove_btn.clicked.connect(lambda: self.removed.emit(self))

        layout.addWidget(self.target_combo, stretch=1)
        layout.addWidget(eq_label)
        layout.addWidget(self.value_input, stretch=1)
        layout.addWidget(remove_btn)

    def set_headers(self, target_headers: list[str]) -> None:
        prev_tgt = self.target_combo.currentData() or ""
        self.target_combo.clear()
        self.target_combo.addItem("-- Select To Column --", "")
        for h in target_headers:
            self.target_combo.addItem(h, h)
        if prev_tgt:
            idx = self.target_combo.findData(prev_tgt)
            if idx >= 0:
                self.target_combo.setCurrentIndex(idx)

    def get_pair(self) -> Optional[tuple[str, str]]:
        col = str(self.target_combo.currentData() or "")
        if col:
            return col, self.value_input.text()
        return None


class ExcelMappingTab(QWidget):
    """Tab 2: Partial Excel mapping, defaults, EPFO rules, editable preview, and UBR export."""

    records_updated = Signal()
    mapping_completed = Signal(str)
    status_changed = Signal(str, bool)

    def __init__(self, service: ExcelMappingService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._service = service
        self._source_path = ""
        self._target_path = ""
        self._source_headers: list[str] = []
        self._target_headers: list[str] = []
        self._mapping_rows: list[_MappingRowWidget] = []
        self._default_rows: list[_DefaultValueRowWidget] = []
        self._last_preview: Optional[ExcelMappingPreview] = None
        self._active_thread: Optional[QThread] = None
        self._active_worker: Optional[_TaskWorker] = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        page_scroll = QScrollArea()
        page_scroll.setWidgetResizable(True)
        page_scroll.setFrameShape(QFrame.Shape.NoFrame)
        page_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        page_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        card = QFrame()
        card.setObjectName("ContentCard")
        main_layout = QVBoxLayout(card)
        main_layout.setContentsMargins(20, 16, 20, 16)
        main_layout.setSpacing(10)

        heading = QLabel("Step 2: Excel Mapping & Filtering")
        heading.setObjectName("PageHeading")
        main_layout.addWidget(heading)

        # File pickers grid
        file_grid = QGridLayout()
        file_grid.setSpacing(8)

        self.from_btn = SecondaryActionButton("Select From File")
        self.from_btn.clicked.connect(self._select_source_file)
        self.from_label = QLabel("No From file selected")
        self.from_label.setStyleSheet("color: #605E5C;")
        self.from_sheet_combo = QComboBox()
        self.from_sheet_combo.setMinimumWidth(175)
        self.from_sheet_combo.currentTextChanged.connect(self._on_source_sheet_changed)
        self.from_header_spin = QSpinBox()
        self.from_header_spin.setRange(1, 50)
        self.from_header_spin.setPrefix("Header Row: ")
        self.from_header_spin.valueChanged.connect(self._reload_source_headers)

        self.to_btn = SecondaryActionButton("Select To File")
        self.to_btn.clicked.connect(self._select_target_file)
        self.to_label = QLabel("No To file selected")
        self.to_label.setStyleSheet("color: #605E5C;")
        self.to_sheet_combo = QComboBox()
        self.to_sheet_combo.setMinimumWidth(175)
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
        controls_row.setSpacing(8)

        controls_row.addWidget(QLabel("Saved Mapping:"))
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(190)
        controls_row.addWidget(self.profile_combo)

        self.load_profile_btn = SecondaryActionButton("Load")
        self.load_profile_btn.clicked.connect(self._on_load_profile)
        controls_row.addWidget(self.load_profile_btn)

        self.save_profile_btn = SecondaryActionButton("Save Mapping")
        self.save_profile_btn.clicked.connect(self._on_save_profile)
        controls_row.addWidget(self.save_profile_btn)

        controls_row.addSpacing(12)
        controls_row.addWidget(QLabel("Filter Column:"))
        self.filter_col_combo = QComboBox()
        self.filter_col_combo.setMinimumWidth(160)
        controls_row.addWidget(self.filter_col_combo)

        self.filter_mode_combo = QComboBox()
        self.filter_mode_combo.addItem("Discard 0 & Blank", RowFilterMode.EXCLUDE_ZERO_AND_BLANK)
        self.filter_mode_combo.addItem("Discard <= 0 & Blank", RowFilterMode.EXCLUDE_LE_ZERO)
        self.filter_mode_combo.addItem("No Filter", RowFilterMode.NONE)
        controls_row.addWidget(self.filter_mode_combo)

        controls_row.addStretch()
        main_layout.addLayout(controls_row)

        # Splitter between (Mapping/Defaults Tabs) and (Editable Excel Preview Table)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setHandleWidth(8)
        self.splitter.setChildrenCollapsible(True)

        self.config_tabs = QTabWidget()

        # Sub-tab 1: Column Mapping
        mapping_page = QWidget()
        mapping_page_layout = QVBoxLayout(mapping_page)
        mapping_page_layout.setContentsMargins(6, 6, 6, 6)
        mapping_page_layout.setSpacing(6)

        map_header = QHBoxLayout()
        map_header.addWidget(QLabel("Map only the columns you want (unmapped Target columns keep their existing defaults):"))
        map_header.addStretch()
        self.add_mapping_btn = QPushButton("+ Add Column")
        self.add_mapping_btn.setObjectName("CompactButton")
        self.add_mapping_btn.clicked.connect(lambda: self._add_mapping_row())
        map_header.addWidget(self.add_mapping_btn)
        mapping_page_layout.addLayout(map_header)

        map_scroll = QScrollArea()
        map_scroll.setWidgetResizable(True)
        map_scroll.setMinimumHeight(140)
        map_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        map_scroll_content = QWidget()
        map_scroll_content.setStyleSheet("background-color: #FAF9F8;")
        self.mappings_layout = QVBoxLayout(map_scroll_content)
        self.mappings_layout.setContentsMargins(6, 6, 6, 6)
        self.mappings_layout.setSpacing(4)
        self.mappings_layout.addStretch()
        map_scroll.setWidget(map_scroll_content)
        mapping_page_layout.addWidget(map_scroll)
        self.config_tabs.addTab(mapping_page, "Column Mapping")

        # Sub-tab 2: Default Values & Auto Rules
        defaults_page = QWidget()
        defaults_layout = QVBoxLayout(defaults_page)
        defaults_layout.setContentsMargins(6, 6, 6, 6)
        defaults_layout.setSpacing(8)

        self.epfo_rules_checkbox = QCheckBox(
            "Auto-fill Gender (M/F), Marital Status (Age ≤ 21 → U), and Relation (M → F, F+M → H, F+U → F)"
        )
        self.epfo_rules_checkbox.setChecked(True)
        defaults_layout.addWidget(self.epfo_rules_checkbox)

        def_header = QHBoxLayout()
        def_header.addWidget(QLabel("Set fixed default values for specific Target columns:"))
        def_header.addStretch()
        self.add_default_btn = QPushButton("+ Add Default")
        self.add_default_btn.setObjectName("CompactButton")
        self.add_default_btn.clicked.connect(lambda: self._add_default_row())
        def_header.addWidget(self.add_default_btn)
        defaults_layout.addLayout(def_header)

        def_scroll = QScrollArea()
        def_scroll.setWidgetResizable(True)
        def_scroll.setMinimumHeight(140)
        def_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        def_scroll_content = QWidget()
        def_scroll_content.setStyleSheet("background-color: #FAF9F8;")
        self.defaults_layout = QVBoxLayout(def_scroll_content)
        self.defaults_layout.setContentsMargins(6, 6, 6, 6)
        self.defaults_layout.setSpacing(4)
        self.defaults_layout.addStretch()
        def_scroll.setWidget(def_scroll_content)
        defaults_layout.addWidget(def_scroll)
        self.config_tabs.addTab(defaults_page, "Default Values && Auto Rules")

        self.splitter.addWidget(self.config_tabs)

        # Bottom panel: Action Bar + Editable Excel Preview Grid
        preview_panel = QWidget()
        preview_layout = QVBoxLayout(preview_panel)
        preview_layout.setContentsMargins(0, 6, 0, 0)
        preview_layout.setSpacing(8)

        preview_bar = QHBoxLayout()
        self.preview_btn = SecondaryActionButton("Preview Data")
        self.preview_btn.clicked.connect(self._on_preview_clicked)
        preview_bar.addWidget(self.preview_btn)

        self.toggle_mapping_btn = QPushButton("Collapse Mapping")
        self.toggle_mapping_btn.setObjectName("CompactButton")
        self.toggle_mapping_btn.setCheckable(True)
        self.toggle_mapping_btn.toggled.connect(self._on_toggle_mapping)
        preview_bar.addWidget(self.toggle_mapping_btn)

        self.summary_label = QLabel(
            "Select From and To files, map columns, and click Preview Data. (Double-click any cell to edit)"
        )
        self.summary_label.setStyleSheet("color: #605E5C; font-weight: 600;")
        preview_bar.addWidget(self.summary_label)
        preview_bar.addStretch()

        self.copy_btn = PrimaryActionButton("Copy && Save (UBR)")
        self.copy_btn.clicked.connect(self._on_copy_clicked)
        preview_bar.addWidget(self.copy_btn)
        preview_layout.addLayout(preview_bar)

        self.preview_table = QTableWidget()
        self.preview_table.setAlternatingRowColors(True)
        self.preview_table.setMinimumHeight(320)
        self.preview_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.preview_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.preview_table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.AnyKeyPressed
        )
        self.preview_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.preview_table.horizontalHeader().setMinimumSectionSize(110)
        self.preview_table.verticalHeader().setDefaultSectionSize(32)
        self.preview_table.setStyleSheet(
            "QTableWidget { background-color: #FFFFFF; gridline-color: #D2D0CE; font-size: 11pt; }"
            "QHeaderView::section { background-color: #F3F2F1; font-weight: 700; padding: 6px; border: 1px solid #D2D0CE; }"
        )
        preview_layout.addWidget(self.preview_table, stretch=1)

        self.splitter.addWidget(preview_panel)
        self.splitter.setSizes([240, 380])
        main_layout.addWidget(self.splitter, stretch=1)

        page_scroll.setWidget(card)
        outer.addWidget(page_scroll)

        self._refresh_profiles_dropdown()
        for _ in range(3):
            self._add_mapping_row()

    def _on_toggle_mapping(self, collapsed: bool) -> None:
        self.config_tabs.setVisible(not collapsed)
        self.toggle_mapping_btn.setText("Expand Mapping" if collapsed else "Collapse Mapping")

    def _run_async(
        self,
        status_text: str,
        fn: Callable[[], Any],
        on_success: Callable[[Any], None],
    ) -> None:
        self._set_busy(True, status_text)
        thread = QThread()
        worker = _TaskWorker(fn)
        worker.moveToThread(thread)
        self._active_thread = thread
        self._active_worker = worker

        thread.started.connect(worker.run)

        def _ok(result: Any) -> None:
            self._set_busy(False, "Ready")
            on_success(result)

        def _err(exc: Exception) -> None:
            self._set_busy(False, "Ready")
            show_friendly_error(self, "Operation Failed", exc)

        worker.finished_ok.connect(_ok, Qt.ConnectionType.QueuedConnection)
        worker.failed.connect(_err, Qt.ConnectionType.QueuedConnection)
        worker.finished_ok.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(self._cleanup_worker, Qt.ConnectionType.QueuedConnection)
        thread.start()

    def _cleanup_worker(self) -> None:
        if self._active_worker is not None:
            self._active_worker.deleteLater()
            self._active_worker = None
        if self._active_thread is not None:
            self._active_thread.deleteLater()
            self._active_thread = None

    def _set_busy(self, busy: bool, message: str) -> None:
        for btn in (self.from_btn, self.to_btn, self.preview_btn, self.copy_btn):
            btn.setEnabled(not busy)
        self.status_changed.emit(message, busy)

    def _select_source_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select From Excel File", "", "Excel Files (*.xlsx *.xlsm)"
        )
        if not path:
            return
        self._run_async(
            f"Loading {Path(path).name}...",
            lambda: self._service.load_sheet_info(path),
            lambda info: self._on_source_loaded(path, info),
        )

    def _on_source_loaded(self, path: str, info: Any) -> None:
        self._source_path = path
        self.from_label.setText(Path(path).name)
        self.from_label.setStyleSheet("color: #201F1E; font-weight: 600;")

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
        self._run_async(
            f"Loading {Path(path).name}...",
            lambda: self._service.load_sheet_info(path),
            lambda info: self._on_target_loaded(path, info),
        )

    def _on_target_loaded(self, path: str, info: Any) -> None:
        self._target_path = path
        self.to_label.setText(Path(path).name)
        self.to_label.setStyleSheet("color: #201F1E; font-weight: 600;")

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
        self._run_async(
            f"Reading sheet '{sheet}'...",
            lambda: self._service.load_sheet_info(self._source_path, sheet_name=sheet),
            lambda info: self._on_source_loaded(self._source_path, info),
        )

    def _on_target_sheet_changed(self, sheet: str) -> None:
        if not self._target_path or not sheet:
            return
        self._run_async(
            f"Reading sheet '{sheet}'...",
            lambda: self._service.load_sheet_info(self._target_path, sheet_name=sheet),
            lambda info: self._on_target_loaded(self._target_path, info),
        )

    def _reload_source_headers(self) -> None:
        if not self._source_path:
            return
        sheet = self.from_sheet_combo.currentText()
        row = self.from_header_spin.value()
        self._run_async(
            f"Reading headers from row {row}...",
            lambda: self._service.load_sheet_info(self._source_path, sheet_name=sheet, header_row=row),
            lambda info: self._apply_source_headers(info.headers),
        )

    def _reload_target_headers(self) -> None:
        if not self._target_path:
            return
        sheet = self.to_sheet_combo.currentText()
        row = self.to_header_spin.value()
        self._run_async(
            f"Reading headers from row {row}...",
            lambda: self._service.load_sheet_info(self._target_path, sheet_name=sheet, header_row=row),
            lambda info: self._apply_target_headers(info.headers),
        )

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
        for drow in self._default_rows:
            drow.set_headers(self._target_headers)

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

    def _add_default_row(self, selected_target: str = "", default_value: str = "") -> None:
        row = _DefaultValueRowWidget(
            target_headers=self._target_headers,
            selected_target=selected_target,
            default_value=default_value,
        )
        row.removed.connect(self._remove_default_row)
        self._default_rows.append(row)
        self.defaults_layout.insertWidget(self.defaults_layout.count() - 1, row)

    def _remove_default_row(self, row: _DefaultValueRowWidget) -> None:
        if row in self._default_rows:
            self._default_rows.remove(row)
            self.defaults_layout.removeWidget(row)
            row.deleteLater()

    def _collect_mappings(self) -> list[ColumnMappingRule]:
        return [r for row in self._mapping_rows if (r := row.get_rule()) is not None]

    def _collect_custom_defaults(self) -> dict[str, str]:
        defaults: dict[str, str] = {}
        for row in self._default_rows:
            pair = row.get_pair()
            if pair is not None:
                defaults[pair[0]] = pair[1]
        return defaults

    def _collect_filter_rule(self) -> RowFilterRule:
        col = str(self.filter_col_combo.currentData() or "")
        raw_mode = self.filter_mode_combo.currentData()
        if isinstance(raw_mode, RowFilterMode):
            mode = raw_mode
        elif isinstance(raw_mode, str) and raw_mode:
            mode = RowFilterMode(raw_mode)
        else:
            mode = RowFilterMode.EXCLUDE_ZERO_AND_BLANK
        return RowFilterRule(column_name=col, mode=mode)

    def _on_preview_clicked(self) -> None:
        if not self._source_path or not self._target_path:
            show_friendly_error(
                self, "Files Required", "Please select both a From File and a To File first."
            )
            return

        src_sheet = self.from_sheet_combo.currentText()
        src_row = self.from_header_spin.value()
        tgt_sheet = self.to_sheet_combo.currentText()
        tgt_row = self.to_header_spin.value()
        mappings = self._collect_mappings()
        filter_rule = self._collect_filter_rule()
        custom_defaults = self._collect_custom_defaults()
        apply_rules = self.epfo_rules_checkbox.isChecked()

        self._run_async(
            "Building Excel preview...",
            lambda: self._service.build_preview(
                source_path=self._source_path,
                source_sheet=src_sheet,
                source_header_row=src_row,
                target_path=self._target_path,
                target_sheet=tgt_sheet,
                target_header_row=tgt_row,
                mappings=mappings,
                filter_rule=filter_rule,
                custom_defaults=custom_defaults,
                apply_epfo_rules=apply_rules,
            ),
            self._render_preview_table,
        )

    def _render_preview_table(self, preview: ExcelMappingPreview) -> None:
        self._last_preview = preview
        self.preview_table.clear()
        self.preview_table.setColumnCount(len(preview.target_headers))
        self.preview_table.setHorizontalHeaderLabels(preview.target_headers)
        self.preview_table.setRowCount(len(preview.rows))

        for r_idx, row_vals in enumerate(preview.rows):
            for c_idx, val in enumerate(row_vals):
                self.preview_table.setItem(r_idx, c_idx, QTableWidgetItem(val))
        self.preview_table.resizeColumnsToContents()

        dup_note = (
            f" | Duplicate UANs: {preview.duplicate_uans_count}"
            if preview.duplicate_uans_count > 0
            else ""
        )
        self.summary_label.setText(
            f"Rows to Copy: {preview.matched_rows} | Discarded: {preview.discarded_rows}{dup_note} (Double-click any cell to edit)"
        )

    def _read_table_rows(self) -> list[list[str]]:
        rows: list[list[str]] = []
        row_count = self.preview_table.rowCount()
        col_count = self.preview_table.columnCount()
        for r in range(row_count):
            row_vals: list[str] = []
            for c in range(col_count):
                item = self.preview_table.item(r, c)
                row_vals.append(item.text() if item is not None else "")
            rows.append(row_vals)
        return rows

    def _on_copy_clicked(self) -> None:
        if not self._target_path:
            show_friendly_error(self, "Files Required", "Please select From and To files first.")
            return
        if self._last_preview is None or self.preview_table.rowCount() == 0:
            show_friendly_error(
                self,
                "Preview Required",
                "Please click 'Preview Data' first to review the rows before saving.",
            )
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

        edited_rows = self._read_table_rows()
        headers = list(self._last_preview.target_headers)
        discarded = self._last_preview.discarded_rows
        dups = self._last_preview.duplicate_uans_count
        tgt_sheet = self.to_sheet_combo.currentText()
        tgt_row = self.to_header_spin.value()

        self._run_async(
            f"Saving {Path(save_path).name}...",
            lambda: self._service.save_preview_rows(
                target_path=self._target_path,
                target_sheet=tgt_sheet,
                target_header_row=tgt_row,
                output_path=save_path,
                target_headers=headers,
                rows=edited_rows,
                discarded_rows=discarded,
                duplicate_uans_count=dups,
            ),
            self._on_save_completed,
        )

    def _on_save_completed(self, result: Any) -> None:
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
            default_values=self._collect_custom_defaults(),
            apply_epfo_rules=self.epfo_rules_checkbox.isChecked(),
        )
        try:
            self._service.save_profile(profile)
            self._refresh_profiles_dropdown()
            idx = self.profile_combo.findData(profile.name)
            if idx >= 0:
                self.profile_combo.setCurrentIndex(idx)
            QMessageBox.information(
                self,
                "Mapping Saved",
                f"Saved mapping profile '{profile.name}' ({len(rules)} column(s)).",
            )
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

        for drow in list(self._default_rows):
            self._remove_default_row(drow)
        for col, val in profile.default_values.items():
            self._add_default_row(selected_target=col, default_value=val)

        self.epfo_rules_checkbox.setChecked(profile.apply_epfo_rules)

        if profile.filter_column:
            idx = self.filter_col_combo.findData(profile.filter_column)
            if idx >= 0:
                self.filter_col_combo.setCurrentIndex(idx)
        mode_idx = self.filter_mode_combo.findData(profile.filter_mode)
        if mode_idx >= 0:
            self.filter_mode_combo.setCurrentIndex(mode_idx)
