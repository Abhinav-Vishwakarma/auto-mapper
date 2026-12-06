"""Playwright adapter for validating UANs via EPFO Register Individual (getAadhaarInfo)."""

from playwright.sync_api import Error as PlaywrightError, Page

from epfo_assistant.domain.exceptions import (
    EpfoAssistantError,
    NetworkRecoveryError,
    SessionExpiredError,
)
from epfo_assistant.domain.models import SystemMemberDetails, UanRecordInput
from epfo_assistant.infrastructure.epfo.aadhaar_info_parser import parse_aadhaar_info_html
from epfo_assistant.infrastructure.epfo.playwright_login import (
    PlaywrightLoginAdapter,
    is_post_login_html,
)


class EpfoValidationAdapter:
    """Reuses the single open Playwright browser context to query getAadhaarInfo."""

    def __init__(self, login_adapter: PlaywrightLoginAdapter) -> None:
        self._login_adapter = login_adapter

    def _require_page(self) -> Page:
        page = self._login_adapter.active_page
        if page is None or page.is_closed():
            raise SessionExpiredError(detail="Playwright browser is not open.")
        html = page.content()
        if not is_post_login_html(html) and "viewRegistraton" not in page.url:
            raise SessionExpiredError(detail="Portal session appears logged out.")
        return page

    def _ensure_individual_registration_page(self, page: Page) -> None:
        if "viewRegistraton" in page.url and page.locator("#uan").count() > 0:
            return
        try:
            member_menu = page.locator("a.nav-link:has-text('Member')").first
            if member_menu.count() > 0:
                member_menu.click()
            reg_link = page.locator("a[href*='viewRegistraton']").first
            if reg_link.count() == 0:
                raise SessionExpiredError(detail="Register Individual menu link not found.")
            reg_link.click()
            page.wait_for_selector("#previousEmployementYes, #uan", timeout=30_000)
        except SessionExpiredError:
            raise
        except PlaywrightError as exc:
            raise NetworkRecoveryError(
                user_message="Could not open the Register Individual page on EPFO. Please check your connection.",
                detail=str(exc),
            ) from exc

    def validate_record(self, record: UanRecordInput) -> SystemMemberDetails:
        return self._login_adapter.run_on_playwright_thread(
            lambda: self._validate_record_impl(record)
        )

    def _validate_record_impl(self, record: UanRecordInput) -> SystemMemberDetails:
        page = self._require_page()
        self._ensure_individual_registration_page(page)

        try:
            # Set Previous Employment/UAN = Yes (#previousEmployementYes) so UAN/Aadhaar/Name/DOB appear
            prev_yes = page.locator("#previousEmployementYes, input[name='isPreviousEmployee'][value='Y']").first
            if prev_yes.count() > 0 and not prev_yes.is_checked():
                prev_yes.click()
                page.wait_for_selector("#uan", state="visible", timeout=10_000)

            page.fill("#uan", record.uan)
            page.fill("#aadharVerify", record.aadhaar_no)
            page.fill("#nameVerify", record.excel_name)
            page.fill("#dobVerify", record.excel_dob)

            consent = page.locator("#aadhaarConsentChkBox, #aadhaarConsent").first
            if consent.count() > 0 and not consent.is_checked():
                consent.check()

            verify_btn = page.locator(".btn-verify").first
            if verify_btn.count() == 0:
                raise EpfoAssistantError(
                    user_message="Could not find the Verify button on the EPFO page."
                )

            with page.expect_response(
                lambda resp: "getAadhaarInfo" in resp.url, timeout=30_000
            ) as resp_info:
                verify_btn.click()

            response = resp_info.value
            if response.status in (401, 403):
                raise SessionExpiredError(detail=f"HTTP {response.status} from getAadhaarInfo")
            html = response.text()
            if "var logoutUrl" not in html and "login" in response.url.lower():
                raise SessionExpiredError(detail="Redirected to login page.")

            # Dismiss modal if open so the next record can be entered cleanly
            ok_btn = page.locator("#showMemberInfoButton, .modal .btn-close, .modal button:has-text('Ok')").first
            if ok_btn.count() > 0:
                try:
                    ok_btn.click(timeout=2_000)
                except Exception:
                    pass

            return parse_aadhaar_info_html(html)
        except (SessionExpiredError, EpfoAssistantError):
            raise
        except PlaywrightError as exc:
            raise NetworkRecoveryError(
                user_message="A network error occurred while checking UAN details on EPFO. Please try again.",
                detail=str(exc),
            ) from exc
