"""Isolated adapter for the Groq OpenAI-compatible API."""

import logging

from openai import AsyncOpenAI

logger = logging.getLogger(__name__)


class GroqService:
    """Call Groq without coupling provider details to Telegram handlers."""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = "https://api.groq.com/openai/v1",
    ) -> None:
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
        )
        self._model = model

    async def complete(self, prompt: str) -> str:
        """Return a non-empty text completion or raise RuntimeError."""
        try:
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
                max_completion_tokens=4096,
            )
        except Exception as error:
            logger.exception("Groq API request failed")
            raise RuntimeError(f"Ошибка обращения к Groq: {error}") from error

        if not response.choices:
            logger.error("Groq returned no choices. Response ID: %s", response.id)
            raise RuntimeError("Groq вернул пустой список ответов.")

        choice = response.choices[0]
        content = choice.message.content

        if not content or not content.strip():
            logger.error(
                "Groq returned empty content. Model: %s, finish_reason: %s, completion_tokens: %s",
                response.model,
                choice.finish_reason,
                response.usage.completion_tokens if response.usage else None,
            )
            raise RuntimeError(
                f"Groq вернул пустой текст. Причина завершения: {choice.finish_reason}"
            )

        return content.strip()
