
import asyncio
from dataclasses import dataclass

import pytest

from core.inline.engine import InlineEngineError
from core.inline.manager import (
    InlineManager,
    InlineManagerError,
)

OWNER_ID = 123456789
TOKEN = "123456789:TEST_SECRET_TOKEN_123456789012345"


@dataclass
class FakeRecord:
    internal_id: str = "NX-12345678"
    owner_id: int = OWNER_ID
    username: str = "nexus12345678_bot"
    status: str = "active"
    token: str = TOKEN


class FakeFactory:
    def __init__(self, client, registry):
        self.client = client
        self.registry = registry
        self.calls = 0
        self.record = FakeRecord()

    async def create_or_get(self, owner_id):
        self.calls += 1
        assert owner_id == OWNER_ID
        return self.record


class FakeBot:
    def __init__(self, token):
        self.token = token
        self.is_running = False
        self.handler = None
        self.start_calls = 0
        self.stop_calls = 0
        self.fail_start = False
        self.cancel_start = False
        self.stop_error_once = False

    async def start(self, handler):
        self.start_calls += 1

        if self.cancel_start:
            raise asyncio.CancelledError

        if self.fail_start:
            raise RuntimeError("test start error")

        self.handler = handler
        self.is_running = True

        return {"id": OWNER_ID}

    async def stop(self):
        self.stop_calls += 1

        if self.stop_error_once:
            self.stop_error_once = False
            raise RuntimeError("test stop error")

        self.is_running = False


class FakeEngine:
    def __init__(self, bot_client, owner_id):
        from core.inline.engine import InlineEngine

        self._engine = InlineEngine(
            bot_client,
            owner_id,
        )

    @property
    def commands(self):
        return self._engine.commands

    @property
    def callbacks(self):
        return self._engine.callbacks

    def register_command(self, *args, **kwargs):
        return self._engine.register_command(*args, **kwargs)

    def unregister_command(self, *args, **kwargs):
        return self._engine.unregister_command(*args, **kwargs)

    def register_callback(self, *args, **kwargs):
        return self._engine.register_callback(*args, **kwargs)

    def unregister_callback(self, *args, **kwargs):
        return self._engine.unregister_callback(*args, **kwargs)

    async def handle_update(self, update):
        return await self._engine.handle_update(update)


class FakeBotClass:
    instances = []
    fail_start = False
    cancel_start = False
    stop_error_once = False

    def __new__(cls, token):
        instance = FakeBot(token)
        instance.fail_start = cls.fail_start
        instance.cancel_start = cls.cancel_start
        instance.stop_error_once = cls.stop_error_once
        cls.instances.append(instance)
        return instance


@pytest.fixture
def manager():
    FakeBotClass.instances = []
    FakeBotClass.fail_start = False
    FakeBotClass.cancel_start = False
    FakeBotClass.stop_error_once = False

    return InlineManager(
        client=object(),
        registry=object(),
        owner_id=OWNER_ID,
        factory_class=FakeFactory,
        bot_client_class=FakeBotClass,
    )


def run_async(coroutine):
    return asyncio.run(coroutine)


def test_invalid_owner_id():
    with pytest.raises(ValueError):
        InlineManager(
            object(),
            object(),
            0,
            factory_class=FakeFactory,
            bot_client_class=FakeBotClass,
        )

    with pytest.raises(ValueError):
        InlineManager(
            object(),
            object(),
            True,
            factory_class=FakeFactory,
            bot_client_class=FakeBotClass,
        )


def test_register_command_before_start(manager):
    async def handler(query, arguments):
        return []

    manager.register_command("config", handler, "Настройки")

    assert "config" in manager._commands
    assert manager.engine is None


def test_register_callback_before_start(manager):
    async def handler(callback, payload):
        return "Готово"

    manager.register_callback("save", handler)

    assert "save" in manager._callbacks
    assert manager.engine is None


def test_duplicate_command_is_rejected(manager):
    def handler(query, arguments):
        return []

    manager.register_command("config", handler)

    with pytest.raises(InlineEngineError):
        manager.register_command("config", handler)


def test_duplicate_callback_is_rejected(manager):
    def handler(callback, payload):
        return None

    manager.register_callback("save", handler)

    with pytest.raises(InlineEngineError):
        manager.register_callback("save", handler)


def test_unregister_command(manager):
    manager.register_command(
        "config",
        lambda query, arguments: [],
    )

    assert manager.unregister_command("config")
    assert not manager.unregister_command("config")


def test_unregister_callback(manager):
    manager.register_callback(
        "save",
        lambda callback, payload: None,
    )

    assert manager.unregister_callback("save")
    assert not manager.unregister_callback("save")


