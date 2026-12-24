"""Location events become positions and the vehicle's latest row.

Both writes share one transaction and the offsets commit after it. The primary
key on event_id makes a redelivery a no-op; the newer-row check stops an old
event from moving the map back in time.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from confluent_kafka import Message

from app.db import transaction
from app.log import event
from consumers.common import consume_forever, parse_raw, send_dead_letter

INSERT_POSITION = """
INSERT INTO vehicle_positions (event_id, vehicle_id, route_id, lat, lon, speed_kph, occurred_at, position)
VALUES (%s, %s, %s, %s, %s, %s, %s,
        ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography)
ON CONFLICT (event_id) DO NOTHING
"""

UPSERT_LATEST = """
INSERT INTO vehicle_latest (vehicle_id, route_id, lat, lon, speed_kph, occurred_at)
VALUES (%s, %s, %s, %s, %s, %s)
ON CONFLICT (vehicle_id) DO UPDATE SET
    route_id = EXCLUDED.route_id,
    lat = EXCLUDED.lat,
    lon = EXCLUDED.lon,
    speed_kph = EXCLUDED.speed_kph,
    occurred_at = EXCLUDED.occurred_at
WHERE EXCLUDED.occurred_at > vehicle_latest.occurred_at
"""


def parse_instant(value: str) -> datetime:
    """Parse the envelope timestamp, which producers send with a trailing Z."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def handle(message: Message, producer) -> None:
    body, error = parse_raw(message.value())
    if error:
        send_dead_letter(
            producer, message.value(), error, message.topic(), message.partition(), message.offset()
        )
        return
    assert body is not None
    data: dict[str, Any] = body["data"]
    occurred = parse_instant(body["occurred_at"])
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                INSERT_POSITION,
                (
                    uuid.UUID(body["event_id"]),
                    data["vehicle_id"],
                    data["route_id"],
                    data["lat"],
                    data["lon"],
                    data["speed_kph"],
                    occurred,
                    data["lon"],
                    data["lat"],
                ),
            )
            cur.execute(
                UPSERT_LATEST,
                (
                    data["vehicle_id"],
                    data["route_id"],
                    data["lat"],
                    data["lon"],
                    data["speed_kph"],
                    occurred,
                ),
            )


def run() -> None:
    consume_forever("location-writer", ["mobility.vehicle-location.v1"], handle)


if __name__ == "__main__":
    run()