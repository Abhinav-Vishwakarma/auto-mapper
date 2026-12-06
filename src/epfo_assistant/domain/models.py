"""Pure domain models and value objects."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class ValidationStatus(str, Enum):
    """Final validation state for a member record."""

    READY = "READY"
    REQUIRES_REVIEW = "REQUIRES REVIEW"
    FAILED = "FAILED"


class RowFilterMode(str, Enum):
    """Filtering options applied to source Excel rows before mapping."""

    EXCLUDE_ZERO_AND_BLANK = "exclude_zero_and_blank"
    EXCLUDE_LE_ZERO = "exclude_le_zero"
    NONE = "none"


@dataclass(slots=True)
class ColumnMappingRule:
    """Maps one source Excel header to one target Excel header."""

    source_column: str
    target_column: str


@dataclass(slots=True)
class RowFilterRule:
    """Filter rule applied to a selected source column."""

    column_name: str = ""
    mode: RowFilterMode = RowFilterMode.EXCLUDE_ZERO_AND_BLANK


@dataclass(slots=True)
class MappingProfile:
    """Reusable saved column mapping, defaults, and filter configuration."""

    name: str
    mappings: list[ColumnMappingRule] = field(default_factory=list)
    filter_column: str = ""
    filter_mode: RowFilterMode = RowFilterMode.EXCLUDE_ZERO_AND_BLANK
    default_values: dict[str, str] = field(default_factory=dict)
    apply_epfo_rules: bool = True


@dataclass(slots=True)
class ExcelSheetInfo:
    """Metadata about an Excel workbook sheet and its detected headers."""

    sheet_names: list[str]
    selected_sheet: str
    header_row: int
    headers: list[str]


@dataclass(slots=True)
class ExcelMappingPreview:
    """Preview of mapped & filtered rows formatted for Excel-grid display."""

    target_headers: list[str]
    rows: list[list[str]]
    total_source_rows: int
    matched_rows: int
    discarded_rows: int
    duplicate_uans_count: int = 0


@dataclass(slots=True)
class ExcelMappingResult:
    """Summary of the generated UBR output workbook."""

    output_path: str
    rows_written: int
    discarded_rows: int
    duplicate_uans_count: int = 0


@dataclass(slots=True)
class TxtProcessOptions:
    """Options controlling Excel/CSV -> #~# TXT conversion."""

    remove_header_mode: str = "auto"  # "auto" or "count"
    header_lines_count: int = 1
    separator: str = "#~#"
    encoding: str = "utf-8"
    save_intermediate_csv: bool = False


@dataclass(slots=True)
class TxtProcessPreview:
    """Preview of processed #~# TXT lines before saving."""

    lines: list[str]
    removed_header_lines: int
    encoding: str

    @property
    def preview_text(self) -> str:
        """Return joined text with zero trailing whitespace or trailing blank lines."""
        return "\n".join(self.lines)


@dataclass(slots=True)
class TxtProcessResult:
    """Summary of the saved Processed_File.txt (and optional intermediate CSV)."""

    output_path: str
    line_count: int
    removed_header_lines: int
    csv_path: Optional[str] = None


@dataclass(slots=True)
class BulkUploadResult:
    """Outcome of EPFO bulkMemberRegistration upload, error download, and portal delete."""

    status: str  # "completed", "completed_with_errors", "failed"
    message: str
    error_file_path: Optional[str] = None
    deleted_on_portal: bool = False


@dataclass(slots=True)
class ParsedErrorRecord:
    """One parsed line from an EPFO error TXT file."""

    line_number: int
    error_reason: str
    error_category: str
    extracted_uan: str = ""
    aadhaar_last4: str = ""


@dataclass(slots=True)
class ErrorFileSummary:
    """Aggregated summary of a parsed EPFO error TXT file."""

    records: list[ParsedErrorRecord] = field(default_factory=list)
    total_records: int = 0
    processed_count: int = 0
    failed_count: int = 0
    uan_extracted_count: int = 0
    category_counts: dict[str, int] = field(default_factory=dict)


@dataclass(slots=True)
class ErrorAnalysisResult:
    """Outcome of applying Pass 1 UANs or Pass 2 Error Records sheet to UBR Excel."""

    ubr_excel_path: str
    updated_count: int
    aadhaar_mismatch_count: int = 0
    sheet_created: str = ""


@dataclass(slots=True)
class UanRecordInput:
    """One member record read from UBR Excel for getAadhaarInfo validation."""

    row_number: int
    uan: str
    excel_name: str
    excel_dob: str
    excel_gender: str
    aadhaar_no: str = ""
    error_reason: str = ""


@dataclass(slots=True)
class SystemMemberDetails:
    """Parsed system data returned by EPFO getAadhaarInfo."""

    system_name: str = ""
    system_dob: str = ""
    system_gender: str = ""
    aadhaar_masked: str = ""
    aadhaar_status: str = ""
    alert_message: str = ""
    is_verified: bool = False


@dataclass(slots=True)
class UanValidationResult:
    """Side-by-side comparison and validation outcome for one member row."""

    row_number: int
    uan: str
    excel_name: str
    excel_dob: str
    excel_gender: str
    error_reason: str
    system: SystemMemberDetails
    status: ValidationStatus
    highlight: str  # "green", "yellow", or "red"
    remarks: str = ""
    applied_correction: bool = False


@dataclass(slots=True)
class FinalExportRecord:
    """Row written to Final_Validated.xlsx."""

    uan: str
    name: str
    dob: str
    validation_result: ValidationStatus
    remarks: str
    timestamp: str


@dataclass(slots=True)
class SessionTokens:
    """In-memory EPFO session tokens. Never persisted to disk."""

    jsessionid: Optional[str] = None
    hdiv_state: Optional[str] = None
    modify_hdiv_state: Optional[str] = None
    captured_at: Optional[datetime] = None

    @property
    def is_active(self) -> bool:
        """Return True when the minimum required session token is present."""
        return bool(self.jsessionid)


@dataclass(slots=True)
class DashboardState:
    """Live status summary shown on the persistent top dashboard."""

    logged_in: bool = False
    session_status: str = "Not Logged In"
    records_loaded: int = 0
    errors_found: int = 0
    records_validated: int = 0


@dataclass(slots=True)
class FileHistoryEntry:
    """Metadata for a processed file stored in SQLite."""

    file_name: str
    operation: str
    status: str
    record_count: int = 0
    created_at: Optional[datetime] = None
    id: Optional[int] = None


@dataclass(slots=True)
class EpfoConfig:
    """EPFO portal endpoint configuration."""

    base_url: str = "https://unifiedportal-emp.epfindia.gov.in"
    login_url: str = "https://unifiedportal-emp.epfindia.gov.in/epfo/"
    upload_url: str = ""
    error_download_url: str = ""
    get_aadhaar_info_url: str = ""
    login_timeout_seconds: int = 300


@dataclass(slots=True)
class UiConfig:
    """UI theme and typography configuration."""

    theme: str = "office_light"
    font_family: str = "Segoe UI"
    base_font_size_pt: int = 12
    button_font_size_pt: int = 13


@dataclass(slots=True)
class AppSettings:
    """Application settings loaded from config/settings.json."""

    app_name: str = "EPFO Processing Assistant"
    version: str = "0.1.0"
    database_path: str = "data/epfo_assistant.db"
    log_dir: str = "logs"
    downloads_dir: str = "Downloads/ErrorFiles"
    epfo: EpfoConfig = field(default_factory=EpfoConfig)
    ui: UiConfig = field(default_factory=UiConfig)
