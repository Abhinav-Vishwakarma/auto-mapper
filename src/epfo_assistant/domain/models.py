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
