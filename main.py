
import asyncio
import getpass
import json
import logging
import os
import traceback

from dotenv import set_key
from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError

from core.loader import ModuleLoader
from core.logger import setup_logger
from core.banner import print_banner


setup_logger()
print_banner()


def global_exception_handler(loop, context):
    print(f"[Global Error] {context.get('message')}")
    exception = context.get("exception")
    if exception:
        traceback.print_exception(
            type(exception), exception, exception.__traceback__
        )


def get_config():
    """Загружает существующую конфигурацию или создаёт новую."""
    from dotenv import dotenv_values

    config = dotenv_values(".env")

    api_id = config.get("API_ID")
    api_hash = config.get("API_HASH")
    owner_id = config.get("OWNER_ID")
    prefix = config.get("PREFIX") or "/"

    if api_id and api_hash and owner_id:
        try:
            return int(api_id), api_hash, int(owner_id), prefix
        except ValueError:
            print("[Setup] Некорректные данные в .env. Запускаю настройку.")

    print("\n========== NEXUS FIRST SETUP ==========\n")

    while True:
        try:
            api_id = int(input("Введите Telegram API ID: ").strip())
            if api_id > 0:
                break
        except ValueError:
            pass
        print("API ID должен быть положительным числом.")

    while True:
        api_hash = getpass.getpass("Введите Telegram API HASH: ").strip()
        if api_hash:
            break
        print("API HASH не может быть пустым.")

    while True:
        try:
            owner_id = int(input("Введите ваш Telegram User ID: ").strip())
            if owner_id > 0:
                break
        except ValueError:
            pass
        print("User ID должен быть положительным числом.")

    prefix = input("Префикс команд [/]: ").strip() or "/"

    # Сохраняем конфигурацию в локальный .env.
    set_key(".env", "API_ID", str(api_id))
    set_key(".env", "API_HASH", api_hash)
    set_key(".env", "OWNER_ID", str(owner_id))
    set_key(".env", "PREFIX", prefix)

    print("\n[Setup] Конфигурация сохранена.")
    return api_id, api_hash, owner_id, prefix


async def authorize(client):
    """Авторизация по телефону или QR-коду."""
    if await client.is_user_authorized():
        print("[Auth] Найдена действующая сессия.")
        return

    print("\n========== TELEGRAM AUTH ==========")
    print("1. Авторизация по номеру телефона")
    print("2. Авторизация через QR-код")

    while True:
        choice = input("Выберите способ [1/2]: ").strip()
        if choice in ("1", "2"):
            break
        print("Введите 1 или 2.")

    if choice == "1":
        phone = input("Введите номер телефона (+...): ").strip()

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

    else:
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

    if not await client.is_user_authorized():
        raise RuntimeError("Не удалось авторизовать Telegram-аккаунт.")

    print("[Auth] Авторизация успешно завершена.")

class TelegramLogHandler(logging.Handler):
    def __init__(self, client, chat_id):
        super().__init__()
        self.client = client
        self.chat_id = chat_id

    def emit(self, record):
        if record.levelno >= logging.ERROR and self.chat_id:
            try:
                msg = self.format(record)
                self.client.loop.create_task(
                    self.client.send_message(
                        self.chat_id,
                        f"🚨 <b>Ошибка:</b>\n<code>{msg}</code>",
                        parse_mode="html"
                    )
                )
            except Exception:
                pass


async def main():
    api_id, api_hash, owner_id, prefix = get_config()

    saved_prefix = prefix

    if os.path.exists("config_userbot.json"):
        try:
            with open("config_userbot.json", "r", encoding="utf-8") as f:
                data = json.load(f)
                saved_prefix = data.get("prefix", prefix)
        except Exception as e:
            print(f"[Config] Ошибка чтения: {e}")

    client = TelegramClient(
        "userbot_session",
        api_id,
        api_hash
    )

    try:
        await client.connect()
        await authorize(client)

        logger = logging.getLogger()
        logger.addHandler(TelegramLogHandler(client, owner_id))

        loader = ModuleLoader(client)
        loader.load_all(prefix=saved_prefix)
        client.loader = loader

        print(f"\n✅ NEXUS запущен. Префикс: {saved_prefix}")

        if owner_id:
            try:
                await client.send_message(
                    owner_id,
                    f"🚀 <b>NEXUS запущен!</b>\n"
                    f"Префикс: <code>{saved_prefix}</code>",
                    parse_mode="html"
                )
            except Exception:
                pass

        await client.run_until_disconnected()

    finally:
        if client.is_connected():
            await client.disconnect()


if __name__ == "__main__":
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.set_exception_handler(global_exception_handler)

    try:
        loop.run_until_complete(main())
    except KeyboardInterrupt:
        print("\n[NEXUS] Завершение работы.")
    finally:
        loop.close()
