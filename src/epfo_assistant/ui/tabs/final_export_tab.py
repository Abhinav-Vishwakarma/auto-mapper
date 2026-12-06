"""Module 11: Final Export tab generating Final_Validated.xlsx."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from epfo_assistant.application.uan_validation_service import UanValidationService
from epfo_assistant.domain.models import UanValidationResult, ValidationStatus
from epfo_assistant.ui.widgets.common import (
    PrimaryActionButton,
    SecondaryActionButton,
    show_friendly_error,
)


class FinalExportTab(QWidget):
    """Tab 8: Exports Final_Validated.xlsx and offers final TXT regeneration."""

    regenerate_txt_requested = Signal()

    def __init__(self, service: UanValidationService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._service = service
        self._results: list[UanValidationResult] = []
        self._ubr_path = ""

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setObjectName("ContentCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        heading = QLabel("Step 8: Final Export")
        heading.setObjectName("PageHeading")
        layout.addWidget(heading)

        subtitle = QLabel(
            "Export your validated and corrected member records into Final_Validated.xlsx "
            "(UAN, Name, DOB, Validation Result, Remarks, Timestamp)."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        self.summary_label = QLabel("No validated records loaded yet. Complete Step 7 first.")
        self.summary_label.setStyleSheet(
            "background-color: #FAF9F8; border: 1px solid #EDEBE9; "
            "border-radius: 6px; padding: 14px 18px; font-size: 12pt; font-weight: 600;"
        )
        layout.addWidget(self.summary_label)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)

        self.export_btn = PrimaryActionButton("Export Final_Validated.xlsx")
        self.export_btn.clicked.connect(self._on_export_clicked)
        btn_row.addWidget(self.export_btn)

        self.regen_txt_btn = SecondaryActionButton("Regenerate Final #~# TXT from UBR →")
        self.regen_txt_btn.clicked.connect(self.regenerate_txt_requested.emit)
        btn_row.addWidget(self.regen_txt_btn)

        btn_row.addStretch()
        layout.addLayout(btn_row)
        layout.addStretch()
        outer.addWidget(card)

    def set_results(self, results: list[UanValidationResult], ubr_path: str = "") -> None:
        self._results = list(results)
        if ubr_path:
            self._ubr_path = ubr_path
        ready = sum(1 for r in self._results if r.status == ValidationStatus.READY)
        review = sum(1 for r in self._results if r.status == ValidationStatus.REQUIRES_REVIEW)
        failed = sum(1 for r in self._results if r.status == ValidationStatus.FAILED)
        self.summary_label.setText(
            f"Total Records: {len(self._results)}   |   READY: {ready}   |   "
            f"REQUIRES REVIEW: {review}   |   FAILED: {failed}"
        )

    def _on_export_clicked(self) -> None:
        if not self._results:
            show_friendly_error(
                self, "No Records", "Please run Step 7 (UAN Validation) before exporting."
            )
            return

        default_dir = str(Path(self._ubr_path).parent / "Final_Validated.xlsx") if self._ubr_path else "Final_Validated.xlsx"
        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Final Validated Excel",
            default_dir,
            "Excel Files (*.xlsx)",
        )
        if not save_path:
            return

        try:
            out = self._service.export_final_validated(save_path, self._results)
            QMessageBox.information(
                self,
                "Export Successful",
                f"Exported {len(self._results)} record(s) to:\n{Path(out).name}",
            )
        except Exception as exc:
            show_friendly_error(self, "Export Failed", exc)
