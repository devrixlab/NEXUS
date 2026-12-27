# core/permissions.py
import os
import json
import sqlite3


def _owner_id():
    try:
        from config import OWNER_ID
        return int(OWNER_ID)
    except Exception:
        return int(os.getenv("OWNER_ID", "0") or 0)


def _load_list(module_name, key):
    path = os.path.join("hikka_data", f"{module_name}.db")
    if not os.path.isfile(path):
        return []
    try:
        conn = sqlite3.connect(path)
        cur = conn.execute("SELECT value FROM data WHERE key = ?", (key,))
        row = cur.fetchone()
        conn.close()
        if not row:
            return []
        data = json.loads(row[0])
        return data if isinstance(data, list) else []
    except Exception:
        return []


def is_owner(user_id):
    return _owner_id() != 0 and int(user_id) == _owner_id()


def is_sudo(user_id):
    if is_owner(user_id):
        return True
    return int(user_id) in _load_list("HikkaSecurity", "sudo")


def is_trusted(user_id):
    if is_sudo(user_id):
        return True
    return int(user_id) in _load_list("HikkaSecurity", "trusted")


def can_run(user_id, allow_trusted=False):
    if is_owner(user_id):
        return True
    if is_sudo(user_id):
        return True
    if allow_trusted and is_trusted(user_id):
        return True
    return False