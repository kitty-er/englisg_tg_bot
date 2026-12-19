"""Tests for prompt routing and GigaChat failure handling."""

from unittest.mock import AsyncMock

import pytest

from english_exam_bot.models import Section
from english_exam_bot.services.evaluator import Evaluator
from english_exam_bot.services.gigachat import GigaChatService


@pytest.mark.asyncio
async def test_writing_calls_gigachat(exercises) -> None:
    writing = next(item for item in exercises if item.section is Section.WRITING)
    client = AsyncMock()
    client.complete.return_value = "Feedback"
    result = await Evaluator(client).evaluate_writing(writing, "My essay.")
    assert result == "Feedback"
    assert "Task Response" in client.complete.await_args.args[0]


@pytest.mark.asyncio
async def test_writing_rejects_other_section(exercises) -> None:
    reading = next(item for item in exercises if item.section is Section.READING)
    with pytest.raises(ValueError):
        await Evaluator(AsyncMock()).evaluate_writing(reading, "text")


@pytest.mark.asyncio
async def test_gigachat_wraps_provider_errors() -> None:
    service = GigaChatService("key", "scope", "model", True)
    service._complete_sync = lambda prompt: (_ for _ in ()).throw(ConnectionError("offline"))
    with pytest.raises(RuntimeError, match="GigaChat"):
        await service.complete("test")
