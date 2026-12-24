"""Apply passenger deltas to the current occupancy, with an idempotency log.

Snapshots overwrite, deltas add. A message processed twice is ignored by the
processed_events primary key, so a redelivery cannot double-count a boarding.
"""

from __future__ import annotations

import uuid
from typing import Any

from confluent_kafka import Message

from app.db import transaction
from consumers.common import consume_forever, parse_raw, send_dead_letter

CLAIM = """
INSERT INTO processed_events (consumer, event_id) VALUES ('occupancy-processor', %s)
ON CONFLICT DO NOTHING
RETURNING event_id
"""

UPSERT_SNAPSHOT = """
INSERT INTO vehicle_occupancy_current (vehicle_id, passenger_count, capacity, updated_at, last_event_id)
VALUES (%s, %s, %s, now(), %s)
ON CONFLICT (vehicle_id) DO UPDATE SET
    passenger_count = EXCLUDED.passenger_count,
    capacity = EXCLUDED.capacity,
    updated_at = EXCLUDED.updated_at,
    last_event_id = EXCLUDED.last_event_id
"""

ADD_DELTA = """
INSERT INTO vehicle_occupancy_current (vehicle_id, passenger_count, capacity, updated_at, last_event_id)
VALUES (%s, %s, %s, now(), %s)
ON CONFLICT (vehicle_id) DO UPDATE SET
    passenger_count = GREATEST(0, vehicle_occupancy_current.passenger_count + EXCLUDED.passenger_count),
    capacity = EXCLUDED.capacity,
    updated_at = EXCLUDED.updated_at,
    last_event_id = EXCLUDED.last_event_id
"""


def handle(message: Message, producer) -> None:
    body, error = parse_raw(message.value())
    if error:
        send_dead_letter(
            producer, message.value(), error, message.topic(), message.partition(), message.offset()
        )
        return
    assert body is not None
    data: dict[str, Any] = body["data"]
    event_id = uuid.UUID(body["event_id"])
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(CLAIM, (event_id,))
            if cur.fetchone() is None:
                return
            if data["mode"] == "snapshot":
                cur.execute(
                    UPSERT_SNAPSHOT,
                    (data["vehicle_id"], data["count"], data["capacity"], event_id),
                )
            else:
                cur.execute(
                    ADD_DELTA,
                    (data["vehicle_id"], data["delta"], data["capacity"], event_id),
                )


def run() -> None:
    consume_forever("occupancy-processor", ["mobility.passenger-count.v1"], handle)


if __name__ == "__main__":
    run()