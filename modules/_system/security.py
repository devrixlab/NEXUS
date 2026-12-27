# modules/_system/security.py
import os
from .. import loader, utils


class SecurityMod(loader.Module):
    """Система прав: владелец, судо, доверенные. Защита опасных команд."""

    strings = {
        "name": "HikkaSecurity",
        "no_access": "❌ <b>Нет доступа.</b> Эта команда только для владельца.",
        "no_sudo": "❌ <b>Нет доступа.</b> Нужны права sudo.",
        "no_trusted": "❌ <b>Нет доступа.</b> Нужны права trusted.",
        "added_sudo": "✅ Пользователь <code>{uid}</code> добавлен в sudo.",
        "removed_sudo": "🗑 Пользователь <code>{uid}</code> удалён из sudo.",
        "added_trusted": "✅ Пользователь <code>{uid}</code> добавлен в trusted.",
        "removed_trusted": "🗑 Пользователь <code>{uid}</code> удалён из trusted.",
        "already": "⚠️ Пользователь <code>{uid}</code> уже есть в списке.",
        "not_found": "⚠️ Пользователь <code>{uid}</code> не найден в списке.",
        "sudo_list": "📋 <b>Sudo:</b>\n{list}",
        "trusted_list": "📋 <b>Trusted:</b>\n{list}",
        "empty": "—",
        "invalid_uid": "❌ Укажи ID пользователя (число).",
    }

    def __init__(self, client, prefix="/"):
        super().__init__(client, prefix)
        self.config = loader.ModuleConfig(
            loader.ConfigValue("OwnerID", 0, "ID владельца (0 = из .env)"),
        )
        self._owner = int(self.config["OwnerID"] or 0)
        if self._owner == 0:
            # fallback: OWNER_ID из config.py, если есть
            try:
                from config import OWNER_ID
                self._owner = int(OWNER_ID)
            except Exception:
                self._owner = 0

    # -------- списки --------

    def _sudo(self):
        data = self.get("sudo", [])
        return [int(x) for x in data] if isinstance(data, list) else []

    def _trusted(self):
        data = self.get("trusted", [])
        return [int(x) for x in data] if isinstance(data, list) else []

    def _save(self, key, values):
        self.set(key, list(values))

    # -------- проверки --------

    def is_owner(self, event):
        return self._owner != 0 and event.sender_id == self._owner

    def is_sudo(self, event):
        return self.is_owner(event) or event.sender_id in self._sudo()

    def is_trusted(self, event):
        return self.is_sudo(event) or event.sender_id in self._trusted()

    async def require_owner(self, event):
        if not self.is_owner(event):
            await event.edit(self.strings["no_access"], parse_mode="html")
            return False
        return True

    async def require_sudo(self, event):
        if not self.is_sudo(event):
            await event.edit(self.strings["no_sudo"], parse_mode="html")
            return False
        return True

    async def require_trusted(self, event):
        if not self.is_trusted(event):
            await event.edit(self.strings["no_trusted"], parse_mode="html")
            return False
        return True

    # -------- команды управления --------

    @loader.command()
    async def addsudo(self, message):
        """[uid] — добавить пользователя в sudo (только владелец)."""
        if not await self.require_owner(message):
            return
        args = utils.get_args_raw(message).strip()
        if not args.isdigit():
            await utils.answer(message, self.strings["invalid_uid"])
            return
        uid = int(args)
        sudo = self._sudo()
        if uid in sudo:
            await utils.answer(message, self.strings["already"].format(uid=uid))
            return
        sudo.append(uid)
        self._save("sudo", sudo)
        await utils.answer(message, self.strings["added_sudo"].format(uid=uid))

    @loader.command()
    async def delsudo(self, message):
        """[uid] — убрать из sudo (только владелец)."""
        if not await self.require_owner(message):
            return
        args = utils.get_args_raw(message).strip()
        if not args.isdigit():
            await utils.answer(message, self.strings["invalid_uid"])
            return
        uid = int(args)
        sudo = self._sudo()
        if uid not in sudo:
            await utils.answer(message, self.strings["not_found"].format(uid=uid))
            return
        sudo.remove(uid)
        self._save("sudo", sudo)
        await utils.answer(message, self.strings["removed_sudo"].format(uid=uid))

    @loader.command()
    async def addtrusted(self, message):
        """[uid] — добавить пользователя в trusted (только владелец)."""
        if not await self.require_owner(message):
            return
        args = utils.get_args_raw(message).strip()
        if not args.isdigit():
            await utils.answer(message, self.strings["invalid_uid"])
            return
        uid = int(args)
        tr = self._trusted()
        if uid in tr:
            await utils.answer(message, self.strings["already"].format(uid=uid))
            return
        tr.append(uid)
        self._save("trusted", tr)
        await utils.answer(message, self.strings["added_trusted"].format(uid=uid))

    @loader.command()
    async def deltrusted(self, message):
        """[uid] — убрать из trusted (только владелец)."""
        if not await self.require_owner(message):
            return
        args = utils.get_args_raw(message).strip()
        if not args.isdigit():
            await utils.answer(message, self.strings["invalid_uid"])
            return
        uid = int(args)
        tr = self._trusted()
        if uid not in tr:
            await utils.answer(message, self.strings["not_found"].format(uid=uid))
            return
        tr.remove(uid)
        self._save("trusted", tr)
        await utils.answer(message, self.strings["removed_trusted"].format(uid=uid))

    @loader.command()
    async def sudolist(self, message):
        """Показать список sudo."""
        if not await self.require_sudo(message):
            return
        lst = self._sudo()
        text = "\n".join(f"• <code>{x}</code>" for x in lst) if lst else self.strings["empty"]
        await utils.answer(message, self.strings["sudo_list"].format(list=text))

    @loader.command()
    async def trustedlist(self, message):
        """Показать список trusted."""
        if not await self.require_sudo(message):
            return
        lst = self._trusted()
        text = "\n".join(f"• <code>{x}</code>" for x in lst) if lst else self.strings["empty"]
        await utils.answer(message, self.strings["trusted_list"].format(list=text))