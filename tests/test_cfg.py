
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from modules.cfg import ConfigModule


class FakeInlineManager:
    def __init__(self):
        self.commands = {}
        self.callbacks = {}
        self.bot = SimpleNamespace(
            edit_message_text=AsyncMock()
        )
        self.send_inline_result = AsyncMock()

    def register_command(self, name, handler, description=""):
        self.commands[name] = {
            "handler": handler,
            "description": description,
        }

    def register_callback(self, action, handler):
        self.callbacks[action] = handler


@pytest.fixture
def cfg_module(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    manager = FakeInlineManager()

    client = SimpleNamespace(
    inline_manager=manager,
    add_event_handler=lambda *args, **kwargs: None,
)

    module = ConfigModule(client)

    return module


def run_async(coroutine):
    return asyncio.run(coroutine)


def test_cfg_owner_check(monkeypatch, cfg_module):
    monkeypatch.setattr(
        "modules.cfg.is_owner",
        lambda user_id: user_id == 123,
    )

    assert cfg_module._is_owner(
        SimpleNamespace(sender_id=123)
    )

    assert not cfg_module._is_owner(
        SimpleNamespace(sender_id=456)
    )


def test_cfg_registers_inline_handlers(cfg_module):
    manager = cfg_module.inline_manager

    assert "cfg" in manager.commands

    assert "cfg_refresh" in manager.callbacks
    assert "cfg_toggle" in manager.callbacks
    assert "cfg_prefix" in manager.callbacks


def test_cfg_command_denies_non_owner(monkeypatch, cfg_module):
    monkeypatch.setattr(
        cfg_module,
        "_is_owner",
        lambda event: False,
    )

    event = SimpleNamespace(
        chat_id=-100123,
        respond=AsyncMock(),
    )

    run_async(cfg_module.cfg_cmd(event))

    event.respond.assert_not_awaited()
    cfg_module.inline_manager.send_inline_result.assert_not_awaited()


def test_cfg_command_sends_inline_result(monkeypatch, cfg_module):
    monkeypatch.setattr(
        cfg_module,
        "_is_owner",
        lambda event: True,
    )

    event = SimpleNamespace(
        chat_id=-100123,
        respond=AsyncMock(),
    )

    run_async(cfg_module.cfg_cmd(event))

    cfg_module.inline_manager.send_inline_result.assert_awaited_once_with(
        -100123,
        "cfg",
    )


def test_cfg_command_handles_missing_inline_manager(monkeypatch):
    monkeypatch.setattr(
        "modules.cfg.is_owner",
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
    assert "недоступна" in event.respond.await_args.args[0]


def test_cfg_loads_default_settings(cfg_module):
    assert cfg_module.settings == {
        "prefix": "/",
        "triggers_enabled": True,
        "qr_bot_username": "@your_qr_bot",
    }


def test_cfg_builds_inline_menu(cfg_module):
    text, keyboard = cfg_module._get_menu()

    assert "Настройки NEXUS" in text
    assert "Префикс: /" in text
    assert "Триггеры: ВКЛ" in text

    buttons = keyboard["inline_keyboard"]

    assert len(buttons) == 3
    assert buttons[0][0]["text"] == "🔧 Изменить префикс"
    assert buttons[1][0]["text"] == "🔔 Триггеры: ВКЛ"
    assert buttons[2][0]["text"] == "🔄 Обновить"


def test_inline_menu_returns_article(cfg_module):
    results = run_async(
        cfg_module._inline_menu({}, "")
    )

    assert len(results) == 1

    result = results[0]

    assert result["type"] == "article"
    assert result["id"] == "nexus_cfg_menu"
    assert "reply_markup" in result
    assert "input_message_content" in result


def test_refresh_edits_inline_message(cfg_module):
    callback = {
        "inline_message_id": "inline-message-123",
    }

    result = run_async(
        cfg_module._callback_refresh(callback, "")
    )

    assert result == "Меню обновлено"

    cfg_module.inline_manager.bot.edit_message_text.assert_awaited_once()

    kwargs = (
        cfg_module.inline_manager.bot
        .edit_message_text.await_args.kwargs
    )

    assert kwargs["inline_message_id"] == "inline-message-123"
    assert "Настройки NEXUS" in kwargs["text"]
    assert "reply_markup" in kwargs


def test_refresh_rejects_missing_inline_message_id(cfg_module):
    result = run_async(
        cfg_module._callback_refresh({}, "")
    )

    assert result == "Не удалось определить сообщение"

    cfg_module.inline_manager.bot.edit_message_text.assert_not_awaited()


def test_toggle_triggers_changes_and_saves(cfg_module):
    result = run_async(
        cfg_module._callback_toggle(
            {"inline_message_id": "inline-123"},
            "",
        )
    )

    assert result == "Меню обновлено"
    assert cfg_module.settings["triggers_enabled"] is False

    cfg_module.inline_manager.bot.edit_message_text.assert_awaited_once()


def test_toggle_triggers_can_be_enabled_again(cfg_module):
    cfg_module.settings["triggers_enabled"] = False

    run_async(
        cfg_module._callback_toggle(
            {"inline_message_id": "inline-123"},
            "",
        )
    )

    assert cfg_module.settings["triggers_enabled"] is True


def test_toggle_rolls_back_when_save_fails(monkeypatch, cfg_module):
    monkeypatch.setattr(
        cfg_module,
        "_save_settings",
        lambda: False,
    )

    result = run_async(
        cfg_module._callback_toggle(
            {"inline_message_id": "inline-123"},
            "",
        )
    )

    assert result == "Не удалось сохранить настройки"
    assert cfg_module.settings["triggers_enabled"] is True

    cfg_module.inline_manager.bot.edit_message_text.assert_not_awaited()


def test_prefix_callback_returns_instruction(cfg_module):
    result = run_async(
        cfg_module._callback_prefix({}, "")
    )

    assert ".setprefix !" in result


def test_setprefix_denies_non_owner(monkeypatch, cfg_module):
    monkeypatch.setattr(
        cfg_module,
        "_is_owner",
        lambda event: False,
    )

    event = SimpleNamespace(
        text=".setprefix !",
        reply=AsyncMock(),
    )

    run_async(cfg_module.set_prefix(event))

    event.reply.assert_not_awaited()


def test_setprefix_changes_setting(monkeypatch ,cfg_module):
    monkeypatch.setattr(
    cfg_module,
    "_is_owner",
    lambda event: True,
)

    event = SimpleNamespace(
    sender_id=123,
    text=".setprefix !",
    reply=AsyncMock(),
)

    run_async(cfg_module.set_prefix(event))

    assert cfg_module.settings["prefix"] == "!"
    event.reply.assert_awaited_once()


def test_setprefix_rejects_multiple_characters(monkeypatch, cfg_module):
    monkeypatch.setattr(
    cfg_module,
    "_is_owner",
    lambda event: True,
)

    event = SimpleNamespace(
    sender_id=123,
    text=".setprefix abc",
    reply=AsyncMock(),
)

    run_async(cfg_module.set_prefix(event))

    assert cfg_module.settings["prefix"] == "/"

    assert "одним символом" in (
        event.reply.await_args.args[0]
    )


def test_setprefix_rejects_missing_argument(monkeypatch, cfg_module):
    monkeypatch.setattr(
    cfg_module,
    "_is_owner",
    lambda event: True,
)

    event = SimpleNamespace(
    sender_id=123,
    text=".setprefix ",
    reply=AsyncMock(),
)

    run_async(cfg_module.set_prefix(event))

    assert "Формат" in event.reply.await_args.args[0]


def test_setprefix_rolls_back_when_save_fails(monkeypatch, cfg_module):
    monkeypatch.setattr(
    cfg_module,
    "_is_owner",
    lambda event: True,
)

    monkeypatch.setattr(
        cfg_module,
        "_save_settings",
        lambda: False,
    )

    event = SimpleNamespace(
    sender_id=123,
    text=".setprefix !",
    reply=AsyncMock(),
)

    run_async(cfg_module.set_prefix(event))

    assert cfg_module.settings["prefix"] == "/"
    assert "Не удалось сохранить" in event.reply.await_args.args[0]


def test_settings_are_saved_and_reloaded(cfg_module):
    cfg_module.settings["prefix"] = "!"
    cfg_module.settings["triggers_enabled"] = False

    assert cfg_module._save_settings()

    new_module = ConfigModule(
    SimpleNamespace(
        inline_manager=FakeInlineManager(),
        add_event_handler=lambda *args, **kwargs: None,
    )
)

    assert new_module.settings["prefix"] == "!"
    assert new_module.settings["triggers_enabled"] is False
