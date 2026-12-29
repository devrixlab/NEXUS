
import os
import sys
import ast
import asyncio
import importlib.util
import subprocess
import re
import shutil
import shlex
import html

from hikka_compat.loader import Module, command
from core.permissions import is_owner
from core.loader import DOWNLOADED_CATEGORY


MODULES_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "modules",
)

DOWNLOADED_DIR = os.path.join(
    MODULES_DIR,
    "_downloaded",
)

MAX_FILE_SIZE = 5 * 1024 * 1024

PIP_ALIASES = {
    "PIL": "Pillow",
    "cv2": "opencv-python",
    "yaml": "PyYAML",
    "bs4": "beautifulsoup4",
    "hikkatl": "hikka-tl-new",
    "dotenv": "python-dotenv",
    "dateutil": "python-dateutil",
    "sklearn": "scikit-learn",
    "pyaudioop": "audioop-lts",
    "pydub": "fitzyracing-pydub",
    "magic": "python-magic",
    "jwt": "PyJWT",
    "OpenSSL": "pyOpenSSL",
    "speech_recognition": "SpeechRecognition",
    "attr": "attrs",
    "pkg_resources": "setuptools",
}

STDLIB = set(sys.builtin_module_names) | {
    "os", "sys", "re", "json", "time", "datetime", "asyncio",
    "math", "random", "io", "itertools", "functools",
    "collections", "typing", "urllib", "http", "sqlite3",
    "logging", "threading", "subprocess", "pathlib", "shutil",
    "tempfile", "uuid", "hashlib", "hmac", "base64", "secrets",
    "string", "textwrap", "difflib", "enum", "abc", "copy",
    "pickle", "csv", "configparser", "argparse", "warnings",
    "traceback", "inspect", "importlib", "ast", "contextlib",
    "dataclasses", "unittest", "socket", "ssl", "select",
    "signal", "struct", "binascii", "zlib", "gzip", "zipfile",
    "tarfile", "multiprocessing", "concurrent",
}

SKIP_MODULES = {
    "__future__", "hikka", "hikka_compat", "loader",
    "utils", "core", "client", "modules",
}


def extract_imports(content: str):
    imports = set()

    try:
        tree = ast.parse(content)
    except SyntaxError:
        for match in re.finditer(
            r"^\s*(?:from\s+([a-zA-Z_][\w.]*)|import\s+([a-zA-Z_][\w.]*))",
            content,
            re.MULTILINE,
        ):
            imports.add(
                (match.group(1) or match.group(2)).split(".")[0]
            )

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
    except (
        ImportError,
        ValueError,
        ModuleNotFoundError,
    ):
        return False


def resolve_pip_names(imports: set):
    to_install = []

    for imp in sorted(imports):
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
    except SyntaxError as error:
        return (
            False,
            f"Синтаксическая ошибка: "
            f"{error.msg} (строка {error.lineno})",
        )

    return True, None


async def install_one(pkg: str):
    def _run():
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                pkg,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )

    loop = asyncio.get_running_loop()

    try:
        result = await loop.run_in_executor(
            None,
            _run,
        )
    except subprocess.TimeoutExpired:
        return False, f"❌ `{pkg}` — превышено время установки"
    except Exception as error:
        return False, (
            f"❌ `{pkg}` — {html.escape(str(error))}"
        )

    if result.returncode == 0:
        return True, f"✅ `{pkg}` установлен"

    error_lines = (
        result.stderr or result.stdout or ""
    ).strip().splitlines()

    short_error = (
        error_lines[-1]
        if error_lines
        else "unknown error"
    )

    return False, (
        f"❌ `{pkg}` — ошибка: "
        f"{html.escape(short_error)}"
    )


