import asyncio

from core.permissions import is_owner

from .. import loader, utils


class RestartMod(loader.Module):
    """Перезапуск NEXUS через Docker restart policy."""

    strings = {
        "name": "Restart",
        "no_access": "❌ <b>Нет доступа.</b> Только для владельца.",
        "restarting": "🔄 <b>Перезапуск NEXUS...</b>",
    }

    @loader.command()
    async def restart(self, message):
        """Перезапустить юзербота."""

        if not is_owner(message.sender_id):
            await utils.answer(
                message,
                self.strings["no_access"],
            )
            return

        await utils.answer(
            message,
            self.strings["restarting"],
        )

        # Даём Telegram время доставить ответ.
        await asyncio.sleep(1.5)

        # Сообщаем main.py о намеренном перезапуске.
        self.client._nexus_restart_requested = True

        # Завершаем соединение.
        self.client.disconnect()
