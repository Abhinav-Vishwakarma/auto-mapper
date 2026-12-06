"""Adapter for parsing EPFO error TXT files and updating UBR Excel workbooks."""

import re
from pathlib import Path
from typing import Optional
from zipfile import BadZipFile

import openpyxl
from openpyxl.styles import Font
from openpyxl.utils.exceptions import InvalidFileException

from epfo_assistant.domain.exceptions import FileValidationError
from epfo_assistant.domain.models import ErrorFileSummary, ParsedErrorRecord

_LINE_RE = re.compile(r"^Line No:\s*(\d+)\s*(.+)$", re.IGNORECASE)
_UAN_RE = re.compile(r"mapped with UAN\s+(\d{12})", re.IGNORECASE)
_AADHAAR_LAST4_RE = re.compile(r"AADHAAR\s+X+\s+X+\s+(\d{4})", re.IGNORECASE)
_FOOTER_RE = re.compile(
    r"Total records\s*:\s*(\d+)\s*,\s*Record'?s processed\s*:\s*(\d+)\s*,\s*Record'?s failed\s*:\s*(\d+)",
    re.IGNORECASE,
)


def _categorize_error(reason: str, extracted_uan: str) -> str:
    low = reason.lower()
    if extracted_uan:
        return "UAN Already Mapped"
    if "valid aadhaar" in low:
        return "Invalid Aadhaar"
    if "name mismatch" in low:
        return "Name Mismatch"
    if "dob mismatch" in low:
        return "DOB Mismatch"
    if "already active" in low:
        return "Already Active"
    if "multiple uan" in low:
        return "Multiple UANs"
    if "umang" in low or "not allowed" in low:
        return "UMANG Required"
    return "Other"


