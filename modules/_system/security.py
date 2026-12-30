
# modules/_system/security.py

from core.permissions import (
    _normalize_user_id,
    is_owner,
    is_sudo,
)

from .. import loader, utils


class SecurityMod(loader.Module):
    """Система прав NEXUS: владелец и sudo."""

    strings = {
        "name": "HikkaSecurity",
        "no_access": "❌ <b>Нет доступа.</b> Эта команда только для владельца.",
        "no_sudo": "❌ <b>Нет доступа.</b> Нужны права sudo.",
        "added_sudo": "✅ Пользователь <code>{uid}</code> добавлен в sudo.",
        "removed_sudo": "🗑 Пользователь <code>{uid}</code> удалён из sudo.",
        "already": "⚠️ Пользователь <code>{uid}</code> уже есть в списке.",
        "not_found": "⚠️ Пользователь <code>{uid}</code> не найден в списке.",
        "sudo_list": "📋 <b>Sudo:</b>\n{list}",
        "empty": "—",
        "invalid_uid": "❌ Укажи корректный положительный Telegram ID.",
        "owner_cannot_be_sudo": "⚠️ Владелец уже имеет полный доступ.",
    }

    # -------- списки --------

    def _sudo(self):
        """Получить список sudo с безопасной обработкой ID."""
        data = self.get("sudo", [])

        if not isinstance(data, list):
            return []

        result = []

        for item in data:
            uid = _normalize_user_id(item)

            if uid is not None and uid not in result:
                result.append(uid)

        return result

    def _save_sudo(self, values):
        """Сохранить список sudo в SQLite."""
        self.set("sudo", values)

    # -------- проверки --------

    def is_owner(self, event):
        return is_owner(event.sender_id)

    def is_sudo(self, event):
        return is_sudo(event.sender_id)

    async def require_owner(self, event):
        """Разрешить выполнение только владельцу."""
        if not self.is_owner(event):
            await event.edit(
                self.strings["no_access"],
                parse_mode="html",
            )
            return False

        return True

    async def require_sudo(self, event):
        """Разрешить выполнение владельцу или sudo."""
        if not self.is_sudo(event):
            await event.edit(
                self.strings["no_sudo"],
                parse_mode="html",
            )
            return False

        return True

    # -------- команды управления --------

    @loader.command()
    async def addsudo(self, message):
        """[uid] — добавить пользователя в sudo (только владелец)."""
        if not await self.require_owner(message):
            return

        args = utils.get_args_raw(message).strip()
        uid = _normalize_user_id(args)

        if uid is None:
            await utils.answer(
                message,
                self.strings["invalid_uid"],
            )
            return

        if is_owner(uid):
            await utils.answer(
                message,
                self.strings["owner_cannot_be_sudo"],
            )
            return

        sudo = self._sudo()

        if uid in sudo:
            await utils.answer(
                message,
                self.strings["already"].format(uid=uid),
            )
            return

        sudo.append(uid)
        self._save_sudo(sudo)

        await utils.answer(
            message,
            self.strings["added_sudo"].format(uid=uid),
        )

    @loader.command()
    async def delsudo(self, message):
        """[uid] — убрать пользователя из sudo (только владелец)."""
        if not await self.require_owner(message):
            return

        args = utils.get_args_raw(message).strip()
        uid = _normalize_user_id(args)

        if uid is None:
            await utils.answer(
                message,
                self.strings["invalid_uid"],
            )
            return

        sudo = self._sudo()

        if uid not in sudo:
            await utils.answer(
                message,
                self.strings["not_found"].format(uid=uid),
            )
            return

        sudo.remove(uid)
        self._save_sudo(sudo)

        await utils.answer(
            message,
            self.strings["removed_sudo"].format(uid=uid),
        )

    @loader.command()
    async def sudolist(self, message):
        """Показать список sudo."""
        if not await self.require_sudo(message):
            return

        sudo = self._sudo()

        lst = (
            "\n".join(
                f"• <code>{uid}</code>"
                for uid in sudo
            )
            if sudo
            else self.strings["empty"]
        )

        await utils.answer(
            message,
            self.strings["sudo_list"].format(list=lst),
        )
