"""OpenPyXL adapter for reading UBR error rows, applying corrections, and exporting Final_Validated.xlsx."""

from datetime import datetime
from pathlib import Path
from typing import Optional
from zipfile import BadZipFile

import openpyxl
from openpyxl.styles import Font
from openpyxl.utils.exceptions import InvalidFileException

from epfo_assistant.domain.exceptions import FileValidationError
from epfo_assistant.domain.models import FinalExportRecord, UanRecordInput
from epfo_assistant.infrastructure.files.openpyxl_excel_adapter import (
    _format_cell_value,
    _parse_date_string,
)


class FinalExportAdapter:
    """Handles UBR Excel record loading, correction updates, and Final_Validated.xlsx export."""

    def _open_wb(self, file_path: str) -> openpyxl.Workbook:
        path = Path(file_path)
        if not path.exists():
            raise FileValidationError(user_message=f"Excel file not found: {path.name}")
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

    def read_ubr_records(
        self,
        ubr_excel_path: str,
        sheet_name: str,
        header_row: int = 1,
        error_rows_only: bool = True,
    ) -> list[UanRecordInput]:
        wb = self._open_wb(ubr_excel_path)
        try:
            if sheet_name not in wb.sheetnames:
                raise FileValidationError(
                    user_message=f"Sheet '{sheet_name}' was not found in {Path(ubr_excel_path).name}."
                )
            ws = wb[sheet_name]
            headers = [
                str(ws.cell(row=header_row, column=c).value or "").strip()
                for c in range(1, ws.max_column + 1)
            ]

            uan_col = self._find_col(headers, ("uan", "uan no"))
            name_col = self._find_col(headers, ("membername", "name", "name of employees"))
            dob_col = self._find_col(headers, ("dob", "date of birth"))
            gender_col = self._find_col(headers, ("gender",))
            aadhaar_col = self._find_col(headers, ("aadhaarno", "aadhaar", "aadhar card", "aadhaar no"))
            reason_col = self._find_col(headers, ("error reason", "reason", "error description"))

            if uan_col is None:
                raise FileValidationError(user_message="No 'UAN' column found in the selected sheet.")

            records: list[UanRecordInput] = []
            for r_idx in range(header_row + 1, ws.max_row + 1):
                uan_val = _format_cell_value(ws.cell(row=r_idx, column=uan_col).value)
                name_val = _format_cell_value(ws.cell(row=r_idx, column=name_col).value) if name_col else ""
                dob_val = (
                    _format_cell_value(ws.cell(row=r_idx, column=dob_col).value, is_date_col=True)
                    if dob_col
                    else ""
                )
                gender_val = _format_cell_value(ws.cell(row=r_idx, column=gender_col).value) if gender_col else ""
                aadhaar_val = _format_cell_value(ws.cell(row=r_idx, column=aadhaar_col).value) if aadhaar_col else ""
                reason_val = _format_cell_value(ws.cell(row=r_idx, column=reason_col).value) if reason_col else ""

                if not any((uan_val, name_val, aadhaar_val)):
                    continue
                if error_rows_only and reason_col is not None and not reason_val:
                    continue

                records.append(
                    UanRecordInput(
                        row_number=r_idx,
                        uan=uan_val,
                        excel_name=name_val,
                        excel_dob=dob_val,
                        excel_gender=gender_val,
                        aadhaar_no=aadhaar_val,
                        error_reason=reason_val,
                    )
                )
            return records
        finally:
            wb.close()

    def apply_correction_to_ubr(
        self,
        ubr_excel_path: str,
        sheet_names: list[str],
        header_row: int,
        row_number: int,
        new_name: str,
        new_dob: str,
        new_gender: str,
    ) -> None:
        wb = self._open_wb(ubr_excel_path)
        try:
            for sname in sheet_names:
                if sname not in wb.sheetnames:
                    continue
                ws = wb[sname]
                if row_number > ws.max_row:
                    continue
                headers = [
                    str(ws.cell(row=header_row, column=c).value or "").strip()
                    for c in range(1, ws.max_column + 1)
                ]
                name_col = self._find_col(headers, ("membername", "name", "name of employees"))
                dob_col = self._find_col(headers, ("dob", "date of birth"))
                gender_col = self._find_col(headers, ("gender",))

                if name_col and new_name:
                    ws.cell(row=row_number, column=name_col, value=new_name)
                if dob_col and new_dob:
                    parsed_dt = _parse_date_string(new_dob)
                    cell = ws.cell(row=row_number, column=dob_col)
                    if parsed_dt is not None:
                        cell.value = parsed_dt
                        cell.number_format = "dd/mm/yyyy"
                    else:
                        cell.value = new_dob
                if gender_col and new_gender:
                    ws.cell(row=row_number, column=gender_col, value=new_gender)

            wb.save(ubr_excel_path)
        except OSError as exc:
            raise FileValidationError(
                user_message="Could not update UBR Excel. Please make sure it is not open in Excel.",
                detail=str(exc),
            ) from exc
        finally:
            wb.close()

    def export_final_validated(
        self,
        output_path: str,
        records: list[FinalExportRecord],
    ) -> None:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Final Validated"

        headers = ["UAN", "Name", "DOB", "Validation Result", "Remarks", "Timestamp"]
        ws.append(headers)
        for col_idx in range(1, len(headers) + 1):
            ws.cell(row=1, column=col_idx).font = Font(bold=True)

        for r_idx, rec in enumerate(records, start=2):
            uan_cell = ws.cell(row=r_idx, column=1, value=rec.uan)
            uan_cell.number_format = "@"
            ws.cell(row=r_idx, column=2, value=rec.name)
            dob_cell = ws.cell(row=r_idx, column=3)
            parsed_dt = _parse_date_string(rec.dob)
            if parsed_dt is not None:
                dob_cell.value = parsed_dt
                dob_cell.number_format = "dd/mm/yyyy"
            else:
                dob_cell.value = rec.dob
            ws.cell(row=r_idx, column=4, value=rec.validation_result.value)
            ws.cell(row=r_idx, column=5, value=rec.remarks)
            ws.cell(row=r_idx, column=6, value=rec.timestamp)

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        wb.save(out)
        wb.close()
