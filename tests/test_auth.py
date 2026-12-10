from __future__ import annotations

import asyncio

from app.bot.middlewares.auth import AuthMiddleware


class FakeUser:
    def __init__(self, user_id):
        self.id = user_id


class FakeChat:
    def __init__(self, chat_type):
        self.type = chat_type


class FakeMessage:
    def __init__(self, chat_type="private", user_id=1):
        self.chat = FakeChat(chat_type)
        self.from_user = FakeUser(user_id)
        self.answers = []

    async def answer(self, text, **kwargs):
        self.answers.append(text)


def test_private_chat_only():
    mw = AuthMiddleware(allowed_user_ids=set())
    msg = FakeMessage(chat_type="group", user_id=1)
    data = {"event_from_user": msg.from_user, "event_chat": msg.chat, "lang": "en"}
    called = {"v": False}

    async def handler(event, data):
        called["v"] = True

    asyncio.run(mw(handler, msg, data))
    assert called["v"] is False
    assert len(msg.answers) == 1


def test_allowed_user_ids():
    mw = AuthMiddleware(allowed_user_ids={42})
    msg = FakeMessage(chat_type="private", user_id=1)
    data = {"event_from_user": msg.from_user, "event_chat": msg.chat, "lang": "en"}
    called = {"v": False}

    async def handler(event, data):
        called["v"] = True

    asyncio.run(mw(handler, msg, data))
    assert called["v"] is False
    assert len(msg.answers) == 1

    msg2 = FakeMessage(chat_type="private", user_id=42)
    data2 = {"event_from_user": msg2.from_user, "event_chat": msg2.chat, "lang": "en"}
    asyncio.run(mw(handler, msg2, data2))
    assert called["v"] is True
