
# core/permissions.py

import json
import os
import sqlite3


SUDO_DB_PATH = os.path.join(
    "hikka_data",
    "SecurityMod.db",
)


def _normalize_user_id(user_id):
    """Безопасно преобразовать Telegram ID в положительное число."""
    if user_id is None or isinstance(user_id, bool):
        return None

    try:
        user_id = int(user_id)
    except (TypeError, ValueError, OverflowError):
        return None

    return user_id if user_id > 0 else None


def _owner_id():
    """Получить Telegram ID владельца."""
    try:
        from config import OWNER_ID

        owner_id = _normalize_user_id(OWNER_ID)
        if owner_id is not None:
            return owner_id
    except Exception:
        pass

    return _normalize_user_id(os.getenv("OWNER_ID"))


def _load_sudo_list():
    """Загрузить список sudo из SQLite."""
    if not os.path.isfile(SUDO_DB_PATH):
        return []

    try:
        with sqlite3.connect(SUDO_DB_PATH, timeout=5) as conn:
            row = conn.execute(
                "SELECT value FROM data WHERE key = ?",
                ("sudo",),
            ).fetchone()

        if not row:
            return []

        data = json.loads(row[0])

        if not isinstance(data, list):
            return []

        result = []
        for item in data:
            normalized = _normalize_user_id(item)

            if normalized is not None and normalized not in result:
                result.append(normalized)

        return result

    except (
        sqlite3.Error,
        json.JSONDecodeError,
        TypeError,
        ValueError,
    ):
        return []


def is_owner(user_id):
    """Проверить, является ли пользователь владельцем."""
    user_id = _normalize_user_id(user_id)
    owner_id = _owner_id()

    return owner_id is not None and user_id == owner_id


def is_sudo(user_id):
    """Проверить, является ли пользователь владельцем или sudo."""
    user_id = _normalize_user_id(user_id)

    if user_id is None:
        return False

    if is_owner(user_id):
        return True

    return user_id in _load_sudo_list()


def can_run(user_id, owner_only=False):
    """
    Проверить права пользователя.

    owner_only=True — только владелец.
    owner_only=False — владелец или sudo.
    """
    if owner_only:
        return is_owner(user_id)

    return is_sudo(user_id)
