"""Database access.

Each process owns one small connection pool. Consumers use a transaction per
message so a commit and an offset commit stay ordered in the right direction:
write first, commit after, then offset.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator, Sequence

import psycopg
from psycopg_pool import ConnectionPool

_pool: ConnectionPool | None = None


def pool() -> ConnectionPool:
    """Return the process-wide pool, creating it on first use."""
    global _pool
    if _pool is None:
        from app.config import settings

        _pool = ConnectionPool(
            settings.database_url,
            min_size=1,
            max_size=4,
            open=True,
            kwargs={"autocommit": False},
        )
    return _pool


@contextmanager
def transaction() -> Iterator[psycopg.Connection]:
    """Commit on success, roll back on any exception."""
    conn = pool().getconn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        pool().putconn(conn)


def fetch_all(query: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            cols = [d.name for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]


def fetch_one(query: str, params: Sequence[Any] = ()) -> dict[str, Any] | None:
    rows = fetch_all(query, params)
    return rows[0] if rows else None