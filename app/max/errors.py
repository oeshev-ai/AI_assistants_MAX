"""Ошибки Bot API MAX. Поля совместимы с прежними проверками доставки."""

from __future__ import annotations


class SendMessage:
    """Заглушка метода для тестов, которые кладут метод в исключение."""

    def __init__(self, chat_id: int = 0, text: str = "", **_kwargs: object) -> None:
        self.chat_id = chat_id
        self.text = text


class MaxApiError(Exception):
    """Ответ API или обрыв сети. ``retry_after`` есть у 429."""

    def __init__(
        self,
        message: str = "",
        *,
        method: object | None = None,
        retry_after: int | None = None,
        code: str = "",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.method = method
        self.retry_after = 0 if retry_after is None else int(retry_after)
        self.code = code


class MaxBadRequest(MaxApiError):
    """400 и прочие отказы запроса, включая ``attachment.not.ready``."""


class MaxRetryAfter(MaxApiError):
    """429. ``retry_after`` — секунды до повтора."""


class MaxNetworkError(MaxApiError):
    """Таймаут, обрыв или 5xx."""
