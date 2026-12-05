"""Modular base/placeholder tab widget for workflow steps."""

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from epfo_assistant.ui.widgets.common import PrimaryActionButton


class WorkflowTabShell(QWidget):
    """Clean, accessible container for an individual EPFO workflow step."""

    def __init__(
        self,
        title: str,
        description: str,
        action_label: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(16)

        card = QFrame()
        card.setObjectName("ContentCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 24, 24, 24)
        card_layout.setSpacing(14)

        heading = QLabel(title)
        heading.setObjectName("PageHeading")
        card_layout.addWidget(heading)

        subtitle = QLabel(description)
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        card_layout.addWidget(subtitle)

        action_row = QHBoxLayout()
        self.primary_button = PrimaryActionButton(action_label)
        action_row.addWidget(self.primary_button)
        action_row.addStretch()
        card_layout.addLayout(action_row)

        card_layout.addStretch()
        outer.addWidget(card)
