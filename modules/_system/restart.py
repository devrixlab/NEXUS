# modules/_system/restart.py
import os
import sys
import asyncio
import subprocess
from hikka_compat.loader import Module, command

class RestartMod(Module):
    strings = {"name": "Restart"}

    @command()
    async def restart(self, event):
        """Перезапустить юзербот"""
        print("[Restart] Старт")
        from modules._system.github_dlm import OWNER_ID
        if OWNER_ID != 0 and event.sender_id != OWNER_ID:
            return

        await event.edit("🔄 <b>Перезапуск юзербота...</b>", parse_mode="html")
        await asyncio.sleep(1)

        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        main_path = os.path.join(project_root, "main.py")

        # Убираем перенаправление, чтобы видеть ошибки в новом окне
        flags = (
            subprocess.CREATE_BREAKAWAY_FROM_JOB
            | subprocess.CREATE_NEW_CONSOLE
        )

        print(f"[Restart] Запускаю: {sys.executable} {main_path}")
        
        subprocess.Popen(
            [sys.executable, main_path],
            cwd=project_root,
            creationflags=flags
        )
        
        os._exit(0)