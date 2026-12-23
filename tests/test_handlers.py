from pathlib import Path

import pytest

from english_exam_bot.bot.handlers import _parse_objective_answers
from english_exam_bot.models import Exercise, Question, Section


@pytest.fixture
def listening_exercise() -> Exercise:
    questions = [
        Question(number=i, prompt=f"Question {i}", answers=["answer"]) for i in range(31, 41)
    ]

    return Exercise(
        exercise_id="test-listening",
        title="Test Listening",
        section=Section.LISTENING,
        questions=questions,
        source_file=Path("test.json"),
        instructions="",
        content="",
    )


def test_parses_actual_ielts_question_numbers(listening_exercise: Exercise) -> None:
    text = "\n".join(f"{i}. answer" for i in range(31, 41))

    result = _parse_objective_answers(text, listening_exercise)

    assert result == ["answer"] * 10


def test_parses_sequential_question_numbers(listening_exercise: Exercise) -> None:
    text = "\n".join(f"{i}. answer" for i in range(1, 11))

    result = _parse_objective_answers(text, listening_exercise)

    assert result == ["answer"] * 10


def test_parses_unnumbered_answers(listening_exercise: Exercise) -> None:
    text = "\n".join(["answer"] * 10)

    result = _parse_objective_answers(text, listening_exercise)

    assert result == ["answer"] * 10


def test_parses_skipped_answers(listening_exercise: Exercise) -> None:
    text = "31. answer\n32. -\n33. answer"

    result = _parse_objective_answers(text, listening_exercise)

    assert result[:3] == ["answer", "", "answer"]
