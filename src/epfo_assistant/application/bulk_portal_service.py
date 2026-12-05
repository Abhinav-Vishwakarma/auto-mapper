"""Application service for Modules 4 & 5: Portal File Upload & Error File Download."""

from pathlib import Path
from typing import Optional

from epfo_assistant.domain.exceptions import FileValidationError, SessionExpiredError
from epfo_assistant.domain.models import BulkUploadResult, FileHistoryEntry
from epfo_assistant.domain.protocols import (
    EpfoBulkPortalProtocol,
    HistoryRepositoryProtocol,
    LoggerProtocol,
    SessionStoreProtocol,
)


class BulkPortalService:
    """Coordinates EPFO bulk file upload, error download, and activity delete."""

    def __init__(
        self,
        portal_adapter: EpfoBulkPortalProtocol,
        session_store: SessionStoreProtocol,
        history_repo: HistoryRepositoryProtocol,
        logger: LoggerProtocol,
        downloads_dir: str = "Downloads/ErrorFiles",
    ) -> None:
        self._portal = portal_adapter
        self._session = session_store
        self._history = history_repo
        self._logger = logger
        self._downloads_dir = downloads_dir

    def _ensure_session(self) -> None:
        if not self._session.is_active():
            raise SessionExpiredError(detail="No active session in SessionStore.")

    def upload_and_process(self, txt_path: str, auto_delete: bool = True) -> BulkUploadResult:
        self._ensure_session()
        if not txt_path or not Path(txt_path).exists():
            raise FileValidationError(user_message="Please select a valid .txt file to upload.")

        self._logger.info(f"Uploading file to EPFO bulk registration: {Path(txt_path).name}")
        result = self._portal.upload_and_process(
            txt_path=txt_path,
            downloads_dir=self._downloads_dir,
            auto_delete=auto_delete,
        )

        self._history.add_file_history(
            FileHistoryEntry(
                file_name=Path(txt_path).name,
                operation="EPFO_UPLOAD",
                status=result.status.upper(),
                record_count=0,
            )
        )
        self._logger.info(
            f"EPFO upload finished: status={result.status}, deleted_on_portal={result.deleted_on_portal}"
        )
        return result

    def download_latest_error(self, auto_delete: bool = True) -> Optional[str]:
        self._ensure_session()
        path = self._portal.download_latest_error_file(
            downloads_dir=self._downloads_dir,
            auto_delete=auto_delete,
        )
        if path:
            self._history.add_file_history(
                FileHistoryEntry(
                    file_name=Path(path).name,
                    operation="ERROR_DOWNLOAD",
                    status="SUCCESS",
                    record_count=0,
                )
            )
            self._logger.info(f"Downloaded EPFO error file: {Path(path).name}")
        return path

    def list_downloaded_error_files(self) -> list[str]:
        folder = Path(self._downloads_dir)
        if not folder.exists():
            return []
        files = sorted(folder.glob("*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
        return [str(f) for f in files]
