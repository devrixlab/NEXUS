
import os
import json
import sqlite3


def _owner_id():
    """Получить Telegram ID владельца."""
    try:
        from config import OWNER_ID
        return int(OWNER_ID)
    except (ImportError, AttributeError, TypeError, ValueError):
        try:
            return int(os.getenv("OWNER_ID", "0") or 0)
        except (TypeError, ValueError):
            return 0


def _normalize_user_id(user_id):
    """Безопасно преобразовать Telegram ID в int."""
    if user_id is None:
        return None

    try:
        return int(user_id)
    except (TypeError, ValueError):
        return None


def _load_list(module_name, key):
    """Загрузить список пользователей из SQLite."""
    path = os.path.join("hikka_data", f"{module_name}.db")

    if not os.path.isfile(path):
        return []

    try:
        with sqlite3.connect(path) as conn:
            cur = conn.execute(
                "SELECT value FROM data WHERE key = ?",
                (key,),
            )
            row = cur.fetchone()

        if not row:
            return []

        data = json.loads(row[0])
        return data if isinstance(data, list) else []

    except (sqlite3.Error, json.JSONDecodeError, TypeError, ValueError):
        return []


def _is_in_list(user_id, key):
    """Проверить наличие пользователя в списке."""
    user_id = _normalize_user_id(user_id)

    if user_id is None:
        return False

    for item in _load_list("HikkaSecurity", key):
        if _normalize_user_id(item) == user_id:
            return True

    return False


def is_owner(user_id):
    """Проверить, является ли пользователь владельцем."""
    user_id = _normalize_user_id(user_id)
    owner_id = _normalize_user_id(_owner_id())

    return (
        owner_id is not None
        and owner_id != 0
        and user_id == owner_id
    )


def is_sudo(user_id):
    """Проверить права владельца или sudo."""
    if is_owner(user_id):
        return True

    return _is_in_list(user_id, "sudo")


def is_trusted(user_id):
    """Проверить права владельца, sudo или trusted."""
    if is_sudo(user_id):
        return True

    return _is_in_list(user_id, "trusted")


def can_run(user_id, allow_trusted=False):
    """Проверить, может ли пользователь выполнять команду."""
    if is_owner(user_id):
        return True

    if is_sudo(user_id):
        return True

    if allow_trusted and is_trusted(user_id):
        return True

    return False
