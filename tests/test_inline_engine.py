import asyncio

import pytest

from core.inline.engine import (
    InlineEngine,
    InlineEngineError,
)

OWNER_ID = 123456789
OTHER_ID = 987654321


class FakeBot:
    def __init__(self):
        self.inline_answers = []
        self.callback_answers = []

    async def answer_inline_query(
        self,
        inline_query_id,
        results,
        cache_time=0,
        is_personal=True,
    ):
        self.inline_answers.append({
            "inline_query_id": inline_query_id,
            "results": results,
            "cache_time": cache_time,
            "is_personal": is_personal,
        })

    async def answer_callback_query(
        self,
        callback_query_id,
        text=None,
        show_alert=False,
    ):
        self.callback_answers.append({
            "callback_query_id": callback_query_id,
            "text": text,
            "show_alert": show_alert,
        })


def run_async(coroutine):
    return asyncio.run(coroutine)


def make_inline_query(user_id=OWNER_ID, query=""):
    return {
        "id": "inline-123",
        "from": {
            "id": user_id,
        },
        "query": query,
    }


def make_callback(user_id=OWNER_ID, data="nexus:test:"):
    return {
        "id": "callback-123",
        "from": {
            "id": user_id,
        },
        "data": data,
    }


@pytest.fixture
def engine():
    bot = FakeBot()
    return InlineEngine(bot, OWNER_ID), bot


def test_invalid_owner_id():
    bot = FakeBot()

    with pytest.raises(ValueError):
        InlineEngine(bot, 0)

    with pytest.raises(ValueError):
        InlineEngine(bot, True)


def test_register_command(engine):
    instance, _ = engine

    async def handler(query, arguments):
        return []

    instance.register_command(
        "config",
        handler,
        "Настройки NEXUS",
    )

    assert "config" in instance.commands
    assert instance.commands["config"]["description"] == (
        "Настройки NEXUS"
    )


def test_register_command_normalizes_name(engine):
    instance, _ = engine

    instance.register_command(
        "  CONFIG ",
        lambda query, arguments: [],
    )

    assert "config" in instance.commands


def test_invalid_command_name(engine):
    instance, _ = engine

    with pytest.raises(ValueError):
        instance.register_command(
            "bad command",
            lambda query, arguments: [],
        )

    with pytest.raises(ValueError):
        instance.register_command(
            "config",
            None,
        )


def test_duplicate_command_is_rejected(engine):
    instance, _ = engine

    def handler(query, arguments):
        return []

    instance.register_command("config", handler)

    with pytest.raises(InlineEngineError):
        instance.register_command("config", handler)


def test_unregister_command(engine):
    instance, _ = engine

    instance.register_command(
        "config",
        lambda query, arguments: [],
    )

    assert instance.unregister_command("config")
    assert not instance.unregister_command("config")


def test_register_callback(engine):
    instance, _ = engine

    instance.register_callback(
        "save",
        lambda callback, payload: "Сохранено",
    )

    assert "save" in instance.callbacks


def test_duplicate_callback_is_rejected(engine):
    instance, _ = engine

    def handler(callback, payload):
        return None

    instance.register_callback("save", handler)

    with pytest.raises(InlineEngineError):
        instance.register_callback("save", handler)


def test_unregister_callback(engine):
    instance, _ = engine

    instance.register_callback(
        "save",
        lambda callback, payload: None,
    )

    assert instance.unregister_callback("save")
    assert not instance.unregister_callback("save")


def test_make_callback_data():
    data = InlineEngine.make_callback_data(
        "save",
        "config",
    )

    assert data == "nexus:save:config"


def test_callback_data_rejects_long_payload():
    with pytest.raises(ValueError):
        InlineEngine.make_callback_data(
            "save",
            "x" * 100,
        )


def test_callback_data_rejects_invalid_action():
    with pytest.raises(ValueError):
        InlineEngine.make_callback_data(
            "bad action",
        )


def test_parse_callback_data():
    result = InlineEngine._parse_callback_data(
        "nexus:save:config",
    )

    assert result == ("save", "config")


def test_parse_callback_data_rejects_invalid_values():
    assert InlineEngine._parse_callback_data(None) is None
    assert InlineEngine._parse_callback_data("wrong:save:test") is None
    assert InlineEngine._parse_callback_data("nexus:bad action:x") is None
    assert InlineEngine._parse_callback_data("x" * 100) is None


def test_empty_inline_query_returns_help(engine):
    instance, bot = engine

    instance.register_command(
        "config",
        lambda query, arguments: [],
        "Настройки",
    )

    instance.register_command(
        "modules",
        lambda query, arguments: [],
        "Модули",
    )

    run_async(
        instance.handle_inline_query(
            make_inline_query()
        )
    )

    results = bot.inline_answers[0]["results"]

    assert len(results) == 2
    assert results[0]["id"] == "help_config"
    assert results[1]["id"] == "help_modules"


