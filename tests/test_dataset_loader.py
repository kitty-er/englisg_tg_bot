"""Tests for JSON dataset normalization."""

from pathlib import Path

import pytest

from english_exam_bot.data.dataset_loader import load_exercises
from english_exam_bot.models import Section


def test_loads_all_three_sections(exercises) -> None:
    assert {item.section for item in exercises} == set(Section)


def test_extracts_reading_questions_and_answer_key(exercises) -> None:
    reading = next(item for item in exercises if item.section is Section.READING)
    assert reading.content == "A short passage."
    assert reading.questions[0].answers == ("A",)


def test_missing_dataset_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_exercises(tmp_path / "missing")
