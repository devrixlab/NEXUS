
import asyncio
import getpass
import html
import json
import logging
import os
import traceback

from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError

from config import API_ID, API_HASH, PREFIX, OWNER_ID
from core.loader import ModuleLoader
from core.logger import setup_logger
from core.banner import print_banner


setup_logger()
print_banner()


def global_exception_handler(loop, context):
    """Глобальный обработчик ошибок asyncio."""
    message = context.get("message", "Unknown asyncio error")
    print(f"[Global Error] {message}")

    exception = context.get("exception")
    if exception:
        traceback.print_exception(
            type(exception),
            exception,
            exception.__traceback__
        )


def get_saved_prefix():
    """Получает сохранённый префикс команд."""
    if not os.path.exists("config_userbot.json"):
        return PREFIX

    try:
        with open("config_userbot.json", "r", encoding="utf-8") as file:
            data = json.load(file)

        if isinstance(data, dict):
            return data.get("prefix") or PREFIX

    except (OSError, json.JSONDecodeError) as error:
        logging.error(
            "[Config] Ошибка чтения config_userbot.json: %s",
            error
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

    choice = input("Выберите способ авторизации (1/2): ").strip()

    if choice == "1":
        phone = input("Введите номер телефона: ").strip()

        sent_code = await client.send_code_request(phone)
        code = input("Введите код из Telegram: ").strip()

        try:
            await client.sign_in(
                phone=phone,
                code=code,
                phone_code_hash=sent_code.phone_code_hash
            )

        except SessionPasswordNeededError:
            password = getpass.getpass("Введите пароль 2FA: ")
            await client.sign_in(password=password)

    elif choice == "2":
        qr = await client.qr_login()

        while True:
            print("\nОтсканируйте QR-код через Telegram:")
            print("Настройки → Устройства → Подключить устройство\n")

            try:
                import qrcode

                image = qrcode.QRCode(border=1)
                image.add_data(qr.url)
                image.make(fit=True)
                image.print_ascii(invert=True)

            except ImportError:
                print("QR-ссылка:", qr.url)
                print("Для отображения QR установите qrcode[pil].")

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
        raise ValueError("Неверный способ авторизации. Выберите 1 или 2.")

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
                        f"🚨 <b>Ошибка:</b>\n<code>{message}</code>",
                        parse_mode="html"
                    )
                except Exception:
                    pass

            loop.create_task(send_error())

        except Exception:
            pass


async def main():
    """Основной цикл NEXUS."""

    saved_prefix = get_saved_prefix()

    # Клиент создаётся внутри работающего event loop.
    client = TelegramClient(
        "userbot_session",
        API_ID,
        API_HASH
    )

    logger = logging.getLogger()
    telegram_handler = None

    try:
        await client.connect()

        # Сначала авторизация, затем загрузка модулей.
        await authorize(client)

        if OWNER_ID:
            telegram_handler = TelegramLogHandler(
                client,
                OWNER_ID
            )
            logger.addHandler(telegram_handler)

        loader = ModuleLoader(client)
        client.loader = loader
        loader.load_all(prefix=saved_prefix)

        print(
            f"\n✅ Юзербот запущен. Префикс: {saved_prefix}"
        )

        if OWNER_ID:
            try:
                await client.send_message(
                    OWNER_ID,
                    (
                        "🚀 <b>Юзербот запущен!</b>\n"
                        f"Префикс: <code>{html.escape(saved_prefix)}</code>"
                    ),
                    parse_mode="html"
                )
            except Exception as error:
                logger.warning(
                    "Не удалось отправить уведомление владельцу: %s",
                    error
                )

        await client.run_until_disconnected()

        if getattr(client, "_nexus_restart_requested", False):
            logging.warning(
                "[NEXUS] Перезапуск по команде владельца."
            )
            raise SystemExit(1)

    finally:
        if telegram_handler is not None:
            logger.removeHandler(telegram_handler)
            telegram_handler.close()

        if client.is_connected():
            client.disconnect()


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
