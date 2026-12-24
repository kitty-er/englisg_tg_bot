"""The bot must write every checked task to the history that the Mini App displays."""

import json
import threading
from datetime import UTC, datetime
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.request import urlopen

from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import TelegramMethod
from aiogram.types import Chat, Message, Update, User

from english_exam_bot.bot.handlers import register_handlers
from english_exam_bot.bot.states import PracticeStates
from english_exam_bot.models import Exercise, Section
from english_exam_bot.services.progress import ProgressStore
from english_exam_bot.services.task_service import TaskService
from miniapp.backend import create_handler

USER_ID = 5150


class FakeSession(BaseSession):
    """Telegram API stub: records nothing, answers every request successfully."""

    async def close(self) -> None:
        return None

    async def make_request(self, bot: Bot, method: TelegramMethod[Any], timeout: int | None = None):
        if method.__returning__ is Message:
            return Message(
                message_id=1,
                date=datetime.now(UTC),
                chat=Chat(id=USER_ID, type="private"),
            )
        return True

    async def stream_content(self, *args: Any, **kwargs: Any):  # pragma: no cover
        yield b""


class FakeEvaluator:
    """LLM stand-in: explanations work, Writing evaluation fails like an unavailable API."""

    async def explain_objective_result(self, *args: Any) -> str:
        return "explanation"

    async def evaluate_writing(self, *args: Any) -> str:
        raise RuntimeError("LLM is down")


def _message_update(update_id: int, text: str) -> Update:
    return Update(
        update_id=update_id,
        message=Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=Chat(id=USER_ID, type="private"),
            from_user=User(id=USER_ID, is_bot=False, first_name="Anna"),
            text=text,
        ),
    )


def _get_json(url: str) -> Any:
    with urlopen(url, timeout=5) as response:  # noqa: S310
        return json.loads(response.read())


async def test_bot_results_show_up_in_miniapp_history(
    tmp_path: Path, exercises: list[Exercise]
) -> None:
    db = tmp_path / "progress.sqlite3"
    progress = ProgressStore(db)
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher.include_router(
        register_handlers(TaskService(exercises), FakeEvaluator(), progress)  # type: ignore[arg-type]
    )
    bot = Bot("123456:TEST-TOKEN", session=FakeSession())
    context = dispatcher.fsm.get_context(bot=bot, chat_id=USER_ID, user_id=USER_ID)

    reading = next(e for e in exercises if e.section is Section.READING)
    await context.set_state(PracticeStates.waiting_objective_answers)
    await context.update_data(exercise_id=reading.exercise_id)
    await dispatcher.feed_update(bot, _message_update(1, "1. A\n2. wrong"))

    writing = next(e for e in exercises if e.section is Section.WRITING)
    await context.set_state(PracticeStates.waiting_writing)
    await context.update_data(exercise_id=writing.exercise_id)
    await dispatcher.feed_update(bot, _message_update(2, "My essay text."))

    server = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        create_handler(Path("miniapp/web"), db, Path("dataset"), allow_dev_user=True),
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        history = _get_json(f"{base}/api/history?user_id={USER_ID}")["items"]
        progress_data = _get_json(f"{base}/api/progress?user_id={USER_ID}")["summary"]
    finally:
        server.shutdown()
        server.server_close()

    by_section = {item["section"]: item for item in history}
    assert set(by_section) == {"reading", "writing"}
    assert (by_section["reading"]["correct"], by_section["reading"]["total"]) == (1, 2)
    assert [d["is_correct"] for d in by_section["reading"]["details"]] == [True, False]
    assert by_section["reading"]["title"] == reading.title
    # the essay is stored even though the LLM failed
    assert by_section["writing"]["user_answers"] == ["My essay text."]
    assert progress_data["reading"]["attempts"] == 1
    assert progress_data["writing"]["attempts"] == 1
