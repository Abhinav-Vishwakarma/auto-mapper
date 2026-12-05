"""Playwright adapter for EPFO bulkMemberRegistration upload, error download, and delete."""

import time
from pathlib import Path
from typing import Optional

from playwright.sync_api import Error as PlaywrightError, Page

from epfo_assistant.domain.exceptions import (
    EpfoAssistantError,
    FileValidationError,
    NetworkRecoveryError,
    SessionExpiredError,
)
from epfo_assistant.domain.models import BulkUploadResult
from epfo_assistant.infrastructure.epfo.playwright_login import (
    PlaywrightLoginAdapter,
    is_post_login_html,
)


class PlaywrightBulkPortalAdapter:
    """Automates upload, error download, and activity delete using the active login browser."""

    def __init__(self, login_adapter: PlaywrightLoginAdapter) -> None:
        self._login_adapter = login_adapter

    def _require_page(self) -> Page:
        page = self._login_adapter.active_page
        if page is None or page.is_closed():
            raise SessionExpiredError(detail="Playwright browser is not open.")
        html = page.content()
        if not is_post_login_html(html) and "bulkMemberRegistration" not in page.url:
            raise SessionExpiredError(detail="Portal session appears logged out.")
        return page

    def _navigate_to_bulk_registration(self, page: Page) -> None:
        if "bulkMemberRegistration" in page.url and page.locator("#bulkRegistrationFile").count() > 0:
            return
        try:
            member_menu = page.locator("a.nav-link:has-text('Member')").first
            if member_menu.count() > 0:
                member_menu.click()
            bulk_link = page.locator("a[href*='bulkMemberRegistration']").first
            if bulk_link.count() == 0:
                raise SessionExpiredError(detail="Bulk registration menu link not found.")
            bulk_link.click()
            page.wait_for_selector("#bulkRegistrationFile", timeout=30_000)
        except SessionExpiredError:
            raise
        except PlaywrightError as exc:
            raise NetworkRecoveryError(
                user_message="Could not open the Bulk Registration page on EPFO. Please check your connection.",
                detail=str(exc),
            ) from exc

    def _download_from_first_row(
        self,
        page: Page,
        downloads_dir: str,
        auto_delete: bool,
    ) -> tuple[Optional[str], bool]:
        first_row = page.locator("#viewMemRegDetBulk tbody tr:not(.jqgfirstrow)").first
        if first_row.count() == 0:
            return None, False

        error_path: Optional[str] = None
        dl_link = first_row.locator("a.js-open-file, a[title*='Download']").first
        if dl_link.count() > 0:
            dest_dir = Path(downloads_dir)
            dest_dir.mkdir(parents=True, exist_ok=True)
            with page.expect_download(timeout=30_000) as dl_info:
                dl_link.click()
            download = dl_info.value
            filename = download.suggested_filename or f"error_{int(time.time())}.txt"
            target_file = dest_dir / filename
            download.save_as(str(target_file))
            error_path = str(target_file)

        deleted = False
        if auto_delete:
            del_link = first_row.locator("a.js-delete-activity, a[title*='Delete']").first
            if del_link.count() > 0:
                page.once("dialog", lambda dialog: dialog.accept())
                del_link.click()
                page.wait_for_timeout(1000)
                deleted = True

        return error_path, deleted

    def upload_and_process(
        self,
        txt_path: str,
        downloads_dir: str,
        auto_delete: bool = True,
        timeout_seconds: int = 120,
    ) -> BulkUploadResult:
        return self._login_adapter.run_on_playwright_thread(
            lambda: self._upload_and_process_impl(txt_path, downloads_dir, auto_delete, timeout_seconds)
        )

    def _upload_and_process_impl(
        self,
        txt_path: str,
        downloads_dir: str,
        auto_delete: bool = True,
        timeout_seconds: int = 120,
    ) -> BulkUploadResult:
        src = Path(txt_path)
        if not src.exists():
            raise FileValidationError(user_message=f"Upload file not found: {src.name}")

        page = self._require_page()
        self._navigate_to_bulk_registration(page)

        try:
            page.set_input_files("#bulkRegistrationFile", str(src.resolve()))
            if not page.is_checked("#aadhaarConsent"):
                page.check("#aadhaarConsent")
            page.click("#btnSubmit")
            page.wait_for_load_state("domcontentloaded", timeout=30_000)

            deadline = time.monotonic() + max(30, timeout_seconds)
            while time.monotonic() < deadline:
                if not is_post_login_html(page.content()) and "bulkMemberRegistration" not in page.url:
                    raise SessionExpiredError(detail="Redirected away from bulk registration.")

                first_row = page.locator("#viewMemRegDetBulk tbody tr:not(.jqgfirstrow)").first
                if first_row.count() > 0:
                    row_text = (first_row.inner_text() or "").strip()
                    low = row_text.lower()
                    if "process completed with validation errors" in low:
                        err_path, deleted = self._download_from_first_row(page, downloads_dir, auto_delete)
                        return BulkUploadResult(
                            status="completed_with_errors",
                            message="Upload finished with validation errors. Error file downloaded.",
                            error_file_path=err_path,
                            deleted_on_portal=deleted,
                        )
                    if "process completed" in low:
                        _, deleted = self._download_from_first_row(page, downloads_dir, auto_delete)
                        return BulkUploadResult(
                            status="completed",
                            message="Upload processed successfully with no validation errors.",
                            error_file_path=None,
                            deleted_on_portal=deleted,
                        )
                    if "processing failed" in low:
                        _, deleted = self._download_from_first_row(page, downloads_dir, auto_delete)
                        return BulkUploadResult(
                            status="failed",
                            message="EPFO portal reported 'Processing failed' for this file.",
                            error_file_path=None,
                            deleted_on_portal=deleted,
                        )

                time.sleep(2.0)

            raise EpfoAssistantError(
                user_message="File was submitted, but processing took longer than expected. Please check the portal table."
            )
        except (SessionExpiredError, FileValidationError, EpfoAssistantError):
            raise
        except PlaywrightError as exc:
            raise NetworkRecoveryError(
                user_message="A network or browser error occurred while uploading to EPFO. Please try again.",
                detail=str(exc),
            ) from exc

    def download_latest_error_file(
        self,
        downloads_dir: str,
        auto_delete: bool = True,
    ) -> Optional[str]:
        return self._login_adapter.run_on_playwright_thread(
            lambda: self._download_latest_error_impl(downloads_dir, auto_delete)
        )

    def _download_latest_error_impl(
        self,
        downloads_dir: str,
        auto_delete: bool = True,
    ) -> Optional[str]:
        page = self._require_page()
        self._navigate_to_bulk_registration(page)
        try:
            err_path, _ = self._download_from_first_row(page, downloads_dir, auto_delete)
            return err_path
        except PlaywrightError as exc:
            raise NetworkRecoveryError(
                user_message="Could not download the error file from EPFO. Please try again.",
                detail=str(exc),
            ) from exc
