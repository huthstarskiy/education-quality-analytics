"""Подключение к SQLite и транзакционные операции."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path):
        self.path = Path(path)

    def connect(self):
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        # Встроенный lower в SQLite не учитывает регистр кириллицы.
        connection.create_function("fold", 1, lambda value: str(value or "").casefold(), deterministic=True)
        return connection

    @contextmanager
    def read(self):
        connection = self.connect()
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def write(self):
        connection = self.connect()
        try:
            # Блокировка записи берется до выполнения изменяющих запросов.
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.read() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA synchronous = NORMAL")
            schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
            connection.executescript(schema)
            connection.execute("PRAGMA user_version = 1")
            connection.commit()

    def query(self, sql, parameters=()):
        with self.read() as connection:
            return [dict(row) for row in connection.execute(sql, parameters)]

    def one(self, sql, parameters=()):
        with self.read() as connection:
            row = connection.execute(sql, parameters).fetchone()
            return dict(row) if row is not None else None

    def scalar(self, sql, parameters=()):
        with self.read() as connection:
            row = connection.execute(sql, parameters).fetchone()
            return row[0] if row is not None else None

    def execute(self, sql, parameters=()):
        with self.write() as connection:
            cursor = connection.execute(sql, parameters)
            return cursor.lastrowid

    def metadata(self, key):
        return self.scalar("SELECT value FROM metadata WHERE key = ?", (key,))

    def audit(self, user_id, operation, details=""):
        self.execute(
            "INSERT INTO audit_log(user_id, operation, details, created_at) VALUES (?, ?, ?, ?)",
            (user_id, operation, str(details)[:2000], now()),
        )

    def integrity(self):
        with self.read() as connection:
            result = connection.execute("PRAGMA quick_check").fetchone()[0]
            violations = connection.execute("PRAGMA foreign_key_check").fetchall()
        return result == "ok" and not violations
