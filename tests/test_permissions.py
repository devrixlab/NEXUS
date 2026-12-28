
import json
import sqlite3

from core import permissions


def setup_permissions(monkeypatch, owner_id=123, sudo_ids=None):
    monkeypatch.setattr(permissions, "_owner_id", lambda: owner_id)
    monkeypatch.setattr(
        permissions,
        "_load_sudo_list",
        lambda: sudo_ids or [],
    )


def create_sudo_db(path, value):
    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE data (key TEXT PRIMARY KEY, value TEXT)"
        )
        conn.execute(
            "INSERT INTO data (key, value) VALUES (?, ?)",
            ("sudo", value),
        )


def test_owner_can_run(monkeypatch):
    setup_permissions(monkeypatch)

    assert permissions.is_owner(123)
    assert permissions.is_sudo(123)
    assert permissions.can_run(123)


def test_other_user_cannot_run(monkeypatch):
    setup_permissions(monkeypatch)

    assert not permissions.is_owner(456)
    assert not permissions.is_sudo(456)
    assert not permissions.can_run(456)


def test_sudo_user_can_run(monkeypatch):
    setup_permissions(monkeypatch, sudo_ids=[456])

    assert not permissions.is_owner(456)
    assert permissions.is_sudo(456)
    assert permissions.can_run(456)


def test_sudo_cannot_run_owner_only_command(monkeypatch):
    setup_permissions(monkeypatch, sudo_ids=[456])

    assert permissions.can_run(456)
    assert not permissions.can_run(456, owner_only=True)


def test_owner_can_run_owner_only_command(monkeypatch):
    setup_permissions(monkeypatch)

    assert permissions.can_run(123, owner_only=True)


def test_none_user_id_is_denied(monkeypatch):
    setup_permissions(monkeypatch)

    assert not permissions.is_owner(None)
    assert not permissions.is_sudo(None)
    assert not permissions.can_run(None)


def test_invalid_user_id_is_denied(monkeypatch):
    setup_permissions(monkeypatch)

    for user_id in ("invalid", "", "abc", 0, -1):
        assert not permissions.is_owner(user_id)
        assert not permissions.is_sudo(user_id)
        assert not permissions.can_run(user_id)


def test_sudo_list_contains_valid_ids_only(monkeypatch):
    setup_permissions(monkeypatch, sudo_ids=[456])

    assert permissions.can_run(456)
    assert not permissions.can_run(789)


def test_zero_owner_id_does_not_grant_access(monkeypatch):
    setup_permissions(monkeypatch, owner_id=0)

    assert not permissions.is_owner(123)
    assert not permissions.can_run(123)


def test_invalid_owner_id_does_not_grant_access(monkeypatch):
    setup_permissions(monkeypatch, owner_id="invalid")

    assert not permissions.is_owner(123)
    assert not permissions.can_run(123)


def test_sudo_list_is_loaded_from_sqlite(monkeypatch, tmp_path):
    db_path = tmp_path / "SecurityMod.db"
    create_sudo_db(db_path, json.dumps([456, 789]))

    monkeypatch.setattr(permissions, "SUDO_DB_PATH", str(db_path))
    monkeypatch.setattr(permissions, "_owner_id", lambda: 123)

    assert permissions._load_sudo_list() == [456, 789]
    assert permissions.is_sudo(456)
    assert permissions.can_run(789)


def test_invalid_ids_in_sqlite_are_ignored(monkeypatch, tmp_path):
    db_path = tmp_path / "SecurityMod.db"
    create_sudo_db(
        db_path,
        json.dumps([456, "789", 0, -1, "invalid", None, True, 456]),
    )

    monkeypatch.setattr(permissions, "SUDO_DB_PATH", str(db_path))

    assert permissions._load_sudo_list() == [456, 789]


def test_invalid_json_in_sqlite_returns_empty_list(monkeypatch, tmp_path):
    db_path = tmp_path / "SecurityMod.db"
    create_sudo_db(db_path, "{invalid json")

    monkeypatch.setattr(permissions, "SUDO_DB_PATH", str(db_path))

    assert permissions._load_sudo_list() == []


def test_non_list_sqlite_value_returns_empty_list(monkeypatch, tmp_path):
    db_path = tmp_path / "SecurityMod.db"
    create_sudo_db(db_path, json.dumps({"user": 456}))

    monkeypatch.setattr(permissions, "SUDO_DB_PATH", str(db_path))

    assert permissions._load_sudo_list() == []


def test_missing_sqlite_database_returns_empty_list(monkeypatch, tmp_path):
    db_path = tmp_path / "missing.db"

    monkeypatch.setattr(permissions, "SUDO_DB_PATH", str(db_path))

    assert permissions._load_sudo_list() == []
