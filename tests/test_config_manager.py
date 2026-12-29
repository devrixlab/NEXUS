
import json
from types import SimpleNamespace

import pytest

from core.config_manager import ConfigManager
from hikka_compat.loader import (
    ConfigValue,
    ModuleConfig,
    validators,
)


class FakeLoader:
    def __init__(self, modules=None):
        self.modules = modules or []


class NativeModule:
    name = "NativeTest"
    version = "1.0"
    author = "NEXUS"
    description = "Native test module"

    config_schema = {
        "enabled": {
            "type": "boolean",
            "default": True,
            "description": "Enable module",
        },
        "delay": {
            "type": "integer",
            "default": 30,
            "description": "Delay in seconds",
        },
        "mode": {
            "type": "choice",
            "default": "normal",
            "choices": ["normal", "fast"],
            "description": "Execution mode",
        },
    }

    def __init__(self):
        self.config = {
            "enabled": True,
            "delay": 30,
            "mode": "normal",
        }
        self._nexus_category = "system"
        self._nexus_source_path = "/modules/_system/native.py"


class HikkaModule:
    name = "HikkaTest"

    def __init__(self, fail_save=False):
        self.config = ModuleConfig(
            ConfigValue(
                "Bot",
                "@example",
                "Bot username",
                validator=validators.String(),
            ),
            ConfigValue(
                "CheckInterval",
                30,
                "Check interval",
                validator=validators.Integer(),
            ),
            ConfigValue(
                "Enabled",
                True,
                "Enable module",
                validator=validators.Boolean(),
            ),
            ConfigValue(
                "Mode",
                "normal",
                "Execution mode",
                validator=validators.Choice(
                    possible_values=["normal", "fast"],
                ),
            ),
        )

        self._nexus_category = "downloaded"
        self._nexus_source_path = (
            "/modules/_downloaded/hikka_test.py"
        )
        self.fail_save = fail_save
        self.save_calls = 0

    def _save_config_to_db(self):
        self.save_calls += 1

        if self.fail_save:
            raise RuntimeError("Database error")


@pytest.fixture
def native_module():
    return NativeModule()


@pytest.fixture
def hikka_module():
    return HikkaModule()


@pytest.fixture
def manager(tmp_path):
    return ConfigManager(
        FakeLoader(),
        native_config_file=str(
            tmp_path / "module_configs.json"
        ),
    )


# --------------------------------------------------
# Initialization
# --------------------------------------------------


def test_manager_requires_loader():
    with pytest.raises(ValueError):
        ConfigManager(None)


def test_manager_loads_empty_native_config(tmp_path):
    path = tmp_path / "configs.json"

    manager = ConfigManager(
        FakeLoader(),
        native_config_file=str(path),
    )

    assert manager._native_configs == {}


def test_manager_loads_existing_native_config(tmp_path):
    path = tmp_path / "configs.json"
    data = {"system:/test.py": {"enabled": False}}

    path.write_text(
        json.dumps(data),
        encoding="utf-8",
    )

    manager = ConfigManager(
        FakeLoader(),
        native_config_file=str(path),
    )

    assert manager._native_configs == data


def test_manager_handles_invalid_json(tmp_path):
    path = tmp_path / "configs.json"
    path.write_text("{invalid", encoding="utf-8")

    manager = ConfigManager(
        FakeLoader(),
        native_config_file=str(path),
    )

    assert manager._native_configs == {}


# --------------------------------------------------
# Module discovery
# --------------------------------------------------


def test_get_modules_returns_all_categories(
    manager,
    native_module,
    hikka_module,
):
    manager.loader.modules = [
        native_module,
        hikka_module,
    ]

    assert manager.get_modules() == [
        native_module,
        hikka_module,
    ]


def test_get_modules_filters_system(
    manager,
    native_module,
    hikka_module,
):
    manager.loader.modules = [
        native_module,
        hikka_module,
    ]

    assert manager.get_modules("system") == [
        native_module,
    ]


def test_get_modules_filters_downloaded(
    manager,
    native_module,
    hikka_module,
):
    manager.loader.modules = [
        native_module,
        hikka_module,
    ]

    assert manager.get_modules("downloaded") == [
        hikka_module,
    ]


def test_get_modules_rejects_unknown_category(manager):
    with pytest.raises(ValueError):
        manager.get_modules("unknown")


def test_get_modules_uses_dynamic_loader_list(
    manager,
    native_module,
):
    assert manager.get_modules() == []

    manager.loader.modules.append(native_module)

    assert manager.get_modules() == [native_module]


# --------------------------------------------------
# Configuration detection
# --------------------------------------------------


def test_hikka_module_has_config(manager, hikka_module):
    assert manager.has_config(hikka_module) is True


