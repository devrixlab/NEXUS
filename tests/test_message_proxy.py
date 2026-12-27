
import asyncio

from core.message_proxy import HtmlMessageProxy


class FakeMessage:
    def __init__(self):
        self.calls = []

    async def edit(self, *args, **kwargs):
        self.calls.append(("edit", args, kwargs))
        return "edited"

    async def reply(self, *args, **kwargs):
        self.calls.append(("reply", args, kwargs))
        return "replied"

    async def respond(self, *args, **kwargs):
        self.calls.append(("respond", args, kwargs))
        return "responded"

    async def answer(self, *args, **kwargs):
        self.calls.append(("answer", args, kwargs))
        return "answered"


def test_edit_uses_html_by_default():
    message = FakeMessage()
    proxy = HtmlMessageProxy(message)

    result = asyncio.run(proxy.edit("Hello"))

    assert result == "edited"
    assert message.calls[0][2]["parse_mode"] == "html"


def test_explicit_parse_mode_is_preserved():
    message = FakeMessage()
    proxy = HtmlMessageProxy(message)

    asyncio.run(proxy.edit("Hello", parse_mode="md"))

    assert message.calls[0][2]["parse_mode"] == "md"


def test_reply_uses_html_by_default():
    message = FakeMessage()
    proxy = HtmlMessageProxy(message)

    asyncio.run(proxy.reply("Hello"))

    assert message.calls[0][2]["parse_mode"] == "html"


def test_other_attributes_are_forwarded():
    message = FakeMessage()
    message.sender_id = 12345

    proxy = HtmlMessageProxy(message)

    assert proxy.sender_id == 12345
