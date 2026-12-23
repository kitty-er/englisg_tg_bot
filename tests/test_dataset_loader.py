"""Tests for JSON dataset normalization."""

from pathlib import Path

import pytest

from english_exam_bot.data.dataset_loader import (
    _summary_questions,
    _table_questions,
    load_exercises,
)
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


def test_summary_questions_include_accepted_answers() -> None:
    questions = _summary_questions(
        [
            {
                "question_order": 9,
                "prompt": "The cycle is {{gap_1}}.",
                "answer": "Saros cycle",
                "accepted_answers": ["the Saros cycle"],
            }
        ],
        {},
    )

    assert len(questions) == 1
    assert questions[0].answers == ("Saros cycle", "the Saros cycle")
    assert questions[0].accepted_answers == ("the Saros cycle",)
    assert questions[0].number == 9


def test_table_questions_include_accepted_answers() -> None:
    questions = _table_questions(
        [
            {
                "question_order": 10,
                "prompt": "Complete the table.",
                "completion_gaps": [
                    {
                        "gap_text": "Name: {{gap}}",
                        "answer": "Hipparchus",
                        "accepted_answers": ["Hipparchos"],
                    }
                ],
            }
        ],
        {},
    )

    assert len(questions) == 1
    assert questions[0].answers == ("Hipparchus", "Hipparchos")
    assert questions[0].accepted_answers == ("Hipparchos",)
    assert questions[0].number == 10
