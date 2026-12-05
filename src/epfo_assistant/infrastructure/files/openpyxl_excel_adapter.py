"""OpenPyXL adapter for reading Excel files and generating UBR mapped workbooks."""

from datetime import date, datetime
from pathlib import Path
from typing import Any
from zipfile import BadZipFile

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException

from epfo_assistant.domain.exceptions import FileValidationError


def _format_cell_value(value: Any) -> str:
    """Convert an Excel cell value to a clean string without scientific notation or .0."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:.2f}".rstrip("0").rstrip(".")
    if isinstance(value, int):
        return str(value)
    return str(value).strip()


def _deduplicate_headers(raw_headers: list[str]) -> list[str]:
    """Ensure duplicate header names in a sheet are uniquely identifiable."""
    seen: dict[str, int] = {}
    result: list[str] = []
    for header in raw_headers:
        if not header:
            result.append("")
            continue
        count = seen.get(header, 0) + 1
        seen[header] = count
        result.append(header if count == 1 else f"{header} ({count})")
    return result


class OpenPyxlExcelAdapter:
    """Reads source/target Excel workbooks and writes UBR mapped output."""

    def _open_workbook(self, file_path: str, *, read_only: bool = True) -> openpyxl.Workbook:
        path = Path(file_path)
        if not path.exists():
            raise FileValidationError(
                user_message=f"Selected Excel file was not found: {path.name}"
            )
        try:
            return openpyxl.load_workbook(path, read_only=read_only, data_only=read_only)
        except (InvalidFileException, BadZipFile, OSError, ValueError) as exc:
            raise FileValidationError(
                user_message=f"Could not open '{path.name}'. Please check that it is a valid Excel (.xlsx) file.",
                detail=str(exc),
            ) from exc

    def get_sheet_names(self, file_path: str) -> list[str]:
        wb = self._open_workbook(file_path, read_only=True)
        try:
            return list(wb.sheetnames)
        finally:
            wb.close()

    def detect_header_row(self, file_path: str, sheet_name: str, max_scan_rows: int = 10) -> int:
        """Heuristically locate the 1-based header row by counting non-numeric text headers."""
        wb = self._open_workbook(file_path, read_only=True)
        try:
            if sheet_name not in wb.sheetnames:
                raise FileValidationError(
                    user_message=f"Sheet '{sheet_name}' was not found in the selected Excel file."
                )
            ws = wb[sheet_name]
            best_row = 1
            best_score = -1
            for row_idx, row in enumerate(
                ws.iter_rows(min_row=1, max_row=max_scan_rows, values_only=True), start=1
            ):
                non_empty = [v for v in row if v is not None and str(v).strip() != ""]
                text_cells = [v for v in non_empty if isinstance(v, str)]
                score = len(text_cells) * 2 + len(non_empty)
                if score > best_score and len(text_cells) >= 2:
                    best_score = score
                    best_row = row_idx
            return best_row
        finally:
            wb.close()

    def read_headers(self, file_path: str, sheet_name: str, header_row: int) -> list[str]:
        wb = self._open_workbook(file_path, read_only=True)
        try:
            if sheet_name not in wb.sheetnames:
                raise FileValidationError(
                    user_message=f"Sheet '{sheet_name}' was not found in the selected Excel file."
                )
            ws = wb[sheet_name]
            row_values = next(
                ws.iter_rows(min_row=header_row, max_row=header_row, values_only=True),
                (),
            )
            raw_headers = [_format_cell_value(v) for v in row_values]
            # Trim trailing empty columns
            while raw_headers and raw_headers[-1] == "":
                raw_headers.pop()
            return [h for h in _deduplicate_headers(raw_headers) if h]
        finally:
            wb.close()

    def read_rows(
        self, file_path: str, sheet_name: str, header_row: int
    ) -> tuple[list[str], list[dict[str, str]]]:
        wb = self._open_workbook(file_path, read_only=True)
        try:
            if sheet_name not in wb.sheetnames:
                raise FileValidationError(
                    user_message=f"Sheet '{sheet_name}' was not found in the selected Excel file."
                )
            ws = wb[sheet_name]
            rows_iter = ws.iter_rows(min_row=header_row, values_only=True)
            header_tuple = next(rows_iter, ())
            raw_headers = [_format_cell_value(v) for v in header_tuple]
            while raw_headers and raw_headers[-1] == "":
                raw_headers.pop()
            headers = _deduplicate_headers(raw_headers)

            records: list[dict[str, str]] = []
            for row in rows_iter:
                row_dict: dict[str, str] = {}
                has_value = False
                for idx, header in enumerate(headers):
                    if not header:
                        continue
                    cell_val = row[idx] if idx < len(row) else None
                    formatted = _format_cell_value(cell_val)
                    if formatted != "":
                        has_value = True
                    row_dict[header] = formatted
                if has_value:
                    records.append(row_dict)

            return [h for h in headers if h], records
        finally:
            wb.close()

    def write_mapped_workbook(
        self,
        template_path: str,
        template_sheet: str,
        template_header_row: int,
        output_path: str,
        target_headers: list[str],
        mapped_rows: list[list[str]],
    ) -> None:
        """Clone template workbook, replace existing data rows in target sheet, and save."""
        wb = self._open_workbook(template_path, read_only=False)
        try:
            if template_sheet not in wb.sheetnames:
                raise FileValidationError(
                    user_message=f"Target sheet '{template_sheet}' was not found."
                )
            ws = wb[template_sheet]

            # Clear existing rows below header row (replace mode)
            if ws.max_row > template_header_row:
                ws.delete_rows(
                    idx=template_header_row + 1,
                    amount=ws.max_row - template_header_row,
                )

            # Write new mapped rows starting right below template_header_row
            for row_offset, row_values in enumerate(mapped_rows, start=1):
                target_row_idx = template_header_row + row_offset
                for col_idx, val in enumerate(row_values, start=1):
                    cell = ws.cell(row=target_row_idx, column=col_idx, value=val)
                    # Preserve long numeric IDs (UAN, Aadhaar, Bank A/c) as text
                    if val.isdigit() and len(val) >= 10:
                        cell.number_format = "@"

            out = Path(output_path)
            out.parent.mkdir(parents=True, exist_ok=True)
            wb.save(out)
        except FileValidationError:
            raise
        except OSError as exc:
            raise FileValidationError(
                user_message="Could not save the output Excel file. Please check that it is not open in Excel.",
                detail=str(exc),
            ) from exc
        finally:
            wb.close()
