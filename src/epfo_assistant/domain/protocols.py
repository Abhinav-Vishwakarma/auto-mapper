"""Domain protocols (interfaces) for dependency inversion."""

from typing import Optional, Protocol

from epfo_assistant.domain.models import (
    BulkUploadResult,
    ErrorFileSummary,
    FileHistoryEntry,
    FinalExportRecord,
    ParsedErrorRecord,
    SessionTokens,
    SystemMemberDetails,
    UanRecordInput,
)


class SessionStoreProtocol(Protocol):
    """In-memory store for active EPFO session tokens."""

    def set_tokens(self, tokens: SessionTokens) -> None: ...
    def get_tokens(self) -> SessionTokens: ...
    def is_active(self) -> bool: ...
    def clear(self) -> None: ...


class CredentialStoreProtocol(Protocol):
    """Secure OS credential storage (Windows Credential Manager via keyring)."""

    def save_username(self, service_key: str, username: str) -> None: ...
    def get_username(self, service_key: str) -> Optional[str]: ...
    def delete_credentials(self, service_key: str) -> None: ...


class LoggerProtocol(Protocol):
    """Application logger with automatic sensitive-data masking."""

    def info(self, message: str) -> None: ...
    def warning(self, message: str) -> None: ...
    def error(self, message: str) -> None: ...


class HistoryRepositoryProtocol(Protocol):
    """Persistence interface for non-sensitive history and settings."""

    def add_file_history(self, entry: FileHistoryEntry) -> int: ...
    def list_file_history(self, limit: int = 50) -> list[FileHistoryEntry]: ...
    def set_setting(self, key: str, value: str) -> None: ...
    def get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]: ...


class EpfoLoginAdapterProtocol(Protocol):
    """Browser automation port for interactive EPFO portal login."""

    def launch_and_wait_for_login(
        self,
        login_url: str,
        timeout_seconds: int = 300,
    ) -> SessionTokens: ...

    def is_browser_open(self) -> bool: ...

    def close(self) -> None: ...


class ExcelAdapterProtocol(Protocol):
    """Port for reading source/target Excel workbooks and writing mapped output."""

    def get_sheet_names(self, file_path: str) -> list[str]: ...

    def detect_header_row(self, file_path: str, sheet_name: str, max_scan_rows: int = 10) -> int: ...

    def read_headers(self, file_path: str, sheet_name: str, header_row: int) -> list[str]: ...

    def read_rows(
        self, file_path: str, sheet_name: str, header_row: int
    ) -> tuple[list[str], list[dict[str, str]]]: ...

    def read_template_defaults(
        self, file_path: str, sheet_name: str, header_row: int
    ) -> dict[str, str]: ...

    def write_mapped_workbook(
        self,
        template_path: str,
        template_sheet: str,
        template_header_row: int,
        output_path: str,
        target_headers: list[str],
        mapped_rows: list[list[str]],
    ) -> None: ...


class TxtProcessorAdapterProtocol(Protocol):
    """Port for reading Excel/CSV/TXT rows and writing #~# delimited TXT files."""

    def read_csv_or_txt_rows(self, file_path: str, encoding: str = "utf-8") -> list[list[str]]: ...

    def write_csv_rows(self, output_path: str, rows: list[list[str]], encoding: str = "utf-8") -> None: ...

    def write_txt_lines(self, output_path: str, lines: list[str], encoding: str = "utf-8") -> None: ...


class EpfoBulkPortalProtocol(Protocol):
    """Port for EPFO bulkMemberRegistration upload, error download, and activity delete."""

    def upload_and_process(
        self,
        txt_path: str,
        downloads_dir: str,
        auto_delete: bool = True,
        timeout_seconds: int = 120,
    ) -> BulkUploadResult: ...

    def download_latest_error_file(
        self,
        downloads_dir: str,
        auto_delete: bool = True,
    ) -> Optional[str]: ...


class ErrorAnalysisAdapterProtocol(Protocol):
    """Port for parsing EPFO error TXT files and updating UBR Excel workbooks."""

    def parse_error_txt(self, error_txt_path: str) -> ErrorFileSummary: ...

    def update_uans_in_ubr(
        self,
        ubr_excel_path: str,
        sheet_name: str,
        header_row: int,
        records: list[ParsedErrorRecord],
    ) -> tuple[int, int]: ...

    def create_error_records_sheet(
        self,
        ubr_excel_path: str,
        source_sheet: str,
        header_row: int,
        records: list[ParsedErrorRecord],
        target_sheet: str = "Error Records",
    ) -> int: ...

    def export_errors_xlsx(
        self,
        output_path: str,
        records: list[ParsedErrorRecord],
    ) -> None: ...


class EpfoValidationAdapterProtocol(Protocol):
    """Port for validating UAN records against EPFO getAadhaarInfo."""

    def validate_record(self, record: UanRecordInput) -> SystemMemberDetails: ...


class FinalExportAdapterProtocol(Protocol):
    """Port for updating UBR Excel corrections and exporting Final_Validated.xlsx."""

    def read_ubr_records(
        self,
        ubr_excel_path: str,
        sheet_name: str,
        header_row: int = 1,
        error_rows_only: bool = True,
    ) -> list[UanRecordInput]: ...

    def apply_correction_to_ubr(
        self,
        ubr_excel_path: str,
        sheet_names: list[str],
        header_row: int,
        row_number: int,
        new_name: str,
        new_dob: str,
        new_gender: str,
    ) -> None: ...

    def export_final_validated(
        self,
        output_path: str,
        records: list[FinalExportRecord],
    ) -> None: ...
