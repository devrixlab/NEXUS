
import asyncio
import contextlib

from core.inline.bot_client import BotClient
from core.inline.bot_factory import BotFactory
from core.inline.engine import InlineEngine, InlineEngineError


class InlineManagerError(RuntimeError):
    """Ошибка управления inline-подсистемой NEXUS."""


class InlineManager:
    """Управляет жизненным циклом персонального inline-бота NEXUS."""

    def __init__(
        self,
        client,
        registry,
        owner_id,
        factory_class=BotFactory,
        bot_client_class=BotClient,
        engine_class=InlineEngine,
    ):
        if (
            isinstance(owner_id, bool)
            or not isinstance(owner_id, int)
            or owner_id <= 0
        ):
            raise ValueError("Некорректный Telegram ID владельца")

        self.client = client
        self.registry = registry
        self.owner_id = owner_id

        self.factory = factory_class(client, registry)

        self.bot_client_class = bot_client_class
        self.engine_class = engine_class

        self.bot = None
        self.engine = None
        self.bot_record = None

        self._commands = {}
        self._callbacks = {}

        self._lifecycle_lock = asyncio.Lock()

    @property
    def is_running(self):
        return (
            self.bot is not None
            and self.bot.is_running
        )

    @property
    def internal_id(self):
        if self.bot_record is None:
            return None

        return self.bot_record.internal_id

    @property
    def username(self):
        if self.bot_record is None:
            return None

        return self.bot_record.username

    def register_command(self, name, handler, description=""):
        validator = self.engine_class(
            bot_client=self.bot,
            owner_id=self.owner_id,
        )

        validator.register_command(
            name,
            handler,
            description,
        )

        normalized_name = name.strip().lower()

        if normalized_name in self._commands:
            raise InlineEngineError(
                f"Команда '{normalized_name}' уже зарегистрирована"
            )

        if self.engine is not None:
            self.engine.register_command(
                normalized_name,
                handler,
                description,
            )

        self._commands[normalized_name] = {
            "handler": handler,
            "description": description,
        }

    def unregister_command(self, name):
        if not isinstance(name, str):
            return False

        normalized_name = name.strip().lower()

        if normalized_name not in self._commands:
            return False

        if self.engine is not None:
            self.engine.unregister_command(normalized_name)

        self._commands.pop(normalized_name, None)
        return True

    def register_callback(self, action, handler):
        validator = self.engine_class(
            bot_client=self.bot,
            owner_id=self.owner_id,
        )

        validator.register_callback(action, handler)

        normalized_action = action.strip().lower()

        if normalized_action in self._callbacks:
            raise InlineEngineError(
                f"Callback '{normalized_action}' уже зарегистрирован"
            )

        if self.engine is not None:
            self.engine.register_callback(
                normalized_action,
                handler,
            )

        self._callbacks[normalized_action] = handler

    def unregister_callback(self, action):
        if not isinstance(action, str):
            return False

        normalized_action = action.strip().lower()

        if normalized_action not in self._callbacks:
            return False

        if self.engine is not None:
            self.engine.unregister_callback(normalized_action)

        self._callbacks.pop(normalized_action, None)
        return True

    def _build_engine(self, bot):
        engine = self.engine_class(
            bot_client=bot,
            owner_id=self.owner_id,
        )

        for name, command in self._commands.items():
            engine.register_command(
                name,
                command["handler"],
                command["description"],
            )

        for action, handler in self._callbacks.items():
            engine.register_callback(
                action,
                handler,
            )

        return engine

    async def send_inline_result(self, chat_id, query):
        """
        Запрашивает inline-результат персонального бота
        и отправляет первый результат в указанный чат.
        """

        if chat_id is None:
            raise ValueError("chat_id отсутствует")

        if not isinstance(query, str) or not query.strip():
            raise ValueError("Inline-запрос пуст")

        if not self.is_running:
            raise InlineManagerError(
                "Персональный inline-бот не запущен"
            )

        username = self.username

        if not isinstance(username, str) or not username.strip():
            raise InlineManagerError(
                "Username персонального бота отсутствует"
            )

        inline_query = getattr(
            self.client,
            "inline_query",
            None,
        )

        if not callable(inline_query):
            raise InlineManagerError(
                "Telethon-клиент не поддерживает inline_query"
            )

        try:
            results = await inline_query(
                username,
                query.strip(),
                entity=chat_id,
            )

            if not results:
                raise InlineManagerError(
                    "Персональный бот не вернул inline-результаты"
                )

            first_result = results[0]
            click = getattr(first_result, "click", None)

            if not callable(click):
                raise InlineManagerError(
                    "Некорректный inline-результат Telegram"
                )

            return await click(entity=chat_id)

        except InlineManagerError:
            raise

        except Exception as error:
            raise InlineManagerError(
                "Не удалось отправить inline-результат в чат"
            ) from error

    def _clear_runtime_state(self, bot=None):
        """Сбрасывает состояние только для указанного клиента."""

        if bot is not None and self.bot is not bot:
            return

        self.bot = None
        self.engine = None
        self.bot_record = None

    @staticmethod
    async def _cleanup_bot(bot):
        """Best-effort очистка после неудачного запуска."""

        with contextlib.suppress(BaseException):
            await bot.stop()

    async def _stop_stale_bot(self):
        """
        Останавливает старый клиент, polling которого уже завершился.

        При ошибке ссылки на старый клиент сохраняются, чтобы можно
        было повторить остановку и не потерять его ресурсы.
        """

        bot = self.bot

        if bot is None or bot.is_running:
            return

        await bot.stop()

        self._clear_runtime_state(bot)

    async def start(self):
        async with self._lifecycle_lock:
            if self.is_running:
                return self.bot_record

            await self._stop_stale_bot()

            record = await self.factory.create_or_get(
                self.owner_id
            )

            if record is None or record.status != "active":
                raise InlineManagerError(
                    "Персональный Telegram-бот не активирован"
                )

            if not record.token:
                raise InlineManagerError(
                    "В реестре отсутствует токен активного бота"
                )

            bot = self.bot_client_class(record.token)

            try:
                engine = self._build_engine(bot)
                await bot.start(engine.handle_update)

            except asyncio.CancelledError:
                await self._cleanup_bot(bot)
                raise

            except Exception as error:
                await self._cleanup_bot(bot)

                raise InlineManagerError(
                    "Не удалось запустить inline-подсистему"
                ) from error

            self.bot = bot
            self.engine = engine
            self.bot_record = record

            return record

    async def stop(self):
        async with self._lifecycle_lock:
            bot = self.bot

            if bot is None:
                self._clear_runtime_state()
                return

            await bot.stop()

            self._clear_runtime_state(bot)
