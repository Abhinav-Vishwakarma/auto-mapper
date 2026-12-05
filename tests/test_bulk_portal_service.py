"""Tests for Phase 6 EPFO Bulk Upload, Error Download, and Portal Delete."""

from datetime import datetime
from typing import Optional

import pytest

from epfo_assistant.application.bulk_portal_service import BulkPortalService
from epfo_assistant.domain.exceptions import SessionExpiredError
from epfo_assistant.domain.models import BulkUploadResult, SessionTokens
from epfo_assistant.infrastructure.database.sqlite_repository import SqliteHistoryRepository
from epfo_assistant.infrastructure.logging.masked_logger import MaskedLogger
from epfo_assistant.infrastructure.security.session_store import InMemorySessionStore
from epfo_assistant.ui.tabs.download_errors_tab import DownloadErrorsTab
from epfo_assistant.ui.tabs.upload_file_tab import UploadFileTab


class _FakeBulkPortalAdapter:
    def __init__(self) -> None:
        self.uploaded_path = ""
        self.auto_delete_used = False

    def upload_and_process(
        self,
        txt_path: str,
        downloads_dir: str,
        auto_delete: bool = True,
        timeout_seconds: int = 120,
    ) -> BulkUploadResult:
        self.uploaded_path = txt_path
        self.auto_delete_used = auto_delete
        return BulkUploadResult(
            status="completed_with_errors",
            message="Upload finished with validation errors. Error file downloaded.",
            error_file_path=f"{downloads_dir}/error_123.txt",
            deleted_on_portal=auto_delete,
        )

    def download_latest_error_file(
        self,
        downloads_dir: str,
        auto_delete: bool = True,
    ) -> Optional[str]:
        return f"{downloads_dir}/error_manual.txt"


def test_bulk_portal_requires_active_session(tmp_path) -> None:
    store = InMemorySessionStore()
    service = BulkPortalService(
        portal_adapter=_FakeBulkPortalAdapter(),
        session_store=store,
        history_repo=SqliteHistoryRepository(db_path=tmp_path / "test.db"),
        logger=MaskedLogger(log_dir=tmp_path, name="test_bulk_no_sess"),
        downloads_dir=str(tmp_path / "ErrorFiles"),
    )
    txt_file = tmp_path / "UBR20261205.txt"
    txt_file.write_text("102010484690#~#Test", encoding="utf-8")

    with pytest.raises(SessionExpiredError) as exc_info:
        service.upload_and_process(str(txt_file))
    assert "Session expired" in exc_info.value.user_message


def test_bulk_portal_upload_download_and_delete(tmp_path) -> None:
    store = InMemorySessionStore()
    store.set_tokens(SessionTokens(jsessionid="ACTIVE_TOK", captured_at=datetime.now()))
    adapter = _FakeBulkPortalAdapter()
    service = BulkPortalService(
        portal_adapter=adapter,
        session_store=store,
        history_repo=SqliteHistoryRepository(db_path=tmp_path / "test2.db"),
        logger=MaskedLogger(log_dir=tmp_path, name="test_bulk_ok"),
        downloads_dir=str(tmp_path / "ErrorFiles"),
    )
    txt_file = tmp_path / "UBR20261205.txt"
    txt_file.write_text("102010484690#~#Test", encoding="utf-8")

    result = service.upload_and_process(str(txt_file), auto_delete=True)
    assert result.status == "completed_with_errors"
    assert result.deleted_on_portal is True
    assert result.error_file_path is not None
    assert adapter.auto_delete_used is True


def test_upload_and_download_tabs_ui_smoke(qtbot, tmp_path) -> None:
    store = InMemorySessionStore()
    service = BulkPortalService(
        portal_adapter=_FakeBulkPortalAdapter(),
        session_store=store,
        history_repo=SqliteHistoryRepository(db_path=tmp_path / "ui.db"),
        logger=MaskedLogger(log_dir=tmp_path, name="test_bulk_ui"),
        downloads_dir=str(tmp_path / "ErrorFiles"),
    )
    up_tab = UploadFileTab(service=service)
    dl_tab = DownloadErrorsTab(service=service)
    qtbot.addWidget(up_tab)
    qtbot.addWidget(dl_tab)

    assert up_tab.upload_btn.text() == "Upload && Process"
    assert up_tab.auto_delete_checkbox.isChecked() is True
    assert dl_tab.download_btn.text() == "Download Latest Error File"