class LoadMod(Module):
    strings = {
        "name": "LoadMod",
    }

    def __init__(self, client, prefix="/"):
        super().__init__(client, prefix)
        self.client = client

    def _is_owner(self, event):
        return is_owner(event.sender_id)

    @command()
    async def unloadmod(self, event):
        """Выгрузить ранее загруженный скачанный Hikka-модуль."""

        if not self._is_owner(event):
            await event.edit(
                "❌ <b>Нет доступа.</b> Только для владельца.",
                parse_mode="html",
            )
            return

        try:
            arguments = shlex.split(event.raw_text or "")
        except ValueError:
            await event.edit(
                "❌ Не удалось разобрать аргументы.",
                parse_mode="html",
            )
            return

        if len(arguments) != 2:
            await event.edit(
                "Использование: <code>/unloadmod имя_файла.py</code>",
                parse_mode="html",
            )
            return

        filename = arguments[1]

        if (
            not filename.lower().endswith(".py")
            or filename in {".", ".."}
            or "/" in filename
            or "\\" in filename
            or ".." in filename
        ):
            await event.edit(
                "❌ Недопустимое имя файла.",
                parse_mode="html",
            )
            return

        loader_instance = getattr(
            self.client,
            "loader",
            None,
        )

        if loader_instance is None:
            await event.edit(
                "❌ Загрузчик модулей не найден.",
                parse_mode="html",
            )
            return

        module_path = os.path.join(
            DOWNLOADED_DIR,
            filename,
        )

        try:
            unloaded_count = loader_instance.unload_hikka_module(
                module_path
            )
        except Exception as error:
            await event.edit(
                "❌ Ошибка выгрузки: "
                f"<code>{html.escape(str(error))}</code>",
                parse_mode="html",
            )
            return

        if unloaded_count < 0:
            await event.edit(
                "❌ Не удалось корректно выгрузить модуль.",
                parse_mode="html",
            )
        elif unloaded_count == 0:
            await event.edit(
                f"⚠️ Модуль <code>{html.escape(filename)}</code> "
                "не найден среди загруженных.",
                parse_mode="html",
            )
        else:
            await event.edit(
                f"✅ Модуль <code>{html.escape(filename)}</code> "
                f"выгружен. Экземпляров: {unloaded_count}.",
                parse_mode="html",
            )

    async def _restore_old_module(
        self,
        loader_instance,
        save_path,
        old_module_unloaded,
    ):
        """Восстановить старую версию скачанного модуля."""
        if not old_module_unloaded:
            return True

        try:
            restored = loader_instance.load_hikka_module(
                save_path,
                self.prefix,
                category=DOWNLOADED_CATEGORY,
            )

            return bool(restored)

        except Exception:
            return False

    @command()
    async def lm(self, event):
        """Загрузить Hikka-модуль из файла или текста."""

        if not self._is_owner(event):
            await event.edit(
                "❌ <b>Нет доступа.</b> Только для владельца.",
                parse_mode="html",
            )
            return

        reply = await event.get_reply_message()

        if not reply:
            await event.edit(
                "❌ Ответь на сообщение с .py-файлом или кодом.",
                parse_mode="html",
            )
            return

        content = None
        filename = None

        # Получаем Python-файл из вложения.
        if reply.document and (reply.document.attributes or []):
            name = None

            for attr in reply.document.attributes:
                if hasattr(attr, "file_name"):
                    name = attr.file_name
                    break

            if name and name.lower().endswith(".py"):
                if reply.document.size > MAX_FILE_SIZE:
                    await event.edit(
                        "❌ Файл слишком большой (> 5 МБ).",
                        parse_mode="html",
                    )
                    return

                data = await reply.download_media(bytes)

                try:
                    content = data.decode("utf-8")
                except Exception as error:
                    await event.edit(
                        f"❌ Не удалось прочитать файл: "
                        f"{html.escape(str(error))}",
                        parse_mode="html",
                    )
                    return

                filename = os.path.basename(name)

        # Получаем код из текста сообщения.
        if content is None and reply.raw_text:
            content = reply.raw_text
            filename = "loaded_mod.py"

        if not content:
            await event.edit(
                "❌ Нет .py-файла или кода в сообщении.",
                parse_mode="html",
            )
            return

        if len(content.encode("utf-8")) > MAX_FILE_SIZE:
            await event.edit(
                "❌ Код слишком большой (> 5 МБ).",
                parse_mode="html",
            )
            return

        # Проверяем имя файла.
        if (
            not filename
            or not filename.lower().endswith(".py")
            or filename in {".", ".."}
            or "/" in filename
            or "\\" in filename
            or ".." in filename
        ):
            await event.edit(
                "❌ Недопустимое имя файла.",
                parse_mode="html",
            )
            return

        # Проверяем синтаксис.
        valid, error = validate_python(content)

        if not valid:
            await event.edit(
                f"❌ {error}",
                parse_mode="html",
            )
            return

        # Разбираем аргументы команды.
        try:
            arguments = shlex.split(event.raw_text or "")
        except ValueError:
            await event.edit(
                "❌ Не удалось разобрать аргументы команды.",
                parse_mode="html",
            )
            return

        flags = arguments[1:]

        unknown_flags = [
            flag
            for flag in flags
            if flag != "--install-deps"
        ]

        if unknown_flags:
            await event.edit(
                "❌ Неизвестный аргумент. "
                "Доступный флаг: `--install-deps`.",
                parse_mode="html",
            )
            return

        install_deps = "--install-deps" in flags

        # Определяем зависимости.
        imports = extract_imports(content)
        to_install = resolve_pip_names(imports)

        if to_install and not install_deps:
            await event.edit(
                "📦 Найдены зависимости:\n"
                f"`{', '.join(to_install)}`\n"
                "⚠️ Автоустановка отключена.\n"
                f"Установи вручную: `pip install {' '.join(to_install)}`\n"
                "Или повтори команду с `--install-deps`.",
                parse_mode="html",
            )
            return

        if to_install:
            await event.edit(
                "📦 Устанавливаю зависимости:\n"
                f"`{', '.join(to_install)}`",
                parse_mode="html",
            )

            log = []

            for package in to_install:
                success, message = await install_one(package)
                log.append(message)

                await event.edit(
                    "📦 Установка:\n" + "\n".join(log),
                    parse_mode="html",
                )

                if not success:
                    await event.edit(
                        "❌ Ошибка установки:\n"
                        + "\n".join(log),
                        parse_mode="html",
                    )
                    return

        # Подготавливаем папку скачанных модулей.
        os.makedirs(
            DOWNLOADED_DIR,
            exist_ok=True,
        )

        save_path = os.path.join(
            DOWNLOADED_DIR,
            filename,
        )

        temp_path = save_path + ".tmp"
        backup_path = save_path + ".bak"

        had_old = os.path.isfile(save_path)
        old_module_unloaded = False
        backup_created = False
        new_module_loaded = False

        loader_instance = getattr(
            self.client,
            "loader",
            None,
        )

        if loader_instance is None:
            from core.loader import ModuleLoader

            loader_instance = ModuleLoader(self.client)
            self.client.loader = loader_instance

        try:
            # Сохраняем старую версию.
            if had_old:
                shutil.copy2(
                    save_path,
                    backup_path,
                )
                backup_created = True

            # Записываем новую версию во временный файл.
            with open(
                temp_path,
                "w",
                encoding="utf-8",
            ) as file:
                file.write(content)

                file.flush()
                os.fsync(file.fileno())

            # Выгружаем старый экземпляр.
            unloaded_count = loader_instance.unload_hikka_module(
                save_path
            )

            if unloaded_count < 0:
                raise RuntimeError(
                    "Не удалось корректно выгрузить старый модуль."
                )

            old_module_unloaded = unloaded_count > 0

            # Загружаем новую версию как скачанный модуль.
            result = loader_instance.load_hikka_module(
                temp_path,
                self.prefix,
                module_file=save_path,
                category=DOWNLOADED_CATEGORY,
            )

            if not result:
                raise RuntimeError(
                    "Новая версия модуля не загрузилась."
                )

            new_module_loaded = True

            # Атомарно заменяем основной файл.
            os.replace(
                temp_path,
                save_path,
            )

            # Удаляем резервную копию после успешной замены.
            if backup_created and os.path.exists(backup_path):
                os.remove(backup_path)

            await event.edit(
                f"✅ Модуль `{html.escape(filename)}` "
                "успешно загружен и сохранён.",
                parse_mode="html",
            )

        except Exception as error:
            # Удаляем экземпляр новой версии, если он успел загрузиться.
            if new_module_loaded:
                try:
                    loader_instance.unload_hikka_module(
                        save_path
                    )
                except Exception:
                    pass

            # Восстанавливаем старый файл.
            if backup_created and os.path.exists(backup_path):
                try:
                    os.replace(
                        backup_path,
                        save_path,
                    )
                except Exception as restore_error:
                    await event.edit(
                        "❌ Ошибка обновления и восстановления.\n"
                        f"Исходная ошибка: "
                        f"`{html.escape(str(error))}`\n"
                        f"Ошибка восстановления: "
                        f"`{html.escape(str(restore_error))}`",
                        parse_mode="html",
                    )
                    return

            elif not had_old:
                if os.path.exists(save_path):
                    os.remove(save_path)

            # Возвращаем старый экземпляр в работу.
            restored = await self._restore_old_module(
                loader_instance,
                save_path,
                old_module_unloaded,
            )

            if not restored:
                await event.edit(
                    "❌ Новая версия не загрузилась. "
                    "Файл восстановлен, но старый экземпляр "
                    "не удалось запустить повторно.\n"
                    f"Ошибка: `{html.escape(str(error))}`",
                    parse_mode="html",
                )
                return

            await event.edit(
                "❌ Обновление отменено. "
                "Предыдущая версия сохранена.\n"
                f"Причина: `{html.escape(str(error))}`",
                parse_mode="html",
            )

        finally:
            # Удаляем временный файл.
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
