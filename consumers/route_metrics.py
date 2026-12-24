"""Maintain traffic_current and the last-five-minute route metrics.

Metrics are recomputed from Postgres every twenty seconds, so an event that
arrives late still lands in its window. The consumer only has to keep the group
alive and apply traffic conditions; the timer does the aggregation.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any

from confluent_kafka import Message

from app.db import fetch_all, transaction
from consumers.common import consume_forever, parse_raw, send_dead_letter

TICK_S = 20
WINDOW_MINUTES = 5

_last_refresh = 0.0

UPSERT_TRAFFIC = """
INSERT INTO traffic_current (route_segment_id, route_id, congestion, updated_at)
VALUES (%s, %s, %s, now())
ON CONFLICT (route_segment_id) DO UPDATE SET
    congestion = EXCLUDED.congestion,
    updated_at = EXCLUDED.updated_at
"""


def _apply_traffic(data: dict[str, Any]) -> None:
    route_id = data["route_segment_id"].rsplit("-s", 1)[0]
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                UPSERT_TRAFFIC,
                (data["route_segment_id"], route_id, data["congestion"]),
            )


def _refresh() -> None:
    """Recompute every route's last-five-minute row and upsert it."""
    global _last_refresh
    rows = fetch_all(
        """
        SELECT r.id, r.free_flow_kph, ST_Length(r.geom::geography) / 1000 AS km,
               COUNT(DISTINCT p.vehicle_id) AS active_vehicles,
               COALESCE(AVG(p.speed_kph), 0) AS mean_speed
        FROM routes r
        LEFT JOIN vehicle_positions p
          ON p.route_id = r.id AND p.occurred_at >= NOW() - INTERVAL '5 minutes'
        GROUP BY r.id, r.free_flow_kph, r.geom
        """
    )
    occupancy = {
        row["route_id"]: float(row["mean_occupancy"] or 0)
        for row in fetch_all(
            """
            SELECT v.route_id, AVG(o.passenger_count::numeric / NULLIF(r.capacity, 0)) AS mean_occupancy
            FROM vehicle_latest v
            JOIN vehicle_occupancy_current o ON o.vehicle_id = v.vehicle_id
            JOIN routes r ON r.id = v.route_id
            GROUP BY v.route_id
            """
        )
    }
    window_end = datetime.now(timezone.utc)
    window_start = window_end - timedelta(minutes=WINDOW_MINUTES)
    with transaction() as conn:
        with conn.cursor() as cur:
            for row in rows:
                mean_speed = float(row["mean_speed"] or 0)
                km = float(row["km"] or 0)
                free_flow = float(row["free_flow_kph"])
                delay_s = 0.0
                if mean_speed > 0 and free_flow > 0:
                    delay_s = max(0.0, (km / mean_speed - km / free_flow) * 3600)
                cur.execute(
                    """
                    INSERT INTO route_metrics_5m (
                        route_id, window_start, window_end, active_vehicles,
                        mean_speed_kph, mean_occupancy, delay_estimate_s
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (route_id, window_start) DO UPDATE SET
                        window_end = EXCLUDED.window_end,
                        active_vehicles = EXCLUDED.active_vehicles,
                        mean_speed_kph = EXCLUDED.mean_speed_kph,
                        mean_occupancy = EXCLUDED.mean_occupancy,
                        delay_estimate_s = EXCLUDED.delay_estimate_s
                    """,
                    (
                        row["id"],
                        window_start,
                        window_end,
                        int(row["active_vehicles"]),
                        round(mean_speed, 2),
                        round(occupancy.get(row["id"], 0.0), 3),
                        int(round(delay_s)),
                    ),
                )
    _last_refresh = time.monotonic()


def handle(message: Message, producer) -> None:
    body, error = parse_raw(message.value())
    if error:
        send_dead_letter(
            producer, message.value(), error, message.topic(), message.partition(), message.offset()
        )
        return
    assert body is not None
    if body["event_type"] == "traffic.condition.v1":
        _apply_traffic(body["data"])


def tick() -> None:
    if time.monotonic() - _last_refresh >= TICK_S:
        _refresh()


def run() -> None:
    consume_forever("route-metrics", ["mobility.traffic-condition.v1"], handle, on_tick=tick)


if __name__ == "__main__":
    run()