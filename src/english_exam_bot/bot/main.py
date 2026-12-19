"""Application entry point."""

import asyncio
import logging

from aiogram import Bot, Dispatcher

from english_exam_bot.bot.handlers import register_handlers
from english_exam_bot.config import load_settings
from english_exam_bot.data.dataset_loader import load_exercises
from english_exam_bot.models import Section
from english_exam_bot.services.evaluator import Evaluator
from english_exam_bot.services.gigachat import GigaChatService
from english_exam_bot.services.progress import ProgressStore
from english_exam_bot.services.task_service import TaskService


async def run() -> None:
    """Initialize dependencies and start long polling."""
    settings = load_settings()
    exercises = load_exercises(settings.dataset_dir)
    if not exercises:
        raise RuntimeError(
            "Не найдено ни одного задания. Проверьте DATASET_DIR и структуру датасета."
        )
    counts = {section.value: sum(item.section is section for item in exercises)
              for section in Section}
    logging.info("Загружены задания: %s", counts)
    tasks = TaskService(exercises)
    giga = GigaChatService(
        settings.gigachat_credentials,
        settings.gigachat_scope,
        settings.gigachat_model,
        settings.gigachat_verify_ssl_certs,
    )
    evaluator = Evaluator(giga)
    progress = ProgressStore(settings.database_path)
    bot = Bot(token=settings.telegram_bot_token)
    dispatcher = Dispatcher()
    dispatcher.include_router(register_handlers(tasks, evaluator, progress))
    try:
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()


def main() -> None:
    """Configure logging and run the bot."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    asyncio.run(run())


if __name__ == "__main__":
    main()
