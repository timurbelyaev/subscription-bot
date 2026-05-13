from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from arq import ArqRedis

from app.db.session import async_session_factory


class DbSessionMiddleware(BaseMiddleware):
    """Прокидывает AsyncSession в data['session']."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        async with async_session_factory() as session:
            data["session"] = session
            return await handler(event, data)


class ArqPoolMiddleware(BaseMiddleware):
    """Прокидывает arq pool в data['arq_pool']."""

    def __init__(self, pool: ArqRedis) -> None:
        self._pool = pool

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        data["arq_pool"] = self._pool
        return await handler(event, data)
