"""Pedagogical prompts for IELTS Listening, Reading, and Writing."""

import json

from english_exam_bot.models import Exercise, Section
from english_exam_bot.services.gigachat import GigaChatService


class Evaluator:
    """Create section-specific prompts and request explanatory feedback."""

    def __init__(self, gigachat: GigaChatService) -> None:
        """Initialize evaluator with the provider adapter."""
        self._gigachat = gigachat

    async def explain_objective_result(
        self, exercise: Exercise, user_answers: list[str], details: list[str]
    ) -> str:
        """Explain already graded Listening/Reading answers; do not re-grade them."""
        section = exercise.section.value
        prompt = (
            "Ты преподаватель английского языка и объясняешь результат IELTS.\n"
            f"Раздел: {section}. Задание: {exercise.title}.\n"
            f"Вопросы и ответы пользователя: {json.dumps(user_answers, ensure_ascii=False)}\n"
            f"Результат проверки по ключам датасета: {json.dumps(details, ensure_ascii=False)}\n"
            "Не меняй вердикты и правильные ответы из результата проверки. "
            "Объясни причины ошибок, укажи на полезные стратегии и лексику. "
            "Отвечай по-русски, примеры английских выражений оставляй на английском."
        )
        return await self._gigachat.complete(prompt)

    async def evaluate_writing(self, exercise: Exercise, essay: str) -> str:
        """Evaluate a Writing response using IELTS-relevant pedagogical criteria."""
        if exercise.section is not Section.WRITING:
            raise ValueError("Оценка эссе доступна только для Writing.")
        prompt = (
            "Ты опытный преподаватель IELTS. Проведи подробный учебный разбор Writing.\n"
            f"Задание: {exercise.content or exercise.instructions or exercise.title}\n"
            f"Текст студента:\n{essay}\n\n"
            "Структура ответа:\n"
            "1. Предварительная оценка и оговорка, что это не официальный балл IELTS.\n"
            "2. Task Response/Achievement, Coherence and Cohesion, Lexical Resource, "
            "Grammatical Range and Accuracy — отдельная оценка и аргументация.\n"
            "3. Таблица или список ошибок: исходный фрагмент, исправление, объяснение.\n"
            "4. Примеры улучшения отдельных предложений без переписывания всего эссе.\n"
            "5. Три приоритетные рекомендации для следующей попытки.\n"
            "Пиши по-русски, английские примеры сохраняй. Не выдумывай ошибки."
        )
        return await self._gigachat.complete(prompt)
