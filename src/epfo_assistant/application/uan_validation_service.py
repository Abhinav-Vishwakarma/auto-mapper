"""Application service for Modules 8, 9, 10 & 11: UAN Validation, Correction, Revalidation & Final Export."""

from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from epfo_assistant.application.dashboard_service import DashboardService
from epfo_assistant.domain.exceptions import FileValidationError, SessionExpiredError
from epfo_assistant.domain.models import (
    FileHistoryEntry,
    FinalExportRecord,
    SystemMemberDetails,
    UanRecordInput,
    UanValidationResult,
    ValidationStatus,
)
from epfo_assistant.domain.protocols import (
    EpfoValidationAdapterProtocol,
    ExcelAdapterProtocol,
    FinalExportAdapterProtocol,
    HistoryRepositoryProtocol,
    LoggerProtocol,
    SessionStoreProtocol,
)


def _compare_record(
    rec: UanRecordInput,
    system: SystemMemberDetails,
) -> tuple[ValidationStatus, str, str]:
    """Return (ValidationStatus, highlight_color, remarks) comparing Excel vs System data."""
    if not system.system_name and not system.system_dob:
        return ValidationStatus.FAILED, "red", system.alert_message or "Validation failed"

    name_match = rec.excel_name.strip().lower() == system.system_name.strip().lower()
    dob_match = (not system.system_dob) or (rec.excel_dob.strip() == system.system_dob.strip())
    gender_match = (
        not system.system_gender
        or not rec.excel_gender
        or rec.excel_gender.strip().upper()[:1] == system.system_gender.strip().upper()[:1]
    )

    if system.is_verified and name_match and dob_match and gender_match:
        return ValidationStatus.READY, "green", system.alert_message or "Member details matched"

    diffs: list[str] = []
    if not name_match and system.system_name:
        diffs.append("Name differs")
    if not dob_match and system.system_dob:
        diffs.append("DOB differs")
    if not gender_match and system.system_gender:
        diffs.append("Gender differs")
    if not diffs:
        diffs.append(system.alert_message or "Requires review")

    return ValidationStatus.REQUIRES_REVIEW, "yellow", "; ".join(diffs)


class UanValidationService:
    """Coordinates getAadhaarInfo validation, side-by-side corrections, revalidation, and export."""

    def __init__(
        self,
        validation_adapter: EpfoValidationAdapterProtocol,
        export_adapter: FinalExportAdapterProtocol,
        excel_adapter: ExcelAdapterProtocol,
        session_store: SessionStoreProtocol,
        history_repo: HistoryRepositoryProtocol,
        dashboard_service: DashboardService,
        logger: LoggerProtocol,
    ) -> None:
        self._validator = validation_adapter
        self._exporter = export_adapter
        self._excel = excel_adapter
        self._session = session_store
        self._history = history_repo
        self._dashboard = dashboard_service
        self._logger = logger

    def get_sheets(self, ubr_excel_path: str) -> list[str]:
        return self._excel.get_sheet_names(ubr_excel_path)

    def load_records(
        self,
        ubr_excel_path: str,
        sheet_name: str,
        header_row: int = 1,
        error_rows_only: bool = True,
    ) -> list[UanRecordInput]:
        return self._exporter.read_ubr_records(
            ubr_excel_path=ubr_excel_path,
            sheet_name=sheet_name,
            header_row=header_row,
            error_rows_only=error_rows_only,
        )

    def validate_records(
        self,
        records: list[UanRecordInput],
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> list[UanValidationResult]:
        if not self._session.is_active():
            raise SessionExpiredError(detail="No active session in SessionStore.")
        if not records:
            raise FileValidationError(user_message="No records found to validate.")

        results: list[UanValidationResult] = []
        total = len(records)

        for idx, rec in enumerate(records, start=1):
            if progress_cb:
                progress_cb(idx, total, f"Checking record {idx}/{total} (Row {rec.row_number})...")
            system = self._validator.validate_record(rec)
            status, highlight, remarks = _compare_record(rec, system)
            results.append(
                UanValidationResult(
                    row_number=rec.row_number,
                    uan=rec.uan,
                    excel_name=rec.excel_name,
                    excel_dob=rec.excel_dob,
                    excel_gender=rec.excel_gender,
                    error_reason=rec.error_reason,
                    system=system,
                    status=status,
                    highlight=highlight,
                    remarks=remarks,
                )
            )
            if progress_cb:
                progress_cb(idx, total, f"Row {rec.row_number}: {remarks}")

        ready_count = sum(1 for r in results if r.status == ValidationStatus.READY)
        self._dashboard.update_counts(records_validated=ready_count)
        self._logger.info(
            f"UAN validation completed: total={total}, ready={ready_count}, "
            f"review={sum(1 for r in results if r.status == ValidationStatus.REQUIRES_REVIEW)}, "
            f"failed={sum(1 for r in results if r.status == ValidationStatus.FAILED)}"
        )
        return results

    def apply_correction(
        self,
        ubr_excel_path: str,
        sheet_names: list[str],
        header_row: int,
        result: UanValidationResult,
    ) -> UanValidationResult:
        new_name = result.system.system_name or result.excel_name
        new_dob = result.system.system_dob or result.excel_dob
        new_gender = result.system.system_gender or result.excel_gender

        self._exporter.apply_correction_to_ubr(
            ubr_excel_path=ubr_excel_path,
            sheet_names=sheet_names,
            header_row=header_row,
            row_number=result.row_number,
            new_name=new_name,
            new_dob=new_dob,
            new_gender=new_gender,
        )
        result.excel_name = new_name
        result.excel_dob = new_dob
        result.excel_gender = new_gender
        result.applied_correction = True
        result.status = ValidationStatus.READY
        result.highlight = "green"
        result.remarks = "Updated with system data"

        self._logger.info(f"Applied system correction to Row {result.row_number} (UAN {result.uan}).")
        return result

    def export_final_validated(
        self,
        output_path: str,
        results: list[UanValidationResult],
    ) -> str:
        if not results:
            raise FileValidationError(user_message="No validated records to export yet.")

        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        export_rows = [
            FinalExportRecord(
                uan=r.uan,
                name=r.excel_name,
                dob=r.excel_dob,
                validation_result=r.status,
                remarks=r.remarks,
                timestamp=stamp,
            )
            for r in results
        ]
        self._exporter.export_final_validated(output_path=output_path, records=export_rows)

        out_name = Path(output_path).name
        self._history.add_file_history(
            FileHistoryEntry(
                file_name=out_name,
                operation="FINAL_EXPORT",
                status="SUCCESS",
                record_count=len(export_rows),
            )
        )
        self._logger.info(f"Exported final validated workbook: {out_name}, rows={len(export_rows)}")
        return output_path
