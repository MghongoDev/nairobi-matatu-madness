"""Database migration: schema, indexes and the seeded route catalog.

Runs once per stack through the one-shot `migrate` service. The geometry is a
geography column so distance queries return metres without a cast at every call.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute(
        """
        CREATE TABLE routes (
            id            text PRIMARY KEY,
            name          text NOT NULL,
            color         text NOT NULL,
            free_flow_kph numeric(6,2) NOT NULL,
            capacity      integer NOT NULL,
            fare_min      numeric(6,2) NOT NULL,
            fare_max      numeric(6,2) NOT NULL,
            geom          geometry(LineString,4326) NOT NULL,
            stops         jsonb NOT NULL DEFAULT '[]'::jsonb
        )
        """
    )
    op.execute(
        """
        CREATE TABLE vehicle_positions (
            event_id    uuid PRIMARY KEY,
            vehicle_id  text NOT NULL,
            route_id    text NOT NULL REFERENCES routes(id),
            lat         double precision NOT NULL,
            lon         double precision NOT NULL,
            speed_kph   numeric(6,2) NOT NULL,
            occurred_at timestamptz NOT NULL,
            position    geography(Point,4326) NOT NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX vehicle_positions_vehicle_time_idx "
        "ON vehicle_positions (vehicle_id, occurred_at DESC)"
    )
    op.execute(
        "CREATE INDEX vehicle_positions_route_time_idx "
        "ON vehicle_positions (route_id, occurred_at DESC)"
    )
    op.execute(
        "CREATE INDEX vehicle_positions_geom_idx ON vehicle_positions USING gist (position)"
    )
    op.execute(
        """
        CREATE TABLE vehicle_latest (
            vehicle_id text PRIMARY KEY,
            route_id   text NOT NULL REFERENCES routes(id),
            lat        double precision NOT NULL,
            lon        double precision NOT NULL,
            speed_kph  numeric(6,2) NOT NULL,
            occurred_at timestamptz NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE vehicle_occupancy_current (
            vehicle_id      text PRIMARY KEY,
            passenger_count integer NOT NULL,
            capacity        integer NOT NULL,
            updated_at      timestamptz NOT NULL,
            last_event_id   uuid NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE processed_events (
            consumer    text NOT NULL,
            event_id    uuid NOT NULL,
            processed_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (consumer, event_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE traffic_current (
            route_segment_id text PRIMARY KEY,
            route_id         text NOT NULL REFERENCES routes(id),
            congestion       numeric(4,3) NOT NULL,
            updated_at       timestamptz NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE route_metrics_5m (
            route_id           text NOT NULL REFERENCES routes(id),
            window_start       timestamptz NOT NULL,
            window_end         timestamptz NOT NULL,
            active_vehicles    integer NOT NULL,
            mean_speed_kph     numeric(6,2) NOT NULL,
            mean_occupancy     numeric(5,3) NOT NULL,
            delay_estimate_s   integer NOT NULL,
            PRIMARY KEY (route_id, window_start)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE mobility_alerts (
            id           bigserial PRIMARY KEY,
            event_id     uuid NOT NULL UNIQUE,
            alert_type   text NOT NULL,
            severity     text NOT NULL,
            vehicle_id   text,
            route_id     text,
            evidence     jsonb NOT NULL,
            detected_at  timestamptz NOT NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX mobility_alerts_time_idx ON mobility_alerts (detected_at DESC)"
    )
    op.execute(
        """
        CREATE TABLE dead_letter_events (
            id         bigserial PRIMARY KEY,
            received_at timestamptz NOT NULL DEFAULT now(),
            source     text NOT NULL,
            topic      text,
            partition  integer,
            kafka_offset bigint,
            error      text NOT NULL,
            original   jsonb NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE scenario_state (
            id         integer PRIMARY KEY,
            value      jsonb NOT NULL,
            updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("INSERT INTO scenario_state (id, value) VALUES (1, '{}'::jsonb)")


def downgrade() -> None:
    for table in (
        "scenario_state",
        "dead_letter_events",
        "mobility_alerts",
        "route_metrics_5m",
        "traffic_current",
        "processed_events",
        "vehicle_occupancy_current",
        "vehicle_latest",
        "vehicle_positions",
        "routes",
    ):
        op.execute(f"DROP TABLE IF EXISTS {table}")