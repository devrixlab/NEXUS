
import re
import os
import json
import sqlite3
import time

from core.base import Module as BaseModule
from core.message_proxy import HtmlMessageProxy
from core.permissions import can_run
from telethon import events


def tds(func):
    return func


class _Validator:
    def __init__(self, *args, **kwargs):
        pass

    def __call__(self, value):
        return value


class validators:
    class Hidden(_Validator):
        pass

    class String(_Validator):
        pass

    class Boolean(_Validator):
        pass

    class Integer(_Validator):
        pass

    class Float(_Validator):
        pass

    class Choice(_Validator):
        def __init__(self, possible_values=None, *a, **kw):
            self.possible_values = possible_values or []

    class Series(_Validator):
        pass

    class TelegramID(_Validator):
        pass

    class Union(_Validator):
        pass

    class Link(_Validator):
        pass

    class EntityLike(_Validator):
        pass

    class List(_Validator):
        pass

    class Dict(_Validator):
        pass

    class None_(_Validator):
        pass

    class Any(_Validator):
        pass


class ConfigValue:
    def __init__(
        self,
        *args,
        default=None,
        doc=None,
        validator=None,
        name=None,
        **kwargs,
    ):
        if len(args) >= 2 and isinstance(args[0], str):
            self.name = args[0]
            self.default = args[1]
            self.doc = args[2] if len(args) > 2 else doc
        elif len(args) == 1:
            self.default = args[0]
            self.name = name or "unknown"
            self.doc = doc
        else:
            self.default = default
            self.name = name or "unknown"
            self.doc = doc

        self.validator = validator
        self.value = self.default

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, instance, owner):
        if instance is None:
            return self

        return instance.__dict__.get(self.name, self.default)

    def __set__(self, instance, value):
        instance.__dict__[self.name] = value


class ModuleConfig:
    def __init__(self, *args, **kwargs):
        self._config = {}
        self._values = {}

        for arg in args:
            if isinstance(arg, ConfigValue):
                self._values[arg.name] = arg
                self._config[arg.name] = arg.default

        for name, arg in kwargs.items():
            if isinstance(arg, ConfigValue):
                arg.name = name
                self._values[name] = arg
                self._config[name] = arg.default

    def __getitem__(self, key):
        return self._config.get(key)

    def __setitem__(self, key, value):
        self._config[key] = value

    def to_dict(self):
        return dict(self._config)

    def get_values(self):
        return self._values


