# core/base.py
import re
from telethon import TelegramClient, events
from core.message_proxy import HtmlMessageProxy
from core.permissions import can_run


class Module:
    name = "Module"
    version = "1.0.0"
    author = "Unknown"
    description = "Описание модуля"

    def __init__(self, client: TelegramClient, prefix: str = "."):
        self.client = client
        self.prefix = prefix
        self.config = {}
        self.commands = []

        for attr_name in dir(self):
            attr = getattr(self, attr_name)
            if hasattr(attr, "_is_command"):
                pattern = attr._command_pattern
                safe_prefix = re.escape(self.prefix)
                async def wrapped(event, _attr=attr):
                    if not can_run(event.sender_id):
                        return
                    return await _attr(HtmlMessageProxy(event))
                self.client.add_event_handler(
                    wrapped,
                    events.NewMessage(pattern=rf"{safe_prefix}{pattern}(?:\s|$)")
                )
                self.commands.append(pattern)


def command(pattern: str):
    def decorator(func):
        func._is_command = True
        func._command_pattern = pattern
        return func
    return decorator


API_ID = REMOVED_SECRET
API_HASH = "REMOVED_SECRET"
PREFIX = "."