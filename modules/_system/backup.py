# modules/_system/backup.py
import os
import io
import json
import zipfile
import shutil
from datetime import datetime
from .. import loader, utils
from core.permissions import is_owner


BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BACKUP_DIR = os.path.join(BASE_DIR, "backups")
HIKKA_DATA = os.path.join(BASE_DIR, "hikka_data")
MODULES_DIR = os.path.join(BASE_DIR, "modules")
EXTRA_FILES = ["config_userbot.json", "boss_cooldowns.json"]
MODULES_LIST_NAME = "modules_list.txt"


class BackupMod(loader.Module):
    """Резервное копирование и восстановление данных юзербота."""

    strings = {
        "name": "HikkaBackup",
        "no_access": "❌ <b>Нет доступа.</b> Только для владельца.",
        "creating": "⏳ Создаю резервную копию…",
        "created": "✅ <b>Бэкап создан.</b>\nФайл: <code>{name}</code>\nРазмер: <code>{size} КБ</code>",
        "no_data": "❌ Нет данных для бэкапа (hikka_data и файлы отсутствуют).",
        "restoring": "⏳ Восстанавливаю из бэкапа…",
        "restored": "✅ <b>Восстановлено.</b> Файлов: <code>{count}</code>\n"
                    "Резервная копия текущего состояния: <code>{safety}</code>",
        "no_reply": "❌ Ответь на сообщение с zip-архивом бэкапа.",
        "no_zip": "❌ В ответе нет zip-файла.",
        "bad_zip": "❌ Не удалось открыть zip-архив.",
        "not_backup": "❌ Архив не похож на бэкап NEXUS (нет hikka_data/ или config_userbot.json).",
        "not_found_backup": "❌ Бэкап <code>{name}</code> не найден в <code>{dir}</code>.",
        "list": "📦 <b>Бэкапы:</b>\n{list}",
        "empty": "—",
        "invalid_name": "❌ Недопустимое имя бэкапа.",
    }

    def __init__(self, client, prefix="/"):
        super().__init__(client, prefix)
        os.makedirs(BACKUP_DIR, exist_ok=True)

    # -------- helpers --------

    @staticmethod
    def _is_owner(event):
        return is_owner(event.sender_id)

    def _modules_list(self):
        names = []
        for root, _, files in os.walk(MODULES_DIR):
            for f in files:
                if f.endswith(".py") and not f.startswith("__"):
                    rel = os.path.relpath(os.path.join(root, f), BASE_DIR)
                    names.append(rel.replace("\\", "/"))
        return "\n".join(sorted(names))

    # -------- создание бэкапа --------

    def _build_zip(self):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        name = f"nexus_backup_{ts}.zip"
        path = os.path.join(BACKUP_DIR, name)
        count = 0
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            if os.path.isdir(HIKKA_DATA):
                for root, _, files in os.walk(HIKKA_DATA):
                    for f in files:
                        full = os.path.join(root, f)
                        rel = os.path.relpath(full, BASE_DIR)
                        zf.write(full, rel)
                        count += 1
            for extra in EXTRA_FILES:
                full = os.path.join(BASE_DIR, extra)
                if os.path.isfile(full):
                    zf.write(full, extra)
                    count += 1
            # список модулей (без .env и *.session)
            mods = self._modules_list()
            if mods:
                zf.writestr(MODULES_LIST_NAME, mods)
                count += 1
        size_kb = max(1, os.path.getsize(path) // 1024)
        return path, name, size_kb, count

    @loader.command()
    async def backup(self, message):
        """Создать резервную копию."""
        if not self._is_owner(message):
            await utils.answer(message, self.strings["no_access"])
            return
        await utils.answer(message, self.strings["creating"])
        path, name, size_kb, count = self._build_zip()
        if count == 0:
            await utils.answer(message, self.strings["no_data"])
            return
        await utils.answer(
            message,
            self.strings["created"].format(name=name, size=size_kb),
        )
        # отправляем в личку владельцу, при ошибке — в чат
        try:
            from config import OWNER_ID
            await self.client.send_file(OWNER_ID, path, caption=f"📦 {name}")
        except Exception:
            try:
                await self.client.send_file(message.chat_id, path, caption=f"📦 {name}")
            except Exception:
                pass

    # -------- список --------

    @loader.command()
    async def backups(self, message):
        """Показать список бэкапов."""
        if not self._is_owner(message):
            await utils.answer(message, self.strings["no_access"])
            return
        if not os.path.isdir(BACKUP_DIR):
            await utils.answer(message, self.strings["empty"])
            return
        items = sorted(os.listdir(BACKUP_DIR))
        if not items:
            await utils.answer(message, self.strings["empty"])
            return
        lst = "\n".join(f"• <code>{x}</code>" for x in items)
        await utils.answer(message, self.strings["list"].format(list=lst))

    # -------- восстановление --------

    @staticmethod
    def _normalize_zip_path(name: str):
        # заменяем обратные слэши, убираем ведущие /
        return name.replace("\\", "/").lstrip("/")

    def _is_nexus_backup(self, zf: zipfile.ZipFile):
        names = set(zf.namelist())
        return any(
            n.startswith("hikka_data/") or n == "config_userbot.json" or n == "config_userbot.json"
            for n in names
        ) or "hikka_data/" in names

    def _restore_zip(self, data: bytes):
        count = 0
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            if not self._is_nexus_backup(zf):
                raise ValueError("not a nexus backup")
            base = os.path.abspath(BASE_DIR)
            for info in zf.infolist():
                if info.is_dir():
                    continue
                # пропускаем symlink
                mode = (info.external_attr >> 16) & 0o170000
                if mode == 0o120000:
                    continue
                norm = self._normalize_zip_path(info.filename)
                target = os.path.abspath(os.path.join(base, norm))
                if not (target == base or target.startswith(base + os.sep)):
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with zf.open(info) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                count += 1
        return count

    @loader.command()
    async def restore(self, message):
        """[имя] — восстановить из zip (в reply) или из backups/<имя>."""
        if not self._is_owner(message):
            await utils.answer(message, self.strings["no_access"])
            return

        args = utils.get_args_raw(message).strip()
        reply = await message.get_reply_message()

        data = None
        if reply and reply.document:
            name = ""
            for attr in reply.document.attributes or []:
                if hasattr(attr, "file_name"):
                    name = attr.file_name
                    break
            if name.lower().endswith(".zip"):
                await utils.answer(message, self.strings["restoring"])
                data = await reply.download_media(bytes)
            else:
                await utils.answer(message, self.strings["no_zip"])
                return
        elif args:
            if "/" in args or "\\" in args or ".." in args:
                await utils.answer(message, self.strings["invalid_name"])
                return
            path = os.path.join(BACKUP_DIR, args)
            if not os.path.isfile(path):
                await utils.answer(
                    message,
                    self.strings["not_found_backup"].format(name=args, dir=BACKUP_DIR),
                )
                return
            await utils.answer(message, self.strings["restoring"])
            with open(path, "rb") as f:
                data = f.read()
        else:
            await utils.answer(message, self.strings["no_reply"])
            return

        if not data:
            await utils.answer(message, self.strings["bad_zip"])
            return

        # авто-бэкап текущего состояния перед восстановлением
        safety_path, safety_name, _, _ = self._build_zip()

        try:
            count = self._restore_zip(data)
        except ValueError:
            await utils.answer(message, self.strings["not_backup"])
            return
        except Exception:
            await utils.answer(message, self.strings["bad_zip"])
            return

        await utils.answer(
            message,
            self.strings["restored"].format(count=count, safety=safety_name),
        )