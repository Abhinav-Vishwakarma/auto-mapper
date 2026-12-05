"""Module 1: Interactive EPFO Portal Login tab."""

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from epfo_assistant.application.login_service import LoginService
from epfo_assistant.ui.widgets.common import (
    PrimaryActionButton,
    SecondaryActionButton,
    show_friendly_error,
)


class _LoginWorker(QObject):
    """Runs blocking Playwright login flow off the Qt UI thread."""

    succeeded = Signal()
    failed = Signal(object)

    def __init__(self, login_service: LoginService) -> None:
        super().__init__()
        self._login_service = login_service

    def run(self) -> None:
        try:
            self._login_service.login()
            self.succeeded.emit()
        except Exception as exc:
            self.failed.emit(exc)


class LoginTab(QWidget):
    """Tab 1: Guides the operator through manual Captcha/OTP login."""

    session_changed = Signal()

    def __init__(self, login_service: LoginService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._login_service = login_service
        self._thread: QThread | None = None
        self._worker: _LoginWorker | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(16)

        card = QFrame()
        card.setObjectName("ContentCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        heading = QLabel("Step 1: Login to EPFO Portal")
        heading.setObjectName("PageHeading")
        layout.addWidget(heading)

        instructions = QLabel(
            "1. Click the Login button below to open the EPFO Employer Portal.\n"
            "2. Enter your Username, Password, Captcha, and OTP in the browser window.\n"
            "3. Wait here — this screen will automatically show 'Login Successful' once you are signed in."
        )
        instructions.setObjectName("PageSubtitle")
        instructions.setWordWrap(True)
        layout.addWidget(instructions)

        self.status_banner = QLabel("Status: Not Logged In")
        self.status_banner.setStyleSheet(
            "background-color: #FAF9F8; border: 1px solid #EDEBE9; "
            "border-radius: 6px; padding: 12px 16px; font-size: 13pt; font-weight: 600;"
        )
        layout.addWidget(self.status_banner)

        button_row = QHBoxLayout()
        button_row.setSpacing(12)

        self.login_button = PrimaryActionButton("Login")
        self.login_button.clicked.connect(self._on_login_clicked)
        button_row.addWidget(self.login_button)

        self.logout_button = SecondaryActionButton("Logout / Clear Session")
        self.logout_button.clicked.connect(self._on_logout_clicked)
        self.logout_button.setEnabled(False)
        button_row.addWidget(self.logout_button)

        button_row.addStretch()
        layout.addLayout(button_row)
        layout.addStretch()

        outer.addWidget(card)
        self._sync_status()

    def _on_login_clicked(self) -> None:
        self.login_button.setEnabled(False)
        self.logout_button.setEnabled(False)
        self.status_banner.setText("Status: Waiting for login in browser window...")
        self.status_banner.setStyleSheet(
            "background-color: #FFF4CE; border: 1px solid #F7E19C; color: #5C4300; "
            "border-radius: 6px; padding: 12px 16px; font-size: 13pt; font-weight: 600;"
        )

        self._thread = QThread(self)
        self._worker = _LoginWorker(self._login_service)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.succeeded.connect(self._on_login_succeeded)
        self._worker.failed.connect(self._on_login_failed)
        self._worker.succeeded.connect(self._thread.quit)
        self._worker.failed.connect(self._thread.quit)
        self._thread.finished.connect(self._cleanup_thread)
        self._thread.start()

    def _on_login_succeeded(self) -> None:
        self._sync_status()
        self.session_changed.emit()

    def _on_login_failed(self, exc: Exception) -> None:
        self._sync_status()
        self.session_changed.emit()
        show_friendly_error(self, "Login Not Completed", exc)

    def _on_logout_clicked(self) -> None:
        self._login_service.logout()
        self._sync_status()
        self.session_changed.emit()

    def _cleanup_thread(self) -> None:
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None
        if self._thread is not None:
            self._thread.deleteLater()
            self._thread = None

    def _sync_status(self) -> None:
        logged_in = self._login_service.is_logged_in()
        if logged_in:
            self.status_banner.setText("Login Successful — Session Active")
            self.status_banner.setStyleSheet(
                "background-color: #DFF6DD; border: 1px solid #107C10; color: #107C10; "
                "border-radius: 6px; padding: 12px 16px; font-size: 13pt; font-weight: 700;"
            )
            self.login_button.setEnabled(False)
            self.logout_button.setEnabled(True)
        else:
            self.status_banner.setText("Status: Not Logged In")
            self.status_banner.setStyleSheet(
                "background-color: #FAF9F8; border: 1px solid #EDEBE9; color: #201F1E; "
                "border-radius: 6px; padding: 12px 16px; font-size: 13pt; font-weight: 600;"
            )
            self.login_button.setEnabled(True)
            self.logout_button.setEnabled(False)
