"""Tests for exercise selection and objective grading."""

import pytest

from english_exam_bot.models import Question, Section
from english_exam_bot.services.task_service import TaskService


def test_selects_each_section(exercises) -> None:
    service = TaskService(exercises)
    for section in Section:
        assert service.choose(section).section is section


def test_grades_using_dataset_key(exercises) -> None:
    reading = next(item for item in exercises if item.section is Section.READING)
    correct, total, details = TaskService.grade(reading, ["A", "two"])
    assert (correct, total) == (2, 2)
    assert all("Верно" in item for item in details)


def test_missing_answer_key_is_not_guessed(exercises) -> None:
    writing = next(item for item in exercises if item.section is Section.WRITING)
    with pytest.raises(ValueError):
        TaskService.grade(writing, ["some answer"])


def test_grades_accepted_alternative_answer() -> None:
    question = Question(
        prompt="Complete the sentence.",
        answers=("Saros cycle",),
        accepted_answers=("the Saros cycle",),
        number=9,
    )
    exercise = _reading_exercise(question)

    correct, total, details = TaskService.grade(exercise, ["the Saros cycle"])

    assert (correct, total) == (1, 1)
    assert "Верно" in details[0]


def test_grades_case_and_whitespace_insensitively() -> None:
    question = Question(
        prompt="Complete the sentence.",
        answers=("Saros cycle",),
        number=9,
    )
    exercise = _reading_exercise(question)

    correct, total, _ = TaskService.grade(exercise, ["  SAROS   CYCLE  "])

    assert (correct, total) == (1, 1)


def test_rejects_answer_not_in_dataset_key() -> None:
    question = Question(
        prompt="Complete the sentence.",
        answers=("X-ray tomography",),
        number=9,
    )
    exercise = _reading_exercise(question)

    correct, total, details = TaskService.grade(
        exercise,
        ["X-ray computed tomography"],
    )

    assert (correct, total) == (0, 1)
    assert "Неверно" in details[0]


def _reading_exercise(question: Question):
    from english_exam_bot.models import Exercise

    return Exercise(
        exercise_id="reading-test",
        section=Section.READING,
        title="Reading test",
        instructions="Answer the question.",
        content="A short passage.",
        questions=(question,),
    )
