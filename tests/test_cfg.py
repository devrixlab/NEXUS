import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from modules.cfg import ConfigModule


@pytest.fixture
def cfg_module(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    client = SimpleNamespace(
        add_event_handler=lambda *args, **kwargs: None
    )

    module = ConfigModule(client)

    return module


def test_cfg_owner_check(monkeypatch, cfg_module):
    monkeypatch.setattr("modules.cfg.is_owner", lambda user_id: user_id == 123)

    assert cfg_module._is_owner(SimpleNamespace(sender_id=123))
    assert not cfg_module._is_owner(SimpleNamespace(sender_id=456))


def test_cfg_command_denies_non_owner(monkeypatch, cfg_module):
    monkeypatch.setattr(cfg_module, "_is_owner", lambda event: False)

    event = SimpleNamespace(respond=AsyncMock())

    asyncio.run(cfg_module.cfg_cmd(event))

    event.respond.assert_not_awaited()


def test_setprefix_denies_non_owner(monkeypatch, cfg_module):
    monkeypatch.setattr(cfg_module, "_is_owner", lambda event: False)

    event = SimpleNamespace(text=".setprefix !", reply=AsyncMock())

    asyncio.run(cfg_module.set_prefix(event))

    event.reply.assert_not_awaited()


def test_callback_denies_non_owner(cfg_module):
    event = SimpleNamespace(
        sender_id=456,
        answer=AsyncMock(),
        data=b"cfg_toggle_triggers",
        edit=AsyncMock(),
    )

    asyncio.run(cfg_module._callback_handler(event))

    event.answer.assert_awaited_once_with(
        "❌ У вас нет прав.",
        alert=True,
    )
    event.edit.assert_not_awaited()
    assert cfg_module.settings["triggers_enabled"] is True


def test_cfg_loads_default_settings(cfg_module):
    assert cfg_module.settings == {
        "prefix": "/",
        "triggers_enabled": True,
        "qr_bot_username": "@your_qr_bot",
    }
