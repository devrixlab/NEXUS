# hikka_compat/utils.py
import asyncio


async def answer(message, text, **kwargs):
    kwargs.setdefault("parse_mode", "html")
    try:
        return await message.edit(text, **kwargs)
    except Exception:
        return await message.reply(text, **kwargs)

async def answer_file(message, file, caption=None, **kwargs):
    return await message.client.send_file(
        message.chat_id, file, caption=caption, **kwargs
    )

async def run_sync(func, *args, **kwargs):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, lambda: func(*args, **kwargs))

def get_args_raw(message):
    text = getattr(message, "text", "") or ""
    parts = text.split(maxsplit=1)
    return parts[1] if len(parts) > 1 else ""

def get_args(message):
    raw = get_args_raw(message)
    return raw.split() if raw else []

def escape_html(text):
    if not text:
        return ""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def get_chat_id(message):
    return message.chat_id

def mention(user_id, name):
    return f'<a href="tg://user?id={user_id}">{name}</a>'
