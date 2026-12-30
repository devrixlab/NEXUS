
import contextlib

from core.base import Module, command
from core.config_manager import ConfigManager
from core.inline.engine import InlineEngine
from core.permissions import is_owner


class ConfigModule(Module):
    name = "Config"
    version = "2.0.0"
    author = "NEXUS"
    description = "Управление конфигурацией модулей"

    CATEGORY_SYSTEM = "system"
    CATEGORY_DOWNLOADED = "downloaded"

    def __init__(self, client, prefix="."):
        super().__init__(client, prefix)

        loader = getattr(client, "loader", None)

        self.config_manager = (
            ConfigManager(loader)
            if loader is not None
            else None
        )

        self.inline_manager = getattr(
            client,
            "inline_manager",
            None,
        )

        self._pending_edits = {}

        self._register_inline_handlers()

    # --------------------------------------------------
    # Вспомогательные методы
    # --------------------------------------------------

    @staticmethod
    def _base36(number):
        alphabet = "0123456789abcdefghijklmnopqrstuvwxyz"

        if number < 0:
            raise ValueError("Индекс не может быть отрицательным")

        if number == 0:
            return "0"

        result = ""

        while number:
            number, remainder = divmod(number, 36)
            result = alphabet[remainder] + result

        return result

    @staticmethod
    def _from_base36(value):
        return int(value, 36)

    @staticmethod
    def _button(text, callback_data):
        return {
            "text": str(text),
            "callback_data": callback_data,
        }

    @staticmethod
    def _callback_data(action, payload=""):
        return InlineEngine.make_callback_data(
            action,
            payload,
        )

    @staticmethod
    def _truncate(value, limit=35):
        value = str(value)

        if len(value) > limit:
            return value[:limit - 3] + "..."

        return value

    def _owner(self, event):
        return is_owner(event.sender_id)

    def _manager_available(self):
        return (
            self.config_manager is not None
            and self.inline_manager is not None
        )

    def _get_modules(self, category):
        if self.config_manager is None:
            return []

        return self.config_manager.get_modules(category)

    def _get_module(self, category, index):
        modules = self._get_modules(category)

        if index < 0 or index >= len(modules):
            return None

        return modules[index]

    # --------------------------------------------------
    # Регистрация Inline
    # --------------------------------------------------

    def _register_inline_handlers(self):
        if self.inline_manager is None:
            return

        self.inline_manager.register_command(
            "cfg",
            self._inline_menu,
            "Конфигурация модулей NEXUS",
        )

        callbacks = {
            "cfg_refresh": self._callback_refresh,
            "cfg_back": self._callback_back,
            "cfg_cat": self._callback_category,
            "cfg_mod": self._callback_module,
            "cfg_toggle": self._callback_toggle,
            "cfg_choice": self._callback_choice,
            "cfg_edit": self._callback_edit,
        }

        for action, handler in callbacks.items():
            self.inline_manager.register_callback(
                action,
                handler,
            )

    # --------------------------------------------------
    # Главное меню
    # --------------------------------------------------

    def _home_menu(self):
        modules_system = self._get_modules(
            self.CATEGORY_SYSTEM
        )

        modules_downloaded = self._get_modules(
            self.CATEGORY_DOWNLOADED
        )

        text = (
            "⚙️ NEXUS — Конфигурация модулей\n\n"
            "Выбери категорию:\n\n"
            f"🛠 Системные: {len(modules_system)}\n"
            f"📦 Скачанные: {len(modules_downloaded)}"
        )

        keyboard = {
            "inline_keyboard": [
                [
                    self._button(
                        "🛠 Системные",
                        self._callback_data(
                            "cfg_cat",
                            "s",
                        ),
                    ),
                ],
                [
                    self._button(
                        "📦 Скачанные",
                        self._callback_data(
                            "cfg_cat",
                            "d",
                        ),
                    ),
                ],
                [
                    self._button(
                        "🔄 Обновить",
                        self._callback_data("cfg_refresh"),
                    ),
                ],
            ],
        }

        return text, keyboard

    # --------------------------------------------------
    # Категории
    # --------------------------------------------------

    def _category_menu(self, category):
        modules = self._get_modules(category)

        category_name = (
            "Системные"
            if category == self.CATEGORY_SYSTEM
            else "Скачанные"
        )

        icon = (
            "🛠"
            if category == self.CATEGORY_SYSTEM
            else "📦"
        )

        text = (
            f"{icon} {category_name}\n\n"
            f"Модулей: {len(modules)}\n\n"
            "Выбери модуль:"
        )

        keyboard = []

        for index, module in enumerate(modules):
            info = self.config_manager.get_module_info(
                module
            )

            name = self._truncate(
                info["name"],
                30,
            )

            keyboard.append([
                self._button(
                    f"⚙️ {name}",
                    self._callback_data(
                        "cfg_mod",
                        (
                            f"{'s' if category == self.CATEGORY_SYSTEM else 'd'}"
                            f".{self._base36(index)}"
                        ),
                    ),
                ),
            ])

        keyboard.extend([
            [
                self._button(
                    "⬅️ Назад",
                    self._callback_data("cfg_back", "h"),
                ),
                self._button(
                    "🔄",
                    self._callback_data("cfg_refresh"),
                ),
            ],
        ])

        return text, {
            "inline_keyboard": keyboard,
        }

    # --------------------------------------------------
    # Конфигурация модуля
    # --------------------------------------------------

    def _module_menu(self, category, index):
        module = self._get_module(category, index)

        if module is None:
            return (
                "❌ Модуль больше не загружен.",
                {
                    "inline_keyboard": [[
                        self._button(
                            "⬅️ Назад",
                            self._callback_data(
                                "cfg_back",
                                "h",
                            ),
                        ),
                    ]],
                },
            )

        info = self.config_manager.get_module_info(
            module
        )

        config = self.config_manager.get_config(
            module
        )
        category_code = (
          "s"
          if category == self.CATEGORY_SYSTEM
          else "d"
)
        text = (
            f"⚙️ {info['name']}\n\n"
            f"Класс: {info['class_name']}\n"
            f"Версия: {info['version']}\n"
            f"Автор: {info['author']}\n\n"
            f"{info['description'] or 'Описание отсутствует'}\n"
        )

        keyboard = []

        if not config["supported"] or not config["parameters"]:
            text += "\n\nℹ️ У этого модуля нет настроек."

        else:
            text += "\n\nПараметры:\n"


            for parameter_index, parameter in enumerate(
                config["parameters"]
            ):
                key = parameter["key"]
                value = parameter["value"]
                config_type = parameter["type"]

                text += (
                    f"\n• {key}: "
                    f"{self._truncate(value, 45)}"
                )

                if parameter["description"]:
                    text += (
                        f"\n  {parameter['description']}"
                    )

                payload = (
                    f"{category_code}."
                    f"{self._base36(index)}."
                    f"{self._base36(parameter_index)}"
                )

                if config_type == "boolean":
                    keyboard.append([
                        self._button(
                            (
                                f"{key}: "
                                f"{'ВКЛ' if value else 'ВЫКЛ'}"
                            ),
                            self._callback_data(
                                "cfg_toggle",
                                payload,
                            ),
                        ),
                    ])

                elif config_type == "choice":
                    choices = parameter.get("choices") or []

                    for choice_index, choice in enumerate(
                        choices
                    ):
                        label = (
                            f"✓ {choice}"
                            if choice == value
                            else str(choice)
                        )

                        choice_payload = (
                            f"{payload}."
                            f"{self._base36(choice_index)}"
                        )

                        keyboard.append([
                            self._button(
                                self._truncate(label, 30),
                                self._callback_data(
                                    "cfg_choice",
                                    choice_payload,
                                ),
                            ),
                        ])

                elif config_type in (
                    "string",
                    "integer",
                    "float",
                ):
                    keyboard.append([
                        self._button(
                            f"✏️ Изменить {key}",
                            self._callback_data(
                                "cfg_edit",
                                payload,
                            ),
                        ),
                    ])

        keyboard.append([
            self._button(
                "⬅️ Назад",
                self._callback_data(
                    "cfg_back",
                    category_code,
                ),
            ),
            self._button(
                "🔄 Обновить",
                self._callback_data("cfg_refresh"),
            ),
        ])

        return text, {
            "inline_keyboard": keyboard,
        }

    # --------------------------------------------------
    # Отображение и редактирование Inline-сообщения
    # --------------------------------------------------

    async def _inline_menu(self, query, arguments):
        text, keyboard = self._home_menu()

        return [{
            "type": "article",
            "id": "nexus_cfg",
            "title": "⚙️ Конфигурация модулей",
            "description": "Управление настройками модулей NEXUS",
            "input_message_content": {
                "message_text": text,
            },
            "reply_markup": keyboard,
        }]

    async def _render_callback(self, callback, view):
        if not self._manager_available():
            return "CFG недоступен"

        inline_message_id = callback.get(
            "inline_message_id"
        )

        if not inline_message_id:
            return "Не удалось определить inline-сообщение"

        if view == "home":
            text, keyboard = self._home_menu()

        elif view.startswith("category:"):
            category = view.split(":", 1)[1]

            text, keyboard = self._category_menu(
                category
            )

        elif view.startswith("module:"):
            _, category, index = view.split(":")

            text, keyboard = self._module_menu(
                category,
                int(index),
            )

        else:
            return "Неизвестная страница"

        await self.inline_manager.bot.edit_message_text(
            text=text,
            inline_message_id=inline_message_id,
            reply_markup=keyboard,
        )

        return None

    # --------------------------------------------------
    # Callback: обновление
    # --------------------------------------------------

    async def _callback_refresh(self, callback, payload):
        return await self._render_callback(
            callback,
            "home",
        )

    # --------------------------------------------------
    # Callback: навигация
    # --------------------------------------------------

    async def _callback_back(self, callback, payload):
        if payload == "h":
            return await self._render_callback(
                callback,
                "home",
            )

        category = (
            self.CATEGORY_SYSTEM
            if payload == "s"
            else self.CATEGORY_DOWNLOADED
        )

        return await self._render_callback(
            callback,
            f"category:{category}",
        )

    async def _callback_category(self, callback, payload):
        if payload not in ("s", "d"):
            return "Некорректная категория"

        category = (
            self.CATEGORY_SYSTEM
            if payload == "s"
            else self.CATEGORY_DOWNLOADED
        )

        return await self._render_callback(
            callback,
            f"category:{category}",
        )

    async def _callback_module(self, callback, payload):
        try:
            category_code, index = payload.split(".")
            index = self._from_base36(index)

        except (ValueError, TypeError):
            return "Некорректный модуль"

        if category_code not in ("s", "d"):
            return "Некорректная категория"

        category = (
            self.CATEGORY_SYSTEM
            if category_code == "s"
            else self.CATEGORY_DOWNLOADED
        )

        return await self._render_callback(
            callback,
            f"module:{category}:{index}",
        )

    # --------------------------------------------------
    # Callback: Boolean
    # --------------------------------------------------

    async def _callback_toggle(self, callback, payload):
        try:
            category_code, module_index, parameter_index = (
                payload.split(".")
            )

            module_index = self._from_base36(module_index)
            parameter_index = self._from_base36(parameter_index)

        except (ValueError, TypeError):
            return "Некорректный параметр"

        category = (
            self.CATEGORY_SYSTEM
            if category_code == "s"
            else self.CATEGORY_DOWNLOADED
        )

        module = self._get_module(
            category,
            module_index,
        )

        if module is None:
            return "Модуль больше не загружен"

        config = self.config_manager.get_config(module)
        parameters = config["parameters"]

        if parameter_index >= len(parameters):
            return "Параметр больше не существует"

        parameter = parameters[parameter_index]

        if parameter["type"] != "boolean":
            return "Это не логический параметр"

        try:
            self.config_manager.set_value(
                module,
                parameter["key"],
                not parameter["value"],
            )

        except Exception as error:
            return f"Ошибка сохранения: {error}"

        return await self._render_callback(
            callback,
            f"module:{category}:{module_index}",
        )

    # --------------------------------------------------
    # Callback: Choice
    # --------------------------------------------------

    async def _callback_choice(self, callback, payload):
        try:
            (
                category_code,
                module_index,
                parameter_index,
                choice_index,
            ) = payload.split(".")

            module_index = self._from_base36(module_index)
            parameter_index = self._from_base36(parameter_index)
            choice_index = self._from_base36(choice_index)

        except (ValueError, TypeError):
            return "Некорректный параметр"

        category = (
            self.CATEGORY_SYSTEM
            if category_code == "s"
            else self.CATEGORY_DOWNLOADED
        )

        module = self._get_module(
            category,
            module_index,
        )

        if module is None:
            return "Модуль больше не загружен"

        config = self.config_manager.get_config(module)
        parameters = config["parameters"]

        if parameter_index >= len(parameters):
            return "Параметр больше не существует"

        parameter = parameters[parameter_index]
        choices = parameter.get("choices") or []

        if parameter["type"] != "choice":
            return "Это не параметр Choice"

        if choice_index >= len(choices):
            return "Вариант больше не существует"

        try:
            self.config_manager.set_value(
                module,
                parameter["key"],
                choices[choice_index],
            )

        except Exception as error:
            return f"Ошибка сохранения: {error}"

        return await self._render_callback(
            callback,
            f"module:{category}:{module_index}",
        )

    # --------------------------------------------------
    # Callback: редактирование
    # --------------------------------------------------

    async def _callback_edit(self, callback, payload):
        try:
            category_code, module_index, parameter_index = (
                payload.split(".")
            )

            module_index = self._from_base36(module_index)
            parameter_index = self._from_base36(parameter_index)

        except (ValueError, TypeError):
            return "Некорректный параметр"

        category = (
            self.CATEGORY_SYSTEM
            if category_code == "s"
            else self.CATEGORY_DOWNLOADED
        )

        module = self._get_module(
            category,
            module_index,
        )

        if module is None:
            return "Модуль больше не загружен"

        config = self.config_manager.get_config(module)
        parameters = config["parameters"]

        if parameter_index >= len(parameters):
            return "Параметр больше не существует"

        parameter = parameters[parameter_index]

        if parameter["type"] not in (
            "string",
            "integer",
            "float",
        ):
            return "Этот тип нельзя редактировать таким способом"

        self._pending_edits[self.inline_manager.owner_id] = {
            "module": module,
            "key": parameter["key"],
            "type": parameter["type"],
            "inline_message_id": callback.get(
                "inline_message_id"
            ),
            "category": category,
            "module_index": module_index,
        }

        return (
            f"Отправь .cfgvalue <значение>\n"
            f"Параметр: {parameter['key']}"
        )

    # --------------------------------------------------
    # Команда изменения значения
    # --------------------------------------------------

    @command("cfgvalue")
    async def cfgvalue_cmd(self, event):
        if not self._owner(event):
            return

        owner_id = event.sender_id

        pending = self._pending_edits.get(owner_id)

        if pending is None:
            await event.reply(
                "❌ Сначала выбери параметр в CFG."
            )
            return

        if not event.text:
            return

        parts = event.text.split(maxsplit=1)

        if len(parts) < 2:
            await event.reply(
                "❌ Укажи новое значение."
            )
            return

        raw_value = parts[1].strip()
        config_type = pending["type"]

        try:
            if config_type == "integer":
                value = int(raw_value)

            elif config_type == "float":
                value = float(raw_value.replace(",", "."))

            else:
                value = raw_value

            result = self.config_manager.set_value(
                pending["module"],
                pending["key"],
                value,
            )

        except (ValueError, TypeError) as error:
            await event.reply(
                f"❌ Некорректное значение: {error}"
            )
            return

        except Exception as error:
            await event.reply(
                f"❌ Ошибка сохранения: {error}"
            )
            return

        self._pending_edits.pop(owner_id, None)

        await event.reply(
            f"✅ {result['key']} изменён и сохранён."
        )

        inline_message_id = pending.get(
            "inline_message_id"
        )

        if inline_message_id and self.inline_manager.bot:
            with contextlib.suppress(Exception):
                await self._render_callback(
                    {
                        "inline_message_id": inline_message_id,
                    },
                    (
                        f"module:{pending['category']}:"
                        f"{pending['module_index']}"
                    ),
                )


    # --------------------------------------------------
    # Команда открытия CFG
    # --------------------------------------------------

    @command("cfg")
    async def cfg_cmd(self, event):
        if not self._owner(event):
            return

        if not self._manager_available():
            await event.respond(
                "❌ CFG или Inline-подсистема недоступны."
            )
            return

        try:
            await self.inline_manager.send_inline_result(
                event.chat_id,
                "cfg",
            )

        except Exception:
            await event.respond(
                "❌ Не удалось открыть CFG. "
                "Проверь запуск персонального бота."
            )
            raise
