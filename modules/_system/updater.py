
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
        "pulling": "⬇️ Обновляю из репозитория…",
        "pulled": "✅ Обновлено. Перезапускаю…",
        "pull_failed": "❌ Ошибка git pull: <code>{err}</code>",
        "req_changed": "📦 requirements.txt изменился, ставлю зависимости…",
        "req_installed": "✅ Зависимости установлены.",
        "req_failed": "❌ Ошибка установки зависимостей: <code>{err}</code>",
        "restarting": "🔄 Перезапуск…",
        "not_git_repo": "❌ Нет .git — обновление через git невозможно.",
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

    # -------- git helpers --------

    def _run_git(self, args, timeout=60):
        try:
            res = subprocess.run(
                ["git"] + args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )

            return (
                res.returncode,
                (res.stdout or "").strip(),
                (res.stderr or "").strip(),
            )

        except Exception as error:
            return 1, "", str(error)

    def _is_git_repo(self):
        return os.path.exists(".git")

    # -------- restart --------

        # -------- restart --------

    async def _restart(self):
        """Перезапуск NEXUS через основной механизм приложения."""

        self.client._nexus_restart_requested = True
        self.client.disconnect()

    # -------- commands --------

    # -------- commands --------

    @loader.command()
    async def source(self, message):
        """Показать URL репозитория юзербота."""

        await utils.answer(
            message,
            self.strings["source"].format(
                url=self.config["GitOriginUrl"]
            ),
        )

    @loader.command()
    async def update(self, message):
        """Обновить юзербот из git-репозитория."""

        args = utils.get_args_raw(message).strip()
        force = "-f" in args.split()

        if not self._is_git_repo():
            await utils.answer(
                message,
                self.strings["no_git"],
            )
            return

        await utils.answer(
            message,
            self.strings["checking"],
        )

        # 1. Получаем изменения с удалённого репозитория.
        code, out, err = self._run_git(
            ["fetch", "--all"]
        )

        if code != 0:
            await utils.answer(
                message,
                self.strings["pull_failed"].format(
                    err=err or out
                ),
            )
            return

        # 2. Проверяем локальный и удалённый коммиты.
        code, local_hash, local_error = self._run_git(
            ["rev-parse", "HEAD"]
        )

        if code != 0:
            await utils.answer(
                message,
                self.strings["pull_failed"].format(
                    err=local_error or "Не удалось определить локальный коммит."
                ),
            )
            return

        code, remote_hash, remote_error = self._run_git(
            ["rev-parse", "@{u}"]
        )

        if code != 0:
            await utils.answer(
                message,
                self.strings["pull_failed"].format(
                    err=remote_error or "Не настроена upstream-ветка."
                ),
            )
            return

        if local_hash == remote_hash and not force:
            await utils.answer(
                message,
                self.strings["up_to_date"],
            )
            return

        # 3. Сохраняем старый requirements.txt.
        req_before = None

        if os.path.isfile("requirements.txt"):
            with open(
                "requirements.txt",
                "r",
                encoding="utf-8",
            ) as file:
                req_before = file.read()

        # 4. Обновляем репозиторий.
        await utils.answer(
            message,
            self.strings["pulling"],
        )

        code, out, err = self._run_git(
            ["pull", "--ff-only"]
        )

        if code != 0:
            await utils.answer(
                message,
                self.strings["pull_failed"].format(
                    err=err or out
                ),
            )
            return

        # 5. Проверяем requirements.txt.
        req_after = None

        if os.path.isfile("requirements.txt"):
            with open(
                "requirements.txt",
                "r",
                encoding="utf-8",
            ) as file:
                req_after = file.read()

        if req_before != req_after and req_after:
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

            except Exception as error:
                await utils.answer(
                    message,
                    self.strings["req_failed"].format(
                        err=str(error)[-300:]
                    ),
                )
                return

            if result.returncode != 0:
                await utils.answer(
                    message,
                    self.strings["req_failed"].format(
                        err=(
                            result.stderr
                            or result.stdout
                            or "Unknown error"
                        )[-300:]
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

        # 6. Перезапуск.
        if self.config["AutoRestart"]:
            await asyncio.sleep(1)
            await self._restart()
