
import asyncio
import os
import subprocess
import sys

from .. import loader, utils


class UpdaterMod(loader.Module):
    """Обновление юзербота из git-репозитория и перезапуск."""

    strings = {
        "name": "HikkaUpdater",
        "source": "📦 <b>Репозиторий:</b> <code>{url}</code>",
        "checking": "🔎 Проверяю обновления…",
        "no_git": "❌ Это не git-репозиторий (нет .git). Обновление невозможно.",
        "up_to_date": "✅ Обновлений нет. Вы на последнем коммите.",
        "dirty": (
            "⚠️ Рабочая директория содержит локальные изменения. "
            "Сначала сохраните или отмените их."
        ),
        "pulling": "⬇️ Обновляю из репозитория…",
        "pulled": "✅ Обновлено. Перезапускаю…",
        "pull_failed": "❌ Ошибка Git: <code>{err}</code>",
        "req_changed": "📦 requirements.txt изменился, устанавливаю зависимости…",
        "req_installed": "✅ Зависимости установлены.",
        "req_failed": (
            "❌ Ошибка установки зависимостей: <code>{err}</code>\n"
            "Попытка вернуть предыдущую версию кода…"
        ),
        "rollback_success": (
            "↩️ Код возвращён к предыдущему коммиту. "
            "Перезапуск отменён."
        ),
        "rollback_failed": (
            "❌ Не удалось вернуть предыдущий коммит: <code>{err}</code>\n"
            "Требуется ручная проверка."
        ),
        "restarting": "🔄 Перезапуск…",
        "no_upstream": "❌ Не настроена upstream-ветка Git.",
    }

    def __init__(self, client, prefix="/"):
        super().__init__(client, prefix)

        self.config = loader.ModuleConfig(
            loader.ConfigValue(
                "GitOriginUrl",
                "https://github.com/your/repo",
                "URL git-репозитория юзербота",
            ),
            loader.ConfigValue(
                "AutoRestart",
                True,
                "Перезапускать после обновления",
            ),
        )

    # Git helpers

    def _run_git(self, args, timeout=60):
        try:
            result = subprocess.run(
                ["git"] + args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )

            return (
                result.returncode,
                (result.stdout or "").strip(),
                (result.stderr or "").strip(),
            )

        except Exception as error:
            return 1, "", str(error)

    def _is_git_repo(self):
        code, stdout, _ = self._run_git(
            ["rev-parse", "--is-inside-work-tree"]
        )
        return code == 0 and stdout.strip() == "true" 
    def _escape(self, value):
        return utils.escape_html(str(value or ""))[-300:]

    async def _send_git_error(self, message, error):
        await utils.answer(
            message,
            self.strings["pull_failed"].format(
                err=self._escape(error)
            ),
        )

    # Restart

    async def _restart(self):
        """Перезапуск NEXUS через основной механизм приложения."""

        self.client._nexus_restart_requested = True
        self.client.disconnect()

    # Commands

    @loader.command()
    async def source(self, message):
        """Показать URL репозитория юзербота."""

        await utils.answer(
            message,
            self.strings["source"].format(
                url=self._escape(self.config["GitOriginUrl"])
            ),
        )

    @loader.command()
    async def update(self, message):
        """Обновить юзербот из git-репозитория."""

        args = utils.get_args_raw(message).strip().split()
        force = "-f" in args

        if not self._is_git_repo():
            await utils.answer(message, self.strings["no_git"])
            return

        await utils.answer(message, self.strings["checking"])

        # Не перезаписываем локальные изменения пользователя.
        code, status, error = self._run_git(
            ["status", "--porcelain"]
        )

        if code != 0:
            await self._send_git_error(
                message, error or status
            )
            return

        if status:
            await utils.answer(message, self.strings["dirty"])
            return

        # Получаем изменения.
        code, out, err = self._run_git(["fetch", "--all"])

        if code != 0:
            await self._send_git_error(message, err or out)
            return

        # Определяем текущую и удалённую версии.
        code, local_hash, error = self._run_git(
            ["rev-parse", "HEAD"]
        )

        if code != 0:
            await self._send_git_error(message, error)
            return

        code, remote_hash, error = self._run_git(
            ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"]
        )

        if code != 0:
            await utils.answer(message, self.strings["no_upstream"])
            return

        if not force:
            code, remote_commit, error = self._run_git(
                ["rev-parse", "@{u}"]
            )

            if code != 0:
                await self._send_git_error(message, error)
                return

            if local_hash == remote_commit:
                await utils.answer(
                    message, self.strings["up_to_date"]
                )
                return

        # Сохраняем старые зависимости.
        requirements_before = None

        if os.path.isfile("requirements.txt"):
            try:
                with open(
                    "requirements.txt",
                    "r",
                    encoding="utf-8",
                ) as file:
                    requirements_before = file.read()
            except OSError as error:
                await self._send_git_error(message, error)
                return

        await utils.answer(message, self.strings["pulling"])

        # Применяем уже полученные изменения без обращения к сети.
        code, out, err = self._run_git(
            ["merge", "--ff-only", "@{u}"]
        )

        if code != 0:
            await self._send_git_error(message, err or out)
            return

         # Проверяем изменения зависимостей.
        requirements_after = None

        if os.path.isfile("requirements.txt"):
            try:
                with open(
                    "requirements.txt",
                    "r",
                    encoding="utf-8",
                ) as file:
                    requirements_after = file.read()

            except OSError as error:
                await self._send_git_error(message, error)

                # Возвращаем код к предыдущему commit.
                code, out, err = self._run_git(
                    ["reset", "--hard", local_hash]
                )

                if code == 0:
                    await utils.answer(
                        message,
                        self.strings["rollback_success"],
                    )
                else:
                    await utils.answer(
                        message,
                        self.strings["rollback_failed"].format(
                            err=self._escape(err or out)
                        ),
                    )

                return

        if requirements_before != requirements_after:
            # Удалённый или пустой requirements.txt — откатываем код.
            if not requirements_after or not requirements_after.strip():
                await utils.answer(
                    message,
                    "⚠️ requirements.txt удалён или пуст. "
                    "Возвращаю предыдущую версию кода.",
                )

                code, out, err = self._run_git(
                    ["reset", "--hard", local_hash]
                )

                if code == 0:
                    await utils.answer(
                        message,
                        self.strings["rollback_success"],
                    )
                else:
                    await utils.answer(
                        message,
                        self.strings["rollback_failed"].format(
                            err=self._escape(err or out)
                        ),
                    )

                return

            await utils.answer(
                message,
                self.strings["req_changed"],
            )

            try:
                result = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "pip",
                        "install",
                        "-r",
                        "requirements.txt",
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=300,
                )

                install_error = (
                    result.stderr or result.stdout or "Unknown error"
                )

            except Exception as error:
                result = None
                install_error = str(error)

            if result is None or result.returncode != 0:
                await utils.answer(
                    message,
                    self.strings["req_failed"].format(
                        err=self._escape(install_error)
                    ),
                )

                # Возвращаем код к предыдущему commit.
                code, out, err = self._run_git(
                    ["reset", "--hard", local_hash]
                )

                if code == 0:
                    await utils.answer(
                        message,
                        self.strings["rollback_success"],
                    )
                else:
                    await utils.answer(
                        message,
                        self.strings["rollback_failed"].format(
                            err=self._escape(err or out)
                        ),
                    )

                return

            await utils.answer(
                message,
                self.strings["req_installed"],
            )

        await utils.answer(
            message,
            self.strings["pulled"],
        )

        if self.config["AutoRestart"]:
            await asyncio.sleep(1)
            await self._restart()