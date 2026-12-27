# modules/cfg.py
from core.base import Module, command
from telethon import events, Button
import json
import os

OWNER_ID = 0  # ⚠️ ЗАМЕНИ НА СВОЙ ID (@userinfobot)
CONFIG_FILE = "config_userbot.json"

class ConfigModule(Module):
    name = "Config"
    version = "1.1.0"
    author = "Ты"
    description = "Настройки юзербота"

    def __init__(self, client, prefix="."):
        super().__init__(client, prefix)
        self.settings = self._load_settings()
        
        self.client.add_event_handler(
            self._callback_handler,
            events.CallbackQuery(pattern=r"cfg_")
        )

    def _load_settings(self):
        default = {
            "prefix": "/",
            "triggers_enabled": True,
            "qr_bot_username": "@your_qr_bot"
        }
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    default.update(data)
            except (json.JSONDecodeError, OSError):
                pass
        return default

    def _save_settings(self):
        # Атомарное сохранение (защита от сбоев)
        tmp_file = CONFIG_FILE + ".tmp"
        try:
            with open(tmp_file, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=2)
            os.replace(tmp_file, CONFIG_FILE)
        except OSError as e:
            print(f"[Config] Ошибка сохранения: {e}")

    def _is_owner(self, event):
        return OWNER_ID == 0 or event.sender_id == OWNER_ID

    def _get_menu(self):
        """Формирует текст и кнопки меню."""
        text = "⚙️ **Настройки юзербота:**\n\n"
        for key, value in self.settings.items():
            text += f"• `{key}` = `{value}`\n"
        
        buttons = [
            [Button.inline("🔧 Изменить префикс", data="cfg_prefix")],
            [Button.inline("🔔 Триггеры: ВКЛ/ВЫКЛ", data="cfg_toggle_triggers")],
            [Button.inline("🔄 Обновить", data="cfg_refresh")],
        ]
        return text, buttons

    @command("cfg")
    async def cfg_cmd(self, event):
        if not self._is_owner(event):
            return
        text, buttons = self._get_menu()
        await event.respond(text, buttons=buttons, parse_mode="markdown")

    async def _callback_handler(self, event):
        # 1. Проверка владельца
        if not self._is_owner(event):
            await event.answer("❌ У вас нет прав.", alert=True)
            return

        data = event.data.decode("utf-8")
        
        if data == "cfg_refresh":
            await event.answer("Обновлено")
            text, buttons = self._get_menu()
            await event.edit(text, buttons=buttons, parse_mode="markdown")
        
        elif data == "cfg_toggle_triggers":
            self.settings["triggers_enabled"] = not self.settings["triggers_enabled"]
            self._save_settings()
            await event.answer("Триггеры переключены")
            text, buttons = self._get_menu()
            await event.edit(text, buttons=buttons, parse_mode="markdown")
        
        elif data == "cfg_prefix":
            await event.answer("Введи новый префикс командой .setprefix <символ>")
            await event.edit("⌨️ Чтобы изменить префикс, напиши: `.setprefix /`")

    @command("setprefix")
    async def set_prefix(self, event):
        if not self._is_owner(event):
            return
        if not event.text:
            return
            
        args = event.text.split(maxsplit=1)
        if len(args) < 2:
            await event.reply("❌ Формат: `.setprefix <символ>`")
            return
        new_prefix = args[1].strip()
        if len(new_prefix) != 1:
            await event.reply("❌ Префикс должен быть одним символом.")
            return
        self.settings["prefix"] = new_prefix
        self._save_settings()
        await event.reply(f"✅ Префикс изменён на `{new_prefix}`. Перезапусти юзербота, чтобы применить.")