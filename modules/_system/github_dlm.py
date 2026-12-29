
import os
import re
import ast
import aiohttp

from html import escape
from pathlib import PurePosixPath
from urllib.parse import urlparse

from hikka_compat.loader import Module, command
from core.permissions import can_run


PROJECT_DIR = os.path.dirname(
    os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
)

MODULES_DIR = os.path.join(
    PROJECT_DIR,
    "modules",
    "_downloaded",
)

MAX_FILE_SIZE = 5 * 1024 * 1024
DOWNLOAD_TIMEOUT = 30


def convert_to_raw(url: str):
    """Преобразовать допустимую GitHub-ссылку в raw URL."""
    try:
        parsed = urlparse(url.strip())

        if (
            parsed.scheme != "https"
            or parsed.username
            or parsed.password
            or parsed.port is not None
            or parsed.query
            or parsed.fragment
        ):
            return None

        hostname = parsed.hostname

    except (AttributeError, TypeError, ValueError):
        return None

    if hostname == "raw.githubusercontent.com":
        path = parsed.path.strip("/")
        parts = path.split("/")

        if len(parts) < 4 or not path.endswith(".py"):
            return None

        return f"https://raw.githubusercontent.com/{path}"

    if hostname != "github.com":
        return None

    match = re.fullmatch(
        r"/([^/]+)/([^/]+)/(?:blob|raw)/([^/]+)/(.+)",
        parsed.path,
    )

    if not match:
        return None

    owner, repo, branch, filepath = match.groups()

    if not filepath.endswith(".py"):
        return None

    return (
        "https://raw.githubusercontent.com/"
        f"{owner}/{repo}/{branch}/{filepath}"
    )


def safe_filename(url: str):
    """Получить безопасное имя Python-файла."""
    try:
        parsed = urlparse(url)
        raw_parts = parsed.path.split("/")

        if ".." in raw_parts or "." in raw_parts:
            return None

        filename = PurePosixPath(parsed.path).name

    except (AttributeError, TypeError, ValueError):
        return None

    if not filename or not filename.endswith(".py"):
        return None

    if not re.fullmatch(r"[a-zA-Z0-9_.-]+\.py", filename):
        return None

    if filename.startswith(".") or ".." in filename:
        return None

    return filename


def validate_python(content: str):
    """Проверить синтаксис Python."""
    try:
        ast.parse(content)
    except SyntaxError as exc:
        return False, (
            f"Синтаксическая ошибка: {exc.msg} "
            f"(строка {exc.lineno})"
        )

    return True, None


async def download_python_file(url: str):
    """Скачать Python-файл с ограничением размера."""
    timeout = aiohttp.ClientTimeout(
        total=DOWNLOAD_TIMEOUT
    )

    async with aiohttp.ClientSession(
        timeout=timeout
    ) as session:
        async with session.get(
            url,
            allow_redirects=False,
        ) as response:
            if response.status != 200:
                raise RuntimeError(
                    f"GitHub вернул HTTP {response.status}"
                )

            content_length = response.headers.get(
                "Content-Length"
            )

            if content_length:
                try:
                    if int(content_length) > MAX_FILE_SIZE:
                        raise RuntimeError(
                            "Файл превышает лимит 5 МБ"
                        )
                except ValueError:
                    pass

            chunks = []
            total_size = 0

            async for chunk in response.content.iter_chunked(
                65536
            ):
                total_size += len(chunk)

                if total_size > MAX_FILE_SIZE:
                    raise RuntimeError(
                        "Файл превышает лимит 5 МБ"
                    )

                chunks.append(chunk)

    try:
        return b"".join(chunks).decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise RuntimeError(
            "Файл должен иметь кодировку UTF-8"
        ) from exc


