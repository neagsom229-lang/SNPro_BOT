from __future__ import annotations

from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware

from app.i18n.loader import t


class AuthMiddleware(BaseMiddleware):
    def __init__(self, allowed_user_ids: set[int]) -> None:
        self.allowed_user_ids = allowed_user_ids

    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        chat = data.get("event_chat")

        # Only private chats are allowed.
        if chat is not None and getattr(chat, "type", None) != "private":
            answer = getattr(event, "answer", None)
            if callable(answer):
                await answer(t("en", "private_only"))
            return None

        if self.allowed_user_ids:
            user_id = getattr(user, "id", None)
            if user_id not in self.allowed_user_ids:
                lang = data.get("lang", "en")
                answer = getattr(event, "answer", None)
                if callable(answer):
                    # CallbackQuery.answer supports show_alert; Message.answer ignores it.
                    try:
                        await answer(t(lang, "not_allowed"), show_alert=True)
                    except TypeError:
                        await answer(t(lang, "not_allowed"))
                return None

        return await handler(event, data)
