"""SQLite schema and repository for file history, processing history, validation results, and settings."""

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from epfo_assistant.domain.models import FileHistoryEntry

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS file_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_name TEXT NOT NULL,
    operation TEXT NOT NULL,
    status TEXT NOT NULL,
    record_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS processing_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workflow_step TEXT NOT NULL,
    status TEXT NOT NULL,
    details TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS validation_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uan_masked TEXT NOT NULL,
    member_name TEXT NOT NULL DEFAULT '',
    validation_status TEXT NOT NULL,
    remarks TEXT NOT NULL DEFAULT '',
    validated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class SqliteHistoryRepository:
    """SQLite repository storing operational history and non-sensitive settings."""

    def __init__(self, db_path: str | Path = "data/epfo_assistant.db") -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def add_file_history(self, entry: FileHistoryEntry) -> int:
        timestamp = (entry.created_at or datetime.now()).isoformat(timespec="seconds")
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO file_history (file_name, operation, status, record_count, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (entry.file_name, entry.operation, entry.status, entry.record_count, timestamp),
            )
            return int(cursor.lastrowid or 0)

    def list_file_history(self, limit: int = 50) -> list[FileHistoryEntry]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, file_name, operation, status, record_count, created_at
                FROM file_history
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        return [
            FileHistoryEntry(
                id=row[0],
                file_name=row[1],
                operation=row[2],
                status=row[3],
                record_count=row[4],
                created_at=datetime.fromisoformat(row[5]),
            )
            for row in rows
        ]

    def set_setting(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )

    def get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?",
                (key,),
            ).fetchone()
        return row[0] if row else default