def test_start_creates_and_starts_bot(manager):
    record = run_async(manager.start())

    assert record.internal_id == "NX-12345678"
    assert manager.is_running
    assert manager.username == "nexus12345678_bot"
    assert manager.internal_id == "NX-12345678"

    bot = FakeBotClass.instances[0]

    assert bot.token == TOKEN
    assert bot.handler is not None


def test_start_registers_pending_handlers(manager):
    async def command_handler(query, arguments):
        return []

    async def callback_handler(callback, payload):
        return "Готово"

    manager.register_command(
        "config",
        command_handler,
        "Настройки",
    )

    manager.register_callback("save", callback_handler)

    run_async(manager.start())

    assert "config" in manager.engine.commands
    assert "save" in manager.engine.callbacks


def test_register_handlers_after_start(manager):
    run_async(manager.start())

    manager.register_command(
        "modules",
        lambda query, arguments: [],
    )

    manager.register_callback(
        "refresh",
        lambda callback, payload: "Обновлено",
    )

    assert "modules" in manager.engine.commands
    assert "refresh" in manager.engine.callbacks


def test_unregister_handlers_after_start(manager):
    run_async(manager.start())

    manager.register_command(
        "config",
        lambda query, arguments: [],
    )

    manager.register_callback(
        "save",
        lambda callback, payload: None,
    )

    assert manager.unregister_command("config")
    assert manager.unregister_callback("save")

    assert "config" not in manager.engine.commands
    assert "save" not in manager.engine.callbacks


def test_start_is_idempotent(manager):
    async def scenario():
        first = await manager.start()
        second = await manager.start()

        assert first is second
        assert len(FakeBotClass.instances) == 1
        assert manager.factory.calls == 1

    run_async(scenario())


def test_stop_closes_bot(manager):
    async def scenario():
        await manager.start()
        bot = manager.bot

        await manager.stop()

        assert bot.stop_calls == 1
        assert not manager.is_running
        assert manager.bot is None
        assert manager.engine is None
        assert manager.bot_record is None

    run_async(scenario())


def test_stop_without_start(manager):
    run_async(manager.stop())

    assert manager.bot is None
    assert not manager.is_running


def test_start_rejects_inactive_record(manager):
    manager.factory.record.status = "creating"

    with pytest.raises(InlineManagerError, match="не активирован"):
        run_async(manager.start())

    assert not FakeBotClass.instances


def test_start_rejects_missing_token(manager):
    manager.factory.record.token = None

    with pytest.raises(InlineManagerError, match="отсутствует токен"):
        run_async(manager.start())

    assert not FakeBotClass.instances


def test_start_failure_cleans_up_bot(manager):
    FakeBotClass.fail_start = True

    with pytest.raises(InlineManagerError, match="Не удалось запустить"):
        run_async(manager.start())

    bot = FakeBotClass.instances[0]

    assert bot.stop_calls == 1
    assert manager.bot is None
    assert manager.engine is None
    assert not manager.is_running


def test_start_can_be_retried_after_failure(manager):
    async def scenario():
        FakeBotClass.fail_start = True

        with pytest.raises(InlineManagerError):
            await manager.start()

        FakeBotClass.fail_start = False

        record = await manager.start()

        assert record.status == "active"
        assert manager.is_running
        assert len(FakeBotClass.instances) == 2

    run_async(scenario())


def test_start_uses_factory_once(manager):
    run_async(manager.start())

    assert manager.factory.calls == 1


def test_engine_receives_owner_id(manager):
    manager.engine_class = FakeEngine

    run_async(manager.start())

    assert manager.engine is not None
    assert manager.engine._engine.owner_id == OWNER_ID


def test_manager_exposes_empty_properties_before_start(manager):
    assert manager.internal_id is None
    assert manager.username is None
    assert manager.is_running is False


def test_command_registration_rejects_invalid_name(manager):
    with pytest.raises(ValueError):
        manager.register_command(
            "bad command",
            lambda query, arguments: [],
        )


def test_callback_registration_rejects_invalid_action(manager):
    with pytest.raises(ValueError):
        manager.register_callback(
            "bad action",
            lambda callback, payload: None,
        )


def test_stop_failure_preserves_manager_state(manager):
    async def scenario():
        await manager.start()

        bot = manager.bot
        engine = manager.engine
        record = manager.bot_record

        bot.stop_error_once = True

        with pytest.raises(RuntimeError, match="test stop error"):
            await manager.stop()

        assert manager.bot is bot
        assert manager.engine is engine
        assert manager.bot_record is record
        assert manager.is_running

        await manager.stop()

        assert bot.stop_calls == 2
        assert manager.bot is None
        assert manager.engine is None
        assert manager.bot_record is None

    run_async(scenario())


