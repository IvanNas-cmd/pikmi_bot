"""Throttling middleware to protect the bot against rapid click spam."""
import time
from typing import Any, Awaitable, Callable, Dict
from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject


class AntiFloodMiddleware(BaseMiddleware):
    def __init__(self, limit: float = 0.8):
        """
        :param limit: Minimum seconds required between consecutive actions from the same user.
        """
        self.limit = limit
        self._user_timestamps: Dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if not user:
            return await handler(event, data)

        now = time.time()
        last_time = self._user_timestamps.get(user.id, 0.0)

        # If user clicked faster than the rate limit
        if now - last_time < self.limit:
            if isinstance(event, CallbackQuery):
                try:
                    await event.answer("Пожалуйста, не нажимай так часто! ⏳", show_alert=False)
                except Exception:
                    pass
            elif isinstance(event, Message):
                # Silently ignore flood messages
                pass
            return None

        self._user_timestamps[user.id] = now

        # Periodic cleanup of old timestamps to keep memory usage minimal
        if len(self._user_timestamps) > 2000:
            threshold = now - (self.limit * 10)
            self._user_timestamps = {
                uid: ts for uid, ts in self._user_timestamps.items() if ts > threshold
            }

        return await handler(event, data)

