"""Isolated adapter for the official GigaChat Python SDK."""

import asyncio

from gigachat import GigaChat


class GigaChatService:
    """Call GigaChat without coupling provider details to Telegram handlers."""

    def __init__(self, credentials: str, scope: str, model: str, verify_ssl: bool) -> None:
        """Store credentials and model configuration."""
        self._credentials = credentials
        self._scope = scope
        self._model = model
        self._verify_ssl = verify_ssl

    def _complete_sync(self, prompt: str) -> str:
        """Execute one synchronous SDK request."""
        with GigaChat(
            credentials=self._credentials,
            scope=self._scope,
            model=self._model,
            verify_ssl_certs=self._verify_ssl,
        ) as client:
            response = client.chat.create(prompt)
            if not response.messages:
                raise RuntimeError("GigaChat вернул пустой ответ.")
            content = response.messages[0].content
            if isinstance(content, str):
                return content
            if content and hasattr(content[0], "text"):
                return str(content[0].text or "")
            raise RuntimeError("Не удалось прочитать ответ GigaChat.")

    async def complete(self, prompt: str) -> str:
        """Run blocking SDK work in a thread so the bot event loop stays responsive."""
        try:
            return await asyncio.to_thread(self._complete_sync, prompt)
        except Exception as error:
            raise RuntimeError(f"Ошибка обращения к GigaChat: {error}") from error
