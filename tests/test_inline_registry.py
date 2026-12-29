
import sqlite3

import pytest
from cryptography.fernet import Fernet

from core.inline.registry import BotRegistry


@pytest.fixture
def registry(tmp_path):
    return BotRegistry(
        database_path=tmp_path / "nexus_inline.db",
        master_key=Fernet.generate_key(),
    )


def test_registry_creates_database(registry):
    assert registry.database_path.exists()


def test_reserve_bot_creates_record(registry):
    record = registry.reserve_bot(123456789)

    assert record.owner_id == 123456789
    assert record.internal_id.startswith("NX-")
    assert len(record.internal_id) == 11
    assert record.status == "creating"
    assert record.username is None
    assert record.token is None


def test_reserve_bot_is_idempotent(registry):
    first = registry.reserve_bot(123456789)
    second = registry.reserve_bot(123456789)

    assert first.internal_id == second.internal_id


def test_different_owners_get_different_ids(registry):
    first = registry.reserve_bot(123456789)
    second = registry.reserve_bot(987654321)

    assert first.internal_id != second.internal_id
    assert first.owner_id != second.owner_id


def test_activate_bot_saves_encrypted_token(registry):
    registry.reserve_bot(123456789)

    token = "123456789:TEST_SECRET_TOKEN"

    record = registry.activate_bot(
        123456789,
        "nexus7f3a91c2_bot",
        token,
    )

    assert record.status == "active"
    assert record.username == "nexus7f3a91c2_bot"
    assert record.token == token


def test_token_is_not_stored_as_plaintext(registry):
    registry.reserve_bot(123456789)

    token = "123456789:TEST_SECRET_TOKEN"

    registry.activate_bot(
        123456789,
        "nexus7f3a91c2_bot",
        token,
    )

    with sqlite3.connect(registry.database_path) as connection:
        row = connection.execute(
            "SELECT token_encrypted FROM bots WHERE owner_id = ?",
            (123456789,),
        ).fetchone()

    assert row is not None
    assert row[0] is not None
    assert token.encode() not in row[0]


def test_get_token_returns_token_only_for_active_bot(registry):
    registry.reserve_bot(123456789)

    assert registry.get_token(123456789) is None

    registry.activate_bot(
        123456789,
        "nexus7f3a91c2_bot",
        "123456789:TEST_SECRET_TOKEN",
    )

    assert registry.get_token(123456789) == (
        "123456789:TEST_SECRET_TOKEN"
    )


def test_cannot_activate_bot_twice(registry):
    registry.reserve_bot(123456789)

    registry.activate_bot(
        123456789,
        "nexus7f3a91c2_bot",
        "123456789:TEST_SECRET_TOKEN",
    )

    with pytest.raises(RuntimeError):
        registry.activate_bot(
            123456789,
            "nexus7f3a91c2_bot",
            "987654321:ANOTHER_TOKEN",
        )


@pytest.mark.parametrize(
    "owner_id",
    [0, -1, None, "123456789", True, 1.5],
)
def test_invalid_owner_id_is_rejected(registry, owner_id):
    with pytest.raises(ValueError):
        registry.reserve_bot(owner_id)


@pytest.mark.parametrize(
    "username",
    [
        "",
        "@",
        "abc",
        "invalid username",
        "name-with-dash",
        "a" * 33,
    ],
)
def test_invalid_username_is_rejected(registry, username):
    registry.reserve_bot(123456789)

    with pytest.raises(ValueError):
        registry.activate_bot(
            123456789,
            username,
            "123456789:TEST_SECRET_TOKEN",
        )


def test_empty_token_is_rejected(registry):
    registry.reserve_bot(123456789)

    with pytest.raises(ValueError):
        registry.activate_bot(
            123456789,
            "nexus7f3a91c2_bot",
            "",
        )


def test_activate_requires_reserved_record(registry):
    with pytest.raises(RuntimeError):
        registry.activate_bot(
            123456789,
            "nexus7f3a91c2_bot",
            "123456789:TEST_SECRET_TOKEN",
        )


def test_delete_bot(registry):
    registry.reserve_bot(123456789)

    assert registry.delete_bot(123456789) is True
    assert registry.get_bot(123456789) is None
    assert registry.delete_bot(123456789) is False


def test_wrong_encryption_key_cannot_decrypt_token(tmp_path):
    database = tmp_path / "nexus_inline.db"

    first_registry = BotRegistry(
        database_path=database,
        master_key=Fernet.generate_key(),
    )

    first_registry.reserve_bot(123456789)
    first_registry.activate_bot(
        123456789,
        "nexus7f3a91c2_bot",
        "123456789:TEST_SECRET_TOKEN",
    )

    second_registry = BotRegistry(
        database_path=database,
        master_key=Fernet.generate_key(),
    )

    with pytest.raises(RuntimeError):
        second_registry.get_token(123456789)


def test_token_is_hidden_from_record_repr(registry):
    registry.reserve_bot(123456789)

    record = registry.activate_bot(
        123456789,
        "nexus7f3a91c2_bot",
        "123456789:TEST_SECRET_TOKEN",
    )

    assert "TEST_SECRET_TOKEN" not in repr(record)
