
import asyncio
import os
import subprocess
import sys

from .. import loader, utils


class UpdaterMod(loader.Module):
    """РћР±РЅРѕРІР»РµРЅРёРµ СЋР·РµСЂР±РѕС‚Р° РёР· git-СЂРµРїРѕР·РёС‚РѕСЂРёСЏ Рё РїРµСЂРµР·Р°РїСѓСЃРє."""

    strings = {
        "name": "HikkaUpdater",
        "source": "рџ“¦ <b>Р РµРїРѕР·РёС‚РѕСЂРёР№:</b> <code>{url}</code>",
        "checking": "рџ”Ћ РџСЂРѕРІРµСЂСЏСЋ РѕР±РЅРѕРІР»РµРЅРёСЏвЂ¦",
        "no_git": "вќЊ Р­С‚Рѕ РЅРµ git-СЂРµРїРѕР·РёС‚РѕСЂРёР№ (РЅРµС‚ .git). РћР±РЅРѕРІР»РµРЅРёРµ РЅРµРІРѕР·РјРѕР¶РЅРѕ.",
        "up_to_date": "вњ… РћР±РЅРѕРІР»РµРЅРёР№ РЅРµС‚. Р’С‹ РЅР° РїРѕСЃР»РµРґРЅРµРј РєРѕРјРјРёС‚Рµ.",
        "dirty": (
            "вљ пёЏ Р Р°Р±РѕС‡Р°СЏ РґРёСЂРµРєС‚РѕСЂРёСЏ СЃРѕРґРµСЂР¶РёС‚ Р»РѕРєР°Р»СЊРЅС‹Рµ РёР·РјРµРЅРµРЅРёСЏ. "
            "РЎРЅР°С‡Р°Р»Р° СЃРѕС…СЂР°РЅРёС‚Рµ РёР»Рё РѕС‚РјРµРЅРёС‚Рµ РёС…."
        ),
        "pulling": "в¬‡пёЏ РћР±РЅРѕРІР»СЏСЋ РёР· СЂРµРїРѕР·РёС‚РѕСЂРёСЏвЂ¦",
        "pulled": "вњ… РћР±РЅРѕРІР»РµРЅРѕ. РџРµСЂРµР·Р°РїСѓСЃРєР°СЋвЂ¦",
        "pull_failed": "вќЊ РћС€РёР±РєР° Git: <code>{err}</code>",
        "req_changed": "рџ“¦ requirements.txt РёР·РјРµРЅРёР»СЃСЏ, СѓСЃС‚Р°РЅР°РІР»РёРІР°СЋ Р·Р°РІРёСЃРёРјРѕСЃС‚РёвЂ¦",
        "req_installed": "вњ… Р—Р°РІРёСЃРёРјРѕСЃС‚Рё СѓСЃС‚Р°РЅРѕРІР»РµРЅС‹.",
        "req_failed": (
            "вќЊ РћС€РёР±РєР° СѓСЃС‚Р°РЅРѕРІРєРё Р·Р°РІРёСЃРёРјРѕСЃС‚РµР№: <code>{err}</code>\n"
            "РџРѕРїС‹С‚РєР° РІРµСЂРЅСѓС‚СЊ РїСЂРµРґС‹РґСѓС‰СѓСЋ РІРµСЂСЃРёСЋ РєРѕРґР°вЂ¦"
        ),
        "rollback_success": (
            "в†©пёЏ РљРѕРґ РІРѕР·РІСЂР°С‰С‘РЅ Рє РїСЂРµРґС‹РґСѓС‰РµРјСѓ РєРѕРјРјРёС‚Сѓ. "
            "РџРµСЂРµР·Р°РїСѓСЃРє РѕС‚РјРµРЅС‘РЅ."
        ),
        "rollback_failed": (
            "вќЊ РќРµ СѓРґР°Р»РѕСЃСЊ РІРµСЂРЅСѓС‚СЊ РїСЂРµРґС‹РґСѓС‰РёР№ РєРѕРјРјРёС‚: <code>{err}</code>\n"
            "РўСЂРµР±СѓРµС‚СЃСЏ СЂСѓС‡РЅР°СЏ РїСЂРѕРІРµСЂРєР°."
        ),
        "restarting": "рџ”„ РџРµСЂРµР·Р°РїСѓСЃРєвЂ¦",
        "no_upstream": "вќЊ РќРµ РЅР°СЃС‚СЂРѕРµРЅР° upstream-РІРµС‚РєР° Git.",
    }

    def __init__(self, client, prefix="/"):
        super().__init__(client, prefix)

        self.config = loader.ModuleConfig(
            loader.ConfigValue(
                "GitOriginUrl",
                "https://github.com/your/repo",
                "URL git-СЂРµРїРѕР·РёС‚РѕСЂРёСЏ СЋР·РµСЂР±РѕС‚Р°",
            ),
            loader.ConfigValue(
                "AutoRestart",
                True,
                "РџРµСЂРµР·Р°РїСѓСЃРєР°С‚СЊ РїРѕСЃР»Рµ РѕР±РЅРѕРІР»РµРЅРёСЏ",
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
        """РџРµСЂРµР·Р°РїСѓСЃРє NEXUS С‡РµСЂРµР· РѕСЃРЅРѕРІРЅРѕР№ РјРµС…Р°РЅРёР·Рј РїСЂРёР»РѕР¶РµРЅРёСЏ."""

        self.client._nexus_restart_requested = True
        self.client.disconnect()

    # Commands

    @loader.command()
    async def source(self, message):
        """РџРѕРєР°Р·Р°С‚СЊ URL СЂРµРїРѕР·РёС‚РѕСЂРёСЏ СЋР·РµСЂР±РѕС‚Р°."""

        await utils.answer(
            message,
            self.strings["source"].format(
                url=self._escape(self.config["GitOriginUrl"])
            ),
        )

    @loader.command()
    async def update(self, message):
        """РћР±РЅРѕРІРёС‚СЊ СЋР·РµСЂР±РѕС‚ РёР· git-СЂРµРїРѕР·РёС‚РѕСЂРёСЏ."""

        args = utils.get_args_raw(message).strip().split()
        force = "-f" in args

        if not self._is_git_repo():
            await utils.answer(message, self.strings["no_git"])
            return

        await utils.answer(message, self.strings["checking"])

        # РќРµ РїРµСЂРµР·Р°РїРёСЃС‹РІР°РµРј Р»РѕРєР°Р»СЊРЅС‹Рµ РёР·РјРµРЅРµРЅРёСЏ РїРѕР»СЊР·РѕРІР°С‚РµР»СЏ.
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

        # РџРѕР»СѓС‡Р°РµРј РёР·РјРµРЅРµРЅРёСЏ.
        code, out, err = self._run_git(["fetch", "--all"])

        if code != 0:
            await self._send_git_error(message, err or out)
            return

        # РћРїСЂРµРґРµР»СЏРµРј С‚РµРєСѓС‰СѓСЋ Рё СѓРґР°Р»С‘РЅРЅСѓСЋ РІРµСЂСЃРёРё.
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

        # РЎРѕС…СЂР°РЅСЏРµРј СЃС‚Р°СЂС‹Рµ Р·Р°РІРёСЃРёРјРѕСЃС‚Рё.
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

        # РћР±РЅРѕРІР»СЏРµРј С‚РѕР»СЊРєРѕ fast-forward.
        code, out, err = self._run_git(
            ["pull", "--ff-only"]
        )

        if code != 0:
            await self._send_git_error(message, err or out)
            return

         # РџСЂРѕРІРµСЂСЏРµРј РёР·РјРµРЅРµРЅРёСЏ Р·Р°РІРёСЃРёРјРѕСЃС‚РµР№.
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

                # Р’РѕР·РІСЂР°С‰Р°РµРј РєРѕРґ Рє РїСЂРµРґС‹РґСѓС‰РµРјСѓ commit.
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
            # РЈРґР°Р»С‘РЅРЅС‹Р№ РёР»Рё РїСѓСЃС‚РѕР№ requirements.txt вЂ” РѕС‚РєР°С‚С‹РІР°РµРј РєРѕРґ.
            if not requirements_after or not requirements_after.strip():
                await utils.answer(
                    message,
                    "вљ пёЏ requirements.txt СѓРґР°Р»С‘РЅ РёР»Рё РїСѓСЃС‚. "
                    "Р’РѕР·РІСЂР°С‰Р°СЋ РїСЂРµРґС‹РґСѓС‰СѓСЋ РІРµСЂСЃРёСЋ РєРѕРґР°.",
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

                # Р’РѕР·РІСЂР°С‰Р°РµРј РєРѕРґ Рє РїСЂРµРґС‹РґСѓС‰РµРјСѓ commit.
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
