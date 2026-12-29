
import sqlite3

import pytest
from cryptography.fernet import Fernet

from core.inline.registry import BotRegistry


@pytest.fixture
def registry(tmp_path):
    return BotRegistry(
        database_path=tmp_path / "inline.db",
        master_key=Fernet.generate_key(),
    )


@pytest.fixture
def active_registry(registry):
    registry.reserve_bot(123456789)

    registry.activate_bot(
        owner_id=123456789,
        username="nexus12345678_bot",
        token="123456:abcdefghijklmnopqrstuvwxyz",
    )

    return registry


def test_new_bot_has_pending_inline_status(registry):
    record = registry.reserve_bot(123456789)

    assert record.status == "creating"
    assert record.inline_status == "pending"


def test_activated_bot_has_pending_inline_status(active_registry):
    record = active_registry.get_bot(123456789)

    assert record.status == "active"
    assert record.inline_status == "pending"


def test_mark_inline_enabled(active_registry):
    record = active_registry.mark_inline_enabled(123456789)

    assert record.status == "active"
    assert record.inline_status == "enabled"


def test_mark_inline_failed(active_registry):
    record = active_registry.mark_inline_failed(123456789)

    assert record.inline_status == "failed"


def test_mark_inline_pending(active_registry):
    active_registry.mark_inline_enabled(123456789)

    record = active_registry.mark_inline_pending(123456789)

    assert record.inline_status == "pending"


def test_inline_status_survives_registry_restart(tmp_path):
    database_path = tmp_path / "inline.db"
    key = Fernet.generate_key()

    registry = BotRegistry(
        database_path=database_path,
        master_key=key,
    )

    registry.reserve_bot(123456789)
    registry.activate_bot(
        owner_id=123456789,
        username="nexus12345678_bot",
        token="123456:abcdefghijklmnopqrstuvwxyz",
    )
    registry.mark_inline_enabled(123456789)

    reopened_registry = BotRegistry(
        database_path=database_path,
        master_key=key,
    )

    record = reopened_registry.get_bot(123456789)

    assert record.inline_status == "enabled"


def test_invalid_inline_status_is_rejected(active_registry):
    with pytest.raises(ValueError):
        active_registry.set_inline_status(
            123456789,
            "unknown",
        )


def test_inline_status_requires_existing_bot(registry):
    with pytest.raises(RuntimeError, match="не найдена"):
        registry.mark_inline_enabled(123456789)


def test_inline_status_requires_active_bot(registry):
    registry.reserve_bot(123456789)

    with pytest.raises(RuntimeError, match="до активации"):
        registry.mark_inline_enabled(123456789)


def test_legacy_database_is_migrated(tmp_path):
    database_path = tmp_path / "legacy.db"

    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE bots (
                internal_id TEXT PRIMARY KEY,
                owner_id INTEGER NOT NULL UNIQUE,
                username TEXT UNIQUE,
                token_encrypted BLOB,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

        connection.execute(
            """
            INSERT INTO bots (
                internal_id,
                owner_id,
                username,
                token_encrypted,
                status,
                created_at,
                updated_at
            )
            VALUES (
                'NX-12345678',
                123456789,
                'nexus12345678_bot',
                NULL,
                'active',
                '2026-01-01',
                '2026-01-01'
            )
            """
        )

    registry = BotRegistry(
        database_path=database_path,
        master_key=Fernet.generate_key(),
    )

    record = registry.get_bot(123456789)

    assert record is not None
    assert record.status == "active"
    assert record.inline_status == "pending"


def test_activated_bot_token_remains_available_after_inline_failure(
    active_registry,
):
    active_registry.mark_inline_failed(123456789)

    record = active_registry.get_bot(
        123456789,
        include_token=True,
    )

    assert record.status == "active"
    assert record.inline_status == "failed"
    assert record.token == "123456:abcdefghijklmnopqrstuvwxyz"
    assert active_registry.get_token(123456789) == (
        "123456:abcdefghijklmnopqrstuvwxyz"
    )


def test_active_bot_cannot_be_activated_twice(active_registry):
    with pytest.raises(RuntimeError, match="не находится"):
        active_registry.activate_bot(
            owner_id=123456789,
            username="nexus87654321_bot",
            token="654321:abcdefghijklmnopqrstuvwxyz",
        )