def test_inline_command_receives_arguments(engine):
    instance, bot = engine
    received = {}

    async def handler(query, arguments):
        received["query"] = query
        received["arguments"] = arguments

        return [
            {
                "type": "article",
                "id": "result_1",
                "title": "Результат",
                "input_message_content": {
                    "message_text": "Работает",
                },
            }
        ]

    instance.register_command("config", handler)

    run_async(
        instance.handle_inline_query(
            make_inline_query(query="config theme dark")
        )
    )

    assert received["arguments"] == "theme dark"
    assert received["query"]["id"] == "inline-123"
    assert len(bot.inline_answers[0]["results"]) == 1


def test_unknown_inline_command_returns_empty_results(engine):
    instance, bot = engine

    run_async(
        instance.handle_inline_query(
            make_inline_query(query="unknown")
        )
    )

    assert bot.inline_answers[0]["results"] == []


def test_inline_query_rejects_other_user(engine):
    instance, bot = engine

    run_async(
        instance.handle_inline_query(
            make_inline_query(user_id=OTHER_ID)
        )
    )

    assert bot.inline_answers[0]["results"] == []
    assert bot.inline_answers[0]["cache_time"] == 0


def test_inline_handler_error_does_not_escape(engine):
    instance, bot = engine

    async def handler(query, arguments):
        raise RuntimeError("test error")

    instance.register_command("broken", handler)

    run_async(
        instance.handle_inline_query(
            make_inline_query(query="broken")
        )
    )

    assert bot.inline_answers[0]["results"] == []


def test_inline_handler_must_return_list(engine):
    instance, bot = engine

    instance.register_command(
        "broken",
        lambda query, arguments: "not a list",
    )

    run_async(
        instance.handle_inline_query(
            make_inline_query(query="broken")
        )
    )

    assert bot.inline_answers[0]["results"] == []


def test_callback_handler_receives_payload(engine):
    instance, bot = engine
    received = {}

    async def handler(callback, payload):
        received["callback"] = callback
        received["payload"] = payload
        return "Готово"

    instance.register_callback("save", handler)

    run_async(
        instance.handle_callback_query(
            make_callback(data="nexus:save:config")
        )
    )

    assert received["payload"] == "config"
    assert received["callback"]["id"] == "callback-123"

    assert bot.callback_answers[0]["text"] == "Готово"
    assert bot.callback_answers[0]["show_alert"] is False


def test_callback_rejects_other_user(engine):
    instance, bot = engine

    instance.register_callback(
        "save",
        lambda callback, payload: None,
    )

    run_async(
        instance.handle_callback_query(
            make_callback(
                user_id=OTHER_ID,
                data="nexus:save:config",
            )
        )
    )

    assert bot.callback_answers[0]["text"] == "Нет доступа"
    assert bot.callback_answers[0]["show_alert"] is True


def test_unknown_callback_is_rejected(engine):
    instance, bot = engine

    run_async(
        instance.handle_callback_query(
            make_callback(data="nexus:unknown:test")
        )
    )

    assert bot.callback_answers[0]["show_alert"] is True


def test_malformed_callback_is_rejected(engine):
    instance, bot = engine

    run_async(
        instance.handle_callback_query(
            make_callback(data="invalid")
        )
    )

    assert bot.callback_answers[0]["show_alert"] is True


def test_callback_handler_error_is_handled(engine):
    instance, bot = engine

    async def handler(callback, payload):
        raise RuntimeError("test error")

    instance.register_callback("broken", handler)

    run_async(
        instance.handle_callback_query(
            make_callback(data="nexus:broken:")
        )
    )

    assert bot.callback_answers[0]["text"] == (
        "Не удалось выполнить действие"
    )
    assert bot.callback_answers[0]["show_alert"] is True


def test_handle_update_dispatches_inline_query(engine):
    instance, bot = engine

    run_async(
        instance.handle_update({
            "update_id": 1,
            "inline_query": make_inline_query(),
        })
    )

    assert len(bot.inline_answers) == 1
    assert not bot.callback_answers


def test_handle_update_dispatches_callback(engine):
    instance, bot = engine

    run_async(
        instance.handle_update({
            "update_id": 2,
            "callback_query": make_callback(
                data="nexus:unknown:",
            ),
        })
    )

    assert len(bot.callback_answers) == 1
    assert not bot.inline_answers


def test_handle_update_ignores_unknown_update(engine):
    instance, bot = engine

    run_async(
        instance.handle_update({
            "update_id": 3,
            "message": {},
        })
    )

    assert not bot.inline_answers
    assert not bot.callback_answers


def test_handle_update_ignores_invalid_update(engine):
    instance, bot = engine

    run_async(instance.handle_update(None))

    assert not bot.inline_answers
    assert not bot.callback_answers
