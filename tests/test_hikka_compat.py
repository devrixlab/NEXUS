import asyncio

from hikka_compat.loader import (
    ConfigValue,
    ModuleConfig,
    Module,
    command,
)


class FakeClient:
    def __init__(self):
        self.handlers = []

    def add_event_handler(self, callback, event):
        self.handlers.append((callback, event))


def test_config_value_descriptor():
    class Example:
        limit = ConfigValue(10)

    obj = Example()

    assert obj.limit == 10

    obj.limit = 25

    assert obj.limit == 25


def test_module_config_stores_values():
    config = ModuleConfig(
        ConfigValue("limit", 10),
        ConfigValue("enabled", True),
    )

    assert config["limit"] == 10
    assert config["enabled"] is True

    config["limit"] = 20

    assert config.to_dict() == {
        "limit": 20,
        "enabled": True,
    }


def test_module_loads_and_saves_config(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    class ExampleModule(Module):
        limit = ConfigValue(10)

    client = FakeClient()
    module = ExampleModule(client)

    assert module.config["limit"] == 10

    module.config["limit"] = 25
    module._save_config_to_db()
    module._db.close()

    second_module = ExampleModule(client)

    assert second_module.config["limit"] == 25

    second_module._db.close()


def test_module_get_set_persists_data(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    class ExampleModule(Module):
        pass

    module = ExampleModule(FakeClient())

    module.set("test_key", {"value": 123})

    assert module.get("test_key") == {"value": 123}
    assert module.get("missing", "default") == "default"

    module._db.close()


def test_command_is_registered(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    class ExampleModule(Module):
        @command()
        async def ping(self, event):
            return "pong"

    client = FakeClient()
    module = ExampleModule(client)

    # Команда ping и служебная команда hcfg
    assert len(client.handlers) == 2

    module._db.close()
from hikka_compat.loader import watcher, callback_handler


def test_watcher_is_registered_and_executable(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("hikka_compat.loader.can_run", lambda user_id: True)

    class ExampleModule(Module):
        @watcher()
        async def watch_messages(self, event):
            return "watcher works"

    client = FakeClient()
    module = ExampleModule(client)

    # watcher + hcfg
    assert len(client.handlers) == 2

    watcher_handler = next(
        callback for callback, event in client.handlers
        if callback.__name__ == "wrapped"
    )

    class FakeEvent:
        sender_id = 123

    result = asyncio.run(watcher_handler(FakeEvent()))

    assert result == "watcher works"
    module._db.close()


def test_callback_is_registered_and_executable(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("hikka_compat.loader.can_run", lambda user_id: True)

    class ExampleModule(Module):
        @callback_handler()
        async def button_callback(self, event):
            return "callback works"

    client = FakeClient()
    module = ExampleModule(client)

    # callback + hcfg
    assert len(client.handlers) == 2

    callback_handler_func = client.handlers[0][0]

    class FakeEvent:
        sender_id = 123

    result = asyncio.run(callback_handler_func(FakeEvent()))

    assert result == "callback works"
    module._db.close()


def test_watcher_rejects_unauthorized_user(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("hikka_compat.loader.can_run", lambda user_id: False)

    class ExampleModule(Module):
        @watcher()
        async def watch_messages(self, event):
            raise AssertionError("Unauthorized handler was executed")

    client = FakeClient()
    module = ExampleModule(client)

    watcher_func = client.handlers[0][0]

    class FakeEvent:
        sender_id = 999

    result = asyncio.run(watcher_func(FakeEvent()))

    assert result is None
    module._db.close()