
import os
import re
import sqlite3
import uuid

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


PROJECT_DIR = Path(__file__).resolve().parents[2]
DATABASE_DIR = PROJECT_DIR / "hikka_data"
DATABASE_PATH = DATABASE_DIR / "nexus_inline.db"

INLINE_STATUSES = {
    "pending",
    "enabled",
    "failed",
}


@dataclass(frozen=True)
class BotRecord:
    internal_id: str
    owner_id: int
    username: str | None
    status: str
    created_at: str
    updated_at: str
    inline_status: str = "pending"
    token: str | None = field(default=None, repr=False)


class BotRegistry:
    """Реестр персональных Telegram-ботов NEXUS."""

    def __init__(self, database_path=None, master_key=None):
        self.database_path = Path(
            database_path or DATABASE_PATH
        )

        key = master_key or os.getenv("NEXUS_MASTER_KEY")

        if not key:
            raise RuntimeError(
                "NEXUS_MASTER_KEY не задан в .env"
            )

        try:
            if isinstance(key, str):
                key = key.encode("ascii")

            self.cipher = Fernet(key)

        except (ValueError, TypeError, UnicodeEncodeError) as error:
            raise RuntimeError(
                "Некорректный NEXUS_MASTER_KEY"
            ) from error

        self.database_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self._initialize()

    @staticmethod
    def _validate_owner_id(owner_id):
        if (
            isinstance(owner_id, bool)
            or not isinstance(owner_id, int)
            or owner_id <= 0
        ):
            raise ValueError("Некорректный Telegram ID владельца")

        return owner_id

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    def _connect(self):
        connection = sqlite3.connect(
            str(self.database_path),
            timeout=15,
        )
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self):
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS bots (
                    internal_id TEXT PRIMARY KEY,
                    owner_id INTEGER NOT NULL UNIQUE,
                    username TEXT UNIQUE,
                    token_encrypted BLOB,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    inline_status TEXT NOT NULL DEFAULT 'pending'
                )
                """
            )

            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(bots)"
                ).fetchall()
            }

            if "inline_status" not in columns:
                connection.execute(
                    """
                    ALTER TABLE bots
                    ADD COLUMN inline_status TEXT
                    NOT NULL DEFAULT 'pending'
                    """
                )

            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS
                idx_nexus_bots_owner
                ON bots(owner_id)
                """
            )

        try:
            os.chmod(self.database_path, 0o600)
        except OSError:
            pass

    def _to_record(self, row, include_token=False):
        token = None

        if include_token and row["token_encrypted"]:
            try:
                token = self.cipher.decrypt(
                    bytes(row["token_encrypted"])
                ).decode("utf-8")

            except (InvalidToken, UnicodeDecodeError) as error:
                raise RuntimeError(
                    "Не удалось расшифровать токен бота"
                ) from error

        return BotRecord(
            internal_id=row["internal_id"],
            owner_id=row["owner_id"],
            username=row["username"],
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            inline_status=row["inline_status"],
            token=token,
        )

    def get_bot(self, owner_id, include_token=False):
        """Получить запись бота владельца."""

        owner_id = self._validate_owner_id(owner_id)

        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT *
                FROM bots
                WHERE owner_id = ?
                """,
                (owner_id,),
            ).fetchone()

        if row is None:
            return None

        return self._to_record(row, include_token)

    def reserve_bot(self, owner_id):
        """
        Зарезервировать внутреннюю запись перед созданием бота.

        Повторный вызов для того же владельца
        возвращает существующую запись.
        """

        owner_id = self._validate_owner_id(owner_id)
        now = self._now()

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")

            row = connection.execute(
                """
                SELECT *
                FROM bots
                WHERE owner_id = ?
                """,
                (owner_id,),
            ).fetchone()

            if row is not None:
                return self._to_record(row)

            internal_id = (
                "NX-" + uuid.uuid4().hex[:8].upper()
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
                    updated_at,
                    inline_status
                )
                VALUES (?, ?, NULL, NULL, 'creating', ?, ?, 'pending')
                """,
                (
                    internal_id,
                    owner_id,
                    now,
                    now,
                ),
            )

            row = connection.execute(
                """
                SELECT *
                FROM bots
                WHERE owner_id = ?
                """,
                (owner_id,),
            ).fetchone()

            return self._to_record(row)

    def activate_bot(self, owner_id, username, token):
        """Сохранить данные созданного Telegram-бота."""

        owner_id = self._validate_owner_id(owner_id)

        if not isinstance(username, str):
            raise ValueError("Некорректный username")

        username = username.strip().lstrip("@")

        if not re.fullmatch(
            r"[A-Za-z0-9_]{5,32}",
            username,
        ):
            raise ValueError("Некорректный username бота")

        if not isinstance(token, str) or not token.strip():
            raise ValueError("Токен бота отсутствует")

        encrypted_token = self.cipher.encrypt(
            token.strip().encode("utf-8")
        )

        now = self._now()

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")

            row = connection.execute(
                """
                SELECT *
                FROM bots
                WHERE owner_id = ?
                """,
                (owner_id,),
            ).fetchone()

            if row is None:
                raise RuntimeError(
                    "Сначала необходимо зарезервировать бота"
                )

            if row["status"] != "creating":
                raise RuntimeError(
                    "Бот не находится в состоянии создания"
                )

            connection.execute(
                """
                UPDATE bots
                SET username = ?,
                    token_encrypted = ?,
                    status = 'active',
                    inline_status = 'pending',
                    updated_at = ?
                WHERE owner_id = ?
                """,
                (
                    username,
                    encrypted_token,
                    now,
                    owner_id,
                ),
            )

        return self.get_bot(owner_id, include_token=True)

    def set_inline_status(self, owner_id, status):
        """Изменить состояние настройки Inline Mode."""

        owner_id = self._validate_owner_id(owner_id)

        if status not in INLINE_STATUSES:
            raise ValueError(
                "Некорректный статус Inline Mode"
            )

        now = self._now()

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")

            row = connection.execute(
                """
                SELECT status
                FROM bots
                WHERE owner_id = ?
                """,
                (owner_id,),
            ).fetchone()

            if row is None:
                raise RuntimeError(
                    "Запись Telegram-бота не найдена"
                )

            if row["status"] != "active":
                raise RuntimeError(
                    "Нельзя менять Inline Mode "
                    "до активации Telegram-бота"
                )

            connection.execute(
                """
                UPDATE bots
                SET inline_status = ?,
                    updated_at = ?
                WHERE owner_id = ?
                """,
                (
                    status,
                    now,
                    owner_id,
                ),
            )

        return self.get_bot(owner_id)

    def mark_inline_enabled(self, owner_id):
        """Отметить успешное включение Inline Mode."""

        return self.set_inline_status(
            owner_id,
            "enabled",
        )

    def mark_inline_pending(self, owner_id):
        """Вернуть настройку Inline Mode в очередь."""

        return self.set_inline_status(
            owner_id,
            "pending",
        )

    def mark_inline_failed(self, owner_id):
        """Отметить неудачную настройку Inline Mode."""

        return self.set_inline_status(
            owner_id,
            "failed",
        )

    def get_token(self, owner_id):
        """Получить расшифрованный токен активного бота."""

        record = self.get_bot(
            owner_id,
            include_token=True,
        )

        if record is None or record.status != "active":
            return None

        return record.token

    def delete_bot(self, owner_id):
        """Удалить запись бота владельца."""

        owner_id = self._validate_owner_id(owner_id)

        with self._connect() as connection:
            cursor = connection.execute(
                """
                DELETE FROM bots
                WHERE owner_id = ?
                """,
                (owner_id,),
            )

            return cursor.rowcount > 0
