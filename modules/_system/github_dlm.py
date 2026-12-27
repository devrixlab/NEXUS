# modules/_system/github_dlm.py
import os
import re
import sys
import ast
import importlib.util
import inspect
import asyncio
import subprocess
import aiohttp
from urllib.parse import urlparse
from telethon import events
from hikka_compat.loader import Module, command

MODULES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "modules")

# ⚠️ ЗАМЕНИ НА СВОЙ TELEGRAM ID (узнать: @userinfobot)
OWNER_ID = 935954188

# Лимит размера файла (5 МБ)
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


def convert_to_raw(url: str):
    """Превращает ссылку GitHub в raw-ссылку (с проверкой домена)."""
    url = url.strip()
    try:
        parsed = urlparse(url)
    except Exception:
        return None

    # Если уже raw
    if parsed.hostname == "raw.githubusercontent.com" and parsed.scheme == "https":
        return url

    # github.com -> raw.githubusercontent.com
    if parsed.hostname == "github.com" and parsed.scheme == "https":
        m = re.match(r'^/([^/]+)/([^/]+)/(blob|raw)/([^/]+)/(.+)$', parsed.path)
        if m:
            u, r, _, b, p = m.groups()
            return f"https://raw.githubusercontent.com/{u}/{r}/{b}/{p}"
    return None


def parse_requires_header(content: str):
    m = re.search(r"^#\s*requires?:\s*(.+)$", content, re.MULTILINE)
    if not m:
        return []
    return [d.strip() for d in re.split(r"[,\s]+", m.group(1)) if d.strip()]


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


def resolve_pip_names(imports: set, header_deps: list):
    candidates = set()
    for dep in header_deps:
        pkg = re.split(r'[<>=!~;\[]', dep, 1)[0].strip()
        if pkg:
            candidates.add(pkg)
    for imp in imports:
        if imp in STDLIB or imp in SKIP_MODULES:
            continue
        candidates.add(imp)
    to_install = []
    for cand in sorted(candidates):
        if is_module_available(cand):
            continue
        pip_name = PIP_ALIASES.get(cand, cand)
        if pip_name in to_install:
            continue
        to_install.append(pip_name)
    return to_install


def validate_python(content: str):
    try:
        ast.parse(content)
    except SyntaxError as e:
        return False, f"Синтаксическая ошибка: `{e.msg}` (строка {e.lineno})"
    return True, None


async def install_one(pkg: str):
    """Ставит пакет без --upgrade (чтобы не ломать совместимость)."""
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


