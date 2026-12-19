"""Exercise selection and answer grading services."""

import random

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

    def get(self, exercise_id: str) -> Exercise:
        """Return an exercise by its stable identifier."""
        for exercise in self._exercises:
            if exercise.exercise_id == exercise_id:
                return exercise
        raise LookupError("Текущее задание больше не найдено в датасете.")

    @staticmethod
    def grade(exercise: Exercise, user_answers: list[str]) -> tuple[int, int, list[str]]:
        """Compare user answers with dataset answer keys; never ask an LLM to grade."""
        questions = [question for question in exercise.questions if question.answers]
        if not questions:
            raise ValueError("В этом задании датасет не содержит ключей правильных ответов.")
        details: list[str] = []
        correct = 0
        for index, question in enumerate(questions):
            actual = user_answers[index].strip().casefold() if index < len(user_answers) else ""
            expected = {answer.strip().casefold() for answer in question.answers}
            is_correct = actual in expected
            correct += int(is_correct)
            details.append(
                f"{index + 1}. {'Верно' if is_correct else 'Неверно'}; "
                f"ваш ответ: {actual or 'нет ответа'}; "
                f"правильный: {' / '.join(question.answers)}"
            )
        return correct, len(questions), details
