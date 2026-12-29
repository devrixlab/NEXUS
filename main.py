
import asyncio
import getpass
import html
import json
import logging
import os
import traceback
import unicodedata

from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError

from config import API_ID, API_HASH, PREFIX, OWNER_ID
from core.loader import ModuleLoader
from core.logger import setup_logger
from core.banner import print_banner
from core.inline import BotRegistry, InlineManager


setup_logger()
print_banner()


logger = logging.getLogger(__name__)


def global_exception_handler(loop, context):
    """Глобальный обработчик ошибок asyncio."""

    message = context.get("message", "Unknown asyncio error")
    print(f"[Global Error] {message}")

    exception = context.get("exception")

    if exception:
        traceback.print_exception(
            type(exception),
            exception,
            exception.__traceback__,
        )


def get_saved_prefix():
    """Получает сохранённый префикс команд."""

    if not os.path.exists("config_userbot.json"):
        return PREFIX

    try:
        with open(
            "config_userbot.json",
            "r",
            encoding="utf-8",
        ) as file:
            data = json.load(file)

        if isinstance(data, dict):
            return data.get("prefix") or PREFIX

    except (OSError, json.JSONDecodeError) as error:
        logging.error(
            "[Config] Ошибка чтения config_userbot.json: %s",
            error,
        )

    return PREFIX


async def authorize(client):
    """Авторизация Telegram по телефону или QR-коду."""

    if await client.is_user_authorized():
        print("[Auth] Найдена действующая сессия.")
        return

    print("\n========== TELEGRAM AUTH ==========")
    print("1. Авторизация по номеру телефона")
    print("2. Авторизация через QR-код")

    choice = unicodedata.normalize(
        "NFKC",
        input("Выберите способ авторизации (1/2): "),
    ).strip()

    if choice == "1":
        phone = input("Введите номер телефона: ").strip()

        sent_code = await client.send_code_request(phone)
        code = input("Введите код из Telegram: ").strip()

        try:
            await client.sign_in(
                phone=phone,
                code=code,
                phone_code_hash=sent_code.phone_code_hash,
            )

        except SessionPasswordNeededError:
            password = getpass.getpass("Введите пароль 2FA: ")
            await client.sign_in(password=password)

    elif choice == "2":
        qr = await client.qr_login()

        while True:
            print("\nОтсканируйте QR-код через Telegram:")
            print(
                "Настройки → Устройства → "
                "Подключить устройство\n"
            )

            try:
                import qrcode

                image = qrcode.QRCode(border=1)
                image.add_data(qr.url)
                image.make(fit=True)
                image.print_ascii(invert=True)

            except ImportError:
                print("QR-ссылка:", qr.url)
                print(
                    "Для отображения QR установите "
                    "qrcode[pil]."
                )

            try:
                await qr.wait()
                break

            except asyncio.TimeoutError:
                print("\n[Auth] QR-код истёк. Создаю новый...")
                await qr.recreate()

            except SessionPasswordNeededError:
                password = getpass.getpass("Введите пароль 2FA: ")
                await client.sign_in(password=password)
                break

    else:
        raise ValueError(
            "Неверный способ авторизации. Выберите 1 или 2."
        )

    if not await client.is_user_authorized():
        raise RuntimeError(
            "Не удалось авторизовать Telegram-аккаунт."
        )

    print("[Auth] Авторизация успешно завершена.")


class TelegramLogHandler(logging.Handler):
    """Отправляет ошибки владельцу в Telegram."""

    def __init__(self, telegram_client, chat_id):
        super().__init__()
        self.client = telegram_client
        self.chat_id = chat_id

    def emit(self, record):
        if record.levelno < logging.ERROR or not self.chat_id:
            return

        try:
            message = html.escape(self.format(record))
            loop = self.client.loop

            if loop.is_closed() or not loop.is_running():
                return

            async def send_error():
                try:
                    await self.client.send_message(
                        self.chat_id,
                        (
                            "🚨 <b>Ошибка:</b>\n"
                            f"<code>{message}</code>"
                        ),
                        parse_mode="html",
                    )
                except Exception:
                    pass

            loop.create_task(send_error())

        except Exception:
            pass


async def start_inline_subsystem(client):
    """Создаёт или восстанавливает персональную inline-подсистему."""

    me = await client.get_me()

    if me is None or not isinstance(me.id, int) or me.id <= 0:
        raise RuntimeError(
            "Не удалось определить Telegram ID авторизованного аккаунта."
        )

    registry = BotRegistry()

    manager = InlineManager(
        client=client,
        registry=registry,
        owner_id=me.id,
    )

    client.inline_manager = manager

    try:
        record = await manager.start()

    except asyncio.CancelledError:
        try:
            await manager.stop()
        except BaseException:
            logger.exception(
                "[Inline] Ошибка очистки после отмены запуска."
            )

        client.inline_manager = None
        raise

    except Exception:
        try:
            await manager.stop()
        except Exception:
            logger.exception(
                "[Inline] Ошибка очистки после неудачного запуска."
            )

        client.inline_manager = None
        raise

    logger.info(
        "[Inline] Персональный бот активен: @%s (%s)",
        record.username,
        record.internal_id,
    )

    return manager


