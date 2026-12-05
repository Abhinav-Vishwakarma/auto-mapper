"""Application service for Module 2: Excel Mapping, Filtering & Profile Management."""

import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from epfo_assistant.application.dashboard_service import DashboardService
from epfo_assistant.domain.exceptions import FileValidationError
from epfo_assistant.domain.models import (
    ColumnMappingRule,
    ExcelMappingPreview,
    ExcelMappingResult,
    ExcelSheetInfo,
    FileHistoryEntry,
    MappingProfile,
    RowFilterMode,
    RowFilterRule,
)
from epfo_assistant.domain.protocols import (
    ExcelAdapterProtocol,
    HistoryRepositoryProtocol,
    LoggerProtocol,
)

_PROFILES_SETTING_KEY = "excel_mapping_profiles_v1"


def _parse_numeric(value: str) -> Optional[float]:
    cleaned = value.replace(",", "").strip()
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _row_passes_filter(row: dict[str, str], filter_rule: RowFilterRule) -> bool:
    if filter_rule.mode == RowFilterMode.NONE or not filter_rule.column_name:
        return True

    raw_val = row.get(filter_rule.column_name, "").strip()
    if not raw_val:
        return False

    num = _parse_numeric(raw_val)
    if filter_rule.mode == RowFilterMode.EXCLUDE_ZERO_AND_BLANK:
        return num is None or num != 0.0
    if filter_rule.mode == RowFilterMode.EXCLUDE_LE_ZERO:
        return num is None or num > 0.0
    return True


