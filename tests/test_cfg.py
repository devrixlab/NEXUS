
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from modules._system.cfg import ConfigModule


class FakeInlineManager:
    def __init__(self):
        self.commands = {}
        self.callbacks = {}
        self.bot = SimpleNamespace(
            edit_message_text=AsyncMock()
        )
        self.send_inline_result = AsyncMock()
        self.owner_id = 123

    def register_command(self, name, handler, description=""):
        self.commands[name] = {
            "handler": handler,
            "description": description,
        }

    def register_callback(self, action, handler):
        self.callbacks[action] = handler


class FakeNativeModule:
    name = "TestModule"
    version = "1.0.0"
    author = "NEXUS"
    description = "Тестовый модуль"

    config_schema = {
        "enabled": {
            "default": True,
            "type": "boolean",
            "description": "Включение модуля",
        },
        "mode": {
            "default": "normal",
            "type": "choice",
            "choices": ["normal", "fast", "slow"],
            "description": "Режим работы",
        },
        "delay": {
            "default": 10,
            "type": "integer",
            "description": "Задержка",
        },
        "title": {
            "default": "Default",
            "type": "string",
            "description": "Название",
        },
    }

    def __init__(self):
        self.config = {
            "enabled": True,
            "mode": "normal",
            "delay": 10,
            "title": "Default",
        }
        self._nexus_category = "system"
        self._nexus_source_path = "test_module.py"


class FakeModuleWithoutConfig:
    name = "BossAttacker"
    version = "1.0.0"
    author = "NEXUS"
    description = "Модуль без конфигурации"

    def __init__(self):
        self._nexus_category = "downloaded"
        self._nexus_source_path = "boss_attacker.py"


class FakeLoader:
    def __init__(self, modules=None):
        self.modules = modules or []


def run_async(coroutine):
    return asyncio.run(coroutine)


