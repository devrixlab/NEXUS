
import json
import os
import tempfile


class ConfigManager:
    """
    Менеджер конфигурации модулей NEXUS.

    Поддерживает:
    - Hikka ModuleConfig / ConfigValue;
    - нативные модули с явно объявленным config_schema;
    - категории system и downloaded;
    - проверку типов и validators.Choice;
    - сохранение Hikka-конфигурации через SQLite;
    - сохранение нативной конфигурации в JSON.
    """

    SYSTEM_CATEGORY = "system"
    DOWNLOADED_CATEGORY = "downloaded"

    VALID_CATEGORIES = {
        SYSTEM_CATEGORY,
        DOWNLOADED_CATEGORY,
    }

    def __init__(
        self,
        loader,
        native_config_file="module_configs.json",
    ):
        if loader is None:
            raise ValueError("ModuleLoader не передан")

        self.loader = loader
        self.native_config_file = native_config_file
        self._native_configs = self._load_native_configs()

    # --------------------------------------------------
    # Загрузка и сохранение нативной конфигурации
    # --------------------------------------------------

    def _load_native_configs(self):
        if not os.path.isfile(self.native_config_file):
            return {}

        try:
            with open(
                self.native_config_file,
                "r",
                encoding="utf-8",
            ) as file:
                data = json.load(file)

            return data if isinstance(data, dict) else {}

        except (OSError, json.JSONDecodeError):
            return {}

    def _save_native_configs(self):
        directory = os.path.dirname(
            os.path.abspath(self.native_config_file)
        )

        os.makedirs(directory, exist_ok=True)

        fd, tmp_path = tempfile.mkstemp(
            prefix=".nexus-config-",
            suffix=".tmp",
            dir=directory,
        )

        try:
            with os.fdopen(
                fd,
                "w",
                encoding="utf-8",
            ) as file:
                json.dump(
                    self._native_configs,
                    file,
                    ensure_ascii=False,
                    indent=2,
                )
                file.flush()
                os.fsync(file.fileno())

            os.replace(
                tmp_path,
                self.native_config_file,
            )

        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

    # --------------------------------------------------
    # Идентификация модулей
    # --------------------------------------------------

    @staticmethod
    def _module_name(module):
        return getattr(
            module,
            "name",
            type(module).__name__,
        )

    @staticmethod
    def _module_class_name(module):
        return type(module).__name__

    def _module_id(self, module):
        category = getattr(
            module,
            "_nexus_category",
            self.SYSTEM_CATEGORY,
        )

        source_path = getattr(
            module,
            "_nexus_source_path",
            "",
        )

        if source_path:
            identity = os.path.normcase(
                os.path.realpath(source_path)
            )
        else:
            identity = (
                f"{type(module).__module__}."
                f"{type(module).__qualname__}"
            )

        return f"{category}:{identity}"

    def _validate_category(self, category):
        if category not in self.VALID_CATEGORIES:
            raise ValueError(
                f"Неизвестная категория: {category}"
            )

    def get_modules(self, category=None):
        """
        Получить экземпляры загруженных модулей.

        category:
            system      — системные;
            downloaded  — скачанные;
            None        — все.
        """
        if category is not None:
            self._validate_category(category)

        result = []

        for module in self.loader.modules:
            module_category = getattr(
                module,
                "_nexus_category",
                self.SYSTEM_CATEGORY,
            )

            if (
                category is not None
                and module_category != category
            ):
                continue

            result.append(module)

        return result

    # --------------------------------------------------
    # Определение типа конфигурации
    # --------------------------------------------------

    @staticmethod
    def _get_hikka_config(module):
        config = getattr(module, "config", None)

        if config is None:
            return None

        get_values = getattr(
            config,
            "get_values",
            None,
        )

        to_dict = getattr(
            config,
            "to_dict",
            None,
        )

        internal_config = getattr(
            config,
            "_config",
            None,
        )

        if (
            callable(get_values)
            and callable(to_dict)
            and isinstance(internal_config, dict)
        ):
            return config

        return None

    @staticmethod
    def _get_native_schema(module):
        schema = getattr(
            module,
            "config_schema",
            None,
        )

        return schema if isinstance(schema, dict) else None

    def _get_config_type(self, descriptor):
        validator = getattr(
            descriptor,
            "validator",
            None,
        )

        if validator is not None:
            validator_name = type(validator).__name__.lower()

            validator_types = {
                "string": "string",
                "boolean": "boolean",
                "integer": "integer",
                "float": "float",
                "choice": "choice",
                "list": "list",
                "dict": "dict",
            }

            for name, config_type in validator_types.items():
                if name in validator_name:
                    return config_type

        default = getattr(
            descriptor,
            "default",
            None,
        )

        return self._type_from_value(default)

    @staticmethod
    def _type_from_value(value):
        if isinstance(value, bool):
            return "boolean"

        if isinstance(value, int):
            return "integer"

        if isinstance(value, float):
            return "float"

        if isinstance(value, str):
            return "string"

        if isinstance(value, list):
            return "list"

        if isinstance(value, dict):
            return "dict"

        if value is None:
            return "any"

        return "any"

    # --------------------------------------------------
    # Чтение конфигурации
    # --------------------------------------------------

    def has_config(self, module):
        hikka_config = self._get_hikka_config(module)

        if hikka_config is not None:
            return bool(hikka_config.get_values())

        schema = self._get_native_schema(module)

        return bool(schema)

    def get_config(self, module):
        """
        Получить описание конфигурации модуля.

        Возвращает:
        {
            "supported": bool,
            "parameters": [...]
        }
        """
        hikka_config = self._get_hikka_config(module)

        if hikka_config is not None:
            return self._get_hikka_parameters(
                module,
                hikka_config,
            )

        schema = self._get_native_schema(module)

        if schema is not None:
            return self._get_native_parameters(
                module,
                schema,
            )

        return {
            "supported": False,
            "parameters": [],
        }

    def _get_hikka_parameters(self, module, config):
        values = config.get_values()
        current_values = config.to_dict()

        parameters = []

        for key, descriptor in values.items():
            default = getattr(
                descriptor,
                "default",
                None,
            )

            validator = getattr(
                descriptor,
                "validator",
                None,
            )

            choices = getattr(
                validator,
                "possible_values",
                None,
            )

            parameters.append({
                "key": key,
                "value": current_values.get(key, default),
                "default": default,
                "description": getattr(
                    descriptor,
                    "doc",
                    None,
                ) or "",
                "type": self._get_config_type(descriptor),
                "choices": (
                    list(choices)
                    if choices is not None
                    else None
                ),
            })

        return {
            "supported": True,
            "parameters": parameters,
        }

    def _get_native_parameters(self, module, schema):
        config = getattr(module, "config", None)

        if not isinstance(config, dict):
            config = {}

        module_id = self._module_id(module)

        saved_values = self._native_configs.get(
            module_id,
            {},
        )

        parameters = []

        for key, definition in schema.items():
            if not isinstance(key, str):
                continue

            if not isinstance(definition, dict):
                continue

            default = definition.get("default")

            value = saved_values.get(
                key,
                config.get(key, default),
            )

            parameters.append({
                "key": key,
                "value": value,
                "default": default,
                "description": definition.get(
                    "description",
                    "",
                ),
                "type": definition.get(
                    "type",
                    self._type_from_value(default),
                ),
                "choices": definition.get("choices"),
            })

        return {
            "supported": True,
            "parameters": parameters,
        }

    # --------------------------------------------------
    # Валидация
    # --------------------------------------------------

    @staticmethod
    def _validate_value(
        key,
        value,
        config_type,
        choices=None,
    ):
        if config_type == "boolean":
            if not isinstance(value, bool):
                raise TypeError(
                    f"{key}: требуется логическое значение"
                )

        elif config_type == "integer":
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(
                    f"{key}: требуется целое число"
                )

        elif config_type == "float":
            if isinstance(value, bool) or not isinstance(
                value,
                (int, float),
            ):
                raise TypeError(
                    f"{key}: требуется число"
                )

            value = float(value)

        elif config_type == "string":
            if not isinstance(value, str):
                raise TypeError(
                    f"{key}: требуется строка"
                )

        elif config_type == "list":
            if not isinstance(value, list):
                raise TypeError(
                    f"{key}: требуется список"
                )

        elif config_type == "dict":
            if not isinstance(value, dict):
                raise TypeError(
                    f"{key}: требуется объект"
                )

        elif config_type == "choice":
            if choices is None or value not in choices:
                raise ValueError(
                    f"{key}: недопустимый вариант"
                )

        elif config_type == "any":
            pass

        else:
            raise ValueError(
                f"{key}: неизвестный тип {config_type}"
            )

        if choices is not None and value not in choices:
            raise ValueError(
                f"{key}: значение отсутствует среди допустимых вариантов"
            )

        return value

    # --------------------------------------------------
    # Изменение конфигурации
    # --------------------------------------------------

    def set_value(self, module, key, value):
        """
        Изменить и сохранить один параметр.

        При ошибке старое значение сохраняется.
        """
        hikka_config = self._get_hikka_config(module)

        if hikka_config is not None:
            return self._set_hikka_value(
                module,
                hikka_config,
                key,
                value,
            )

        schema = self._get_native_schema(module)

        if schema is not None:
            return self._set_native_value(
                module,
                schema,
                key,
                value,
            )

        raise ValueError(
            "У модуля нет поддерживаемой конфигурации"
        )

    def _set_hikka_value(
        self,
        module,
        config,
        key,
        value,
    ):
        values = config.get_values()

        if key not in values:
            raise KeyError(
                f"Параметр {key} не найден"
            )

        descriptor = values[key]

        validator = getattr(
            descriptor,
            "validator",
            None,
        )

        choices = getattr(
            validator,
            "possible_values",
            None,
        )

        config_type = self._get_config_type(
            descriptor
        )

        value = self._validate_value(
            key,
            value,
            config_type,
            choices,
        )

        old_value = config._config.get(key)

        config._config[key] = value

        try:
            save = getattr(
                module,
                "_save_config_to_db",
                None,
            )

            if not callable(save):
                raise RuntimeError(
                    "Модуль не поддерживает сохранение конфигурации"
                )

            save()

        except Exception:
            config._config[key] = old_value
            raise

        return {
            "key": key,
            "value": value,
            "saved": True,
        }

    def _set_native_value(
        self,
        module,
        schema,
        key,
        value,
    ):
        if key not in schema:
            raise KeyError(
                f"Параметр {key} не найден"
            )

        definition = schema[key]

        if not isinstance(definition, dict):
            raise ValueError(
                f"Некорректная схема параметра {key}"
            )

        config_type = definition.get(
            "type",
            self._type_from_value(
                definition.get("default")
            ),
        )

        value = self._validate_value(
            key,
            value,
            config_type,
            definition.get("choices"),
        )

        config = getattr(module, "config", None)

        if not isinstance(config, dict):
            raise RuntimeError(
                "Нативный модуль должен использовать config как dict"
            )

        module_id = self._module_id(module)

        old_value = config.get(key)

        previous_saved = self._native_configs.get(
            module_id,
            {},
        ).copy()

        config[key] = value

        self._native_configs[module_id] = (
            previous_saved.copy()
        )
        self._native_configs[module_id][key] = value

        try:
            self._save_native_configs()

        except Exception:
            if old_value is None:
                config.pop(key, None)
            else:
                config[key] = old_value

            if previous_saved:
                self._native_configs[module_id] = previous_saved
            else:
                self._native_configs.pop(module_id, None)

            raise

        return {
            "key": key,
            "value": value,
            "saved": True,
        }

    # --------------------------------------------------
    # Информация о модуле
    # --------------------------------------------------

    def get_module_info(self, module):
        category = getattr(
            module,
            "_nexus_category",
            self.SYSTEM_CATEGORY,
        )

        return {
            "name": self._module_name(module),
            "class_name": self._module_class_name(module),
            "category": category,
            "version": getattr(
                module,
                "version",
                "Unknown",
            ),
            "author": getattr(
                module,
                "author",
                "Unknown",
            ),
            "description": getattr(
                module,
                "description",
                "",
            ),
            "has_config": self.has_config(module),
        }

    def get_modules_info(self, category=None):
        return [
            self.get_module_info(module)
            for module in self.get_modules(category)
        ]
