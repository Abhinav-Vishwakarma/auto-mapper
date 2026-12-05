"""Persistent top Dashboard bar with green/red operational indicators."""

from PySide6.QtWidgets import QFrame, QHBoxLayout, QWidget

from epfo_assistant.domain.models import DashboardState
from epfo_assistant.ui.widgets.common import StatusIndicatorCard


class DashboardBar(QFrame):
    """Top status strip displaying login, session, and record metrics."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("DashboardBar")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(12)

        self.logged_in_card = StatusIndicatorCard("Logged In", "No", show_dot=True)
        self.session_card = StatusIndicatorCard("Session Status", "Not Logged In", show_dot=True)
        self.records_loaded_card = StatusIndicatorCard("Records Loaded", "0")
        self.errors_found_card = StatusIndicatorCard("Errors Found", "0", show_dot=True)
        self.records_validated_card = StatusIndicatorCard("Records Validated", "0")

        for card in (
            self.logged_in_card,
            self.session_card,
            self.records_loaded_card,
            self.errors_found_card,
            self.records_validated_card,
        ):
            layout.addWidget(card)

        self.errors_found_card.set_indicator(is_ok=True)

    def update_state(self, state: DashboardState) -> None:
        """Refresh all dashboard cards from a DashboardState snapshot."""
        self.logged_in_card.set_value(
            "Yes" if state.logged_in else "No",
            is_ok=state.logged_in,
        )
        self.session_card.set_value(
            state.session_status,
            is_ok=state.logged_in,
        )
        self.records_loaded_card.set_value(str(state.records_loaded))
        self.errors_found_card.set_value(
            str(state.errors_found),
            is_ok=(state.errors_found == 0),
        )
        self.records_validated_card.set_value(str(state.records_validated))