class GithubDlm(Module):
    """Загрузка и управление скачанными Hikka-модулями."""

    strings = {"name": "GitHub DLM"}

    def __init__(self, client, prefix="."):
        super().__init__(client, prefix)
        self.client = client

    def _is_owner(self, event):
        return can_run(
            event.sender_id,
            owner_only=True,
        )

    @command()
    async def dlm(self, event):
        """[ссылка] [--force] — загрузить модуль с GitHub."""
        if not self._is_owner(event):
            return

        args = event.raw_text.split(maxsplit=1)

        if len(args) < 2:
            await event.edit(
                "❌ Использование: "
                "<code>.dlm ссылка [--force]</code>",
                parse_mode="html",
            )
            return

        url = args[1].strip()
        force = False

        if url.endswith("--force"):
            force = True
            url = url[:-7].strip()

        raw_url = convert_to_raw(url)

        if not raw_url:
            await event.edit(
                "❌ Неверная ссылка. "
                "Разрешены только HTTPS-ссылки GitHub.",
                parse_mode="html",
            )
            return

        filename = safe_filename(raw_url)

        if not filename:
            await event.edit(
                "❌ Недопустимое имя Python-файла.",
                parse_mode="html",
            )
            return

        os.makedirs(
            MODULES_DIR,
            exist_ok=True,
        )

        save_path = os.path.join(
            MODULES_DIR,
            filename,
        )

        # Временный файл не имеет расширения .py,
        # поэтому Loader не сможет принять его за модуль.
        tmp_path = os.path.join(
            MODULES_DIR,
            f"_nexus_tmp_{filename}.tmp",
        )

        file_exists = os.path.isfile(save_path)

        if file_exists and not force:
            await event.edit(
                f"⚠️ <code>{escape(filename)}</code> уже существует. "
                "Для обновления используй <code>--force</code>.",
                parse_mode="html",
            )
            return

        msg = await event.edit(
            f"⬇️ Скачиваю <code>{escape(filename)}</code>...",
            parse_mode="html",
        )

        try:
            content = await download_python_file(raw_url)
        except Exception as exc:
            await msg.edit(
                "❌ Ошибка скачивания: "
                f"<code>{escape(str(exc))}</code>",
                parse_mode="html",
            )
            return

        valid, error = validate_python(content)

        if not valid:
            await msg.edit(
                "❌ Файл не прошёл проверку:\n"
                f"<code>{escape(error)}</code>",
                parse_mode="html",
            )
            return

        new_file_installed = False

        try:
            with open(
                tmp_path,
                "w",
                encoding="utf-8",
                newline="",
            ) as file:
                file.write(content)

            # Обновление существующего файла.
            # Новая версия применится после перезапуска.
            if file_exists:
                os.replace(
                    tmp_path,
                    save_path,
                )

                await msg.edit(
                    f"✅ Файл <code>{escape(filename)}</code> обновлён.\n"
                    "Для применения изменений перезапусти NEXUS.",
                    parse_mode="html",
                )
                return

            loader_instance = getattr(
                self.client,
                "loader",
                None,
            )

            if loader_instance is None:
                from core.loader import ModuleLoader

                loader_instance = ModuleLoader(
                    self.client
                )
                self.client.loader = loader_instance

            # Сначала сохраняем файл по постоянному пути.
            os.replace(
                tmp_path,
                save_path,
            )
            new_file_installed = True

            from core.loader import DOWNLOADED_CATEGORY

            result = loader_instance.load_hikka_module(
                save_path,
                self.prefix,
                category=DOWNLOADED_CATEGORY,
            )

            if not result:
                if os.path.exists(save_path):
                    os.remove(save_path)

                new_file_installed = False

                await msg.edit(
                    "❌ Не удалось загрузить модуль. "
                    "Сохранённый файл удалён.",
                    parse_mode="html",
                )
                return

            await msg.edit(
                f"✅ Модуль <code>{escape(filename)}</code> "
                "загружен и сохранён в скачанные модули.",
                parse_mode="html",
            )

        except Exception as exc:
            for path in (tmp_path,):
                if os.path.exists(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass

            if new_file_installed and os.path.exists(save_path):
                try:
                    os.remove(save_path)
                except OSError:
                    pass

            await msg.edit(
                "❌ Ошибка загрузки: "
                f"<code>{escape(str(exc))}</code>",
                parse_mode="html",
            )


        except Exception as exc:
            for path in (tmp_path,):
                if os.path.exists(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass

            await msg.edit(
                "❌ Ошибка загрузки: "
                f"<code>{escape(str(exc))}</code>",
                parse_mode="html",
            )

    @command()
    async def unload(self, event):
        """[имя] — выгрузить модуль."""
        if not self._is_owner(event):
            return

        args = event.raw_text.split(maxsplit=1)

        if len(args) < 2:
            await event.edit(
                "❌ Использование: <code>.unload имя</code>",
                parse_mode="html",
            )
            return

        name = args[1].strip().lower()

        loader_instance = getattr(
            self.client,
            "loader",
            None,
        )

        if loader_instance is None:
            await event.edit(
                "❌ Loader не найден.",
                parse_mode="html",
            )
            return

        matched = [
            mod
            for mod in loader_instance.modules
            if (
                str(getattr(mod, "name", "")).lower() == name
                or mod.__class__.__name__.lower() == name
            )
        ]

        if not matched:
            await event.edit(
                f"❌ Модуль <code>{escape(name)}</code> не найден.",
                parse_mode="html",
            )
            return

        errors = []
        removed_count = 0

        for mod in matched:
            try:
                unload_method = getattr(
                    mod,
                    "_unload_module",
                    None,
                )

                if not callable(unload_method):
                    errors.append(
                        mod.__class__.__name__
                    )
                    continue

                unload_method()

                loader_instance.modules.remove(mod)
                removed_count += 1

            except Exception as exc:
                errors.append(
                    f"{mod.__class__.__name__}: {exc}"
                )

        if errors:
            error_text = "\n".join(
                escape(str(item)) for item in errors
            )

            await event.edit(
                f"⚠️ Выгружено: {removed_count}\n"
                f"Ошибки:\n<code>{error_text}</code>",
                parse_mode="html",
            )
            return

        await event.edit(
            f"✅ Модуль <code>{escape(name)}</code> "
            f"выгружен. Экземпляров: {removed_count}.",
            parse_mode="html",
        )

    @command()
    async def modules(self, event):
        """Показать загруженные модули."""
        if not self._is_owner(event):
            return

        loader_instance = getattr(
            self.client,
            "loader",
            None,
        )

        if loader_instance is None:
            await event.edit(
                "❌ Loader не найден.",
                parse_mode="html",
            )
            return

        if not loader_instance.modules:
            await event.edit(
                "📭 Нет загруженных модулей.",
                parse_mode="html",
            )
            return

        lines = ["📦 <b>Загруженные модули:</b>"]

        for mod in loader_instance.modules:
            name = getattr(
                mod,
                "name",
                mod.__class__.__name__,
            )
            lines.append(
                f"• <code>{escape(str(name))}</code>"
            )

        await event.edit(
            "\n".join(lines),
            parse_mode="html",
        )
