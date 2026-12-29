# core/inline/engine.py

import inspect
import logging
import re


logger = logging.getLogger(__name__)


class InlineEngineError(RuntimeError):
    """Ошибка конфигурации inline-движка."""


class InlineEngine:
    """Универсальный маршрутизатор inline-запросов и callback NEXUS."""

    CALLBACK_PREFIX = "nexus"
    CALLBACK_MAX_BYTES = 64

    COMMAND_PATTERN = re.compile(r"^[a-z0-9_]{1,32}$")
    CALLBACK_ACTION_PATTERN = re.compile(r"^[a-z0-9_]{1,24}$")

    def __init__(self, bot_client, owner_id):
        if (
            isinstance(owner_id, bool)
            or not isinstance(owner_id, int)
            or owner_id <= 0
        ):
            raise ValueError("Некорректный Telegram ID владельца")

        self.bot = bot_client
        self.owner_id = owner_id

        self.commands = {}
        self.callbacks = {}

    @staticmethod
    def _validate_handler(handler, name):
        if not callable(handler):
            raise ValueError(
                f"Обработчик {name} должен быть вызываемым объектом"
            )

    def register_command(
        self,
        name,
        handler,
        description="",
    ):
        """Регистрирует команду, доступную через inline-запрос."""

        if not isinstance(name, str):
            raise ValueError("Название команды должно быть строкой")

        name = name.strip().lower()

        if not self.COMMAND_PATTERN.fullmatch(name):
            raise ValueError("Некорректное название inline-команды")

        self._validate_handler(handler, name)

        if name in self.commands:
            raise InlineEngineError(
                f"Команда '{name}' уже зарегистрирована"
            )

        if not isinstance(description, str):
            raise ValueError("Описание команды должно быть строкой")

        self.commands[name] = {
            "handler": handler,
            "description": description.strip(),
        }

    def unregister_command(self, name):
        if not isinstance(name, str):
            return False

        return self.commands.pop(
            name.strip().lower(),
            None,
        ) is not None

    def register_callback(self, action, handler):
        """Регистрирует обработчик callback-действия."""

        if not isinstance(action, str):
            raise ValueError("Название callback должно быть строкой")

        action = action.strip().lower()

        if not self.CALLBACK_ACTION_PATTERN.fullmatch(action):
            raise ValueError("Некорректное название callback")

        self._validate_handler(handler, action)

        if action in self.callbacks:
            raise InlineEngineError(
                f"Callback '{action}' уже зарегистрирован"
            )

        self.callbacks[action] = handler

    def unregister_callback(self, action):
        if not isinstance(action, str):
            return False

        return self.callbacks.pop(
            action.strip().lower(),
            None,
        ) is not None

    @classmethod
    def make_callback_data(cls, action, payload=""):
        """Формирует callback_data в формате nexus:action:payload."""

        if not isinstance(action, str):
            raise ValueError("Название callback должно быть строкой")

        action = action.strip().lower()

        if not cls.CALLBACK_ACTION_PATTERN.fullmatch(action):
            raise ValueError("Некорректное название callback")

        if not isinstance(payload, str):
            raise ValueError("Callback payload должен быть строкой")

        data = f"{cls.CALLBACK_PREFIX}:{action}:{payload}"

        if len(data.encode("utf-8")) > cls.CALLBACK_MAX_BYTES:
            raise ValueError(
                "callback_data превышает ограничение Telegram в 64 байта"
            )

        return data

    @classmethod
    def _parse_callback_data(cls, data):
        if not isinstance(data, str):
            return None

        if len(data.encode("utf-8")) > cls.CALLBACK_MAX_BYTES:
            return None

        parts = data.split(":", 2)

        if len(parts) != 3:
            return None

        prefix, action, payload = parts

        if prefix != cls.CALLBACK_PREFIX:
            return None

        if not cls.CALLBACK_ACTION_PATTERN.fullmatch(action):
            return None

        return action, payload

    def _is_owner(self, telegram_user):
        if not isinstance(telegram_user, dict):
            return False

        user_id = telegram_user.get("id")

        return (
            isinstance(user_id, int)
            and not isinstance(user_id, bool)
            and user_id == self.owner_id
        )

    @staticmethod
    async def _invoke(handler, *args):
        result = handler(*args)

        if inspect.isawaitable(result):
            result = await result

        return result

    @staticmethod
    def _build_help_results(commands):
        results = []

        for name, command in sorted(commands.items()):
            description = (
                command["description"]
                or f"Команда {name}"
            )

            results.append({
                "type": "article",
                "id": f"help_{name}",
                "title": f".{name}",
                "description": description,
                "input_message_content": {
                    "message_text": (
                        f"Inline-команда NEXUS: {name}"
                    ),
                },
            })

        return results

    @staticmethod
    def _validate_inline_results(results):
        if not isinstance(results, list):
            raise ValueError(
                "Inline-обработчик должен вернуть список результатов"
            )

        for result in results:
            if not isinstance(result, dict):
                raise ValueError(
                    "Каждый inline-результат должен быть словарём"
                )

            if not isinstance(result.get("type"), str):
                raise ValueError(
                    "У inline-результата отсутствует тип"
                )

            result_id = result.get("id")

            if not isinstance(result_id, str) or not result_id:
                raise ValueError(
                    "У inline-результата отсутствует ID"
                )

        return results

    async def handle_inline_query(self, query):
        """Обрабатывает Telegram inline_query."""

        if not isinstance(query, dict):
            return

        query_id = query.get("id")

        if not isinstance(query_id, str) or not query_id:
            return

        if not self._is_owner(query.get("from")):
            await self.bot.answer_inline_query(
                query_id,
                [],
                cache_time=0,
                is_personal=True,
            )
            return

        query_text = query.get("query", "")

        if not isinstance(query_text, str):
            query_text = ""

        query_text = query_text.strip()

        if not query_text:
            results = self._build_help_results(self.commands)

        else:
            parts = query_text.split(maxsplit=1)
            command_name = parts[0].lower()
            arguments = parts[1] if len(parts) > 1 else ""

            command = self.commands.get(command_name)

            if command is None:
                results = []

            else:
                try:
                    results = await self._invoke(
                        command["handler"],
                        query,
                        arguments,
                    )

                    results = self._validate_inline_results(results)

                except Exception:
                    logger.exception(
                        "Ошибка inline-команды '%s'",
                        command_name,
                    )
                    results = []

        await self.bot.answer_inline_query(
            query_id,
            results,
            cache_time=0,
            is_personal=True,
        )

    async def handle_callback_query(self, callback_query):
        """Обрабатывает Telegram callback_query."""

        if not isinstance(callback_query, dict):
            return

        callback_id = callback_query.get("id")

        if not isinstance(callback_id, str) or not callback_id:
            return

        if not self._is_owner(callback_query.get("from")):
            await self.bot.answer_callback_query(
                callback_id,
                text="Нет доступа",
                show_alert=True,
            )
            return

        parsed = self._parse_callback_data(
            callback_query.get("data")
        )

        if parsed is None:
            await self.bot.answer_callback_query(
                callback_id,
                text="Некорректная или устаревшая кнопка",
                show_alert=True,
            )
            return

        action, payload = parsed
        handler = self.callbacks.get(action)

        if handler is None:
            await self.bot.answer_callback_query(
                callback_id,
                text="Это действие больше недоступно",
                show_alert=True,
            )
            return

        try:
            result = await self._invoke(
                handler,
                callback_query,
                payload,
            )

            answer_text = result if isinstance(result, str) else None

            await self.bot.answer_callback_query(
                callback_id,
                text=answer_text,
                show_alert=False,
            )

        except Exception:
            logger.exception(
                "Ошибка callback-обработчика '%s'",
                action,
            )

            await self.bot.answer_callback_query(
                callback_id,
                text="Не удалось выполнить действие",
                show_alert=True,
            )

    async def handle_update(self, update):
        """Единая точка входа для обновлений Bot API."""

        if not isinstance(update, dict):
            return

        inline_query = update.get("inline_query")

        if inline_query is not None:
            await self.handle_inline_query(inline_query)
            return

        callback_query = update.get("callback_query")

        if callback_query is not None:
            await self.handle_callback_query(callback_query)