@pytest.fixture
def cfg_module(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    manager = FakeInlineManager()

    native_module = FakeNativeModule()
    downloaded_module = FakeModuleWithoutConfig()

    loader = FakeLoader([
        native_module,
        downloaded_module,
    ])

    client = SimpleNamespace(
        inline_manager=manager,
        loader=loader,
        add_event_handler=lambda *args, **kwargs: None,
    )

    module = ConfigModule(client)

    return module


def test_cfg_owner_check(monkeypatch, cfg_module):
    monkeypatch.setattr(
        "modules._system.cfg.is_owner",
        lambda user_id: user_id == 123,
    )

    assert cfg_module._owner(
        SimpleNamespace(sender_id=123)
    )

    assert not cfg_module._owner(
        SimpleNamespace(sender_id=456)
    )


def test_cfg_registers_inline_handlers(cfg_module):
    manager = cfg_module.inline_manager

    assert "cfg" in manager.commands

    expected_callbacks = {
        "cfg_refresh",
        "cfg_back",
        "cfg_cat",
        "cfg_mod",
        "cfg_toggle",
        "cfg_choice",
        "cfg_edit",
    }

    assert expected_callbacks.issubset(
        manager.callbacks.keys()
    )


def test_cfg_command_denies_non_owner(monkeypatch, cfg_module):
    monkeypatch.setattr(
        cfg_module,
        "_owner",
        lambda event: False,
    )

    event = SimpleNamespace(
        chat_id=-100123,
        sender_id=456,
        respond=AsyncMock(),
    )

    run_async(cfg_module.cfg_cmd(event))

    event.respond.assert_not_awaited()

    cfg_module.inline_manager.send_inline_result.assert_not_awaited()


def test_cfg_command_sends_inline_result(monkeypatch, cfg_module):
    monkeypatch.setattr(
        cfg_module,
        "_owner",
        lambda event: True,
    )

    event = SimpleNamespace(
        chat_id=-100123,
        sender_id=123,
        respond=AsyncMock(),
    )

    run_async(cfg_module.cfg_cmd(event))

    cfg_module.inline_manager.send_inline_result.assert_awaited_once_with(
        -100123,
        "cfg",
    )


def test_cfg_command_handles_missing_inline_manager(monkeypatch):
    monkeypatch.setattr(
        "modules._system.cfg.is_owner",
        lambda user_id: True,
    )

    module = ConfigModule(
        SimpleNamespace(
            add_event_handler=lambda *args, **kwargs: None,
        )
    )

    event = SimpleNamespace(
        sender_id=123,
        chat_id=-100123,
        respond=AsyncMock(),
    )

    run_async(module.cfg_cmd(event))

    event.respond.assert_awaited_once()
    assert "недоступны" in event.respond.await_args.args[0].lower()


def test_manager_available(cfg_module):
    assert cfg_module._manager_available()


def test_manager_unavailable_without_loader(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    module = ConfigModule(
        SimpleNamespace(
            add_event_handler=lambda *args, **kwargs: None,
        )
    )

    assert not module._manager_available()


def test_home_menu_contains_two_categories(cfg_module):
    text, keyboard = cfg_module._home_menu()

    assert "Конфигурация модулей" in text
    assert "Системные: 1" in text
    assert "Скачанные: 1" in text

    buttons = keyboard["inline_keyboard"]

    assert len(buttons) == 3
    assert buttons[0][0]["text"] == "🛠 Системные"
    assert buttons[1][0]["text"] == "📦 Скачанные"
    assert buttons[2][0]["text"] == "🔄 Обновить"


def test_home_menu_has_only_two_categories(cfg_module):
    _, keyboard = cfg_module._home_menu()

    category_buttons = keyboard["inline_keyboard"][:2]

    assert len(category_buttons) == 2


def test_inline_menu_returns_article(cfg_module):
    results = run_async(
        cfg_module._inline_menu({}, "")
    )

    assert len(results) == 1

    result = results[0]

    assert result["type"] == "article"
    assert result["id"] == "nexus_cfg"
    assert "reply_markup" in result
    assert "input_message_content" in result


def test_category_menu_system(cfg_module):
    text, keyboard = cfg_module._category_menu("system")

    assert "Системные" in text

    buttons = [
        button["text"]
        for row in keyboard["inline_keyboard"]
        for button in row
    ]

    assert any("TestModule" in button for button in buttons)
    assert len(keyboard["inline_keyboard"]) == 2


def test_category_menu_downloaded(cfg_module):
    text, keyboard = cfg_module._category_menu("downloaded")

    assert "Скачанные" in text

    buttons = [
        button["text"]
        for row in keyboard["inline_keyboard"]
        for button in row
    ]

    assert any("BossAttacker" in button for button in buttons)
    assert len(keyboard["inline_keyboard"]) == 2


def test_module_menu_shows_parameters(cfg_module):
    text, keyboard = cfg_module._module_menu("system", 0)

    assert "TestModule" in text
    assert "enabled" in text
    assert "mode" in text
    assert "delay" in text
    assert "title" in text

    assert len(keyboard["inline_keyboard"]) > 1


def test_module_without_config_is_displayed(cfg_module):
    text, keyboard = cfg_module._module_menu(
        "downloaded",
        0,
    )

    assert "BossAttacker" in text
    assert "нет настроек" in text.lower()

    assert len(keyboard["inline_keyboard"]) == 1


def test_module_menu_rejects_missing_module(cfg_module):
    text, keyboard = cfg_module._module_menu(
        "system",
        999,
    )

    assert "не загружен" in text.lower()
    assert len(keyboard["inline_keyboard"]) == 1


def test_refresh_edits_home_menu(cfg_module):
    callback = {
        "inline_message_id": "inline-message-123",
    }

    result = run_async(
        cfg_module._callback_refresh(callback, "")
    )

    assert result is None

    cfg_module.inline_manager.bot.edit_message_text.assert_awaited_once()

    kwargs = (
        cfg_module.inline_manager.bot
        .edit_message_text.await_args.kwargs
    )

    assert kwargs["inline_message_id"] == "inline-message-123"
    assert "Конфигурация модулей" in kwargs["text"]
    assert "reply_markup" in kwargs


def test_refresh_rejects_missing_inline_message_id(cfg_module):
    result = run_async(
        cfg_module._callback_refresh({}, "")
    )

    assert result == "Не удалось определить inline-сообщение"

    cfg_module.inline_manager.bot.edit_message_text.assert_not_awaited()


def test_category_callback_opens_system(cfg_module):
    callback = {
        "inline_message_id": "inline-123",
    }

    run_async(
        cfg_module._callback_category(callback, "s")
    )

    kwargs = (
        cfg_module.inline_manager.bot
        .edit_message_text.await_args.kwargs
    )

    assert "Системные" in kwargs["text"]


def test_category_callback_opens_downloaded(cfg_module):
    callback = {
        "inline_message_id": "inline-123",
    }

    run_async(
        cfg_module._callback_category(callback, "d")
    )

    kwargs = (
        cfg_module.inline_manager.bot
        .edit_message_text.await_args.kwargs
    )

    assert "Скачанные" in kwargs["text"]


def test_category_callback_rejects_invalid_category(cfg_module):
    result = run_async(
        cfg_module._callback_category({}, "x")
    )

    assert result == "Некорректная категория"


def test_module_callback_opens_module(cfg_module):
    callback = {
        "inline_message_id": "inline-123",
    }

    run_async(
        cfg_module._callback_module(callback, "s.0")
    )

    kwargs = (
        cfg_module.inline_manager.bot
        .edit_message_text.await_args.kwargs
    )

    assert "TestModule" in kwargs["text"]


def test_back_callback_opens_home(cfg_module):
    callback = {
        "inline_message_id": "inline-123",
    }

    run_async(
        cfg_module._callback_back(callback, "h")
    )

    kwargs = (
        cfg_module.inline_manager.bot
        .edit_message_text.await_args.kwargs
    )

    assert "Конфигурация модулей" in kwargs["text"]


def test_back_callback_opens_category(cfg_module):
    callback = {
        "inline_message_id": "inline-123",
    }

    run_async(
        cfg_module._callback_back(callback, "s")
    )

    kwargs = (
        cfg_module.inline_manager.bot
        .edit_message_text.await_args.kwargs
    )

    assert "Системные" in kwargs["text"]


def test_toggle_boolean_changes_value(cfg_module):
    callback = {
        "inline_message_id": "inline-123",
    }

    run_async(
        cfg_module._callback_toggle(callback, "s.0.0")
    )

    module = cfg_module.config_manager.get_modules("system")[0]

    assert module.config["enabled"] is False

    kwargs = (
        cfg_module.inline_manager.bot
        .edit_message_text.await_args.kwargs
    )

    assert "enabled" in kwargs["text"]


def test_toggle_boolean_can_be_enabled_again(cfg_module):
    callback = {
        "inline_message_id": "inline-123",
    }

    run_async(
        cfg_module._callback_toggle(callback, "s.0.0")
    )

    run_async(
        cfg_module._callback_toggle(callback, "s.0.0")
    )

    module = cfg_module.config_manager.get_modules("system")[0]

    assert module.config["enabled"] is True


def test_toggle_rejects_invalid_parameter(cfg_module):
    result = run_async(
        cfg_module._callback_toggle(
            {"inline_message_id": "inline-123"},
            "s.0.99",
        )
    )

    assert result == "Параметр больше не существует"


def test_toggle_rejects_non_boolean_parameter(cfg_module):
    result = run_async(
        cfg_module._callback_toggle(
            {"inline_message_id": "inline-123"},
            "s.0.1",
        )
    )

    assert result == "Это не логический параметр"


def test_choice_callback_changes_value(cfg_module):
    callback = {
        "inline_message_id": "inline-123",
    }

    run_async(
        cfg_module._callback_choice(callback, "s.0.1.1")
    )

    module = cfg_module.config_manager.get_modules("system")[0]

    assert module.config["mode"] == "fast"


def test_choice_callback_rejects_invalid_choice(cfg_module):
    result = run_async(
        cfg_module._callback_choice(
            {"inline_message_id": "inline-123"},
            "s.0.1.99",
        )
    )

    assert result == "Вариант больше не существует"


def test_edit_callback_creates_pending_edit(cfg_module):
    callback = {
        "inline_message_id": "inline-123",
    }

    result = run_async(
        cfg_module._callback_edit(callback, "s.0.2")
    )

    assert ".cfgvalue <значение>" in result

    pending = cfg_module._pending_edits[123]

    assert pending["key"] == "delay"
    assert pending["type"] == "integer"


def test_edit_callback_rejects_boolean(cfg_module):
    result = run_async(
        cfg_module._callback_edit(
            {"inline_message_id": "inline-123"},
            "s.0.0",
        )
    )

    assert result == "Этот тип нельзя редактировать таким способом"


def test_cfgvalue_updates_integer(monkeypatch, cfg_module):
    monkeypatch.setattr(
        "modules._system.cfg.is_owner",
        lambda user_id: user_id == 123,
    )

    run_async(
        cfg_module._callback_edit(
            {"inline_message_id": "inline-123"},
            "s.0.2",
        )
    )

    event = SimpleNamespace(
        sender_id=123,
        text=".cfgvalue 45",
        reply=AsyncMock(),
    )

    run_async(cfg_module.cfgvalue_cmd(event))

    module = cfg_module.config_manager.get_modules("system")[0]

    assert module.config["delay"] == 45

    event.reply.assert_awaited_once()
    assert "сохранён" in event.reply.await_args.args[0].lower()


def test_cfgvalue_updates_string(monkeypatch, cfg_module):
    monkeypatch.setattr(
        "modules._system.cfg.is_owner",
        lambda user_id: user_id == 123,
    )

    run_async(
        cfg_module._callback_edit(
            {"inline_message_id": "inline-123"},
            "s.0.3",
        )
    )

    event = SimpleNamespace(
        sender_id=123,
        text=".cfgvalue NewName",
        reply=AsyncMock(),
    )

    run_async(cfg_module.cfgvalue_cmd(event))

    module = cfg_module.config_manager.get_modules("system")[0]

    assert module.config["title"] == "NewName"


def test_cfgvalue_rejects_invalid_integer(monkeypatch, cfg_module):
    monkeypatch.setattr(
        "modules._system.cfg.is_owner",
        lambda user_id: user_id == 123,
    )

    run_async(
        cfg_module._callback_edit(
            {"inline_message_id": "inline-123"},
            "s.0.2",
        )
    )

    event = SimpleNamespace(
        sender_id=123,
        text=".cfgvalue abc",
        reply=AsyncMock(),
    )

    run_async(cfg_module.cfgvalue_cmd(event))

    module = cfg_module.config_manager.get_modules("system")[0]

    assert module.config["delay"] == 10
    assert "Некорректное значение" in event.reply.await_args.args[0]


def test_cfgvalue_requires_pending_edit(monkeypatch, cfg_module):
    monkeypatch.setattr(
        "modules._system.cfg.is_owner",
        lambda user_id: True,
    )

    event = SimpleNamespace(
        sender_id=123,
        text=".cfgvalue 50",
        reply=AsyncMock(),
    )

    run_async(cfg_module.cfgvalue_cmd(event))

    assert "Сначала выбери параметр" in event.reply.await_args.args[0]


def test_cfgvalue_denies_non_owner(monkeypatch, cfg_module):
    monkeypatch.setattr(
        "modules._system.cfg.is_owner",
        lambda user_id: False,
    )

    event = SimpleNamespace(
        sender_id=456,
        text=".cfgvalue 50",
        reply=AsyncMock(),
    )

    run_async(cfg_module.cfgvalue_cmd(event))

    event.reply.assert_not_awaited()


def test_native_config_is_persisted(cfg_module):
    module = cfg_module.config_manager.get_modules("system")[0]

    cfg_module.config_manager.set_value(
        module,
        "delay",
        99,
    )

    assert module.config["delay"] == 99

    with open("module_configs.json", encoding="utf-8") as file:
        import json
        data = json.load(file)

    module_id = cfg_module.config_manager._module_id(module)

    assert data[module_id]["delay"] == 99


def test_pending_edit_is_cleared_after_success(monkeypatch, cfg_module):
    monkeypatch.setattr(
        "modules._system.cfg.is_owner",
        lambda user_id: True,
    )

    run_async(
        cfg_module._callback_edit(
            {"inline_message_id": "inline-123"},
            "s.0.2",
        )
    )

    event = SimpleNamespace(
        sender_id=123,
        text=".cfgvalue 25",
        reply=AsyncMock(),
    )

    run_async(cfg_module.cfgvalue_cmd(event))

    assert 123 not in cfg_module._pending_edits
