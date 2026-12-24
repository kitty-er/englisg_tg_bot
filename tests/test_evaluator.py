"""Tests for prompt routing and Groq failure handling."""

from unittest.mock import AsyncMock

import pytest

from english_exam_bot.models import Section
from english_exam_bot.services.evaluator import Evaluator
from english_exam_bot.services.groq_service import GroqService


@pytest.mark.asyncio
async def test_writing_calls_groq(exercises) -> None:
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
async def test_groq_wraps_provider_errors() -> None:
    service = GroqService("key", "test-model", "https://api.groq.com/openai/v1")

    async def _fail(*args, **kwargs):
        raise ConnectionError("offline")

    service._client.chat.completions.create = _fail  # type: ignore[method-assign]
    with pytest.raises(RuntimeError, match="Groq"):
        await service.complete("test")
