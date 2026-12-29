
import asyncio
import logging
import math

import aiohttp


logger = logging.getLogger(__name__)


class BotAPIError(RuntimeError):
    """Ошибка взаимодействия с Telegram Bot API."""

    def __init__(
        self,
        message,
        error_code=None,
        retry_after=None,
    ):
        super().__init__(message)
        self.error_code = error_code
        self.retry_after = retry_after


class BotClient:
    """Асинхронный клиент Telegram Bot API для персонального бота NEXUS."""

    API_URL = "https://api.telegram.org/bot{token}/{method}"

    DEFAULT_INLINE_PLACEHOLDER = "NEXUS: выберите действие"

    TERMINAL_POLLING_ERRORS = {
        401,  # Некорректный токен.
        403,  # Доступ запрещён.
        409,  # Конфликт webhook и getUpdates.
    }

    def __init__(
        self,
        token,
        request_timeout=40,
        poll_timeout=30,
        session=None,
    ):
        if not isinstance(token, str) or not token.strip():
            raise ValueError("Токен бота отсутствует")

        if (
            isinstance(request_timeout, bool)
            or not isinstance(request_timeout, (int, float))
            or not math.isfinite(request_timeout)
            or request_timeout <= 0
        ):
            raise ValueError(
                "request_timeout должен быть положительным числом"
            )

        if (
            isinstance(poll_timeout, bool)
            or not isinstance(poll_timeout, int)
            or poll_timeout < 0
            or poll_timeout > 50
        ):
            raise ValueError(
                "poll_timeout должен быть целым числом от 0 до 50"
            )

        self._token = token.strip()
        self.request_timeout = request_timeout
        self.poll_timeout = poll_timeout

        self._session = session
        self._owns_session = session is None

        self._polling_task = None
        self._stop_event = asyncio.Event()
        self._update_handler = None

    @property
    def is_running(self):
        return (
            self._polling_task is not None
            and not self._polling_task.done()
        )

    async def _ensure_session(self):
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(
                total=self.request_timeout
            )

            self._session = aiohttp.ClientSession(
                timeout=timeout
            )
            self._owns_session = True

    async def _request(self, method, params=None):
        await self._ensure_session()

        url = self.API_URL.format(
            token=self._token,
            method=method,
        )

        try:
            async with self._session.post(
                url,
                json=params or {},
            ) as response:
                try:
                    data = await response.json(
                        content_type=None
                    )
                except (ValueError, aiohttp.ContentTypeError) as error:
                    raise BotAPIError(
                        "Telegram Bot API вернул некорректный JSON"
                    ) from error

        except asyncio.CancelledError:
            raise

        except BotAPIError:
            raise

        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            raise BotAPIError(
                "Не удалось связаться с Telegram Bot API"
            ) from error

        if not isinstance(data, dict):
            raise BotAPIError(
                "Telegram Bot API вернул некорректный ответ"
            )

        if data.get("ok") is not True:
            error_code = data.get("error_code")

            if (
                isinstance(error_code, bool)
                or not isinstance(error_code, int)
            ):
                error_code = None

            parameters = data.get("parameters")
            retry_after = None

            if isinstance(parameters, dict):
                candidate = parameters.get("retry_after")

                if (
                    isinstance(candidate, int)
                    and not isinstance(candidate, bool)
                    and candidate >= 0
                ):
                    retry_after = candidate

            if error_code is not None:
                raise BotAPIError(
                    "Telegram Bot API вернул ошибку "
                    f"(код {error_code})",
                    error_code=error_code,
                    retry_after=retry_after,
                )

            raise BotAPIError(
                "Telegram Bot API отклонил запрос"
            )

        return data.get("result")

    async def get_me(self):
        return await self._request("getMe")

    async def set_my_settings(
        self,
        supports_inline_queries=None,
        inline_query_placeholder=None,
        needs_inline_query_location=None,
    ):
        """Изменяет настройки персонального Telegram-бота."""

        boolean_settings = {
            "supports_inline_queries": supports_inline_queries,
            "needs_inline_query_location": needs_inline_query_location,
        }

        params = {}

        for name, value in boolean_settings.items():
            if value is None:
                continue

            if not isinstance(value, bool):
                raise ValueError(
                    f"{name} должен иметь тип bool"
                )

            params[name] = value

        if inline_query_placeholder is not None:
            if not isinstance(inline_query_placeholder, str):
                raise ValueError(
                    "inline_query_placeholder должен быть строкой"
                )

            params["inline_query_placeholder"] = (
                inline_query_placeholder
            )

        if not params:
            raise ValueError(
                "Необходимо указать хотя бы одну настройку"
            )

        result = await self._request(
            "setMySettings",
            params,
        )

        if result is not True:
            raise BotAPIError(
                "Telegram не подтвердил изменение настроек бота"
            )

        return True

    async def enable_inline_mode(
        self,
        placeholder=DEFAULT_INLINE_PLACEHOLDER,
    ):
        """Включает Inline Mode и проверяет его через getMe."""

        if not isinstance(placeholder, str):
            raise ValueError(
                "placeholder должен быть строкой"
            )

        await self.set_my_settings(
            supports_inline_queries=True,
            inline_query_placeholder=placeholder,
        )

        bot_info = await self.get_me()

        if not isinstance(bot_info, dict):
            raise BotAPIError(
                "Telegram вернул некорректную информацию о боте"
            )

        if bot_info.get("supports_inline_queries") is not True:
            raise BotAPIError(
                "Telegram не подтвердил включение Inline Mode"
            )

        return bot_info

    async def get_updates(
        self,
        offset=None,
        timeout=None,
        allowed_updates=None,
    ):
        if timeout is None:
            timeout = self.poll_timeout

        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, int)
            or timeout < 0
            or timeout > 50
        ):
            raise ValueError(
                "timeout должен быть целым числом от 0 до 50"
            )

        params = {
            "timeout": timeout,
        }

        if offset is not None:
            params["offset"] = offset

        if allowed_updates is not None:
            params["allowed_updates"] = allowed_updates

        result = await self._request(
            "getUpdates",
            params,
        )

        if not isinstance(result, list):
            raise BotAPIError(
                "Telegram Bot API вернул некорректный список обновлений"
            )

        return result

    async def answer_callback_query(
        self,
        callback_query_id,
        text=None,
        show_alert=False,
    ):
        if not callback_query_id:
            raise ValueError("callback_query_id отсутствует")

        params = {
            "callback_query_id": callback_query_id,
            "show_alert": bool(show_alert),
        }

        if text is not None:
            params["text"] = str(text)

        return await self._request(
            "answerCallbackQuery",
            params,
        )

    async def answer_inline_query(
        self,
        inline_query_id,
        results,
        cache_time=0,
        is_personal=True,
    ):
        if not inline_query_id:
            raise ValueError("inline_query_id отсутствует")

        if not isinstance(results, list):
            raise ValueError("results должен быть списком")

        if (
            isinstance(cache_time, bool)
            or not isinstance(cache_time, int)
            or cache_time < 0
        ):
            raise ValueError("Некорректный cache_time")

        params = {
            "inline_query_id": inline_query_id,
            "results": results,
            "cache_time": cache_time,
            "is_personal": bool(is_personal),
        }

        return await self._request(
            "answerInlineQuery",
            params,
        )

    async def send_message(
        self,
        chat_id,
        text,
        reply_markup=None,
        parse_mode=None,
    ):
        if chat_id is None:
            raise ValueError("chat_id отсутствует")

        if not isinstance(text, str) or not text:
            raise ValueError("Текст сообщения пуст")

        params = {
            "chat_id": chat_id,
            "text": text,
        }

        if reply_markup is not None:
            params["reply_markup"] = reply_markup

        if parse_mode is not None:
            params["parse_mode"] = parse_mode

        return await self._request(
            "sendMessage",
            params,
        )

    async def edit_message_text(
        self,
        text,
        chat_id=None,
        message_id=None,
        inline_message_id=None,
        reply_markup=None,
        parse_mode=None,
    ):
        if not isinstance(text, str) or not text:
            raise ValueError("Текст сообщения пуст")

        if inline_message_id is not None:
            if chat_id is not None or message_id is not None:
                raise ValueError(
                    "Для inline_message_id нельзя передавать "
                    "chat_id и message_id"
                )

            params = {
                "inline_message_id": inline_message_id,
                "text": text,
            }

        else:
            if chat_id is None or message_id is None:
                raise ValueError(
                    "Необходимо указать chat_id и message_id"
                )

            params = {
                "chat_id": chat_id,
                "message_id": message_id,
                "text": text,
            }

        if reply_markup is not None:
            params["reply_markup"] = reply_markup

        if parse_mode is not None:
            params["parse_mode"] = parse_mode

        return await self._request(
            "editMessageText",
            params,
        )

    async def start(self, update_handler):
        """Проверяет бота и запускает polling в фоновой задаче."""

        if not callable(update_handler):
            raise ValueError(
                "update_handler должен быть вызываемым объектом"
            )

        if self.is_running:
            raise RuntimeError(
                "Polling уже запущен"
            )

        await self._ensure_session()

        try:
            bot_info = await self.get_me()

        except BaseException:
            # При отмене или ошибке запуска не оставляем
            # собственную HTTP-сессию открытой.
            try:
                await self.close()
            except BaseException:
                logger.exception(
                    "Не удалось закрыть HTTP-сессию после ошибки запуска"
                )

            raise

        self._update_handler = update_handler
        self._stop_event.clear()

        self._polling_task = asyncio.create_task(
            self._polling_loop(),
            name="nexus-inline-polling",
        )

        return bot_info

    async def _wait_before_retry(self, delay):
        """Ожидает повторного запроса или команды остановки."""

        try:
            await asyncio.wait_for(
                self._stop_event.wait(),
                timeout=delay,
            )
        except asyncio.TimeoutError:
            pass

    async def _polling_loop(self):
        offset = None

        while not self._stop_event.is_set():
            try:
                updates = await self.get_updates(
                    offset=offset,
                    timeout=self.poll_timeout,
                )

            except asyncio.CancelledError:
                raise

            except BotAPIError as error:
                if error.error_code in self.TERMINAL_POLLING_ERRORS:
                    logger.error(
                        "Polling остановлен: Telegram Bot API "
                        "вернул постоянную ошибку (код %s)",
                        error.error_code,
                    )
                    return

                delay = max(
                    2,
                    error.retry_after or 0,
                )

                logger.warning(
                    "Ошибка получения обновлений Telegram Bot API; "
                    "повтор через %s сек.",
                    delay,
                )

                await self._wait_before_retry(delay)
                continue

            except Exception:
                logger.exception(
                    "Непредвиденная ошибка polling Telegram Bot API"
                )

                await self._wait_before_retry(2)
                continue

            for update in updates:
                if self._stop_event.is_set():
                    break

                if not isinstance(update, dict):
                    continue

                update_id = update.get("update_id")

                if (
                    isinstance(update_id, int)
                    and not isinstance(update_id, bool)
                ):
                    offset = max(
                        offset or 0,
                        update_id + 1,
                    )

                try:
                    if self._update_handler is not None:
                        await self._update_handler(update)

                except asyncio.CancelledError:
                    raise

                except Exception:
                    logger.exception(
                        "Ошибка обработчика обновления NEXUS"
                    )

    async def stop(self):
        """Останавливает polling и закрывает собственную HTTP-сессию."""

        self._stop_event.set()

        task = self._polling_task
        self._polling_task = None

        if task is not None:
            if task is not asyncio.current_task():
                task.cancel()

                try:
                    await task
                except asyncio.CancelledError:
                    pass

        self._update_handler = None

        await self.close()

    async def close(self):
        """Закрывает HTTP-сессию, если она принадлежит клиенту."""

        if (
            self._session is not None
            and self._owns_session
            and not self._session.closed
        ):
            session = self._session
            await session.close()

            if self._session is session:
                self._session = None

    async def __aenter__(self):
        await self._ensure_session()
        return self

    async def __aexit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ):
        await self.stop()
        return False
