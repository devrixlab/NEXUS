# modules/_system/info.py
import os
import time
import platform
import psutil
from telethon.tl.functions.help import GetConfigRequest
from .. import loader, utils


class InfoMod(loader.Module):
    """Информация о юзерботе: пинг, аптайм, версия, нагрузка."""

    strings = {
        "name": "HikkaInfo",
        "ping": "🏓 <b>Понг!</b>\n⏱ Пинг: <code>{ms} мс</code>",
        "ping_fail": "❌ Не удалось измерить пинг.",
        "info": (
            "ℹ️ <b>Информация о юзерботе</b>\n"
            "• Версия: <code>{version}</code>\n"
            "• Аптайм: <code>{uptime}</code>\n"
            "• Пинг: <code>{ms} мс</code>\n"
            "• Модулей: <code>{modules}</code>\n"
            "• Python: <code>{python}</code>\n"
            "• ОС: <code>{os}</code>\n"
            "• CPU: <code>{cpu}%</code>\n"
            "• RAM: <code>{ram}%</code>"
        ),
        "uptime": "⏱ Аптайм: <code>{uptime}</code>",
    }

    def __init__(self, client, prefix="/"):
        super().__init__(client, prefix)
        self.config = loader.ModuleConfig(
            loader.ConfigValue("Version", "1.0.0", "Версия юзербота"),
        )
        self._start = time.time()

    @staticmethod
    def _fmt_uptime(seconds):
        seconds = int(seconds)
        days, seconds = divmod(seconds, 86400)
        hours, seconds = divmod(seconds, 3600)
        minutes, seconds = divmod(seconds, 60)
        parts = []
        if days:
            parts.append(f"{days}д")
        if hours:
            parts.append(f"{hours}ч")
        if minutes:
            parts.append(f"{minutes}м")
        parts.append(f"{seconds}с")
        return " ".join(parts)

    async def _ping_ms(self):
        t0 = time.perf_counter()
        try:
            await self.client(GetConfigRequest())
        except Exception:
            return -1
        t1 = time.perf_counter()
        return int((t1 - t0) * 1000)

    @loader.command()
    async def ping(self, message):
        """Проверить пинг."""
        ms = await self._ping_ms()
        if ms < 0:
            await utils.answer(message, self.strings["ping_fail"])
            return
        await utils.answer(message, self.strings["ping"].format(ms=ms))

    @loader.command()
    async def info(self, message):
        """Информация о юзерботе."""
        ms = await self._ping_ms()
        uptime = self._fmt_uptime(time.time() - self._start)
        try:
            modules = len(getattr(self.client.loader, "modules", []))
        except Exception:
            modules = "?"
        try:
            cpu = int(psutil.cpu_percent(interval=0.1))
            ram = int(psutil.virtual_memory().percent)
        except Exception:
            cpu = ram = "?"
        text = self.strings["info"].format(
            version=self.config["Version"],
            uptime=uptime,
            ms=ms if ms >= 0 else "?",
            modules=modules,
            python=platform.python_version(),
            os=f"{platform.system()} {platform.release()}",
            cpu=cpu,
            ram=ram,
        )
        await utils.answer(message, text)

    @loader.command()
    async def uptime(self, message):
        """Показать аптайм."""
        uptime = self._fmt_uptime(time.time() - self._start)
        await utils.answer(message, self.strings["uptime"].format(uptime=uptime))