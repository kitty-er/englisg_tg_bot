"""Tests for progress persistence."""

from pathlib import Path

from english_exam_bot.models import Section
from english_exam_bot.services.progress import ProgressStore


def test_progress_summary(tmp_path: Path) -> None:
    store = ProgressStore(tmp_path / "progress.sqlite3")
    store.add(42, Section.READING, 3, 5)
    store.add(42, Section.WRITING, None, None)
    summary = store.summary(42)
    assert summary["reading"] == (1, 3, 5)
    assert summary["writing"] == (1, 0, 0)
