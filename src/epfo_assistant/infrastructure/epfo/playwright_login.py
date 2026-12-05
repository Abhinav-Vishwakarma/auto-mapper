"""Playwright adapter for interactive EPFO login and in-memory session capture."""

import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, Callable, Optional, TypeVar

from playwright.sync_api import (
    Browser,
    BrowserContext,
    Error as PlaywrightError,
    Page,
    Playwright,
    sync_playwright,
)

_T = TypeVar("_T")

from epfo_assistant.domain.exceptions import EpfoAssistantError, NetworkRecoveryError
from epfo_assistant.domain.models import SessionTokens

_HDIV_PARAM_RE = re.compile(r"_HDIV_STATE_=([A-Za-z0-9\-]+)")
_HDIV_INPUT_RE = re.compile(
    r'name=["\']_HDIV_STATE_["\'][^>]*value=["\']([A-Za-z0-9\-]+)["\']',
    re.IGNORECASE,
)
_MODIFY_HDIV_RE = re.compile(
    r'MODIFY_HDIV_STATE["\']?\s*[:=]\s*["\']?([A-Za-z0-9\-]+)',
    re.IGNORECASE,
)


def is_post_login_html(html: str) -> bool:
    """Return True if the page HTML shows authenticated EPFO home indicators."""
    return (
        "var logoutUrl" in html
        or "var validateSessionUrl" in html
        or "header-username-color" in html
    )


def extract_hdiv_tokens_from_html(html: str) -> tuple[Optional[str], Optional[str]]:
    """Extract (_HDIV_STATE_, MODIFY_HDIV_STATE) from EPFO portal HTML."""
    hdiv_state: Optional[str] = None
    modify_hdiv_state: Optional[str] = None

    input_match = _HDIV_INPUT_RE.search(html)
    if input_match:
        hdiv_state = input_match.group(1)
    else:
        param_match = _HDIV_PARAM_RE.search(html)
        if param_match:
            hdiv_state = param_match.group(1)

    modify_match = _MODIFY_HDIV_RE.search(html)
    if modify_match:
        modify_hdiv_state = modify_match.group(1)

    return hdiv_state, modify_hdiv_state


class PlaywrightLoginAdapter:
    """Launches visible Chromium for manual Captcha/OTP login and keeps context alive."""

    def __init__(self) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="epfo_playwright")
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None

    def run_on_playwright_thread(self, fn: Callable[[], _T]) -> _T:
        """Execute all Playwright sync API calls on the single dedicated browser thread."""
        return self._executor.submit(fn).result()

    @property
    def active_page(self) -> Optional[Page]:
        """Expose the active Playwright page for downstream portal modules."""
        return self._page

    @property
    def active_context(self) -> Optional[BrowserContext]:
        """Expose the active Playwright context for downstream portal modules."""
        return self._context

    def is_browser_open(self) -> bool:
        """Return True if the browser and page are currently open."""
        return bool(self._browser and self._page)

    def launch_and_wait_for_login(
        self,
        login_url: str,
        timeout_seconds: int = 300,
    ) -> SessionTokens:
        """Open EPFO portal visibly, wait for user login, and capture session tokens."""
        return self.run_on_playwright_thread(
            lambda: self._launch_and_wait_impl(login_url, timeout_seconds)
        )

    def _launch_and_wait_impl(
        self,
        login_url: str,
        timeout_seconds: int = 300,
    ) -> SessionTokens:
        self._close_impl()
        try:
            self._playwright = sync_playwright().start()
            self._browser = self._playwright.chromium.launch(headless=False)
            self._context = self._browser.new_context()
            self._page = self._context.new_page()
            self._page.goto(login_url, wait_until="domcontentloaded", timeout=60_000)

            deadline = time.monotonic() + max(30, timeout_seconds)
            while time.monotonic() < deadline:
                if self._page.is_closed() or not self._browser.is_connected():
                    self._close_impl()
                    raise EpfoAssistantError(
                        user_message="Browser was closed before login completed. Please click Login to try again."
                    )

                html = self._page.content()
                if is_post_login_html(html):
                    return self._capture_tokens(html)

                time.sleep(0.5)

            self._close_impl()
            raise EpfoAssistantError(
                user_message="Login timed out. Please click Login and complete Captcha and OTP within 5 minutes."
            )
        except EpfoAssistantError:
            raise
        except PlaywrightError as exc:
            self._close_impl()
            raise NetworkRecoveryError(
                user_message="Unable to open the EPFO portal. Please check your internet connection and try again.",
                detail=str(exc),
            ) from exc

    def _capture_tokens(self, html: str) -> SessionTokens:
        if not self._context:
            raise EpfoAssistantError(
                user_message="Login session could not be captured. Please try again."
            )

        cookies: list[dict[str, Any]] = self._context.cookies()
        cookie_map = {str(c.get("name", "")).upper(): str(c.get("value", "")) for c in cookies}

        jsessionid = cookie_map.get("JSESSIONID")
        hdiv_from_html, modify_from_html = extract_hdiv_tokens_from_html(html)

        hdiv_state = cookie_map.get("HDIV_STATE") or cookie_map.get("_HDIV_STATE_") or hdiv_from_html
        modify_hdiv_state = cookie_map.get("MODIFY_HDIV_STATE") or modify_from_html

        if not jsessionid:
            raise EpfoAssistantError(
                user_message="Login completed, but session cookie was not found. Please try logging in again."
            )

        return SessionTokens(
            jsessionid=jsessionid,
            hdiv_state=hdiv_state,
            modify_hdiv_state=modify_hdiv_state,
            captured_at=datetime.now(),
        )

    def close(self) -> None:
        """Close the Playwright browser on its dedicated thread."""
        if self._playwright is None and self._browser is None:
            return
        try:
            self.run_on_playwright_thread(self._close_impl)
        except Exception:
            self._close_impl()

    def _close_impl(self) -> None:
        """Close the Playwright browser and release resources."""
        for obj in (self._page, self._context, self._browser):
            if obj is not None:
                try:
                    obj.close()
                except Exception:
                    pass
        if self._playwright is not None:
            try:
                self._playwright.stop()
            except Exception:
                pass
        self._page = None
        self._context = None
        self._browser = None
        self._playwright = None