class ErrorAnalysisAdapter:
    """Parses EPFO error TXT files and updates UBR<YYYYMMDD>.xlsx."""

    def parse_error_txt(self, error_txt_path: str) -> ErrorFileSummary:
        path = Path(error_txt_path)
        if not path.exists():
            raise FileValidationError(user_message=f"Error file not found: {path.name}")

        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise FileValidationError(
                user_message=f"Could not read error file '{path.name}'.",
                detail=str(exc),
            ) from exc

        records: list[ParsedErrorRecord] = []
        category_counts: dict[str, int] = {}
        uan_count = 0
        total_records = 0
        processed_count = 0
        failed_count = 0

        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue

            footer_m = _FOOTER_RE.search(line)
            if footer_m:
                total_records = int(footer_m.group(1))
                processed_count = int(footer_m.group(2))
                failed_count = int(footer_m.group(3))
                continue

            line_m = _LINE_RE.match(line)
            if not line_m:
                continue

            line_no = int(line_m.group(1))
            raw_msg = line_m.group(2).strip().strip(",").strip()

            uan_m = _UAN_RE.search(raw_msg)
            extracted_uan = uan_m.group(1) if uan_m else ""
            if extracted_uan:
                uan_count += 1

            aadhaar_m = _AADHAAR_LAST4_RE.search(raw_msg)
            aadhaar_last4 = aadhaar_m.group(1) if aadhaar_m else ""

            category = _categorize_error(raw_msg, extracted_uan)
            category_counts[category] = category_counts.get(category, 0) + 1

            records.append(
                ParsedErrorRecord(
                    line_number=line_no,
                    error_reason=raw_msg,
                    error_category=category,
                    extracted_uan=extracted_uan,
                    aadhaar_last4=aadhaar_last4,
                )
            )

        if failed_count == 0 and records:
            failed_count = len(records)

        return ErrorFileSummary(
            records=records,
            total_records=total_records,
            processed_count=processed_count,
            failed_count=failed_count,
            uan_extracted_count=uan_count,
            category_counts=category_counts,
        )

    def _open_wb(self, file_path: str) -> openpyxl.Workbook:
        path = Path(file_path)
        if not path.exists():
            raise FileValidationError(user_message=f"UBR Excel file not found: {path.name}")
        try:
            return openpyxl.load_workbook(path)
        except (InvalidFileException, BadZipFile, OSError, ValueError) as exc:
            raise FileValidationError(
                user_message=f"Could not open '{path.name}'. Please check it is a valid .xlsx file.",
                detail=str(exc),
            ) from exc

    @staticmethod
    def _find_col(headers: list[str], candidates: tuple[str, ...]) -> Optional[int]:
        for idx, h in enumerate(headers, start=1):
            if h.strip().lower() in candidates:
                return idx
        return None

    def update_uans_in_ubr(
        self,
        ubr_excel_path: str,
        sheet_name: str,
        header_row: int,
        records: list[ParsedErrorRecord],
    ) -> tuple[int, int]:
        """Write extracted 12-digit UANs into UBR Excel at (header_row + line_number)."""
        wb = self._open_wb(ubr_excel_path)
        try:
            if sheet_name not in wb.sheetnames:
                raise FileValidationError(user_message=f"Sheet '{sheet_name}' not found in UBR Excel.")
            ws = wb[sheet_name]
            headers = [str(ws.cell(row=header_row, column=c).value or "").strip() for c in range(1, ws.max_column + 1)]

            uan_col = self._find_col(headers, ("uan", "uan no"))
            if uan_col is None:
                raise FileValidationError(user_message="Could not find a 'UAN' column in the UBR Excel sheet.")
            aadhaar_col = self._find_col(headers, ("aadhaarno", "aadhaar", "aadhar card", "aadhaar no"))

            updated = 0
            mismatches = 0
            for rec in records:
                if not rec.extracted_uan:
                    continue
                target_row = header_row + rec.line_number
                if target_row > ws.max_row:
                    continue

                if aadhaar_col is not None and rec.aadhaar_last4:
                    cell_aadhaar = str(ws.cell(row=target_row, column=aadhaar_col).value or "").strip()
                    digits = "".join(ch for ch in cell_aadhaar if ch.isdigit())
                    if digits and not digits.endswith(rec.aadhaar_last4):
                        mismatches += 1

                cell = ws.cell(row=target_row, column=uan_col, value=rec.extracted_uan)
                cell.number_format = "@"
                updated += 1

            wb.save(ubr_excel_path)
            return updated, mismatches
        except FileValidationError:
            raise
        except OSError as exc:
            raise FileValidationError(
                user_message="Could not save UBR Excel. Please make sure it is not open in Excel.",
                detail=str(exc),
            ) from exc
        finally:
            wb.close()

    def create_error_records_sheet(
        self,
        ubr_excel_path: str,
        source_sheet: str,
        header_row: int,
        records: list[ParsedErrorRecord],
        target_sheet: str = "Error Records",
    ) -> int:
        """Duplicate source_sheet into 'Error Records' and add Error Category & Error Reason columns."""
        wb = self._open_wb(ubr_excel_path)
        try:
            if source_sheet not in wb.sheetnames:
                raise FileValidationError(user_message=f"Sheet '{source_sheet}' not found in UBR Excel.")

            if target_sheet in wb.sheetnames:
                del wb[target_sheet]

            src_ws = wb[source_sheet]
            err_ws = wb.copy_worksheet(src_ws)
            err_ws.title = target_sheet

            cat_col = err_ws.max_column + 1
            reason_col = err_ws.max_column + 2

            h_cat = err_ws.cell(row=header_row, column=cat_col, value="Error Category")
            h_reason = err_ws.cell(row=header_row, column=reason_col, value="Error Reason")
            h_cat.font = Font(bold=True)
            h_reason.font = Font(bold=True)

            populated = 0
            for rec in records:
                target_row = header_row + rec.line_number
                if target_row <= err_ws.max_row:
                    err_ws.cell(row=target_row, column=cat_col, value=rec.error_category)
                    err_ws.cell(row=target_row, column=reason_col, value=rec.error_reason)
                    populated += 1

            wb.save(ubr_excel_path)
            return populated
        except FileValidationError:
            raise
        except OSError as exc:
            raise FileValidationError(
                user_message="Could not save 'Error Records' sheet. Please close the Excel file if it is open.",
                detail=str(exc),
            ) from exc
        finally:
            wb.close()

    def export_errors_xlsx(self, output_path: str, records: list[ParsedErrorRecord]) -> None:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Errors"
        ws.append(["Line Number", "Extracted UAN", "Aadhaar Last 4", "Error Category", "Error Description"])
        for rec in records:
            ws.append([
                rec.line_number,
                rec.extracted_uan,
                rec.aadhaar_last4,
                rec.error_category,
                rec.error_reason,
            ])
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        wb.save(out)
        wb.close()
