"""OpenPyXL adapter for reading Excel files and generating UBR mapped workbooks."""

from copy import copy
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional
from zipfile import BadZipFile

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException

from epfo_assistant.domain.exceptions import FileValidationError

_EXCEL_EPOCH = datetime(1899, 12, 30)
_DATE_HEADER_TOKENS = ("dob", "doj", "date", "validfrom", "validtill")


def _is_date_header(header: str) -> bool:
    low = header.lower().strip()
    return any(tok in low for tok in _DATE_HEADER_TOKENS)


def _excel_serial_to_date(serial: int | float) -> Optional[datetime]:
    if 1 <= serial <= 100000:
        return _EXCEL_EPOCH + timedelta(days=int(serial))
    return None


def _parse_date_string(value: str) -> Optional[datetime]:
    text = value.strip()
    if not text:
        return None
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d-%b-%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _format_cell_value(value: Any, *, is_date_col: bool = False) -> str:
    """Convert an Excel cell value to a clean string, converting serial dates to DD/MM/YYYY."""
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        if is_date_col:
            dt = _excel_serial_to_date(value)
            if dt is not None:
                return dt.strftime("%d/%m/%Y")
        if isinstance(value, float):
            if value.is_integer():
                return str(int(value))
            return f"{value:.2f}".rstrip("0").rstrip(".")
        return str(value)
    text = str(value).strip()
    if is_date_col and text.isdigit():
        dt = _excel_serial_to_date(int(text))
        if dt is not None:
            return dt.strftime("%d/%m/%Y")
    return text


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
            date_flags = [_is_date_header(h) for h in headers]

            records: list[dict[str, str]] = []
            for row in rows_iter:
                row_dict: dict[str, str] = {}
                has_value = False
                for idx, header in enumerate(headers):
                    if not header:
                        continue
                    cell_val = row[idx] if idx < len(row) else None
                    formatted = _format_cell_value(cell_val, is_date_col=date_flags[idx])
                    if formatted != "":
                        has_value = True
                    row_dict[header] = formatted
                if has_value:
                    records.append(row_dict)

            return [h for h in headers if h], records
        finally:
            wb.close()

    def read_template_defaults(
        self, file_path: str, sheet_name: str, header_row: int
    ) -> dict[str, str]:
        """Read the first data row of the Target sheet as default values for unmapped columns."""
        wb = self._open_workbook(file_path, read_only=True)
        try:
            if sheet_name not in wb.sheetnames:
                return {}
            ws = wb[sheet_name]
            rows_iter = ws.iter_rows(min_row=header_row, max_row=header_row + 1, values_only=True)
            header_tuple = next(rows_iter, ())
            first_data = next(rows_iter, ())
            raw_headers = [_format_cell_value(v) for v in header_tuple]
            while raw_headers and raw_headers[-1] == "":
                raw_headers.pop()
            headers = _deduplicate_headers(raw_headers)

            defaults: dict[str, str] = {}
            for idx, header in enumerate(headers):
                if not header:
                    continue
                val = first_data[idx] if idx < len(first_data) else None
                defaults[header] = _format_cell_value(val, is_date_col=_is_date_header(header))
            return defaults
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
        """Clone template workbook, preserve template row styles/date formats, replace data, and save."""
        wb = self._open_workbook(template_path, read_only=False)
        try:
            if template_sheet not in wb.sheetnames:
                raise FileValidationError(
                    user_message=f"Target sheet '{template_sheet}' was not found."
                )
            ws = wb[template_sheet]

            # Capture cell formatting from template's first data row before clearing
            template_styles: list[dict[str, Any]] = []
            sample_row_idx = template_header_row + 1
            for col_idx, header in enumerate(target_headers, start=1):
                if ws.max_row >= sample_row_idx:
                    tpl_cell = ws.cell(row=sample_row_idx, column=col_idx)
                    is_date_col = _is_date_header(header) or isinstance(
                        tpl_cell.value, (datetime, date)
                    )
                    template_styles.append(
                        {
                            "number_format": tpl_cell.number_format,
                            "font": copy(tpl_cell.font),
                            "border": copy(tpl_cell.border),
                            "alignment": copy(tpl_cell.alignment),
                            "is_date": is_date_col,
                        }
                    )
                else:
                    template_styles.append(
                        {
                            "number_format": "dd/mm/yyyy" if _is_date_header(header) else "General",
                            "font": None,
                            "border": None,
                            "alignment": None,
                            "is_date": _is_date_header(header),
                        }
                    )

            # Clear existing rows below header row (replace mode)
            if ws.max_row > template_header_row:
                ws.delete_rows(
                    idx=template_header_row + 1,
                    amount=ws.max_row - template_header_row,
                )

            # Write new mapped rows with preserved formatting
            for row_offset, row_values in enumerate(mapped_rows, start=1):
                target_row_idx = template_header_row + row_offset
                for col_idx, val in enumerate(row_values, start=1):
                    style = template_styles[col_idx - 1]
                    cell = ws.cell(row=target_row_idx, column=col_idx)
                    if style["font"] is not None:
                        cell.font = copy(style["font"])
                    if style["border"] is not None:
                        cell.border = copy(style["border"])
                    if style["alignment"] is not None:
                        cell.alignment = copy(style["alignment"])

                    if style["is_date"] and val:
                        parsed_dt = _parse_date_string(val)
                        if parsed_dt is not None:
                            cell.value = parsed_dt
                            cell.number_format = style["number_format"] or "dd/mm/yyyy"
                            continue

                    cell.value = val
                    if val.isdigit() and len(val) >= 10:
                        cell.number_format = "@"
                    elif style["number_format"]:
                        cell.number_format = style["number_format"]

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
