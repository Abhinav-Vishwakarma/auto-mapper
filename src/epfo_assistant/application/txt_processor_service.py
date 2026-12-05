"""Application service for Module 3: Excel -> CSV -> #~# TXT conversion."""

import re
from pathlib import Path
from typing import Optional

from epfo_assistant.domain.exceptions import FileValidationError
from epfo_assistant.domain.models import (
    FileHistoryEntry,
    TxtProcessOptions,
    TxtProcessPreview,
    TxtProcessResult,
)
from epfo_assistant.domain.protocols import (
    ExcelAdapterProtocol,
    HistoryRepositoryProtocol,
    LoggerProtocol,
    TxtProcessorAdapterProtocol,
)

_UAN_RE = re.compile(r"^\d{12}$")
_HEADER_KEYWORDS = {
    "uan",
    "uan no",
    "membername",
    "name",
    "dob",
    "doj",
    "gender",
    "relation",
    "wages",
    "maritalstatus",
    "nationality",
    "fatherhusbandname",
}


def _looks_like_header_row(row: list[str]) -> bool:
    if not row:
        return False
    first = row[0].strip()
    if _UAN_RE.match(first):
        return False
    lowered = {cell.strip().lower() for cell in row if cell.strip()}
    if lowered & _HEADER_KEYWORDS:
        return True
    # Also treat row as header if none of the cells are pure 12-digit UANs and first row has text
    return any(cell.strip().isalpha() for cell in row[:4])


class TxtProcessorService:
    """Converts Excel/CSV/TXT into clean #~# delimited EPFO TXT files."""

    def __init__(
        self,
        excel_adapter: ExcelAdapterProtocol,
        txt_adapter: TxtProcessorAdapterProtocol,
        history_repo: HistoryRepositoryProtocol,
        logger: LoggerProtocol,
    ) -> None:
        self._excel = excel_adapter
        self._txt = txt_adapter
        self._history = history_repo
        self._logger = logger

    def get_excel_sheets(self, file_path: str) -> list[str]:
        return self._excel.get_sheet_names(file_path)

    @staticmethod
    def is_excel_file(file_path: str) -> bool:
        return Path(file_path).suffix.lower() in (".xlsx", ".xlsm")

    @staticmethod
    def default_output_path(input_path: str) -> str:
        path = Path(input_path)
        stem = path.stem if path.stem else "Processed_File"
        if stem.upper().startswith("UBR"):
            return str(path.parent / f"{stem}.txt")
        return str(path.parent / "Processed_File.txt")

    def _load_rows(
        self,
        file_path: str,
        sheet_name: Optional[str],
        encoding: str,
    ) -> list[list[str]]:
        if self.is_excel_file(file_path):
            sheets = self._excel.get_sheet_names(file_path)
            if not sheets:
                raise FileValidationError(user_message="The selected Excel file has no sheets.")
            chosen_sheet = sheet_name if sheet_name in sheets else sheets[0]
            header_row = self._excel.detect_header_row(file_path, chosen_sheet)
            headers, records = self._excel.read_rows(file_path, chosen_sheet, header_row)
            rows: list[list[str]] = [headers]
            for rec in records:
                rows.append([rec.get(h, "").strip() for h in headers])
            return rows

        return self._txt.read_csv_or_txt_rows(file_path, encoding=encoding)

    def build_preview(
        self,
        file_path: str,
        options: TxtProcessOptions,
        sheet_name: Optional[str] = None,
    ) -> TxtProcessPreview:
        all_rows = self._load_rows(file_path, sheet_name=sheet_name, encoding=options.encoding)
        if not all_rows:
            raise FileValidationError(user_message="The selected file has no data rows to process.")

        removed = 0
        if options.remove_header_mode == "auto":
            while removed < len(all_rows) and _looks_like_header_row(all_rows[removed]):
                removed += 1
        else:
            removed = min(max(0, options.header_lines_count), len(all_rows))

        data_rows = all_rows[removed:]
        sep = options.separator or "#~#"
        lines: list[str] = []
        for row in data_rows:
            cleaned_cells = [cell.strip() for cell in row]
            joined = sep.join(cleaned_cells).rstrip()
            if joined:
                lines.append(joined)

        return TxtProcessPreview(
            lines=lines,
            removed_header_lines=removed,
            encoding=options.encoding,
        )

    def save_txt(
        self,
        file_path: str,
        output_path: str,
        options: TxtProcessOptions,
        sheet_name: Optional[str] = None,
        edited_text: Optional[str] = None,
    ) -> TxtProcessResult:
        all_rows = self._load_rows(file_path, sheet_name=sheet_name, encoding=options.encoding)
        preview = self.build_preview(file_path, options=options, sheet_name=sheet_name)

        csv_path: Optional[str] = None
        if options.save_intermediate_csv:
            csv_target = str(Path(output_path).with_suffix(".csv"))
            self._txt.write_csv_rows(csv_target, all_rows, encoding=options.encoding)
            csv_path = csv_target

        if edited_text is not None:
            lines = [ln.rstrip() for ln in edited_text.splitlines()]
        else:
            lines = preview.lines

        while lines and lines[-1] == "":
            lines.pop()

        self._txt.write_txt_lines(output_path, lines, encoding=options.encoding)

        out_name = Path(output_path).name
        self._history.add_file_history(
            FileHistoryEntry(
                file_name=out_name,
                operation="TXT_PROCESSOR",
                status="SUCCESS",
                record_count=len(lines),
            )
        )
        self._logger.info(
            f"TXT processing completed: {out_name}, lines={len(lines)}, headers_removed={preview.removed_header_lines}"
        )

        return TxtProcessResult(
            output_path=output_path,
            line_count=len(lines),
            removed_header_lines=preview.removed_header_lines,
            csv_path=csv_path,
        )
