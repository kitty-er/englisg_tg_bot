"""SQLite persistence for user training statistics."""

import sqlite3
from pathlib import Path

from english_exam_bot.models import Section


class ProgressStore:
    """Persist completed attempts and calculate per-section statistics."""

    def __init__(self, database_path: Path) -> None:
        """Create database and initialize schema."""
        database_path.parent.mkdir(parents=True, exist_ok=True)
        self._path = database_path
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS attempts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    section TEXT NOT NULL,
                    correct INTEGER,
                    total INTEGER,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS welcomed_users (
                    user_id INTEGER PRIMARY KEY
                )"""
            )

    def _connect(self) -> sqlite3.Connection:
        """Open a row-independent SQLite connection."""
        return sqlite3.connect(self._path)

    def add(self, user_id: int, section: Section, correct: int | None, total: int | None) -> None:
        """Store one completed exercise attempt."""
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO attempts(user_id, section, correct, total) VALUES (?, ?, ?, ?)",
                (user_id, section.value, correct, total),
            )

    def summary(self, user_id: int) -> dict[str, tuple[int, int, int]]:
        """Return section -> (attempts, correct answers, total questions)."""
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT section, COUNT(*), COALESCE(SUM(correct), 0),
                          COALESCE(SUM(total), 0)
                   FROM attempts WHERE user_id = ? GROUP BY section""",
                (user_id,),
            ).fetchall()
        return {str(row[0]): (int(row[1]), int(row[2]), int(row[3])) for row in rows}

    def register_user(self, user_id: int) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT OR IGNORE INTO welcomed_users(user_id) VALUES (?)",
                (user_id,),
            )
            return cursor.rowcount == 1