async def inline_watchdog(
    manager,
    stop_event,
    check_interval=5,
    initial_retry_delay=2,
    max_retry_delay=60,
):
    """
    Следит за polling и восстанавливает его после завершения.

    Повторно использует существующий InlineManager и его BotFactory.
    """

    if manager is None:
        return

    if (
        check_interval <= 0
        or initial_retry_delay <= 0
        or max_retry_delay <= 0
    ):
        raise ValueError("Интервалы watchdog должны быть положительными")

    retry_delay = initial_retry_delay

    while not stop_event.is_set():
        if manager.is_running:
            retry_delay = initial_retry_delay

            try:
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=check_interval,
                )
            except asyncio.TimeoutError:
                pass

            continue

        if stop_event.is_set():
            break

        try:
            logger.warning(
                "[Inline] Polling остановлен. "
                "Пробую восстановить inline-подсистему."
            )

            await manager.start()

            if manager.is_running:
                logger.info(
                    "[Inline] Polling успешно восстановлен."
                )
                retry_delay = initial_retry_delay
                continue

            raise RuntimeError(
                "InlineManager.start() завершился, "
                "но polling не запущен"
            )

        except asyncio.CancelledError:
            raise

        except Exception:
            logger.exception(
                "[Inline] Не удалось восстановить polling. "
                "Следующая попытка через %s сек.",
                retry_delay,
            )

            try:
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=retry_delay,
                )
            except asyncio.TimeoutError:
                pass

            retry_delay = min(
                retry_delay * 2,
                max_retry_delay,
            )


async def stop_inline_subsystem(manager):
    """Безопасно останавливает inline-подсистему."""

    if manager is None:
        return

    try:
        await manager.stop()
        logger.info("[Inline] Подсистема остановлена.")

    except Exception:
        logger.exception(
            "[Inline] Ошибка при остановке подсистемы."
        )


async def main():
    """Основной цикл NEXUS."""

    saved_prefix = get_saved_prefix()

    client = TelegramClient(
        "userbot_session",
        API_ID,
        API_HASH,
    )

    root_logger = logging.getLogger()
    telegram_handler = None
    inline_manager = None

    watchdog_task = None
    watchdog_stop_event = asyncio.Event()

    try:
        await client.connect()

        # Авторизация пользовательской Telegram-сессии.
        await authorize(client)

        # Уведомления об ошибках.
        if OWNER_ID:
            telegram_handler = TelegramLogHandler(
                client,
                OWNER_ID,
            )
            root_logger.addHandler(telegram_handler)

        # Создание или восстановление персонального бота.
        try:
            inline_manager = await start_inline_subsystem(
                client
            )

            watchdog_task = asyncio.create_task(
                inline_watchdog(
                    inline_manager,
                    watchdog_stop_event,
                ),
                name="nexus-inline-watchdog",
            )

        except asyncio.CancelledError:
            raise

        except Exception:
            root_logger.exception(
                "[Inline] Не удалось запустить inline-подсистему. "
                "NEXUS продолжит работу без inline."
            )

        # Загрузка основных модулей NEXUS.
        loader = ModuleLoader(client)
        client.loader = loader
        loader.load_all(prefix=saved_prefix)

        print(
            f"\n✅ Юзербот запущен. Префикс: {saved_prefix}"
        )

        if inline_manager is not None:
            print(
                "✅ Персональный inline-бот: "
                f"@{inline_manager.username}"
            )

        if OWNER_ID:
            try:
                notification = (
                    "🚀 <b>Юзербот запущен!</b>\n"
                    f"Префикс: <code>"
                    f"{html.escape(saved_prefix)}</code>"
                )

                if inline_manager is not None:
                    notification += (
                        "\nInline: "
                        f"@{html.escape(inline_manager.username)}"
                    )

                await client.send_message(
                    OWNER_ID,
                    notification,
                    parse_mode="html",
                )

            except Exception as error:
                root_logger.warning(
                    "Не удалось отправить уведомление владельцу: %s",
                    error,
                )

        await client.run_until_disconnected()

        if getattr(
            client,
            "_nexus_restart_requested",
            False,
        ):
            root_logger.warning(
                "[NEXUS] Перезапуск по команде владельца."
            )
            raise SystemExit(1)

    finally:
        # Сначала останавливаем watchdog.
        watchdog_stop_event.set()

        if watchdog_task is not None:
            watchdog_task.cancel()

            try:
                await watchdog_task
            except asyncio.CancelledError:
                pass
            except Exception:
                root_logger.exception(
                    "[Inline] Ошибка завершения watchdog."
                )

        # Затем останавливаем персонального бота.
        await stop_inline_subsystem(inline_manager)

        if telegram_handler is not None:
            root_logger.removeHandler(telegram_handler)
            telegram_handler.close()

        if client.is_connected():
            await client.disconnect()


async def run():
    """Запуск приложения с обработчиком asyncio."""

    loop = asyncio.get_running_loop()
    loop.set_exception_handler(global_exception_handler)

    await main()


if __name__ == "__main__":
    try:
        asyncio.run(run())

    except KeyboardInterrupt:
        print("\n[NEXUS] Завершение работы.")
