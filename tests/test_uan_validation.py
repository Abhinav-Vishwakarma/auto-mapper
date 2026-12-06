"""Tests for Phase 8 UAN Validation (getAadhaarInfo HTML parser), Corrections, and Final Export."""

from datetime import datetime

import openpyxl
import pytest

from epfo_assistant.application.dashboard_service import DashboardService
from epfo_assistant.application.uan_validation_service import UanValidationService
from epfo_assistant.domain.exceptions import SessionExpiredError
from epfo_assistant.domain.models import (
    SessionTokens,
    SystemMemberDetails,
    UanRecordInput,
    ValidationStatus,
)
from epfo_assistant.infrastructure.database.sqlite_repository import SqliteHistoryRepository
from epfo_assistant.infrastructure.epfo.aadhaar_info_parser import parse_aadhaar_info_html
from epfo_assistant.infrastructure.files.final_export_adapter import FinalExportAdapter
from epfo_assistant.infrastructure.files.openpyxl_excel_adapter import OpenPyxlExcelAdapter
from epfo_assistant.infrastructure.logging.masked_logger import MaskedLogger
from epfo_assistant.infrastructure.security.session_store import InMemorySessionStore
from epfo_assistant.ui.tabs.final_export_tab import FinalExportTab
from epfo_assistant.ui.tabs.uan_validation_tab import UanValidationTab

SAMPLE_GET_AADHAAR_HTML = """
<div class="alert alert-success d-flex align-items-center mb-2 py-2 px-3" role="alert">
    <span>Member details matched</span>
</div>
<form id="memberRegistration">
    <table class="table table-bordered table-striped verified-member-table mb-0">
        <tbody>
            <tr><th>Name</th><td><pre>KOUSHIK MONDAL</pre></td></tr>
            <tr><th>Date of Birth</th><td>28/06/2003</td></tr>
            <tr><th>Gender</th><td>MALE</td></tr>
            <tr><th>AADHAAR</th><td>XXXXXXXX9802</td></tr>
        </tbody>
    </table>
    <input id="alertMsg" name="alertMessage" type="hidden" value=""/>
    <input id="aadhaarVerificationStatus" name="aadhaarVerificationStatus" type="hidden" value="S"/>
</form>
"""


class _FakeValidationAdapter:
    def validate_record(self, record: UanRecordInput) -> SystemMemberDetails:
        if record.uan == "102110739775":
            return parse_aadhaar_info_html(SAMPLE_GET_AADHAAR_HTML)
        return SystemMemberDetails(alert_message="Invalid UAN", is_verified=False)


def test_parse_aadhaar_info_html_extracts_verified_member_details() -> None:
    details = parse_aadhaar_info_html(SAMPLE_GET_AADHAAR_HTML)
    assert details.system_name == "KOUSHIK MONDAL"
    assert details.system_dob == "28/06/2003"
    assert details.system_gender == "M"
    assert details.aadhaar_masked == "XXXXXXXX9802"
    assert details.aadhaar_status == "S"
    assert details.alert_message == "Member details matched"
    assert details.is_verified is True


def test_uan_validation_correction_and_final_export(tmp_path) -> None:
    ubr_path = tmp_path / "UBR20261206.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Error Records"
    ws.append(["UAN", "memberName", "DOB", "GENDER", "AadhaarNo", "Error Reason"])
    # Name differs slightly -> Yellow (REQUIRES REVIEW)
    ws.append(["102110739775", "Koushik Wrong", "28/06/2003", "M", "111122229802", "Member name mismatch."])
    # Failed UAN -> Red (FAILED)
    ws.append(["109999999999", "Bad User", "01/01/2000", "M", "111122220000", "Invalid"])
    wb.save(ubr_path)

    store = InMemorySessionStore()
    store.set_tokens(SessionTokens(jsessionid="ACTIVE_TOK", captured_at=datetime.now()))
    dashboard = DashboardService(session_store=store)
    logger = MaskedLogger(log_dir=tmp_path, name="test_uan_val")

    service = UanValidationService(
        validation_adapter=_FakeValidationAdapter(),
        export_adapter=FinalExportAdapter(),
        excel_adapter=OpenPyxlExcelAdapter(),
        session_store=store,
        history_repo=SqliteHistoryRepository(db_path=tmp_path / "val.db"),
        dashboard_service=dashboard,
        logger=logger,
    )

    records = service.load_records(str(ubr_path), "Error Records", error_rows_only=True)
    assert len(records) == 2

    results = service.validate_records(records)
    assert results[0].status == ValidationStatus.REQUIRES_REVIEW
    assert results[0].highlight == "yellow"
    assert results[1].status == ValidationStatus.FAILED
    assert results[1].highlight == "red"

    # Apply one-click correction to row 0
    service.apply_correction(str(ubr_path), ["Error Records"], 1, results[0])
    assert results[0].status == ValidationStatus.READY
    assert results[0].highlight == "green"
    assert results[0].excel_name == "KOUSHIK MONDAL"

    # Verify UBR Excel updated
    wb2 = openpyxl.load_workbook(ubr_path)
    assert wb2["Error Records"]["B2"].value == "KOUSHIK MONDAL"
    wb2.close()

    # Export Final_Validated.xlsx
    final_path = tmp_path / "Final_Validated.xlsx"
    service.export_final_validated(str(final_path), results)
    wb_final = openpyxl.load_workbook(final_path)
    ws_final = wb_final["Final Validated"]
    assert ws_final["A2"].value == "102110739775"
    assert ws_final["B2"].value == "KOUSHIK MONDAL"
    assert ws_final["D2"].value == "READY"
    assert ws_final["D3"].value == "FAILED"
    wb_final.close()

    # Masked log check
    log_text = (tmp_path / "epfo_assistant.log").read_text(encoding="utf-8")
    assert "102110739775" not in log_text


def test_uan_validation_requires_session(tmp_path) -> None:
    service = UanValidationService(
        validation_adapter=_FakeValidationAdapter(),
        export_adapter=FinalExportAdapter(),
        excel_adapter=OpenPyxlExcelAdapter(),
        session_store=InMemorySessionStore(),
        history_repo=SqliteHistoryRepository(db_path=tmp_path / "nosess.db"),
        dashboard_service=DashboardService(session_store=InMemorySessionStore()),
        logger=MaskedLogger(log_dir=tmp_path, name="test_uan_nosess"),
    )
    with pytest.raises(SessionExpiredError):
        service.validate_records([UanRecordInput(2, "102110739775", "Test", "01/01/2000", "M")])


def test_uan_validation_and_final_export_tabs_ui_smoke(qtbot, tmp_path) -> None:
    service = UanValidationService(
        validation_adapter=_FakeValidationAdapter(),
        export_adapter=FinalExportAdapter(),
        excel_adapter=OpenPyxlExcelAdapter(),
        session_store=InMemorySessionStore(),
        history_repo=SqliteHistoryRepository(db_path=tmp_path / "ui.db"),
        dashboard_service=DashboardService(session_store=InMemorySessionStore()),
        logger=MaskedLogger(log_dir=tmp_path, name="test_uan_ui"),
    )
    val_tab = UanValidationTab(service=service)
    exp_tab = FinalExportTab(service=service)
    qtbot.addWidget(val_tab)
    qtbot.addWidget(exp_tab)

    assert val_tab.validate_btn.text() == "Validate"
    assert val_tab.revalidate_btn.text() == "Validate Corrected Records"
    assert exp_tab.export_btn.text() == "Export Final_Validated.xlsx"
