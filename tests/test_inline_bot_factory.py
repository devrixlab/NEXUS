
import asyncio

import pytest
from cryptography.fernet import Fernet

from core.inline.bot_factory import (
    BotFactory,
    BotFactoryError,
)
from core.inline.registry import BotRegistry


TOKEN = "123456789:TEST_SECRET_TOKEN_123456789012345"


class FakeResponse:
    def __init__(self, raw_text):
        self.raw_text = raw_text


class FakeConversation:
    def __init__(self, responses):
        self.responses = list(responses)
        self.sent_messages = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return False

    async def send_message(self, message):
        self.sent_messages.append(message)

    async def get_response(self):
        if not self.responses:
            raise RuntimeError("Нет подготовленного ответа")

        return FakeResponse(self.responses.pop(0))


class FakeClient:
    def __init__(self, responses):
        self.fake_conversation = FakeConversation(responses)
        self.conversation_calls = []

    def conversation(self, entity, timeout, exclusive):
        self.conversation_calls.append(
            {
                "entity": entity,
                "timeout": timeout,
                "exclusive": exclusive,
            }
        )
        return self.fake_conversation


class FakeBotClient:
    """Изолированная имитация Telegram Bot API."""

    def __init__(self, token):
        self.token = token
        self.enable_calls = []
        self.closed = False

    async def enable_inline_mode(self, placeholder):
        self.enable_calls.append(placeholder)
        return {
            "supports_inline_queries": True,
        }

    async def stop(self):
        self.closed = True


class FailingFakeBotClient(FakeBotClient):
    async def enable_inline_mode(self, placeholder):
        self.enable_calls.append(placeholder)
        raise RuntimeError("Тестовая ошибка API")


@pytest.fixture
def registry(tmp_path):
    return BotRegistry(
        database_path=tmp_path / "nexus_inline.db",
        master_key=Fernet.generate_key(),
    )


def run_async(coroutine):
    return asyncio.run(coroutine)


def make_factory(client, registry, **kwargs):
    kwargs.setdefault(
        "bot_client_class",
        FakeBotClient,
    )

    return BotFactory(
        client,
        registry,
        **kwargs,
    )


def test_create_bot_success(registry, monkeypatch):
    username = "nexus12345678_bot"

    monkeypatch.setattr(
        BotFactory,
        "_generate_username",
        staticmethod(lambda: username),
    )

    client = FakeClient(
        [
            "Alright, a new bot. How are we going to call it?",
            "Good. Now choose a username for your bot.",
            f"Done! Your bot is ready. Here is the token: {TOKEN}",
        ]
    )

    factory = make_factory(client, registry)

    record = run_async(
        factory.create_or_get(123456789)
    )

    assert record.owner_id == 123456789
    assert record.status == "active"
    assert record.inline_status == "enabled"
    assert record.username == username
    assert record.token == TOKEN

    assert client.fake_conversation.sent_messages == [
        "/newbot",
        f"NEXUS for {record.internal_id}",
        username,
    ]


def test_create_bot_uses_botfather(registry):
    client = FakeClient(
        [
            "Choose a name.",
            "Choose a username.",
            f"Your bot is ready. {TOKEN}",
        ]
    )

    factory = make_factory(client, registry)

    run_async(
        factory.create_or_get(123456789)
    )

    assert client.conversation_calls == [
        {
            "entity": "BotFather",
            "timeout": 60,
            "exclusive": True,
        }
    ]


def test_existing_active_bot_is_returned(registry):
    registry.reserve_bot(123456789)

    registry.activate_bot(
        123456789,
        "nexus12345678_bot",
        TOKEN,
    )

    client = FakeClient([])
    factory = make_factory(client, registry)

    record = run_async(
        factory.create_or_get(123456789)
    )

    assert record.status == "active"
    assert record.inline_status == "enabled"
    assert record.token == TOKEN

    assert client.conversation_calls == []


def test_existing_enabled_bot_does_not_repeat_inline_setup(
    registry,
):
    registry.reserve_bot(123456789)

    registry.activate_bot(
        123456789,
        "nexus12345678_bot",
        TOKEN,
    )

    registry.mark_inline_enabled(123456789)

    client = FakeClient([])
    factory = make_factory(client, registry)

    record = run_async(
        factory.create_or_get(123456789)
    )

    assert record.inline_status == "enabled"
    assert client.conversation_calls == []