class GithubDlm(Module):
    strings = {"name": "GitHub DLM"}

    def __init__(self, client, prefix="."):
        super().__init__(client, prefix)
        self.client = client

    def _is_owner(self, event):
        return OWNER_ID == 0 or event.sender_id == OWNER_ID

    @command()
    async def dlm(self, event):
        if not self._is_owner(event):
            return
        args = event.raw_text.split(maxsplit=1)
        if len(args) < 2:
            await event.edit("❌ Использование: `.dlm <ссылка> [--force]`", parse_mode="html")
            return
        url = args[1].strip()
        force = False
        if url.endswith("--force"):
            force = True
            url = url[:-7].strip()

        raw_url = convert_to_raw(url)
        if not raw_url:
            await event.edit("❌ Неверная ссылка (только GitHub, HTTPS).", parse_mode="html")
            return
        filename = raw_url.split("/")[-1]
        if not filename.endswith(".py"):
            await event.edit("❌ Файл должен быть `.py`", parse_mode="html")
            return
        if "/" in filename or "\\" in filename or ".." in filename:
            await event.edit("❌ Недопустимое имя файла.", parse_mode="html")
            return

        os.makedirs(MODULES_DIR, exist_ok=True)
        save_path = os.path.join(MODULES_DIR, filename)
        tmp_path = save_path + ".tmp"

        if os.path.exists(save_path) and not force:
            await event.edit(f"⚠️ `{filename}` уже есть. Добавь `--force` для перезагрузки.", parse_mode="html")
            return

        msg = await event.edit(f"⬇️ Скачиваю `{filename}`...", parse_mode="html")
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(raw_url, timeout=30) as resp:
                    if resp.status != 200:
                        await msg.edit(f"❌ HTTP {resp.status}", parse_mode="html")
                        return
                    # Проверка размера
                    content_length = resp.headers.get("Content-Length")
                    if content_length and int(content_length) > MAX_FILE_SIZE:
                        await msg.edit(f"❌ Файл слишком большой (> {MAX_FILE_SIZE // 1024 // 1024} МБ)", parse_mode="html")
                        return
                    content = await resp.text()
                    if len(content) > MAX_FILE_SIZE:
                        await msg.edit(f"❌ Файл слишком большой (> {MAX_FILE_SIZE // 1024 // 1024} МБ)", parse_mode="html")
                        return
        except Exception as e:
            await msg.edit(f"❌ Ошибка скачивания: `{e}`", parse_mode="html")
            return

        # Валидация
        ok, err = validate_python(content)
        if not ok:
            await msg.edit(f"❌ Файл не прошёл проверку:\n{err}", parse_mode="html")
            return

        # Анализ зависимостей
        header_deps = parse_requires_header(content)
        imports = extract_imports(content)
        to_install = resolve_pip_names(imports, header_deps)

        if to_install:
            await msg.edit("📦 Зависимости:\n" + f"`{', '.join(to_install)}`\n⬇️ Ставлю...", parse_mode="html")
            log = []
            for pkg in to_install:
                ok, line = await install_one(pkg)
                log.append(line)
                await msg.edit("📦 Установка:\n" + "\n".join(log), parse_mode="html")
                if not ok:
                    await msg.edit("❌ Ошибка установки:\n" + "\n".join(log), parse_mode="html")
                    return

        # Сохраняем во временный файл
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(content)

        # Пытаемся загрузить временный файл
        try:
            from core.loader import ModuleLoader
            loader_instance = getattr(self.client, "loader", None)
            if loader_instance is None:
                loader_instance = ModuleLoader(self.client)
            
            # Проверяем результат загрузки!
            result = loader_instance.load_hikka_module(tmp_path, self.prefix)
            
            if result:
                # Успех — заменяем основной файл
                if os.path.exists(save_path):
                    os.remove(save_path)
                os.rename(tmp_path, save_path)
                await msg.edit(f"✅ Модуль `{filename}` загружен и сохранён.", parse_mode="html")
            else:
                # Неудача — удаляем временный файл
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
                await msg.edit(f"⚠️ Модуль `{filename}` скачан, но не загрузился.\nВременный файл удалён.", parse_mode="html")
        except Exception as e:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            await msg.edit(f"❌ Ошибка загрузки: `{e}`", parse_mode="html")

    @command()
    async def unload(self, event):
        if not self._is_owner(event):
            return
        args = event.raw_text.split(maxsplit=1)
        if len(args) < 2:
            await event.edit("❌ Использование: `.unload <имя>`", parse_mode="html")
            return
        name = args[1].strip().lower()
        loader_instance = getattr(self.client, "loader", None)
        if loader_instance is None:
            await event.edit("❌ loader не найден в client", parse_mode="html")
            return
        removed = 0
        for mod in list(loader_instance.modules):
            if getattr(mod, "name", "").lower() == name or mod.__class__.__name__.lower() == name:
                for attr_name in dir(mod):
                    attr = getattr(mod, attr_name)
                    if callable(attr) and (
                        hasattr(attr, "_is_command")
                        or attr_name.endswith("cmd")
                        or attr_name.startswith("cmd_")
                        or hasattr(attr, "_is_watcher")
                        or attr_name.startswith("watcher_")
                    ):
                        try:
                            self.client.remove_event_handler(attr)
                        except Exception:
                            pass
                loader_instance.modules.remove(mod)
                removed += 1
        if removed:
            await event.edit(f"✅ Выгружено модулей: {removed}", parse_mode="html")
        else:
            await event.edit(f"❌ Модуль `{name}` не найден.", parse_mode="html")

    @command()
    async def modules(self, event):
        if not self._is_owner(event):
            return
        loader_instance = getattr(self.client, "loader", None)
        if loader_instance is None:
            await event.edit("❌ loader не найден в client", parse_mode="html")
            return
        if not loader_instance.modules:
            await event.edit("📭 Нет загруженных модулей.", parse_mode="html")
            return
        lines = ["📦 Загруженные модули:"]
        for mod in loader_instance.modules:
            lines.append(f"• <code>{getattr(mod, 'name', mod.__class__.__name__)}</code>")
        await event.edit("\n".join(lines), parse_mode="html")