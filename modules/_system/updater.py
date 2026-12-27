# modules/_system/updater.py
import os
import subprocess
import sys
import time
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
                "URL git-репозитория юзербота"
            ),
            loader.ConfigValue(
                "AutoRestart",
                True,
                "Перезапускать после обновления"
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
            return res.returncode, (res.stdout or "").strip(), (res.stderr or "").strip()
        except Exception as e:
            return 1, "", str(e)

    def _is_git_repo(self):
        return os.path.isdir(".git")

    # -------- restart --------

    async def _restart(self):
        """Перезапуск процесса (как в restart.py)."""
        await self.client.disconnect()
        os.execv(sys.executable, [sys.executable] + sys.argv)

    # -------- commands --------

    @loader.command()
    async def source(self, message):
        """Показать URL репозитория юзербота."""
        await utils.answer(
            message,
            self.strings["source"].format(url=self.config["GitOriginUrl"]),
        )

    @loader.command()
    async def update(self, message):
        """Обновить юзербот из git-репозитория."""
        args = utils.get_args_raw(message).strip()
        force = "-f" in args

        if not self._is_git_repo():
            await utils.answer(message, self.strings["no_git"])
            return

        await utils.answer(message, self.strings["checking"])

        # 1. Проверяем, есть ли изменения
        code, out, err = self._run_git(["fetch", "--all"])
        if code != 0:
            await utils.answer(message, self.strings["pull_failed"].format(err=err or out))
            return

        code, local_hash, _ = self._run_git(["rev-parse", "HEAD"])
        code2, remote_hash, _ = self._run_git(["rev-parse", "@{u}"])
        if code == 0 and code2 == 0 and local_hash == remote_hash:
            await utils.answer(message, self.strings["up_to_date"])
            return

        if not force:
            # без inline-подтверждения просто продолжаем (или можно добавить кнопки)
            pass

        # 2. Запоминаем requirements.txt до pull
        req_before = None
        if os.path.isfile("requirements.txt"):
            with open("requirements.txt", "r", encoding="utf-8") as f:
                req_before = f.read()

        # 3. git pull
        await utils.answer(message, self.strings["pulling"])
        code, out, err = self._run_git(["pull", "--ff-only"])
        if code != 0:
            await utils.answer(message, self.strings["pull_failed"].format(err=err or out))
            return

        # 4. Проверяем, изменился ли requirements.txt
        req_after = None
        if os.path.isfile("requirements.txt"):
            with open("requirements.txt", "r", encoding="utf-8") as f:
                req_after = f.read()

        if req_before != req_after and req_after:
            await utils.answer(message, self.strings["req_changed"])
            code, out, err = subprocess.run(
                [sys.executable, "-m", "pip", "install", "-r", "requirements.txt"],
                capture_output=True, text=True, encoding="utf-8", errors="replace"
            ).returncode, "", ""
            # упрощённо: проверяем код возврата
            res = subprocess.run(
                [sys.executable, "-m", "pip", "install", "-r", "requirements.txt"],
                capture_output=True, text=True, encoding="utf-8", errors="replace"
            )
            if res.returncode != 0:
                await utils.answer(
                    message,
                    self.strings["req_failed"].format(err=(res.stderr or res.stdout or "")[-300:]),
                )
                return
            await utils.answer(message, self.strings["req_installed"])

        await utils.answer(message, self.strings["pulled"])

        # 5. Перезапуск
        if self.config["AutoRestart"]:
            await asyncio.sleep(1)
            await self._restart()