"""Adapter for reading CSV/TXT rows and writing clean #~# delimited EPFO TXT files."""

import csv
from pathlib import Path

from epfo_assistant.domain.exceptions import FileValidationError


class TxtProcessorAdapter:
    """Handles CSV/TXT reading and trailing-space-free #~# TXT writing."""

    def read_csv_or_txt_rows(self, file_path: str, encoding: str = "utf-8") -> list[list[str]]:
        path = Path(file_path)
        if not path.exists():
            raise FileValidationError(user_message=f"File not found: {path.name}")

        try:
            with path.open("r", encoding=encoding, newline="") as handle:
                reader = csv.reader(handle)
                return [[cell.strip() for cell in row] for row in reader if any(c.strip() for c in row)]
        except UnicodeDecodeError as exc:
            raise FileValidationError(
                user_message=f"Could not read '{path.name}' using {encoding} encoding. Try switching encoding (e.g., cp1252).",
                detail=str(exc),
            ) from exc
        except OSError as exc:
            raise FileValidationError(
                user_message=f"Could not open '{path.name}'.",
                detail=str(exc),
            ) from exc

    def write_csv_rows(self, output_path: str, rows: list[list[str]], encoding: str = "utf-8") -> None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            with out.open("w", encoding=encoding, newline="") as handle:
                writer = csv.writer(handle)
                for row in rows:
                    writer.writerow([cell.strip() for cell in row])
        except (UnicodeEncodeError, OSError) as exc:
            raise FileValidationError(
                user_message=f"Could not save CSV file '{out.name}'.",
                detail=str(exc),
            ) from exc

    def write_txt_lines(self, output_path: str, lines: list[str], encoding: str = "utf-8") -> None:
        """Write lines joined by '\\n' with zero trailing spaces and no trailing blank line at EOF."""
        cleaned_lines = [line.rstrip() for line in lines]
        while cleaned_lines and cleaned_lines[-1] == "":
            cleaned_lines.pop()

        content = "\n".join(cleaned_lines)
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            with out.open("w", encoding=encoding, newline="\n") as handle:
                handle.write(content)
        except UnicodeEncodeError as exc:
            raise FileValidationError(
                user_message=f"Some characters cannot be saved with {encoding} encoding. Please choose UTF-8.",
                detail=str(exc),
            ) from exc
        except OSError as exc:
            raise FileValidationError(
                user_message=f"Could not save TXT file '{out.name}'.",
                detail=str(exc),
            ) from exc
