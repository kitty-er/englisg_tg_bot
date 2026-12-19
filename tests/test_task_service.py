"""Tests for exercise selection and objective grading."""

import pytest

from english_exam_bot.models import Section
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
