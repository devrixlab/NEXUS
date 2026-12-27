# modules/_system/settings.py
import json
import os
from .. import loader, utils


class SettingsMod(loader.Module):
    """Настройки юзербота: префикс, алиасы, конфиги модулей."""

    strings = {
        "name": "HikkaSettings",
        "prefix_current": "⚙️ Текущий префикс: <code>{prefix}</code>",
        "prefix_changed": "✅ Префикс изменён на <code>{prefix}</code>.",
        "prefix_invalid": "❌ Префикс не может быть пустым или длиннее 3 символов.",
        "aliases_empty": "📋 Алиасы не заданы.",
        "aliases_list": "📋 <b>Алиасы:</b>\n{list}",
        "alias_added": "✅ Алиас <code>{alias}</code> → <code>{target}</code>.",
        "alias_removed": "🗑 Алиас <code>{alias}</code> удалён.",
        "alias_exists": "⚠️ Алиас <code>{alias}</code> уже есть.",
        "alias_not_found": "⚠️ Алиас <code>{alias}</code> не найден.",
        "alias_usage": "❌ Использование: <code>.alias &lt;алиас&gt; &lt;команда&gt;</code>",
        "config_list": "⚙️ <b>Конфиги модулей:</b>\n{list}",
        "config_hint": "Используй: <code>.hcfg &lt;Module&gt; &lt;Key&gt; &lt;Value&gt;</code>",
    }

    def __init__(self, client, prefix="/"):
        super().__init__(client, prefix)

    # -------- префикс --------

    @loader.command()
    async def prefix(self, message):
        """[новый префикс] — изменить префикс команд."""
        args = utils.get_args_raw(message).strip()
        if not args:
            await utils.answer(message, self.strings["prefix_current"].format(prefix=self.prefix))
            return
        if len(args) > 3:
            await utils.answer(message, self.strings["prefix_invalid"])
            return
        # сохраняем в config_userbot.json и в БД модуля
        self.prefix = args
        self.set("prefix", args)
        try:
            with open("config_userbot.json", "w", encoding="utf-8") as f:
                json.dump({"prefix": args}, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        await utils.answer(message, self.strings["prefix_changed"].format(prefix=args))

    # -------- алиасы --------

    def _aliases(self):
        data = self.get("aliases", {})
        return data if isinstance(data, dict) else {}

    def _save_aliases(self, data):
        self.set("aliases", data)

    @loader.command()
    async def aliases(self, message):
        """Показать список алиасов."""
        data = self._aliases()
        if not data:
            await utils.answer(message, self.strings["aliases_empty"])
            return
        lst = "\n".join(f"• <code>{k}</code> → <code>{v}</code>" for k, v in data.items())
        await utils.answer(message, self.strings["aliases_list"].format(list=lst))

    @loader.command()
    async def alias(self, message):
        """[алиас] [команда] — добавить/удалить алиас."""
        args = utils.get_args(message)
        if len(args) < 2:
            await utils.answer(message, self.strings["alias_usage"])
            return
        alias, target = args[0], args[1]
        data = self._aliases()
        if alias in data:
            # если уже есть и target совпадает — удаляем
            if data[alias] == target:
                data.pop(alias)
                self._save_aliases(data)
                await utils.answer(message, self.strings["alias_removed"].format(alias=alias))
                return
            await utils.answer(message, self.strings["alias_exists"].format(alias=alias))
            return
        data[alias] = target
        self._save_aliases(data)
        await utils.answer(message, self.strings["alias_added"].format(alias=alias, target=target))

    # -------- конфиги --------

    @loader.command()
    async def fconfig(self, message):
        """Показать список модулей и их конфиги (подсказка)."""
        mods = []
        try:
            for m in getattr(self.client.loader, "modules", []):
                name = getattr(m, "name", m.__class__.__name__)
                cfg = getattr(m, "config", None)
                if cfg and hasattr(cfg, "_config"):
                    keys = ", ".join(cfg._config.keys())
                    mods.append(f"• <code>{name}</code>: {keys}")
                else:
                    mods.append(f"• <code>{name}</code>: —")
        except Exception:
            pass
        if not mods:
            await utils.answer(message, "Модулей нет.")
            return
        text = self.strings["config_list"].format(list="\n".join(mods[:50]))
        await utils.answer(message, text + "\n\n" + self.strings["config_hint"])