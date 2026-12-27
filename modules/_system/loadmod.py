# modules/_system/loadmod.py
import os
import sys
import ast
import asyncio
import importlib.util
import inspect
import subprocess
import re
from telethon import events
from hikka_compat.loader import Module, command

MODULES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "modules")
OWNER_ID = 935954188
MAX_FILE_SIZE = 5 * 1024 * 1024

PIP_ALIASES = {
    "PIL": "Pillow", "cv2": "opencv-python", "yaml": "PyYAML",
    "bs4": "beautifulsoup4", "hikkatl": "hikka-tl-new",
    "dotenv": "python-dotenv", "dateutil": "python-dateutil",
    "sklearn": "scikit-learn", "pyaudioop": "audioop-lts",
    "pydub": "fitzyracing-pydub", "magic": "python-magic",
    "jwt": "PyJWT", "OpenSSL": "pyOpenSSL",
    "speech_recognition": "SpeechRecognition", "attr": "attrs",
    "pkg_resources": "setuptools",
}

STDLIB = set(sys.builtin_module_names) | {
    "os", "sys", "re", "json", "time", "datetime", "asyncio", "math",
    "random", "io", "itertools", "functools", "collections", "typing",
    "urllib", "http", "sqlite3", "logging", "threading", "subprocess",
    "pathlib", "shutil", "tempfile", "uuid", "hashlib", "hmac", "base64",
    "secrets", "string", "textwrap", "difflib", "enum", "abc", "copy",
    "pickle", "csv", "configparser", "argparse", "warnings", "traceback",
    "inspect", "importlib", "ast", "contextlib", "dataclasses", "unittest",
    "socket", "ssl", "select", "signal", "struct", "binascii", "zlib",
    "gzip", "zipfile", "tarfile", "multiprocessing", "concurrent",
}

SKIP_MODULES = {
    "__future__", "hikka", "hikka_compat", "loader", "utils", "core",
    "client", "modules",
}


def extract_imports(content: str):
    imports = set()
    try:
        tree = ast.parse(content)
    except SyntaxError:
        for m in re.finditer(
            r'^\s*(?:from\s+([a-zA-Z_][\w.]*)|import\s+([a-zA-Z_][\w.]*))',
            content, re.MULTILINE,
        ):
            imports.add((m.group(1) or m.group(2)).split(".")[0])
        return imports
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module and node.level == 0:
                imports.add(node.module.split(".")[0])
    return imports


def is_module_available(name: str) -> bool:
    if name in sys.modules:
        return True
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError, ModuleNotFoundError):
        return False


def resolve_pip_names(imports: set):
    to_install = []
    for imp in imports:
        if imp in STDLIB or imp in SKIP_MODULES:
            continue
        if is_module_available(imp):
            continue
        pip_name = PIP_ALIASES.get(imp, imp)
        if pip_name not in to_install:
            to_install.append(pip_name)
    return to_install


def validate_python(content: str):
    try:
        ast.parse(content)
    except SyntaxError as e:
        return False, f"Синтаксическая ошибка: `{e.msg}` (строка {e.lineno})"
    return True, None


async def install_one(pkg: str):
    def _run():
        return subprocess.run(
            [sys.executable, "-m", "pip", "install", pkg],
            capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(None, _run)
    if result.returncode == 0:
        return True, f"✅ `{pkg}` установлен"
    err = (result.stderr or result.stdout or "").strip().splitlines()
    short = err[-1] if err else "unknown error"
    return False, f"❌ `{pkg}` — ошибка: {short}"


class LoadMod(Module):
    strings = {"name": "LoadMod"}

    def __init__(self, client, prefix="/"):
        super().__init__(client, prefix)
        self.client = client

    def _is_owner(self, event):
        return OWNER_ID == 0 or event.sender_id == OWNER_ID

    @command()
    async def lm(self, event):
        """Загрузить модуль из прикреплённого .py-файла (в reply) или из текста."""
        if not self._is_owner(event):
            return
        reply = await event.get_reply_message()
        if not reply:
            await event.edit("❌ Ответь на сообщение с .py-файлом или кодом.", parse_mode="html")
            return

        content = None
        filename = None

        # 1) Вложение .py
        if reply.document and (reply.document.attributes or []):
            name = None
            for attr in reply.document.attributes:
                if hasattr(attr, "file_name"):
                    name = attr.file_name
                    break
            if name and name.endswith(".py"):
                if reply.document.size > MAX_FILE_SIZE:
                    await event.edit("❌ Файл слишком большой (> 5 МБ).", parse_mode="html")
                    return
                data = await reply.download_media(bytes)
                try:
                    content = data.decode("utf-8")
                except Exception as e:
                    await event.edit(f"❌ Не удалось прочитать файл: {e}", parse_mode="html")
                    return
                filename = os.path.basename(name)

        # 2) Текст в сообщении (код)
        if content is None and reply.raw_text:
            content = reply.raw_text
            filename = "loaded_mod.py"

        if not content:
            await event.edit("❌ Нет .py-файла или кода в сообщении.", parse_mode="html")
            return

        if len(content) > MAX_FILE_SIZE:
            await event.edit("❌ Код слишком большой (> 5 МБ).", parse_mode="html")
            return

        ok, err = validate_python(content)
        if not ok:
            await event.edit(f"❌ {err}", parse_mode="html")
            return

        if "/" in filename or "\\" in filename or ".." in filename:
            await event.edit("❌ Недопустимое имя файла.", parse_mode="html")
            return

        os.makedirs(MODULES_DIR, exist_ok=True)
        save_path = os.path.join(MODULES_DIR, filename)
        tmp_path = save_path + ".tmp"

        imports = extract_imports(content)
        to_install = resolve_pip_names(imports)

        if to_install:
            await event.edit("📦 Зависимости:\n`" + ", ".join(to_install) + "`\n⬇️ Ставлю...", parse_mode="html")
            log = []
            for pkg in to_install:
                ok2, line = await install_one(pkg)
                log.append(line)
                await event.edit("📦 Установка:\n" + "\n".join(log), parse_mode="html")
                if not ok2:
                    await event.edit("❌ Ошибка установки:\n" + "\n".join(log), parse_mode="html")
                    return

        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(content)

        try:
            from core.loader import ModuleLoader
            loader_instance = getattr(self.client, "loader", None)
            if loader_instance is None:
                loader_instance = ModuleLoader(self.client)

            result = loader_instance.load_hikka_module(tmp_path, self.prefix)
            if result:
                if os.path.exists(save_path):
                    os.remove(save_path)
                os.rename(tmp_path, save_path)
                await event.edit(f"✅ Модуль `{filename}` загружен и сохранён.", parse_mode="html")
            else:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
                await event.edit(f"⚠️ Модуль `{filename}` не загрузился. Временный файл удалён.", parse_mode="html")
        except Exception as e:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            await event.edit(f"❌ Ошибка загрузки: `{e}`", parse_mode="html")