class ExcelMappingService:
    """Coordinates workbook inspection, partial column mapping, filtering, and UBR export."""

    def __init__(
        self,
        excel_adapter: ExcelAdapterProtocol,
        history_repo: HistoryRepositoryProtocol,
        dashboard_service: DashboardService,
        logger: LoggerProtocol,
    ) -> None:
        self._excel = excel_adapter
        self._history = history_repo
        self._dashboard = dashboard_service
        self._logger = logger

    def load_sheet_info(
        self,
        file_path: str,
        sheet_name: Optional[str] = None,
        header_row: Optional[int] = None,
    ) -> ExcelSheetInfo:
        sheets = self._excel.get_sheet_names(file_path)
        if not sheets:
            raise FileValidationError(user_message="The selected Excel file has no sheets.")

        chosen_sheet = sheet_name if sheet_name in sheets else sheets[0]
        chosen_row = (
            header_row
            if header_row and header_row >= 1
            else self._excel.detect_header_row(file_path, chosen_sheet)
        )
        headers = self._excel.read_headers(file_path, chosen_sheet, chosen_row)
        return ExcelSheetInfo(
            sheet_names=sheets,
            selected_sheet=chosen_sheet,
            header_row=chosen_row,
            headers=headers,
        )

    @staticmethod
    def suggest_default_filter_column(headers: list[str]) -> str:
        """Pick PF wages / PF @12% / PF deduct column automatically if present."""
        priorities = ("pf wages", "pf @12%", "pf deduct", "pf deduction", "epf wages")
        lowered = [(h, h.lower().strip()) for h in headers]
        for target in priorities:
            for original, low in lowered:
                if target in low:
                    return original
        return ""

    @staticmethod
    def default_output_path(target_path: str, today: Optional[datetime] = None) -> str:
        """Generate UBR<YYYYMMDD>.xlsx in the Target Excel's directory."""
        stamp = (today or datetime.now()).strftime("%Y%m%d")
        target_dir = Path(target_path).parent if target_path else Path(".")
        return str(target_dir / f"UBR{stamp}.xlsx")

    def build_preview(
        self,
        source_path: str,
        source_sheet: str,
        source_header_row: int,
        target_path: str,
        target_sheet: str,
        target_header_row: int,
        mappings: list[ColumnMappingRule],
        filter_rule: RowFilterRule,
    ) -> ExcelMappingPreview:
        if not mappings:
            raise FileValidationError(
                user_message="Please select at least one column mapping before previewing."
            )

        _, source_rows = self._excel.read_rows(source_path, source_sheet, source_header_row)
        target_headers = self._excel.read_headers(target_path, target_sheet, target_header_row)
        if not target_headers:
            raise FileValidationError(
                user_message="No column headers were found in the Target Excel sheet."
            )

        target_map = {m.target_column: m.source_column for m in mappings if m.source_column and m.target_column}
        if not target_map:
            raise FileValidationError(
                user_message="Please map at least one From column to a To column."
            )

        filtered_rows = [r for r in source_rows if _row_passes_filter(r, filter_rule)]
        discarded_count = len(source_rows) - len(filtered_rows)

        preview_rows: list[list[str]] = []
        uan_col_idx: Optional[int] = None
        for idx, th in enumerate(target_headers):
            if th.strip().upper() in ("UAN", "UAN NO"):
                uan_col_idx = idx
                break

        seen_uans: set[str] = set()
        duplicate_uans = 0
        for src_row in filtered_rows:
            out_row = [
                src_row.get(target_map[th], "") if th in target_map else ""
                for th in target_headers
            ]
            if uan_col_idx is not None:
                uan_val = out_row[uan_col_idx].strip()
                if uan_val:
                    if uan_val in seen_uans:
                        duplicate_uans += 1
                    seen_uans.add(uan_val)
            preview_rows.append(out_row)

        return ExcelMappingPreview(
            target_headers=target_headers,
            rows=preview_rows,
            total_source_rows=len(source_rows),
            matched_rows=len(preview_rows),
            discarded_rows=discarded_count,
            duplicate_uans_count=duplicate_uans,
        )

    def copy_and_save(
        self,
        source_path: str,
        source_sheet: str,
        source_header_row: int,
        target_path: str,
        target_sheet: str,
        target_header_row: int,
        output_path: str,
        mappings: list[ColumnMappingRule],
        filter_rule: RowFilterRule,
    ) -> ExcelMappingResult:
        preview = self.build_preview(
            source_path=source_path,
            source_sheet=source_sheet,
            source_header_row=source_header_row,
            target_path=target_path,
            target_sheet=target_sheet,
            target_header_row=target_header_row,
            mappings=mappings,
            filter_rule=filter_rule,
        )

        self._excel.write_mapped_workbook(
            template_path=target_path,
            template_sheet=target_sheet,
            template_header_row=target_header_row,
            output_path=output_path,
            target_headers=preview.target_headers,
            mapped_rows=preview.rows,
        )

        out_name = Path(output_path).name
        self._history.add_file_history(
            FileHistoryEntry(
                file_name=out_name,
                operation="EXCEL_MAPPING",
                status="SUCCESS",
                record_count=preview.matched_rows,
            )
        )
        self._dashboard.update_counts(records_loaded=preview.matched_rows)
        self._logger.info(
            f"Excel mapping completed: {out_name}, copied={preview.matched_rows}, discarded={preview.discarded_rows}"
        )

        return ExcelMappingResult(
            output_path=output_path,
            rows_written=preview.matched_rows,
            discarded_rows=preview.discarded_rows,
            duplicate_uans_count=preview.duplicate_uans_count,
        )

    def list_profiles(self) -> list[MappingProfile]:
        raw = self._history.get_setting(_PROFILES_SETTING_KEY)
        if not raw:
            return []
        try:
            items = json.loads(raw)
        except json.JSONDecodeError:
            return []
        profiles: list[MappingProfile] = []
        for item in items:
            profiles.append(
                MappingProfile(
                    name=item["name"],
                    mappings=[
                        ColumnMappingRule(
                            source_column=m["source_column"],
                            target_column=m["target_column"],
                        )
                        for m in item.get("mappings", [])
                    ],
                    filter_column=item.get("filter_column", ""),
                    filter_mode=RowFilterMode(
                        item.get("filter_mode", RowFilterMode.EXCLUDE_ZERO_AND_BLANK.value)
                    ),
                )
            )
        return profiles

    def save_profile(self, profile: MappingProfile) -> None:
        if not profile.name.strip():
            raise FileValidationError(user_message="Please enter a name for the mapping profile.")
        profiles = [p for p in self.list_profiles() if p.name != profile.name]
        profiles.append(profile)
        serialized = [
            {
                "name": p.name,
                "mappings": [
                    {"source_column": m.source_column, "target_column": m.target_column}
                    for m in p.mappings
                ],
                "filter_column": p.filter_column,
                "filter_mode": p.filter_mode.value,
            }
            for p in profiles
        ]
        self._history.set_setting(_PROFILES_SETTING_KEY, json.dumps(serialized))
        self._logger.info(f"Saved Excel mapping profile: {profile.name}")
