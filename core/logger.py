# core/logger.py
import logging
import os
from logging.handlers import RotatingFileHandler

LOG_FILE = "bot.log"
MAX_BYTES = 5 * 1024 * 1024  # 5 МБ
BACKUP_COUNT = 3

def setup_logger():
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    # Формат: 2026-11-24 19:00:00 | INFO | module | message
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # 1. Файл (с ротацией: 5 МБ x 3 файла)
    file_handler = RotatingFileHandler(
        LOG_FILE, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    # 2. Консоль (чтобы видеть в терминале)
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 3. Отключаем спам от Telethon (Got difference...)
    logging.getLogger("telethon.client.updates").setLevel(logging.WARNING)

    return logger