def test_native_module_has_config(manager, native_module):
    assert manager.has_config(native_module) is True


def test_module_without_config_is_unsupported(manager):
    module = SimpleNamespace(
        name="NoConfig",
        config={},
    )

    assert manager.has_config(module) is False

    result = manager.get_config(module)

    assert result == {
        "supported": False,
        "parameters": [],
    }


def test_empty_hikka_config_is_not_supported(manager):
    module = SimpleNamespace(
        config=ModuleConfig(),
    )

    assert manager.has_config(module) is False


# --------------------------------------------------
# Hikka configuration reading
# --------------------------------------------------


def test_get_hikka_config_parameters(manager, hikka_module):
    result = manager.get_config(hikka_module)

    assert result["supported"] is True

    parameters = {
        item["key"]: item
        for item in result["parameters"]
    }

    assert parameters["Bot"]["value"] == "@example"
    assert parameters["Bot"]["default"] == "@example"
    assert parameters["Bot"]["type"] == "string"
    assert parameters["Bot"]["description"] == "Bot username"

    assert parameters["CheckInterval"]["value"] == 30
    assert parameters["CheckInterval"]["type"] == "integer"

    assert parameters["Enabled"]["value"] is True
    assert parameters["Enabled"]["type"] == "boolean"

    assert parameters["Mode"]["type"] == "choice"
    assert parameters["Mode"]["choices"] == [
        "normal",
        "fast",
    ]


def test_get_hikka_config_reflects_current_values(
    manager,
    hikka_module,
):
    hikka_module.config["Bot"] = "@changed"

    result = manager.get_config(hikka_module)

    parameters = {
        item["key"]: item
        for item in result["parameters"]
    }

    assert parameters["Bot"]["value"] == "@changed"


# --------------------------------------------------
# Native configuration reading
# --------------------------------------------------


def test_get_native_config_parameters(
    manager,
    native_module,
):
    result = manager.get_config(native_module)

    assert result["supported"] is True

    parameters = {
        item["key"]: item
        for item in result["parameters"]
    }

    assert parameters["enabled"]["value"] is True
    assert parameters["delay"]["value"] == 30
    assert parameters["mode"]["choices"] == [
        "normal",
        "fast",
    ]


def test_native_config_uses_saved_values(
    manager,
    native_module,
):
    module_id = manager._module_id(native_module)

    manager._native_configs[module_id] = {
        "enabled": False,
        "delay": 60,
    }

    result = manager.get_config(native_module)

    parameters = {
        item["key"]: item
        for item in result["parameters"]
    }

    assert parameters["enabled"]["value"] is False
    assert parameters["delay"]["value"] == 60


# --------------------------------------------------
# Type detection
# --------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (True, "boolean"),
        (False, "boolean"),
        (10, "integer"),
        (1.5, "float"),
        ("text", "string"),
        ([1, 2], "list"),
        ({"a": 1}, "dict"),
        (None, "any"),
    ],
)
def test_type_from_value(manager, value, expected):
    assert manager._type_from_value(value) == expected


# --------------------------------------------------
# Value validation
# --------------------------------------------------


@pytest.mark.parametrize(
    ("value", "config_type"),
    [
        (True, "boolean"),
        (10, "integer"),
        (1.5, "float"),
        ("text", "string"),
        ([1, 2], "list"),
        ({"a": 1}, "dict"),
        (None, "any"),
    ],
)
def test_validate_value_accepts_correct_types(
    manager,
    value,
    config_type,
):
    result = manager._validate_value(
        "test",
        value,
        config_type,
    )

    assert result == value


def test_validate_integer_rejects_boolean(manager):
    with pytest.raises(TypeError):
        manager._validate_value(
            "delay",
            True,
            "integer",
        )


def test_validate_boolean_rejects_integer(manager):
    with pytest.raises(TypeError):
        manager._validate_value(
            "enabled",
            1,
            "boolean",
        )


def test_validate_string_rejects_integer(manager):
    with pytest.raises(TypeError):
        manager._validate_value(
            "name",
            123,
            "string",
        )


def test_validate_choice_accepts_allowed_value(manager):
    assert manager._validate_value(
        "mode",
        "fast",
        "choice",
        ["normal", "fast"],
    ) == "fast"


def test_validate_choice_rejects_unknown_value(manager):
    with pytest.raises(ValueError):
        manager._validate_value(
            "mode",
            "unknown",
            "choice",
            ["normal", "fast"],
        )


def test_validate_rejects_unknown_type(manager):
    with pytest.raises(ValueError):
        manager._validate_value(
            "value",
            "test",
            "unknown",
        )


# --------------------------------------------------
# Hikka configuration modification
# --------------------------------------------------


