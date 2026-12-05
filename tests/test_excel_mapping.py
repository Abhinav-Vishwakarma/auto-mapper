"""Tests for Phase 4 Excel mapping, filtering, UBR export, profiles, and UI tab."""

from datetime import datetime

import openpyxl
import pytest

from epfo_assistant.application.dashboard_service import DashboardService
from epfo_assistant.application.excel_mapping_service import ExcelMappingService
from epfo_assistant.domain.exceptions import FileValidationError
from epfo_assistant.domain.models import (
    ColumnMappingRule,
    MappingProfile,
    RowFilterMode,
    RowFilterRule,
)
from epfo_assistant.infrastructure.database.sqlite_repository import SqliteHistoryRepository
from epfo_assistant.infrastructure.files.openpyxl_excel_adapter import OpenPyxlExcelAdapter
from epfo_assistant.infrastructure.logging.masked_logger import MaskedLogger
from epfo_assistant.infrastructure.security.session_store import InMemorySessionStore
from epfo_assistant.ui.tabs.excel_mapping_tab import ExcelMappingTab


def _create_sample_source(path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Original Details"
    # Row 1: numeric/title row (like Book1.xlsx)
    ws.append([46327, 25, None, None])
    # Row 2: actual headers
    ws.append(["S.NO", "Name of Employees", "UAN NO", "PF wages"])
    ws.append([1, "Bibek Ganguly", "102010484690", 15000])
    ws.append([2, "Zero Wage User", "102029800237", 0])
    ws.append([3, "Blank Wage User", "102068169526", None])
    ws.append([4, "Neetesh Kumar", "102068169527", 12500])
    wb.save(path)


def _create_sample_target(path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "New UAN"
    ws.append(["UAN", "memberName", "wages", "GENDER"])
    # Existing old row that must be replaced
    ws.append(["999999999999", "Old Stale Record", 1000, "M"])
    wb.save(path)


def test_excel_mapping_filter_replace_and_profiles(tmp_path) -> None:
    src_path = tmp_path / "Book1.xlsx"
    tgt_path = tmp_path / "NewUan.xlsx"
    _create_sample_source(src_path)
    _create_sample_target(tgt_path)

    adapter = OpenPyxlExcelAdapter()
    repo = SqliteHistoryRepository(db_path=tmp_path / "test.db")
    store = InMemorySessionStore()
    dashboard = DashboardService(session_store=store)
    logger = MaskedLogger(log_dir=tmp_path, name="test_excel_logger")
    service = ExcelMappingService(adapter, repo, dashboard, logger)

    src_info = service.load_sheet_info(str(src_path))
    assert src_info.selected_sheet == "Original Details"
    assert src_info.header_row == 2
    assert "PF wages" in src_info.headers

    tgt_info = service.load_sheet_info(str(tgt_path))
    assert tgt_info.selected_sheet == "New UAN"
    assert tgt_info.header_row == 1

    assert service.suggest_default_filter_column(src_info.headers) == "PF wages"

    mappings = [
        ColumnMappingRule(source_column="UAN NO", target_column="UAN"),
        ColumnMappingRule(source_column="Name of Employees", target_column="memberName"),
        ColumnMappingRule(source_column="PF wages", target_column="wages"),
    ]
    filter_rule = RowFilterRule(column_name="PF wages", mode=RowFilterMode.EXCLUDE_ZERO_AND_BLANK)

    out_path = service.default_output_path(str(tgt_path), today=datetime(2026, 12, 5))
    assert out_path.endswith("UBR20261205.xlsx")

    result = service.copy_and_save(
        source_path=str(src_path),
        source_sheet=src_info.selected_sheet,
        source_header_row=src_info.header_row,
        target_path=str(tgt_path),
        target_sheet=tgt_info.selected_sheet,
        target_header_row=tgt_info.header_row,
        output_path=out_path,
        mappings=mappings,
        filter_rule=filter_rule,
    )

    assert result.rows_written == 2
    assert result.discarded_rows == 2
    assert dashboard.get_state().records_loaded == 2

    # Verify old stale row was replaced and unmapped GENDER column stays blank
    wb_out = openpyxl.load_workbook(out_path)
    ws_out = wb_out["New UAN"]
    rows_out = list(ws_out.iter_rows(values_only=True))
    assert len(rows_out) == 3  # 1 header + 2 filtered rows
    assert rows_out[1][0] == "102010484690"
    assert rows_out[1][1] == "Bibek Ganguly"
    assert rows_out[1][3] is None or rows_out[1][3] == ""
    assert rows_out[2][1] == "Neetesh Kumar"
    wb_out.close()

    # Verify profile save & load
    service.save_profile(
        MappingProfile(
            name="Monthly_PF",
            mappings=mappings,
            filter_column="PF wages",
            filter_mode=RowFilterMode.EXCLUDE_ZERO_AND_BLANK,
        )
    )
    loaded_profiles = service.list_profiles()
    assert len(loaded_profiles) == 1
    assert loaded_profiles[0].name == "Monthly_PF"
    assert len(loaded_profiles[0].mappings) == 3

    # Verify no full UANs leaked to logs
    log_text = (tmp_path / "epfo_assistant.log").read_text(encoding="utf-8")
    assert "102010484690" not in log_text


def test_corrupt_excel_raises_friendly_error(tmp_path) -> None:
    bad_file = tmp_path / "corrupt.xlsx"
    bad_file.write_text("not a zip excel", encoding="utf-8")
    adapter = OpenPyxlExcelAdapter()
    with pytest.raises(FileValidationError) as exc_info:
        adapter.get_sheet_names(str(bad_file))
    assert "valid Excel" in exc_info.value.user_message


def test_excel_mapping_tab_ui_smoke(qtbot, tmp_path) -> None:
    adapter = OpenPyxlExcelAdapter()
    repo = SqliteHistoryRepository(db_path=tmp_path / "ui_test.db")
    dashboard = DashboardService(session_store=InMemorySessionStore())
    logger = MaskedLogger(log_dir=tmp_path, name="test_excel_ui")
    service = ExcelMappingService(adapter, repo, dashboard, logger)

    tab = ExcelMappingTab(service=service)
    qtbot.addWidget(tab)

    assert tab.from_btn.text() == "Select From File"
    assert tab.to_btn.text() == "Select To File"
    assert tab.copy_btn.text() == "Copy & Save (UBR)"