def test_start_cancellation_cleans_up_and_propagates(manager):
    FakeBotClass.cancel_start = True

    async def scenario():
        with pytest.raises(asyncio.CancelledError):
            await manager.start()

        bot = FakeBotClass.instances[0]

        assert bot.stop_calls == 1
        assert not bot.is_running
        assert manager.bot is None
        assert manager.engine is None
        assert manager.bot_record is None

    run_async(scenario())


def test_start_cancellation_is_not_hidden_by_cleanup_error(manager):
    FakeBotClass.cancel_start = True
    FakeBotClass.stop_error_once = True

    async def scenario():
        with pytest.raises(asyncio.CancelledError):
            await manager.start()

        bot = FakeBotClass.instances[0]

        assert bot.stop_calls == 1
        assert manager.bot is None
        assert manager.engine is None

    run_async(scenario())


def test_failed_live_registration_does_not_change_manager_registry(manager):
    run_async(manager.start())

    original_register = manager.engine.register_command

    def failing_register(*args, **kwargs):
        raise RuntimeError("registration failed")

    manager.engine.register_command = failing_register

    with pytest.raises(RuntimeError, match="registration failed"):
        manager.register_command(
            "broken",
            lambda query, arguments: [],
        )

    assert "broken" not in manager._commands

    manager.engine.register_command = original_register


def test_failed_live_callback_registration_does_not_change_manager_registry(
    manager,
):
    run_async(manager.start())

    original_register = manager.engine.register_callback

    def failing_register(*args, **kwargs):
        raise RuntimeError("registration failed")

    manager.engine.register_callback = failing_register

    with pytest.raises(RuntimeError, match="registration failed"):
        manager.register_callback(
            "broken",
            lambda callback, payload: None,
        )

    assert "broken" not in manager._callbacks

    manager.engine.register_callback = original_register


def test_stop_then_start_reuses_factory_record(manager):
    async def scenario():
        first_record = await manager.start()
        first_bot = manager.bot

        await manager.stop()

        second_record = await manager.start()
        second_bot = manager.bot

        assert first_record is second_record
        assert first_bot is not second_bot
        assert manager.factory.calls == 2
        assert manager.is_running

    run_async(scenario())


def test_start_replaces_bot_after_polling_stops(manager):
    async def scenario():
        await manager.start()

        first_bot = manager.bot
        first_engine = manager.engine
        first_record = manager.bot_record

        # Имитируем завершение polling из-за постоянной ошибки API.
        first_bot.is_running = False

        assert not manager.is_running

        second_record = await manager.start()
        second_bot = manager.bot

        assert second_record is first_record
        assert second_bot is not first_bot
        assert manager.engine is not first_engine
        assert first_bot.stop_calls == 1
        assert second_bot.start_calls == 1
        assert manager.factory.calls == 2
        assert manager.is_running

        await manager.stop()

    run_async(scenario())


def test_start_does_not_replace_stale_bot_if_cleanup_fails(manager):
    async def scenario():
        await manager.start()

        old_bot = manager.bot
        old_engine = manager.engine
        old_record = manager.bot_record

        old_bot.is_running = False
        old_bot.stop_error_once = True

        with pytest.raises(RuntimeError, match="test stop error"):
            await manager.start()

        assert manager.bot is old_bot
        assert manager.engine is old_engine
        assert manager.bot_record is old_record
        assert len(FakeBotClass.instances) == 1
        assert manager.factory.calls == 1

        # Повторный запуск должен сначала успешно очистить старый клиент.
        await manager.start()

        assert len(FakeBotClass.instances) == 2
        assert manager.bot is not old_bot
        assert old_bot.stop_calls == 2
        assert manager.is_running

        await manager.stop()

    run_async(scenario())


def test_stop_clears_state_after_stale_polling(manager):
    async def scenario():
        await manager.start()

        bot = manager.bot
        bot.is_running = False

        assert not manager.is_running

        await manager.stop()

        assert bot.stop_calls == 1
        assert manager.bot is None
        assert manager.engine is None
        assert manager.bot_record is None

    run_async(scenario())


def test_start_does_not_create_duplicate_while_bot_is_running(manager):
    async def scenario():
        first_record = await manager.start()
        first_bot = manager.bot

        second_record = await manager.start()

        assert second_record is first_record
        assert manager.bot is first_bot
        assert len(FakeBotClass.instances) == 1
        assert manager.factory.calls == 1
        assert first_bot.start_calls == 1

        await manager.stop()

    run_async(scenario())
