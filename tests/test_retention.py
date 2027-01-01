"""Retention job test against a disposable Postgres (#10).

Set DATABASE_URL to a throwaway database. The test creates and drops the two
tables it needs and skips when no database is configured.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import psycopg
import pytest

from app.db import transaction
from app.retention import prune_vehicle_positions

pytestmark = pytest.mark.integration


@pytest.fixture
def retention_db():
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL not set")
    with psycopg.connect(url) as conn:
        conn.execute("DROP TABLE IF EXISTS vehicle_positions, routes")
        conn.execute("CREATE TABLE routes (id text PRIMARY KEY)")
        conn.execute(
            "CREATE TABLE vehicle_positions ("
            "event_id uuid PRIMARY KEY, "
            "vehicle_id text NOT NULL, "
            "route_id text NOT NULL REFERENCES routes(id), "
            "occurred_at timestamptz NOT NULL)"
        )
        conn.commit()
        yield
        conn.execute("DROP TABLE IF EXISTS vehicle_positions, routes")
        conn.commit()


def test_prune_only_removes_rows_older_than_48_hours(retention_db) -> None:
    now = datetime.now(timezone.utc)
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO routes (id) VALUES ('route-1')")
            cur.execute(
                "INSERT INTO vehicle_positions "
                "(event_id, vehicle_id, route_id, occurred_at) "
                "VALUES (gen_random_uuid(), 'v-old', 'route-1', %s)",
                (now - timedelta(hours=49),),
            )
            cur.execute(
                "INSERT INTO vehicle_positions "
                "(event_id, vehicle_id, route_id, occurred_at) "
                "VALUES (gen_random_uuid(), 'v-new', 'route-1', %s)",
                (now - timedelta(hours=47),),
            )

    deleted = prune_vehicle_positions()

    assert deleted == 1
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT vehicle_id FROM vehicle_positions ORDER BY vehicle_id")
            assert [row[0] for row in cur.fetchall()] == ["v-new"]