class Module(BaseModule):
    def __init__(self, client, prefix="."):
        self.client = client
        self.prefix = prefix
        self._registered_handlers = []
        self._setup_done = False
        self._setup_module()

    # -------- регистрация обработчиков --------

    def _add_handler(self, callback, event_builder):
        """Зарегистрировать обработчик и сохранить ссылку на него."""
        self.client.add_event_handler(callback, event_builder)

        self._registered_handlers.append(
            (callback, event_builder)
        )

    def _unregister_handlers(self):
        """Удалить все обработчики, зарегистрированные этим модулем."""
        removed = 0

        for callback, event_builder in reversed(
            self._registered_handlers
        ):
            try:
                self.client.remove_event_handler(
                    callback,
                    event_builder,
                )
                removed += 1
            except Exception as exc:
                print(
                    "[HikkaAdapter] Ошибка удаления обработчика: "
                    f"{exc}"
                )

        self._registered_handlers.clear()
        return removed

    def _unload_module(self):
        """Полностью отключить модуль и закрыть его ресурсы."""
        removed = self._unregister_handlers()

        db = getattr(self, "_db", None)

        if db is not None:
            try:
                db.commit()
                db.close()
            except sqlite3.Error as exc:
                print(
                    "[HikkaAdapter] Ошибка закрытия SQLite: "
                    f"{exc}"
                )

        self._db = None
        self._setup_done = False

        return removed

    # -------- настройка модуля --------

    def _setup_module(self):
        if getattr(self, "_setup_done", False):
            return

        self._setup_done = True

        if not hasattr(self, "_registered_handlers"):
            self._registered_handlers = []

        if not hasattr(self, "start_time"):
            self.start_time = time.time()

        if not hasattr(self, "config"):
            self.config = ModuleConfig()

        self._collect_config()

        self.db_path = (
            f"hikka_data/{self.__class__.__name__}.db"
        )

        os.makedirs("hikka_data", exist_ok=True)

        self._db = sqlite3.connect(
            self.db_path,
            check_same_thread=False,
        )

        self._init_db()
        self._load_config_from_db()

        self.strings = getattr(self, "strings", {}) or {}

        if (
            hasattr(self, "strings_ru")
            and isinstance(self.strings_ru, dict)
        ):
            self.strings.update(self.strings_ru)

        self.name = self.strings.get(
            "name",
            self.__class__.__name__,
        )

        # Регистрация команд.
        for attr_name in dir(self):
            if attr_name.startswith("_"):
                continue

            attr = getattr(self, attr_name)

            if not callable(attr):
                continue

            if (
                hasattr(attr, "_is_command")
                or attr_name.endswith("cmd")
            ):
                cmd_name = (
                    attr_name[:-3]
                    if attr_name.endswith("cmd")
                    else attr_name
                )

                async def wrapped(event, _attr=attr):
                    if not can_run(event.sender_id):
                        return

                    return await _attr(
                        HtmlMessageProxy(event)
                    )

                self._add_handler(
                    wrapped,
                    events.NewMessage(
                        pattern=(
                            rf"{re.escape(self.prefix)}"
                            rf"{cmd_name}(?:\s|$)"
                        )
                    ),
                )

                print(
                    "[HikkaAdapter] Зарегистрирована команда: "
                    f"{self.prefix}{cmd_name}"
                )

        # Регистрация watcher'ов.
        for attr_name in dir(self):
            if attr_name.startswith("_"):
                continue

            attr = getattr(self, attr_name)

            if not callable(attr):
                continue

            if hasattr(attr, "_is_watcher"):

                async def wrapped(event, _attr=attr):
                    if not can_run(event.sender_id):
                        return

                    return await _attr(
                        HtmlMessageProxy(event)
                    )

                self._add_handler(
                    wrapped,
                    events.NewMessage(),
                )

                print(
                    "[HikkaAdapter] Зарегистрирован watcher: "
                    f"{attr_name}"
                )

        # Регистрация callback'ов.
        for attr_name in dir(self):
            if attr_name.startswith("_"):
                continue

            attr = getattr(self, attr_name)

            if not callable(attr):
                continue

            if hasattr(attr, "_is_callback"):

                async def wrapped(event, _attr=attr):
                    if not can_run(event.sender_id):
                        return

                    return await _attr(
                        HtmlMessageProxy(event)
                    )

                self._add_handler(
                    wrapped,
                    events.CallbackQuery(),
                )

                print(
                    "[HikkaAdapter] Зарегистрирован callback: "
                    f"{attr_name}"
                )

        self._register_cfg_command()

    # -------- конфигурация --------

    def _collect_config(self):
        for cls in type(self).__mro__:
            for attr_name, attr in vars(cls).items():
                if isinstance(attr, ConfigValue):
                    if (
                        not attr.name
                        or attr.name == "unknown"
                    ):
                        attr.name = attr_name

                    self.config._values[attr_name] = attr

                    if attr_name not in self.config._config:
                        self.config._config[attr_name] = (
                            attr.default
                        )

        for name, cv in self.config._values.items():
            if name not in self.config._config:
                self.config._config[name] = cv.default

    # -------- SQLite --------

    def _init_db(self):
        self._db.execute(
            """
            CREATE TABLE IF NOT EXISTS data (
                key TEXT PRIMARY KEY,
                value TEXT
            )
            """
        )
        self._db.commit()

    def _load_config_from_db(self):
        cur = self._db.execute(
            "SELECT key, value FROM data WHERE key LIKE 'cfg.%'"
        )

        for key, value in cur.fetchall():
            name = key[4:]

            try:
                self.config._config[name] = json.loads(value)
            except (TypeError, ValueError):
                self.config._config[name] = value

    def _save_config_to_db(self):
        for name, value in self.config._config.items():
            self._db.execute(
                """
                INSERT OR REPLACE INTO data (key, value)
                VALUES (?, ?)
                """,
                (
                    f"cfg.{name}",
                    json.dumps(value, ensure_ascii=False),
                ),
            )

        self._db.commit()

    def get(self, key, default=None):
        if self._db is None:
            raise RuntimeError("Модуль уже выгружен")

        cur = self._db.execute(
            "SELECT value FROM data WHERE key = ?",
            (key,),
        )

        row = cur.fetchone()

        if not row:
            return default

        try:
            return json.loads(row[0])
        except (TypeError, ValueError):
            return row[0]

    def set(self, key, value):
        if self._db is None:
            raise RuntimeError("Модуль уже выгружен")

        self._db.execute(
            """
            INSERT OR REPLACE INTO data (key, value)
            VALUES (?, ?)
            """,
            (
                key,
                json.dumps(value, ensure_ascii=False),
            ),
        )

        self._db.commit()

    # -------- команда конфигурации --------

    def _register_cfg_command(self):

        async def cfg_handler(event):
            if not can_run(event.sender_id):
                return

            event = HtmlMessageProxy(event)
            args = event.raw_text.split(maxsplit=3)

            if len(args) < 2:
                text = (
                    f"📋 Конфиг <b>{self.name}</b>:\n"
                    + "\n".join(
                        f"• <code>{k}</code> = "
                        f"<code>{v}</code>"
                        for k, v in self.config._config.items()
                    )
                )

                await event.edit(text, parse_mode="html")
                return

            if (
                args[1].lower() != self.name.lower()
                and args[1].lower()
                != self.__class__.__name__.lower()
            ):
                return

            if len(args) < 3:
                text = (
                    f"📋 Конфиг <b>{self.name}</b>:\n"
                    + "\n".join(
                        f"• <code>{k}</code> = "
                        f"<code>{v}</code>"
                        for k, v in self.config._config.items()
                    )
                )

                await event.edit(text, parse_mode="html")
                return

            key = args[2]

            if len(args) < 4:
                await event.edit(
                    f"<code>{key}</code> = "
                    f"<code>{self.config._config.get(key, '—')}</code>",
                    parse_mode="html",
                )
                return

            value = args[3]

            if key not in self.config._config:
                await event.edit(
                    f"❌ Ключ <code>{key}</code> не найден",
                    parse_mode="html",
                )
                return

            default = self.config._config[key]

            if isinstance(default, bool):
                value = value.lower() in (
                    "1",
                    "true",
                    "yes",
                    "on",
                )

            elif isinstance(default, int):
                try:
                    value = int(value)
                except ValueError:
                    pass

            elif isinstance(default, float):
                try:
                    value = float(value)
                except ValueError:
                    pass

            self.config._config[key] = value
            self._save_config_to_db()

            await event.edit(
                f"✅ <code>{key}</code> = "
                f"<code>{value}</code>",
                parse_mode="html",
            )

        self._add_handler(
            cfg_handler,
            events.NewMessage(
                pattern=rf"{re.escape(self.prefix)}hcfg(?:\s|$)"
            ),
        )

        print(
            "[HikkaAdapter] Зарегистрирована команда: "
            f"{self.prefix}hcfg (для {self.name})"
        )


def command_hikka(*args, **kwargs):
    def decorator(func):
        func._is_command = True
        return func

    return decorator


def watcher(*args, **kwargs):
    def decorator(func):
        def decorator_inner(func):
            func._is_watcher = True
            return func

        return decorator_inner(func)

    return decorator


def callback_handler(*args, **kwargs):
    def decorator(func):
        func._is_callback = True
        return func

    return decorator


def inline_handler(*args, **kwargs):
    def decorator(func):
        return func

    return decorator


def loop(*args, **kwargs):
    def decorator(func):
        return func

    return decorator


command = command_hikka
