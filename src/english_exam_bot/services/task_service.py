"""Exercise selection and answer grading services."""

import random
import re
from typing import Any

from english_exam_bot.models import Exercise, Section


class TaskService:
    """Select exercises and grade objective answers against dataset keys."""

    def __init__(self, exercises: list[Exercise]) -> None:
        """Create a task service from loaded exercises."""
        self._exercises = exercises

    def choose(self, section: Section, exclude_id: str | None = None) -> Exercise:
        """Choose an available exercise, preferring one not used just before."""
        candidates = [item for item in self._exercises if item.section is section]

        if exclude_id and len(candidates) > 1:
            candidates = [item for item in candidates if item.exercise_id != exclude_id]

        if not candidates:
            raise LookupError(f"В датасете нет заданий раздела {section.value}.")

        return random.choice(candidates)

    def choose_listening(self, exclude_id: str | None = None) -> Exercise:
        """Choose a Listening exercise that has all audio files available."""
        candidates = [
            item
            for item in self._exercises
            if item.section is Section.LISTENING
            and item.audio_files
            and all(audio.is_file() for audio in item.audio_files)
        ]

        if exclude_id and len(candidates) > 1:
            candidates = [item for item in candidates if item.exercise_id != exclude_id]

        if not candidates:
            raise LookupError("В датасете нет заданий Listening с доступными аудиофайлами.")

        return random.choice(candidates)

    def choose_first_reading(self) -> Exercise:
        """Choose a Reading test and return its first passage."""
        candidates = [
            item
            for item in self._exercises
            if item.section is Section.READING and item.metadata.get("passage_number") == 1
        ]

        if not candidates:
            raise LookupError("В датасете нет первого текста Reading.")

        return random.choice(candidates)

    def get_next_reading(self, test_id: str, passage_number: int) -> Exercise:
        """Return the requested passage from the same Reading test."""
        for exercise in self._exercises:
            if (
                exercise.section is Section.READING
                and exercise.metadata.get("reading_test_id") == test_id
                and exercise.metadata.get("passage_number") == passage_number
            ):
                return exercise

        raise LookupError("Следующий текст Reading не найден.")

    def get(self, exercise_id: str) -> Exercise:
        """Return an exercise by its stable identifier."""
        for exercise in self._exercises:
            if exercise.exercise_id == exercise_id:
                return exercise

        raise LookupError("Текущее задание больше не найдено в датасете.")

    @staticmethod
    def grade_details(exercise: Exercise, user_answers: list[str]) -> list[dict[str, Any]]:
        """Check every keyed question; the result is stored in the Mini App history."""
        questions = [question for question in exercise.questions if question.answers]

        if not questions:
            raise ValueError("В этом задании датасет не содержит ключей правильных ответов.")

        items: list[dict[str, Any]] = []

        for index, question in enumerate(questions):
            given = user_answers[index] if index < len(user_answers) else ""
            given = re.sub(r"^\d+[\.\)]\s*", "", given).strip()
            actual = " ".join(given.casefold().split())

            expected_answers = set(question.answers + question.accepted_answers)
            expected = {" ".join(answer.casefold().split()) for answer in expected_answers}

            items.append(
                {
                    "number": question.number,
                    "prompt": question.prompt[:300],
                    "user_answer": given,
                    "expected": sorted(expected_answers),
                    "is_correct": actual in expected,
                }
            )

        return items

    @staticmethod
    def grade(exercise: Exercise, user_answers: list[str]) -> tuple[int, int, list[str]]:
        """Compare user answers with dataset answer keys; never ask an LLM to grade."""
        items = TaskService.grade_details(exercise, user_answers)

        details = [
            f"{item['number']}. {'Верно' if item['is_correct'] else 'Неверно'}; "
            f"ваш ответ: {' '.join(str(item['user_answer']).casefold().split()) or 'нет ответа'}; "
            f"правильный: {' / '.join(item['expected'])}"
            for item in items
        ]

        return sum(bool(item["is_correct"]) for item in items), len(items), details

    def choose_writing(
        self,
        task_type: str,
        exclude_id: str | None = None,
    ) -> Exercise:
        candidates = [
            item
            for item in self._exercises
            if item.section is Section.WRITING and item.metadata.get("task_type") == task_type
        ]

        if exclude_id and len(candidates) > 1:
            candidates = [item for item in candidates if item.exercise_id != exclude_id]

        if not candidates:
            raise LookupError(f"В датасете нет заданий Writing типа {task_type}.")

        return random.choice(candidates)
