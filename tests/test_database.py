"""Unit tests for SQLite history and settings repository."""

from epfo_assistant.domain.models import FileHistoryEntry
from epfo_assistant.infrastructure.database.sqlite_repository import SqliteHistoryRepository


def test_sqlite_repository_history_and_settings(tmp_path) -> None:
    repo = SqliteHistoryRepository(db_path=tmp_path / "test.db")

    row_id = repo.add_file_history(
        FileHistoryEntry(
            file_name="Mapped_Output.xlsx",
            operation="EXCEL_MAPPING",
            status="SUCCESS",
            record_count=42,
        )
    )
    assert row_id > 0

    history = repo.list_file_history()
    assert len(history) == 1
    assert history[0].file_name == "Mapped_Output.xlsx"
    assert history[0].record_count == 42

    repo.set_setting("last_export_dir", "C:/Exports")
    assert repo.get_setting("last_export_dir") == "C:/Exports"
    assert repo.get_setting("missing_key", "default_val") == "default_val"
