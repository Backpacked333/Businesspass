"""Postgres access and migrations."""
import re
import threading
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from . import config

Unavailable = psycopg.OperationalError
_pool = None
_lock = threading.Lock()


class Refused(Exception):
    """An expected refusal, worded for the person who sees it."""

    def __init__(self, status: int, code: str, detail: str, **extra):
        super().__init__(detail)
        self.status, self.code, self.detail, self.extra = status, code, detail, extra


def pool() -> ConnectionPool:
    global _pool
    with _lock:
        if _pool is None:
            # Prepared statements are off because a transaction-mode pooler can
            # hand each transaction a different server connection.
            _pool = ConnectionPool(
                config.database_url(), min_size=0, max_size=8, timeout=8, max_idle=60,
                check=ConnectionPool.check_connection, open=True,
                kwargs={"row_factory": dict_row, "prepare_threshold": None, "connect_timeout": 6})
    return _pool


def close():
    global _pool
    with _lock:
        if _pool is not None:
            _pool.close()
            _pool = None


@contextmanager
def tx():
    """One transaction: commits on success, rolls back on any exception.

    The limits stop one stuck request from holding a card's lock, and with it the
    whole pool. They last for this transaction only, so a shared pooler is safe.
    """
    with pool().connection() as conn:
        conn.execute("""SELECT set_config('lock_timeout', '5s', true), set_config('statement_timeout', '10s', true),
                               set_config('idle_in_transaction_session_timeout', '15s', true)""")
        yield conn


def one(db, sql, args=()):
    return db.execute(sql, args).fetchone()


def rows(db, sql, args=()):
    return db.execute(sql, args).fetchall()


def available_migrations() -> list:
    files = sorted((config.ROOT / "migrations").glob("*.sql"))
    for file in files:
        if not re.fullmatch(r"\d{3}_[a-z0-9_]+\.sql", file.name):
            raise RuntimeError(f"Unexpected migration name: {file.name}")
    return files


def migrate(url: str | None = None) -> list[str]:
    """Apply pending migrations in order. Safe to run twice or at the same time."""
    applied = []
    with psycopg.connect(url or config.database_url(), prepare_threshold=None) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(727001)")
        conn.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
            name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())""")
        conn.execute("ALTER TABLE schema_migrations ENABLE ROW LEVEL SECURITY")
        done = {row[0] for row in conn.execute("SELECT name FROM schema_migrations")}
        for file in available_migrations():
            if file.name not in done:
                conn.execute(file.read_text())
                conn.execute("INSERT INTO schema_migrations(name) VALUES (%s)", (file.name,))
                applied.append(file.name)
    return applied


def current(db) -> bool:
    if not one(db, "SELECT to_regclass('schema_migrations') AS found")["found"]:
        return False
    done = {row["name"] for row in rows(db, "SELECT name FROM schema_migrations")}
    return all(file.name in done for file in available_migrations())
