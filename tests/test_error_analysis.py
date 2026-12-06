"""Tests for Phase 7 Two-Pass Error Analysis, UAN update, and Error Records sheet."""

import openpyxl

from epfo_assistant.application.dashboard_service import DashboardService
from epfo_assistant.application.error_analysis_service import ErrorAnalysisService
from epfo_assistant.infrastructure.database.sqlite_repository import SqliteHistoryRepository
from epfo_assistant.infrastructure.files.error_analysis_adapter import ErrorAnalysisAdapter
from epfo_assistant.infrastructure.files.openpyxl_excel_adapter import OpenPyxlExcelAdapter
from epfo_assistant.infrastructure.logging.masked_logger import MaskedLogger
from epfo_assistant.infrastructure.security.session_store import InMemorySessionStore
from epfo_assistant.ui.tabs.error_analysis_tab import ErrorAnalysisTab


def _create_ubr_excel(path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "New UAN"
    ws.append(["UAN", "memberName", "AadhaarNo"])
    ws.append(["", "Koushik Mondal", "111122229802"])
    ws.append(["", "Prasanta Badyakar", "333344447349"])
    ws.append(["", "Invalid Aadhaar User", "123456789012"])
    wb.save(path)


def test_pass1_extracts_uans_with_aadhaar_last4_and_updates_ubr(tmp_path) -> None:
    ubr_path = tmp_path / "UBR20261206.xlsx"
    _create_ubr_excel(ubr_path)

    err1_path = tmp_path / "error_pass1.txt"
    err1_path.write_text(
        "Line No: 1     AADHAAR XXXX XXXX 9802 is already mapped with UAN 102110739775 UAN generation through this module...\n"
        "Line No: 2     AADHAAR XXXX XXXX 7349 is already mapped with UAN 102418273121 UAN generation through this module...\n"
        "Line No: 3  Please enter valid AADHAAR Number.\n",
        encoding="utf-8",
    )

    dashboard = DashboardService(session_store=InMemorySessionStore())
    logger = MaskedLogger(log_dir=tmp_path, name="test_err_p1")
    service = ErrorAnalysisService(
        error_adapter=ErrorAnalysisAdapter(),
        excel_adapter=OpenPyxlExcelAdapter(),
        history_repo=SqliteHistoryRepository(db_path=tmp_path / "db1.db"),
        dashboard_service=dashboard,
        logger=logger,
    )

    summary = service.analyze_error_file(str(err1_path))
    assert len(summary.records) == 3
    assert summary.uan_extracted_count == 2
    assert summary.records[0].aadhaar_last4 == "9802"
    assert summary.records[0].extracted_uan == "102110739775"
    assert summary.records[2].error_category == "Invalid Aadhaar"
    assert dashboard.get_state().errors_found == 3

    res = service.apply_uans_to_ubr(str(ubr_path), "New UAN", summary, header_row=1)
    assert res.updated_count == 2
    assert res.aadhaar_mismatch_count == 0

    wb = openpyxl.load_workbook(ubr_path)
    ws = wb["New UAN"]
    assert ws["A2"].value == "102110739775"
    assert ws["A3"].value == "102418273121"
    assert ws["A4"].value in (None, "")
    wb.close()

    log_text = (tmp_path / "epfo_assistant.log").read_text(encoding="utf-8")
    assert "102110739775" not in log_text


def test_pass2_parses_reasons_and_creates_error_records_sheet(tmp_path) -> None:
    ubr_path = tmp_path / "UBR20261206.xlsx"
    _create_ubr_excel(ubr_path)

    err2_path = tmp_path / "error_pass2.txt"
    err2_path.write_text(
        "Line No: 1  Member name mismatch.,\n"
        "Line No: 2   Member DOB mismatch,\n"
        "Line No: 3  , Multiple UANs found. The provided UAN is not the Primary UAN. Use the Primary UAN (XXXXXXXX0439) for linking.\n"
        "Total records : 88, Record's processed : 85, Record's failed : 3\n",
        encoding="utf-8",
    )

    dashboard = DashboardService(session_store=InMemorySessionStore())
    service = ErrorAnalysisService(
        error_adapter=ErrorAnalysisAdapter(),
        excel_adapter=OpenPyxlExcelAdapter(),
        history_repo=SqliteHistoryRepository(db_path=tmp_path / "db2.db"),
        dashboard_service=dashboard,
        logger=MaskedLogger(log_dir=tmp_path, name="test_err_p2"),
    )

    summary = service.analyze_error_file(str(err2_path))
    assert summary.total_records == 88
    assert summary.processed_count == 85
    assert summary.failed_count == 3
    assert summary.records[0].error_reason == "Member name mismatch."
    assert summary.records[0].error_category == "Name Mismatch"
    assert summary.records[1].error_category == "DOB Mismatch"
    assert summary.records[2].error_category == "Multiple UANs"

    res = service.create_error_records_sheet(str(ubr_path), "New UAN", summary, header_row=1)
    assert res.sheet_created == "Error Records"
    assert res.updated_count == 3

    wb = openpyxl.load_workbook(ubr_path)
    assert "Error Records" in wb.sheetnames
    err_ws = wb["Error Records"]
    assert err_ws["D1"].value == "Error Category"
    assert err_ws["E1"].value == "Error Reason"
    assert err_ws["E2"].value == "Member name mismatch."
    assert err_ws["E3"].value == "Member DOB mismatch"
    wb.close()


def test_error_analysis_tab_ui_smoke(qtbot, tmp_path) -> None:
    service = ErrorAnalysisService(
        error_adapter=ErrorAnalysisAdapter(),
        excel_adapter=OpenPyxlExcelAdapter(),
        history_repo=SqliteHistoryRepository(db_path=tmp_path / "ui.db"),
        dashboard_service=DashboardService(session_store=InMemorySessionStore()),
        logger=MaskedLogger(log_dir=tmp_path, name="test_err_ui"),
    )
    tab = ErrorAnalysisTab(service=service)
    qtbot.addWidget(tab)

    assert tab.pass1_btn.text() == "Pass 1: Update UANs in UBR && Regenerate TXT"
    assert tab.pass2_btn.text() == "Pass 2: Create 'Error Records' Sheet in UBR"
