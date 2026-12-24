"""SQLite persistence for user training statistics."""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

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
            # The Mini App reads its "History" screen from this table.
            connection.execute(
                """CREATE TABLE IF NOT EXISTS miniapp_submissions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    exercise_id TEXT NOT NULL,
                    section TEXT NOT NULL,
                    title TEXT NOT NULL,
                    user_answers_json TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    correct INTEGER,
                    total INTEGER,
                    created_at TEXT NOT NULL
                )"""
            )

    def _connect(self) -> sqlite3.Connection:
        """Open a row-independent SQLite connection."""
        return sqlite3.connect(self._path)

    def add(
        self,
        user_id: int,
        section: Section,
        correct: int | None,
        total: int | None,
        *,
        exercise_id: str = "",
        title: str | None = None,
        answers: list[str] | None = None,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Store one completed attempt for the statistics and, if titled, for the history."""
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO attempts(user_id, section, correct, total) VALUES (?, ?, ?, ?)",
                (user_id, section.value, correct, total),
            )
            if title is not None:
                connection.execute(
                    """INSERT INTO miniapp_submissions(
                        user_id, exercise_id, section, title,
                        user_answers_json, details_json, correct, total, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        user_id,
                        exercise_id,
                        section.value,
                        title,
                        json.dumps(answers or [], ensure_ascii=False),
                        json.dumps(details or [], ensure_ascii=False),
                        correct,
                        total,
                        datetime.now(UTC).isoformat(timespec="seconds"),
                    ),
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
