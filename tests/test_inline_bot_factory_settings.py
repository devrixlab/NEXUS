
import asyncio
from types import SimpleNamespace

import pytest

from core.inline.bot_factory import (
    BotFactory,
    BotFactoryError,
)


class FakeRegistry:
    def __init__(self, record):
        self.record = record
        self.calls = []

    def get_bot(self, owner_id, include_token=False):
        self.calls.append(("get_bot", owner_id, include_token))
        return self.record

    def mark_inline_pending(self, owner_id):
        self.calls.append(("pending", owner_id))
        self.record = SimpleNamespace(
            **{
                **vars(self.record),
                "inline_status": "pending",
            }
        )
        return self.record

    def mark_inline_enabled(self, owner_id):
        self.calls.append(("enabled", owner_id))
        self.record = SimpleNamespace(
            **{
                **vars(self.record),
                "inline_status": "enabled",
            }
        )
        return self.record

    def mark_inline_failed(self, owner_id):
        self.calls.append(("failed", owner_id))
        self.record = SimpleNamespace(
            **{
                **vars(self.record),
                "inline_status": "failed",
            }
        )
        return self.record


class FakeBotClient:
    def __init__(self, token):
        self.token = token
        self.enabled = False
        self.closed = False
        self.should_fail = False

    async def enable_inline_mode(self, placeholder):
        if self.should_fail:
            raise RuntimeError("API error")

        self.enabled = True

    async def stop(self):
        self.closed = True


def make_record(
    status="active",
    inline_status="pending",
    token="123456:abcdefghijklmnopqrstuvwxyz",
):
    return SimpleNamespace(
        internal_id="NX-12345678",
        owner_id=123456789,
        username="nexus12345678_bot",
        status=status,
        inline_status=inline_status,
        token=token,
    )


def test_existing_enabled_bot_is_returned_without_api_call():
    record = make_record(inline_status="enabled")
    registry = FakeRegistry(record)

    factory = BotFactory(
        client=None,
        registry=registry,
    )

    result = asyncio.run(
        factory.create_or_get(123456789)
    )

    assert result is record
    assert not any(
        call[0] in ("pending", "enabled", "failed")
        for call in registry.calls
    )


def test_pending_bot_enables_inline_mode():
    record = make_record()
    registry = FakeRegistry(record)

    clients = []

    class Client(FakeBotClient):
        def __init__(self, token):
            super().__init__(token)
            clients.append(self)

    factory = BotFactory(
        client=None,
        registry=registry,
        bot_client_class=Client,
    )

    result = asyncio.run(
        factory.create_or_get(123456789)
    )

    assert result.inline_status == "enabled"
    assert clients[0].enabled is True
    assert clients[0].closed is True
    assert ("pending", 123456789) in registry.calls
    assert ("enabled", 123456789) in registry.calls


def test_failed_inline_setup_preserves_active_bot():
    record = make_record()
    registry = FakeRegistry(record)

    clients = []

    class Client(FakeBotClient):
        def __init__(self, token):
            super().__init__(token)
            self.should_fail = True
            clients.append(self)

    factory = BotFactory(
        client=None,
        registry=registry,
        bot_client_class=Client,
    )

    with pytest.raises(
        BotFactoryError,
        match="Бот создан",
    ):
        asyncio.run(
            factory.create_or_get(123456789)
        )

    assert registry.record.status == "active"
    assert registry.record.inline_status == "failed"
    assert clients[0].closed is True


def test_failed_inline_setup_can_be_retried():
    record = make_record(inline_status="failed")
    registry = FakeRegistry(record)

    factory = BotFactory(
        client=None,
        registry=registry,
        bot_client_class=FakeBotClient,
    )

    result = asyncio.run(
        factory.create_or_get(123456789)
    )

    assert result.status == "active"
    assert result.inline_status == "enabled"


def test_missing_token_prevents_inline_setup():
    record = make_record(token=None)
    registry = FakeRegistry(record)

    factory = BotFactory(
        client=None,
        registry=registry,
        bot_client_class=FakeBotClient,
    )

    with pytest.raises(
        BotFactoryError,
        match="токен",
    ):
        asyncio.run(
            factory.create_or_get(123456789)
        )


def test_creating_record_does_not_create_duplicate():
    record = make_record(status="creating")
    registry = FakeRegistry(record)

    factory = BotFactory(
        client=None,
        registry=registry,
        bot_client_class=FakeBotClient,
    )

    with pytest.raises(
        BotFactoryError,
        match="незавершённая",
    ):
        asyncio.run(
            factory.create_or_get(123456789)
        )

    assert not any(
        call[0] in ("pending", "enabled", "failed")
        for call in registry.calls
    )


def test_invalid_placeholder_is_rejected():
    with pytest.raises(ValueError):
        BotFactory(
            client=None,
            registry=None,
            inline_placeholder="x" * 65,
        )
