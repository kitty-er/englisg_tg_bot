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
        if exercise.section is not Section.WRITING:
            raise ValueError("Оценка доступна только для Writing.")

        task_type = exercise.metadata.get("task_type")
        min_words = exercise.metadata.get("min_words", 0)

        if task_type == "task1":
            task_criterion = "Task Achievement"
            task_description = (
                "Оцени, насколько студент выделил основные тенденции, "
                "сравнения и ключевые особенности графика. "
                "Не требуй объяснения причин изменения показателей "
                "или личного мнения."
            )
        else:
            task_criterion = "Task Response"
            task_description = (
                "Оцени, насколько студент ответил на все части вопроса, "
                "раскрыл аргументы, привёл примеры и выразил собственную позицию."
            )

        figure_description = str(exercise.metadata.get("figure_description", ""))

        prompt = (
            "Ты опытный преподаватель IELTS Academic Writing. "
            "Проведи подробный учебный разбор ответа студента.\n\n"
            f"Тип задания: {task_type}.\n"
            f"Название: {exercise.title}.\n"
            f"Условие: {exercise.content}.\n"
            f"Описание графика или изображения: {figure_description or 'Не применимо'}.\n"
            f"Минимальное количество слов: {min_words}.\n\n"
            f"Критерий {task_criterion}: {task_description}\n\n"
            f"Текст студента:\n{essay}\n\n"
            "Оцени четыре критерия IELTS по отдельности:\n"
            f"1. {task_criterion}.\n"
            "2. Coherence and Cohesion.\n"
            "3. Lexical Resource.\n"
            "4. Grammatical Range and Accuracy.\n\n"
            "Для каждого критерия укажи предварительный балл и объяснение. "
            "Затем приведи таблицу или список ошибок: исходный фрагмент, "
            "исправление и объяснение. Покажи примеры улучшения отдельных "
            "предложений, но не переписывай весь ответ. "
            "Укажи три приоритетные рекомендации для следующей попытки. "
            "Учитывай количество слов и отдельно сообщи, если оно меньше нормы. "
            "Не выдумывай ошибки и не приписывай ответу отсутствующие идеи. "
            "Это учебная оценка, а не официальный результат IELTS. "
            "Отвечай по-русски, английские примеры оставляй на английском."
        )

        return await self._gigachat.complete(prompt)