def test_existing_creating_record_blocks_duplicate(registry):
    registry.reserve_bot(123456789)

    client = FakeClient([])
    factory = make_factory(client, registry)

    with pytest.raises(
        BotFactoryError,
        match="незавершённая",
    ):
        run_async(
            factory.create_or_get(123456789)
        )

    assert client.conversation_calls == []


def test_taken_username_is_retried(registry, monkeypatch):
    usernames = iter(
        [
            "nexus11111111_bot",
            "nexus22222222_bot",
        ]
    )

    monkeypatch.setattr(
        BotFactory,
        "_generate_username",
        staticmethod(lambda: next(usernames)),
    )

    client = FakeClient(
        [
            "Choose a name.",
            "Choose a username.",
            "Sorry, this username is already taken.",
            f"Your bot is ready. {TOKEN}",
        ]
    )

    factory = make_factory(
        client,
        registry,
        username_attempts=2,
    )

    record = run_async(
        factory.create_or_get(123456789)
    )

    assert record.status == "active"
    assert record.inline_status == "enabled"
    assert record.username == "nexus22222222_bot"

    assert client.fake_conversation.sent_messages == [
        "/newbot",
        f"NEXUS for {record.internal_id}",
        "nexus11111111_bot",
        "nexus22222222_bot",
    ]


def test_all_taken_usernames_leave_creating_record(
    registry,
    monkeypatch,
):
    usernames = iter(
        [
            "nexus11111111_bot",
            "nexus22222222_bot",
        ]
    )

    monkeypatch.setattr(
        BotFactory,
        "_generate_username",
        staticmethod(lambda: next(usernames)),
    )

    client = FakeClient(
        [
            "Choose a name.",
            "Choose a username.",
            "This username is already taken.",
            "This username is already taken.",
        ]
    )

    factory = make_factory(
        client,
        registry,
        username_attempts=2,
    )

    with pytest.raises(
        BotFactoryError,
        match="отклонил",
    ):
        run_async(
            factory.create_or_get(123456789)
        )

    record = registry.get_bot(123456789)

    assert record is not None
    assert record.status == "creating"
    assert record.token is None


def test_missing_token_leaves_creating_record(registry):
    client = FakeClient(
        [
            "Choose a name.",
            "Choose a username.",
            "Something went wrong.",
        ]
    )

    factory = make_factory(client, registry)

    with pytest.raises(
        BotFactoryError,
        match="не подтвердил",
    ):
        run_async(
            factory.create_or_get(123456789)
        )

    record = registry.get_bot(123456789)

    assert record.status == "creating"
    assert record.token is None


def test_empty_name_response_is_rejected(registry):
    client = FakeClient([""])

    factory = make_factory(client, registry)

    with pytest.raises(
        BotFactoryError,
        match="запрос имени",
    ):
        run_async(
            factory.create_or_get(123456789)
        )

    assert registry.get_bot(123456789).status == "creating"


def test_inline_setup_failure_preserves_created_bot(registry):
    client = FakeClient(
        [
            "Choose a name.",
            "Choose a username.",
            f"Your bot is ready. {TOKEN}",
        ]
    )

    factory = make_factory(
        client,
        registry,
        bot_client_class=FailingFakeBotClient,
    )

    with pytest.raises(
        BotFactoryError,
        match="не удалось включить Inline Mode",
    ):
        run_async(
            factory.create_or_get(123456789)
        )

    record = registry.get_bot(
        123456789,
        include_token=True,
    )

    assert record.status == "active"
    assert record.inline_status == "failed"
    assert record.token == TOKEN


def test_failed_inline_setup_can_be_retried(registry):
    registry.reserve_bot(123456789)

    registry.activate_bot(
        123456789,
        "nexus12345678_bot",
        TOKEN,
    )

    registry.mark_inline_failed(123456789)

    client = FakeClient([])
    factory = make_factory(client, registry)

    record = run_async(
        factory.create_or_get(123456789)
    )

    assert record.status == "active"
    assert record.inline_status == "enabled"
    assert record.token == TOKEN
    assert client.conversation_calls == []


def test_invalid_timeout_is_rejected(registry):
    client = FakeClient([])

    with pytest.raises(ValueError):
        make_factory(
            client,
            registry,
            timeout=0,
        )


def test_invalid_username_attempts_is_rejected(registry):
    client = FakeClient([])

    with pytest.raises(ValueError):
        make_factory(
            client,
            registry,
            username_attempts=0,
        )


def test_invalid_owner_id_is_rejected(registry):
    client = FakeClient([])
    factory = make_factory(client, registry)

    with pytest.raises(ValueError):
        run_async(
            factory.create_or_get(0)
        )

    assert client.conversation_calls == []
