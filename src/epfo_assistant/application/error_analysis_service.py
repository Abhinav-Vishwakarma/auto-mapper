"""Application service for Phase 7: Two-Pass EPFO Error Analysis & UBR Excel Update."""

from pathlib import Path

from epfo_assistant.application.dashboard_service import DashboardService
from epfo_assistant.domain.exceptions import FileValidationError
from epfo_assistant.domain.models import (
    ErrorAnalysisResult,
    ErrorFileSummary,
    FileHistoryEntry,
)
from epfo_assistant.domain.protocols import (
    ErrorAnalysisAdapterProtocol,
    ExcelAdapterProtocol,
    HistoryRepositoryProtocol,
    LoggerProtocol,
)


class ErrorAnalysisService:
    """Parses Pass 1/Pass 2 EPFO error TXT files and updates UBR<YYYYMMDD>.xlsx."""

    def __init__(
        self,
        error_adapter: ErrorAnalysisAdapterProtocol,
        excel_adapter: ExcelAdapterProtocol,
        history_repo: HistoryRepositoryProtocol,
        dashboard_service: DashboardService,
        logger: LoggerProtocol,
    ) -> None:
        self._error = error_adapter
        self._excel = excel_adapter
        self._history = history_repo
        self._dashboard = dashboard_service
        self._logger = logger

    def get_ubr_sheets(self, ubr_excel_path: str) -> list[str]:
        return self._excel.get_sheet_names(ubr_excel_path)

    def analyze_error_file(self, error_txt_path: str) -> ErrorFileSummary:
        summary = self._error.parse_error_txt(error_txt_path)
        self._dashboard.update_counts(errors_found=len(summary.records))
        self._logger.info(
            f"Analyzed error file {Path(error_txt_path).name}: "
            f"records={len(summary.records)}, uans_extracted={summary.uan_extracted_count}"
        )
        return summary

    def apply_uans_to_ubr(
        self,
        ubr_excel_path: str,
        sheet_name: str,
        summary: ErrorFileSummary,
        header_row: int = 1,
    ) -> ErrorAnalysisResult:
        if summary.uan_extracted_count == 0:
            raise FileValidationError(
                user_message="No UAN numbers were found in this error file to update."
            )
        updated, mismatches = self._error.update_uans_in_ubr(
            ubr_excel_path=ubr_excel_path,
            sheet_name=sheet_name,
            header_row=header_row,
            records=summary.records,
        )
        self._history.add_file_history(
            FileHistoryEntry(
                file_name=Path(ubr_excel_path).name,
                operation="ERROR_PASS1_UAN_UPDATE",
                status="SUCCESS",
                record_count=updated,
            )
        )
        self._logger.info(
            f"Pass 1 UAN update on {Path(ubr_excel_path).name}: updated={updated}, aadhaar_mismatches={mismatches}"
        )
        return ErrorAnalysisResult(
            ubr_excel_path=ubr_excel_path,
            updated_count=updated,
            aadhaar_mismatch_count=mismatches,
        )

    def create_error_records_sheet(
        self,
        ubr_excel_path: str,
        source_sheet: str,
        summary: ErrorFileSummary,
        header_row: int = 1,
        target_sheet: str = "Error Records",
    ) -> ErrorAnalysisResult:
        populated = self._error.create_error_records_sheet(
            ubr_excel_path=ubr_excel_path,
            source_sheet=source_sheet,
            header_row=header_row,
            records=summary.records,
            target_sheet=target_sheet,
        )
        self._history.add_file_history(
            FileHistoryEntry(
                file_name=Path(ubr_excel_path).name,
                operation="ERROR_PASS2_SHEET",
                status="SUCCESS",
                record_count=populated,
            )
        )
        self._logger.info(
            f"Created '{target_sheet}' sheet in {Path(ubr_excel_path).name}: rows_annotated={populated}"
        )
        return ErrorAnalysisResult(
            ubr_excel_path=ubr_excel_path,
            updated_count=populated,
            sheet_created=target_sheet,
        )

    def export_errors_xlsx(self, output_path: str, summary: ErrorFileSummary) -> None:
        self._error.export_errors_xlsx(output_path=output_path, records=summary.records)
        self._logger.info(
            f"Exported standalone errors workbook: {Path(output_path).name}, count={len(summary.records)}"
        )
