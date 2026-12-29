
import json
import os

from core.base import Module, command
from core.permissions import is_owner


CONFIG_FILE = "config_userbot.json"


class ConfigModule(Module):
    name = "Config"
    version = "1.2.0"
    author = "NEXUS"
    description = "Настройки NEXUS через персонального inline-бота"

    def __init__(self, client, prefix="."):
        super().__init__(client, prefix)

        self.settings = self._load_settings()
        self.inline_manager = getattr(
            client,
            "inline_manager",
            None,
        )

        self._register_inline_handlers()

    def _load_settings(self):
        default = {
            "prefix": "/",
            "triggers_enabled": True,
            "qr_bot_username": "@your_qr_bot",
        }

        if os.path.exists(CONFIG_FILE):
            try:
                with open(
                    CONFIG_FILE,
                    "r",
                    encoding="utf-8",
                ) as file:
                    data = json.load(file)

                if isinstance(data, dict):
                    default.update(data)

            except (json.JSONDecodeError, OSError):
                pass

        return default

    def _save_settings(self):
        """Атомарно сохраняет настройки."""

        tmp_file = CONFIG_FILE + ".tmp"

        try:
            with open(
                tmp_file,
                "w",
                encoding="utf-8",
            ) as file:
                json.dump(
                    self.settings,
                    file,
                    ensure_ascii=False,
                    indent=2,
                )

            os.replace(tmp_file, CONFIG_FILE)

        except OSError as error:
            print(f"[Config] Ошибка сохранения: {error}")
            return False

        return True

    def _is_owner(self, event):
        return is_owner(event.sender_id)

    def _register_inline_handlers(self):
        """Регистрирует CFG в универсальном InlineManager."""

        if self.inline_manager is None:
            return

        self.inline_manager.register_command(
            "cfg",
            self._inline_menu,
            "Открыть настройки NEXUS",
        )

        self.inline_manager.register_callback(
            "cfg_refresh",
            self._callback_refresh,
        )

        self.inline_manager.register_callback(
            "cfg_toggle",
            self._callback_toggle,
        )

        self.inline_manager.register_callback(
            "cfg_prefix",
            self._callback_prefix,
        )

    @staticmethod
    def _make_button(text, callback_data):
        return {
            "text": text,
            "callback_data": callback_data,
        }

    @staticmethod
    def _callback_data(action):
        from core.inline.engine import InlineEngine

        return InlineEngine.make_callback_data(action)

    def _get_menu(self):
        """Формирует текст меню и Bot API клавиатуру."""

        triggers = (
            "ВКЛ"
            if self.settings["triggers_enabled"]
            else "ВЫКЛ"
        )

        text = (
            "⚙️ Настройки NEXUS\n\n"
            f"Префикс: {self.settings['prefix']}\n"
            f"Триггеры: {triggers}\n"
            f"QR-бот: {self.settings['qr_bot_username']}"
        )

        keyboard = {
            "inline_keyboard": [
                [
                    self._make_button(
                        "🔧 Изменить префикс",
                        self._callback_data("cfg_prefix"),
                    ),
                ],
                [
                    self._make_button(
                        f"🔔 Триггеры: {triggers}",
                        self._callback_data("cfg_toggle"),
                    ),
                ],
                [
                    self._make_button(
                        "🔄 Обновить",
                        self._callback_data("cfg_refresh"),
                    ),
                ],
            ],
        }

        return text, keyboard

    async def _inline_menu(self, query, arguments):
        """Возвращает меню CFG для Telegram Inline Mode."""

        text, keyboard = self._get_menu()

        return [
            {
                "type": "article",
                "id": "nexus_cfg_menu",
                "title": "⚙️ Настройки NEXUS",
                "description": "Открыть панель управления",
                "input_message_content": {
                    "message_text": text,
                },
                "reply_markup": keyboard,
            },
        ]

    async def _edit_inline_menu(self, callback):
        """Обновляет уже опубликованное inline-сообщение."""

        inline_message_id = callback.get("inline_message_id")

        if not inline_message_id:
            return "Не удалось определить сообщение"

        if self.inline_manager is None:
            return "Inline-подсистема недоступна"

        bot = self.inline_manager.bot

        if bot is None:
            return "Персональный бот не запущен"

        text, keyboard = self._get_menu()

        await bot.edit_message_text(
            text=text,
            inline_message_id=inline_message_id,
            reply_markup=keyboard,
        )

        return "Меню обновлено"

    async def _callback_refresh(self, callback, payload):
        return await self._edit_inline_menu(callback)

    async def _callback_toggle(self, callback, payload):
        self.settings["triggers_enabled"] = (
            not self.settings["triggers_enabled"]
        )

        if not self._save_settings():
            self.settings["triggers_enabled"] = (
                not self.settings["triggers_enabled"]
            )
            return "Не удалось сохранить настройки"

        return await self._edit_inline_menu(callback)

    async def _callback_prefix(self, callback, payload):
        return (
            "Чтобы изменить префикс, отправь "
            ".setprefix ! в этот чат"
        )

    @command("cfg")
    async def cfg_cmd(self, event):
        if not self._is_owner(event):
            return

        if self.inline_manager is None:
            await event.respond(
                "❌ Inline-подсистема NEXUS недоступна."
            )
            return

        try:
            await self.inline_manager.send_inline_result(
                event.chat_id,
                "cfg",
            )

        except Exception:
            await event.respond(
                "❌ Не удалось открыть меню CFG. "
                "Проверь запуск персонального бота."
            )
            raise

    @command("setprefix")
    async def set_prefix(self, event):
        if not self._is_owner(event):
            return

        if not event.text:
            return

        args = event.text.split(maxsplit=1)

        if len(args) < 2:
            await event.reply(
                "❌ Формат: `.setprefix <символ>`"
            )
            return

        new_prefix = args[1].strip()

        if len(new_prefix) != 1:
            await event.reply(
                "❌ Префикс должен быть одним символом."
            )
            return

        old_prefix = self.settings["prefix"]
        self.settings["prefix"] = new_prefix

        if not self._save_settings():
            self.settings["prefix"] = old_prefix

            await event.reply(
                "❌ Не удалось сохранить префикс."
            )
            return

        await event.reply(
            f"✅ Префикс изменён на `{new_prefix}`. "
            "Перезапусти юзербота, чтобы применить."
        )
