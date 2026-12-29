
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from core.inline.manager import (
    InlineManager,
    InlineManagerError,
)


OWNER_ID = 123456789


class FakeBot:
    def __init__(self, token):
        self.is_running = False

    async def start(self, handler):
        self.is_running = True

    async def stop(self):
        self.is_running = False


class FakeFactory:
    def __init__(self, client, registry):
        self.record = SimpleNamespace(
            internal_id="NX-12345678",
            username="nexus12345678_bot",
            status="active",
            token="test-token",
        )

    async def create_or_get(self, owner_id):
        return self.record


class FakeInlineResult:
    def __init__(self):
        self.click = AsyncMock(return_value="sent-message")


@pytest.fixture
def setup_manager():
    client = SimpleNamespace()

    manager = InlineManager(
        client=client,
        registry=object(),
        owner_id=OWNER_ID,
        factory_class=FakeFactory,
        bot_client_class=FakeBot,
    )

    return manager, client


def run_async(coroutine):
    return asyncio.run(coroutine)


def test_send_inline_result_sends_first_result(setup_manager):
    manager, client = setup_manager

    result = FakeInlineResult()

    client.inline_query = AsyncMock(return_value=[result])

    async def scenario():
        await manager.start()

        sent = await manager.send_inline_result(
            -100123456789,
            "cfg",
        )

        assert sent == "sent-message"

        client.inline_query.assert_awaited_once_with(
            "nexus12345678_bot",
            "cfg",
            entity=-100123456789,
        )

        result.click.assert_awaited_once_with(
            entity=-100123456789,
        )

        await manager.stop()

    run_async(scenario())


def test_send_inline_result_rejects_missing_chat(setup_manager):
    manager, _ = setup_manager

    with pytest.raises(ValueError, match="chat_id"):
        run_async(
            manager.send_inline_result(None, "cfg")
        )


def test_send_inline_result_rejects_empty_query(setup_manager):
    manager, _ = setup_manager

    with pytest.raises(ValueError, match="пуст"):
        run_async(
            manager.send_inline_result(-100123, " ")
        )


def test_send_inline_result_requires_running_bot(setup_manager):
    manager, _ = setup_manager

    with pytest.raises(
        InlineManagerError,
        match="не запущен",
    ):
        run_async(
            manager.send_inline_result(-100123, "cfg")
        )


def test_send_inline_result_rejects_missing_username(setup_manager):
    manager, _ = setup_manager
    manager.bot_record = SimpleNamespace(username=None)
    manager.bot = SimpleNamespace(is_running=True)

    with pytest.raises(
        InlineManagerError,
        match="Username",
    ):
        run_async(
            manager.send_inline_result(-100123, "cfg")
        )


def test_send_inline_result_rejects_missing_telethon_method(
    setup_manager,
):
    manager, _ = setup_manager

    async def scenario():
        await manager.start()

        with pytest.raises(
            InlineManagerError,
            match="inline_query",
        ):
            await manager.send_inline_result(
                -100123,
                "cfg",
            )

        await manager.stop()

    run_async(scenario())


def test_send_inline_result_rejects_empty_results(setup_manager):
    manager, client = setup_manager

    client.inline_query = AsyncMock(return_value=[])

    async def scenario():
        await manager.start()

        with pytest.raises(
            InlineManagerError,
            match="не вернул",
        ):
            await manager.send_inline_result(
                -100123,
                "cfg",
            )

        await manager.stop()

    run_async(scenario())


def test_send_inline_result_wraps_telethon_error(setup_manager):
    manager, client = setup_manager

    client.inline_query = AsyncMock(
        side_effect=RuntimeError("Telegram error")
    )

    async def scenario():
        await manager.start()

        with pytest.raises(
            InlineManagerError,
            match="Не удалось отправить",
        ) as error:
            await manager.send_inline_result(
                -100123,
                "cfg",
            )

        assert isinstance(error.value.__cause__, RuntimeError)

        await manager.stop()

    run_async(scenario())
