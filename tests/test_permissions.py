
from core import permissions


def test_owner_can_run(monkeypatch):
    monkeypatch.setattr(permissions, "_owner_id", lambda: 123)

    assert permissions.can_run(123) is True


def test_other_user_cannot_run(monkeypatch):
    monkeypatch.setattr(permissions, "_owner_id", lambda: 123)
    monkeypatch.setattr(permissions, "_load_list", lambda *args: [])

    assert permissions.can_run(456) is False


def test_sudo_user_can_run(monkeypatch):
    monkeypatch.setattr(permissions, "_owner_id", lambda: 123)

    def fake_load(module, key):
        if key == "sudo":
            return [456]
        return []

    monkeypatch.setattr(permissions, "_load_list", fake_load)

    assert permissions.can_run(456) is True


def test_trusted_user_requires_permission_flag(monkeypatch):
    monkeypatch.setattr(permissions, "_owner_id", lambda: 123)

    def fake_load(module, key):
        if key == "trusted":
            return [789]
        return []

    monkeypatch.setattr(permissions, "_load_list", fake_load)

    assert permissions.can_run(789) is False
    assert permissions.can_run(789, allow_trusted=True) is True
def test_none_user_id_is_denied(monkeypatch):
    monkeypatch.setattr(permissions, "_owner_id", lambda: 123)
    monkeypatch.setattr(permissions, "_load_list", lambda *args: [])

    assert permissions.can_run(None) is False


def test_invalid_user_id_is_denied(monkeypatch):
    monkeypatch.setattr(permissions, "_owner_id", lambda: 123)
    monkeypatch.setattr(permissions, "_load_list", lambda *args: [])

    assert permissions.can_run("invalid") is False


def test_invalid_ids_in_sudo_list_are_ignored(monkeypatch):
    monkeypatch.setattr(permissions, "_owner_id", lambda: 123)
    monkeypatch.setattr(
        permissions,
        "_load_list",
        lambda *args: ["invalid", None, 456],
    )

    assert permissions.can_run(456) is True
    assert permissions.can_run(789) is False