# modules/core_stability.py
from core.base import Module, command
from telethon import events
import traceback

class StabilityModule(Module):
    name = "Stability"
    version = "1.0.0"
    author = "Ты"
    description = "Обработка ошибок и стабильность"

    def __init__(self, client, prefix="."):
        super().__init__(client, prefix)
        # Глобальный обработчик ошибок для всех событий
        self.client.add_event_handler(
            self._error_handler,
            events.NewMessage()
        )
        # Перехватываем ошибки в других обработчиках
        self.client.add_event_handler(
            self._error_handler,
            events.Raw()
        )

    async def _error_handler(self, event):
        # Этот метод не будет вызываться напрямую, 
        # он нужен для перехвата ошибок через client.loop.set_exception_handler
        pass

    @command("logs")
    async def logs_cmd(self, event):
        # Команда для просмотра последних ошибок (пока заглушка)
        await event.reply("📄 Логи пока не подключены. (В разработке)")