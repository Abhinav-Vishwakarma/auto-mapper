"""Tests for Phase 4 Excel mapping, date formatting, defaults, EPFO rules, and UI tab."""

from datetime import date, datetime

import openpyxl
import pytest

from epfo_assistant.application.dashboard_service import DashboardService
from epfo_assistant.application.excel_mapping_service import (
    ExcelMappingService,
    apply_epfo_member_rules,
)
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
    ws.append([46327, 25, None, None, None, None])
    # Row 2: actual headers
    ws.append(["S.NO", "Name of Employees", "UAN NO", "DOB", "Gender", "PF wages"])
    # Serial 37269 = 13/01/2002 (age 24 in Dec 2026)
    ws.append([1, "Bibek Ganguly", "102010484690", 37269, "Male", 15000])
    # Zero PF wages -> discarded
    ws.append([2, "Zero Wage User", "102029800237", 37269, "Male", 0])
    # Female, DOB 15/06/2007 (age 19 in Dec 2026 -> Unmarried 'U' -> Relation 'F')
    ws.append([3, "Anita Devi", "102068169527", 39248, "Female", 12500])
    # Female, DOB 10/01/1995 (age 31 in Dec 2026 -> Married 'M' -> Relation 'H')
    ws.append([4, "Sunita Kumari", "102068169528", 34709, "Female", 14000])
    wb.save(path)


def _create_sample_target(path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "New UAN"
    ws.append(["UAN", "memberName", "DOB", "GENDER", "RELATION", "maritalStatus", "nationality", "wages"])
    ws.append(["999999999999", "Old Stale Record", datetime(2000, 1, 1), "M", "F", "U", "INDIAN ", 1000])
    ws["C2"].number_format = "dd/mm/yyyy"
    wb.save(path)


def test_epfo_member_rules_gender_marital_and_relation() -> None:
    ref = date(2026, 12, 5)
    # Male -> RELATION F
    r1 = apply_epfo_member_rules(
        {"GENDER": "Male", "DOB": "13/01/2002", "maritalStatus": "", "RELATION": ""},
        reference_date=ref,
    )
    assert r1["GENDER"] == "M"
    assert r1["maritalStatus"] == "M"
    assert r1["RELATION"] == "F"

    # Female, age 21 -> maritalStatus U -> RELATION F
    r2 = apply_epfo_member_rules(
        {"GENDER": "Female", "DOB": "05/12/2005", "maritalStatus": "", "RELATION": ""},
        reference_date=ref,
    )
    assert r2["GENDER"] == "F"
    assert r2["maritalStatus"] == "U"
    assert r2["RELATION"] == "F"

    # Female, married -> RELATION H
    r3 = apply_epfo_member_rules(
        {"GENDER": "Female", "DOB": "10/01/1995", "maritalStatus": "", "RELATION": ""},
        reference_date=ref,
    )
    assert r3["GENDER"] == "F"
    assert r3["maritalStatus"] == "M"
    assert r3["RELATION"] == "H"


def test_excel_mapping_preserves_unmapped_defaults_dates_and_profiles(tmp_path) -> None:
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
    tgt_info = service.load_sheet_info(str(tgt_path))

    mappings = [
        ColumnMappingRule(source_column="UAN NO", target_column="UAN"),
        ColumnMappingRule(source_column="Name of Employees", target_column="memberName"),
        ColumnMappingRule(source_column="DOB", target_column="DOB"),
        ColumnMappingRule(source_column="Gender", target_column="GENDER"),
        ColumnMappingRule(source_column="PF wages", target_column="wages"),
    ]
    filter_rule = RowFilterRule(column_name="PF wages", mode=RowFilterMode.EXCLUDE_ZERO_AND_BLANK)

    preview = service.build_preview(
        source_path=str(src_path),
        source_sheet=src_info.selected_sheet,
        source_header_row=src_info.header_row,
        target_path=str(tgt_path),
        target_sheet=tgt_info.selected_sheet,
        target_header_row=tgt_info.header_row,
        mappings=mappings,
        filter_rule=filter_rule,
        custom_defaults={"nationality": "INDIAN"},
        apply_epfo_rules=True,
    )

    assert preview.matched_rows == 3
    assert preview.discarded_rows == 1
    # DOB serial 37269 formatted as DD/MM/YYYY
    assert preview.rows[0][2] == "13/01/2002"
    # Custom default applied
    assert preview.rows[0][6] == "INDIAN"
    # Female age 19 -> U, RELATION F
    assert preview.rows[1][3] == "F"
    assert preview.rows[1][4] == "F"
    assert preview.rows[1][5] == "U"
    # Female age 31 -> M, RELATION H
    assert preview.rows[2][3] == "F"
    assert preview.rows[2][4] == "H"
    assert preview.rows[2][5] == "M"

    out_path = service.default_output_path(str(tgt_path), today=datetime(2026, 12, 5))
    result = service.save_preview_rows(
        target_path=str(tgt_path),
        target_sheet=tgt_info.selected_sheet,
        target_header_row=tgt_info.header_row,
        output_path=out_path,
        target_headers=preview.target_headers,
        rows=preview.rows,
        discarded_rows=preview.discarded_rows,
    )
    assert result.rows_written == 3

    # Verify DOB is written back as real datetime with dd/mm/yyyy format
    wb_out = openpyxl.load_workbook(out_path)
    ws_out = wb_out["New UAN"]
    assert isinstance(ws_out["C2"].value, datetime)
    assert ws_out["C2"].value.strftime("%d/%m/%Y") == "13/01/2002"
    assert ws_out["C2"].number_format == "dd/mm/yyyy"
    assert ws_out["A2"].value == "102010484690"
    wb_out.close()

    # Verify profile save/load includes default_values & apply_epfo_rules
    service.save_profile(
        MappingProfile(
            name="Monthly_PF",
            mappings=mappings,
            filter_column="PF wages",
            filter_mode=RowFilterMode.EXCLUDE_ZERO_AND_BLANK,
            default_values={"nationality": "INDIAN"},
            apply_epfo_rules=True,
        )
    )
    loaded = service.list_profiles()
    assert loaded[0].default_values == {"nationality": "INDIAN"}
    assert loaded[0].apply_epfo_rules is True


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
    assert tab.copy_btn.text() == "Copy && Save (UBR)"
    assert tab.epfo_rules_checkbox.isChecked() is True
