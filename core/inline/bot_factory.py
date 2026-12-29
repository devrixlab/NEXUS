
import asyncio
import inspect
import re
import secrets

from core.inline.bot_client import BotClient
from core.inline.registry import BotRegistry


BOTFATHER = "BotFather"

TOKEN_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_])(\d{5,}:[A-Za-z0-9_-]{20,})(?![A-Za-z0-9_])"
)

USERNAME_TAKEN_MARKERS = (
    "username is already taken",
    "already taken",
    "username занят",
    "имя пользователя занято",
    "такое имя пользователя уже занято",
)


class BotFactoryError(RuntimeError):
    """Ошибка автоматического создания персонального бота."""


class BotFactory:
    """Создаёт персонального бота и настраивает его Inline Mode."""

    def __init__(
        self,
        client,
        registry: BotRegistry,
        timeout=60,
        username_attempts=3,
        bot_client_class=BotClient,
        inline_placeholder="NEXUS: выберите действие",
    ):
        if timeout <= 0:
            raise ValueError("timeout должен быть больше нуля")

        if username_attempts < 1:
            raise ValueError(
                "username_attempts должен быть не меньше 1"
            )

        if not isinstance(inline_placeholder, str):
            raise ValueError("Некорректный inline placeholder")

        if len(inline_placeholder) > 64:
            raise ValueError(
                "Inline placeholder не должен превышать 64 символа"
            )

        self.client = client
        self.registry = registry
        self.timeout = timeout
        self.username_attempts = username_attempts
        self.bot_client_class = bot_client_class
        self.inline_placeholder = inline_placeholder

    @staticmethod
    def _generate_username():
        suffix = secrets.token_hex(4)
        return f"nexus{suffix}_bot"

    @staticmethod
    def _extract_token(text):
        if not isinstance(text, str):
            return None

        match = TOKEN_PATTERN.search(text)
        return match.group(1) if match else None

    @staticmethod
    def _is_username_taken(text):
        if not isinstance(text, str):
            return False

        normalized = text.casefold()

        return any(
            marker in normalized
            for marker in USERNAME_TAKEN_MARKERS
        )

    async def create_or_get(self, owner_id):
        """Получает существующего бота или создаёт нового."""

        existing = self.registry.get_bot(
            owner_id,
            include_token=True,
        )

        if existing is not None:
            if existing.status == "active":
                return await self._ensure_inline(existing)

            raise BotFactoryError(
                "Для владельца уже существует незавершённая "
                "запись создания бота. Повторный запуск запрещён "
                "во избежание создания дубликата."
            )

        record = self.registry.reserve_bot(owner_id)

        try:
            record = await self._create_bot(record)
            return await self._ensure_inline(record)

        except asyncio.CancelledError:
            raise

        except BotFactoryError:
            raise

        except Exception as error:
            raise BotFactoryError(
                f"Не удалось создать Telegram-бота: {error}"
            ) from error

    async def _ensure_inline(self, record):
        """Включает Inline Mode для уже созданного бота."""

        if record.status != "active":
            raise BotFactoryError(
                "Нельзя настроить Inline Mode: бот не активирован."
            )

        if record.inline_status == "enabled":
            if record.token:
                return record

            raise BotFactoryError(
                "У активного бота отсутствует токен."
            )

        if not record.token:
            raise BotFactoryError(
                "Не удалось получить токен активного бота."
            )

        bot_client = None

        try:
            self.registry.mark_inline_pending(record.owner_id)

            bot_client = self.bot_client_class(record.token)

            await bot_client.enable_inline_mode(
                placeholder=self.inline_placeholder,
            )

            self.registry.mark_inline_enabled(record.owner_id)

            updated_record = self.registry.get_bot(
                record.owner_id,
                include_token=True,
            )

            if updated_record is None or not updated_record.token:
                raise BotFactoryError(
                    "Inline Mode включён, но не удалось получить "
                    "сохранённый токен бота."
                )

            return updated_record

        except asyncio.CancelledError:
            try:
                self.registry.mark_inline_pending(
                    record.owner_id,
                )
            except Exception:
                pass

            raise

        except Exception as error:
            try:
                self.registry.mark_inline_failed(
                    record.owner_id,
                )
            except Exception:
                pass

            raise BotFactoryError(
                "Бот создан, но не удалось включить Inline Mode. "
                "Токен сохранён. Настройку можно повторить "
                f"при следующем запуске. Причина: {error}"
            ) from error

        finally:
            if bot_client is not None:
                await self._close_bot_client(bot_client)

    @staticmethod
    async def _close_bot_client(bot_client):
        """Закрывает HTTP-клиент, если он предоставляет метод закрытия."""

        close_method = getattr(bot_client, "stop", None)

        if not callable(close_method):
            close_method = getattr(bot_client, "close", None)

        if not callable(close_method):
            return

        try:
            result = close_method()

            if inspect.isawaitable(result):
                await result

        except Exception:
            pass

    async def _create_bot(self, record):
        """Создаёт бота через BotFather и сохраняет его токен."""

        async with self.client.conversation(
            BOTFATHER,
            timeout=self.timeout,
            exclusive=True,
        ) as conversation:
            await conversation.send_message("/newbot")

            name_response = await conversation.get_response()
            name_text = getattr(name_response, "raw_text", "")

            if not isinstance(name_text, str) or not name_text.strip():
                raise BotFactoryError(
                    "BotFather не прислал запрос имени бота."
                )

            bot_name = f"NEXUS for {record.internal_id}"

            await conversation.send_message(bot_name)

            username_response = await conversation.get_response()
            username_text = getattr(
                username_response,
                "raw_text",
                "",
            )

            if not isinstance(username_text, str):
                raise BotFactoryError(
                    "Не удалось получить ответ BotFather "
                    "после отправки имени."
                )

            if not username_text.strip():
                raise BotFactoryError(
                    "BotFather прислал пустой ответ после имени."
                )

            for attempt in range(self.username_attempts):
                username = self._generate_username()

                await conversation.send_message(username)

                response = await conversation.get_response()
                response_text = getattr(response, "raw_text", "")

                if not isinstance(response_text, str):
                    raise BotFactoryError(
                        "BotFather прислал некорректный ответ."
                    )

                token = self._extract_token(response_text)

                if token:
                    return self.registry.activate_bot(
                        owner_id=record.owner_id,
                        username=username,
                        token=token,
                    )

                if self._is_username_taken(response_text):
                    if attempt + 1 < self.username_attempts:
                        continue

                    raise BotFactoryError(
                        "BotFather отклонил все сгенерированные "
                        "username. Запись оставлена для проверки."
                    )

                raise BotFactoryError(
                    "BotFather не подтвердил создание бота "
                    "и не прислал токен. Запись оставлена "
                    "для проверки."
                )

        raise BotFactoryError(
            "Не удалось завершить создание бота."
        )
