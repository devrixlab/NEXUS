# modules/help.py
from telethon import Button

from .. import loader, utils


@loader.tds
class HelpMod(loader.Module):
    """Красивый список всех команд"""
    strings = {"name": "Help"}

    def _get_cmd_name(self, attr_name):
        if attr_name.endswith("_cmd"):
            return attr_name[:-4]
        if attr_name.endswith("cmd"):
            return attr_name[:-3]
        if attr_name.startswith("cmd_"):
            return attr_name[4:]
        return attr_name

    def _get_doc(self, attr):
        doc = getattr(attr, "__doc__", "") or ""
        doc = doc.strip().split("\n")[0].strip()
        if not doc:
            doc = getattr(attr, "_ru_doc", "") or ""
        return doc

    def _is_cmd(self, attr_name, attr):
        if not callable(attr):
            return False
        if hasattr(attr, "_is_command"):
            return True
        if attr_name.endswith("cmd"):
            return True
        return bool(attr_name.startswith("cmd_"))

    @loader.command(ru_doc="Показать список всех команд")
    async def helpcmd(self, message):
        """Показать список всех команд"""
        args = utils.get_args_raw(message)
        loader_instance = getattr(self.client, "loader", None)
        if loader_instance is None:
            await utils.answer(message, "❌ loader не найден")
            return

        seen = set()
        modules = []
        for mod in loader_instance.modules:
            name = getattr(mod, "name", mod.__class__.__name__)
            if name in seen:
                continue
            seen.add(name)
            modules.append(mod)

        filter_name = args.strip().lower() if args else None
        if filter_name:
            modules = [
                m for m in modules
                if getattr(m, "name", m.__class__.__name__).lower() == filter_name
                or m.__class__.__name__.lower() == filter_name
            ]
            if not modules:
                await utils.answer(message, f"❌ Модуль `{filter_name}` не найден.", parse_mode="html")
                return
            mod = modules[0]
            lines = [f"📚 <b>Команды модуля {mod.name}:</b>\n"]
            for attr_name in dir(mod):
                attr = getattr(mod, attr_name)
                if not self._is_cmd(attr_name, attr):
                    continue
                cmd_name = self._get_cmd_name(attr_name)
                if not cmd_name or cmd_name.startswith("_"):
                    continue
                doc = self._get_doc(attr)
                if doc:
                    lines.append(f"  ▫️ <code>{self.prefix}{cmd_name}</code> — {doc}")
                else:
                    lines.append(f"  ▫️ <code>{self.prefix}{cmd_name}</code>")
            await utils.answer(message, "\n".join(lines), parse_mode="html")
            return

        lines = ["📚 <b>Все модули:</b>\n"]
        total = 0
        for mod in modules:
            mod_name = getattr(mod, "name", mod.__class__.__name__)
            cmds = []
            for attr_name in dir(mod):
                attr = getattr(mod, attr_name)
                if not self._is_cmd(attr_name, attr):
                    continue
                cmd_name = self._get_cmd_name(attr_name)
                if not cmd_name or cmd_name.startswith("_"):
                    continue
                cmds.append(cmd_name)
            if cmds:
                lines.append(f"  ▸ <b>{mod_name}</b> ({len(cmds)} команд)")
                total += len(cmds)

        lines.append(f"\n<i>Всего команд: {total}</i>")

        # Кнопки для быстрого перехода к модулям
        buttons = []
        for mod in modules[:6]:
            name = getattr(mod, "name", mod.__class__.__name__)
            buttons.append([Button.inline(f"📦 {name}", data=f"help_{name.lower()}")])

        await utils.answer(message, "\n".join(lines), parse_mode="html", buttons=buttons)

    # Переименовали, чтобы _setup_module не пропускал
    @loader.callback_handler()
    async def help_callback(self, event):
        data = event.data.decode("utf-8")
        if data.startswith("help_"):
            mod_name = data[5:]
            await event.answer(f"Используй /help {mod_name}")
