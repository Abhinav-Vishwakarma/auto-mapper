"""Reusable accessible UI components and friendly error dialogs."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from epfo_assistant.domain.exceptions import EpfoAssistantError


class PrimaryActionButton(QPushButton):
    """Large, high-contrast primary action button for non-technical users."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("PrimaryButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class SecondaryActionButton(QPushButton):
    """Secondary action button with clear border and comfortable hit area."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("SecondaryButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class StatusIndicatorCard(QFrame):
    """Dashboard metric card with optional green/red status dot."""

    def __init__(
        self,
        title: str,
        initial_value: str = "0",
        show_dot: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("StatusCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(2)

        self._title_label = QLabel(title)
        self._title_label.setObjectName("StatusCardTitle")
        layout.addWidget(self._title_label)

        value_row = QHBoxLayout()
        value_row.setContentsMargins(0, 0, 0, 0)
        value_row.setSpacing(6)

        self._dot_label = QLabel("●")
        self._dot_label.setVisible(show_dot)
        value_row.addWidget(self._dot_label)

        self._value_label = QLabel(initial_value)
        self._value_label.setObjectName("StatusCardValue")
        value_row.addWidget(self._value_label)
        value_row.addStretch()

        layout.addLayout(value_row)
        self.set_indicator(is_ok=False)

    def set_value(self, value: str, *, is_ok: bool | None = None) -> None:
        """Update displayed value and optionally update green/red indicator color."""
        self._value_label.setText(value)
        if is_ok is not None:
            self.set_indicator(is_ok=is_ok)

    def set_indicator(self, *, is_ok: bool) -> None:
        color = "#107C10" if is_ok else "#C50F1F"
        self._dot_label.setStyleSheet(f"color: {color}; font-size: 13pt;")


def show_friendly_error(
    parent: QWidget | None,
    title: str,
    error: Exception | str,
) -> None:
    """Display a plain-language error dialog without technical jargon."""
    if isinstance(error, EpfoAssistantError):
        message = error.user_message
    elif isinstance(error, Exception):
        message = "Something went wrong while completing this step. Please try again."
    else:
        message = error

    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(title)
    box.setText(message)
    box.setStandardButtons(QMessageBox.StandardButton.Ok)
    box.exec()