def test_set_hikka_string(manager, hikka_module):
    result = manager.set_value(
        hikka_module,
        "Bot",
        "@new_bot",
    )

    assert result["saved"] is True
    assert hikka_module.config["Bot"] == "@new_bot"
    assert hikka_module.save_calls == 1


def test_set_hikka_integer(manager, hikka_module):
    manager.set_value(
        hikka_module,
        "CheckInterval",
        60,
    )

    assert hikka_module.config["CheckInterval"] == 60


def test_set_hikka_boolean(manager, hikka_module):
    manager.set_value(
        hikka_module,
        "Enabled",
        False,
    )

    assert hikka_module.config["Enabled"] is False


def test_set_hikka_choice(manager, hikka_module):
    manager.set_value(
        hikka_module,
        "Mode",
        "fast",
    )

    assert hikka_module.config["Mode"] == "fast"


def test_set_hikka_rejects_unknown_key(
    manager,
    hikka_module,
):
    with pytest.raises(KeyError):
        manager.set_value(
            hikka_module,
            "Missing",
            "value",
        )


def test_set_hikka_rejects_invalid_type(
    manager,
    hikka_module,
):
    with pytest.raises(TypeError):
        manager.set_value(
            hikka_module,
            "CheckInterval",
            "not a number",
        )


def test_set_hikka_rejects_invalid_choice(
    manager,
    hikka_module,
):
    with pytest.raises(ValueError):
        manager.set_value(
            hikka_module,
            "Mode",
            "unknown",
        )


def test_set_hikka_rolls_back_after_save_error(manager):
    module = HikkaModule(fail_save=True)

    with pytest.raises(RuntimeError):
        manager.set_value(
            module,
            "Bot",
            "@changed",
        )

    assert module.config["Bot"] == "@example"


# --------------------------------------------------
# Native configuration modification
# --------------------------------------------------


def test_set_native_boolean(
    manager,
    native_module,
):
    result = manager.set_value(
        native_module,
        "enabled",
        False,
    )

    assert result["saved"] is True
    assert native_module.config["enabled"] is False


def test_set_native_integer(
    manager,
    native_module,
):
    manager.set_value(
        native_module,
        "delay",
        90,
    )

    assert native_module.config["delay"] == 90


def test_set_native_choice(
    manager,
    native_module,
):
    manager.set_value(
        native_module,
        "mode",
        "fast",
    )

    assert native_module.config["mode"] == "fast"


def test_set_native_rejects_unknown_key(
    manager,
    native_module,
):
    with pytest.raises(KeyError):
        manager.set_value(
            native_module,
            "missing",
            10,
        )


def test_set_native_rejects_invalid_type(
    manager,
    native_module,
):
    with pytest.raises(TypeError):
        manager.set_value(
            native_module,
            "delay",
            "wrong",
        )


def test_set_native_rejects_invalid_choice(
    manager,
    native_module,
):
    with pytest.raises(ValueError):
        manager.set_value(
            native_module,
            "mode",
            "unknown",
        )


def test_set_native_persists_to_json(
    manager,
    native_module,
    tmp_path,
):
    manager.set_value(
        native_module,
        "enabled",
        False,
    )

    path = tmp_path / "module_configs.json"

    assert path.exists()

    data = json.loads(
        path.read_text(encoding="utf-8")
    )

    module_id = manager._module_id(native_module)

    assert data[module_id]["enabled"] is False


def test_native_config_survives_manager_restart(
    manager,
    native_module,
    tmp_path,
):
    manager.set_value(
        native_module,
        "delay",
        120,
    )

    new_manager = ConfigManager(
        FakeLoader([native_module]),
        native_config_file=str(
            tmp_path / "module_configs.json"
        ),
    )

    result = new_manager.get_config(native_module)

    parameters = {
        item["key"]: item
        for item in result["parameters"]
    }

    assert parameters["delay"]["value"] == 120


# --------------------------------------------------
# Module information
# --------------------------------------------------


def test_get_module_info(manager, native_module):
    result = manager.get_module_info(native_module)

    assert result["name"] == "NativeTest"
    assert result["class_name"] == "NativeModule"
    assert result["category"] == "system"
    assert result["version"] == "1.0"
    assert result["author"] == "NEXUS"
    assert result["has_config"] is True


def test_get_modules_info(manager, native_module, hikka_module):
    manager.loader.modules = [
        native_module,
        hikka_module,
    ]

    result = manager.get_modules_info()

    assert len(result) == 2
    assert result[0]["category"] == "system"
    assert result[1]["category"] == "downloaded"


def test_get_modules_info_filters_category(
    manager,
    native_module,
    hikka_module,
):
    manager.loader.modules = [
        native_module,
        hikka_module,
    ]

    result = manager.get_modules_info("downloaded")

    assert len(result) == 1
    assert result[0]["name"] == "HikkaTest"
