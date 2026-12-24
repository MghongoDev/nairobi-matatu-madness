"""Store alerts. The triggering event_id is unique, so a replay adds nothing."""

from __future__ import annotations

import json
import uuid
from typing import Any

from confluent_kafka import Message

from app.db import transaction
from consumers.common import consume_forever, parse_raw, send_dead_letter

INSERT_ALERT = """
INSERT INTO mobility_alerts (event_id, alert_type, severity, vehicle_id, route_id, evidence, detected_at)
VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s)
ON CONFLICT (event_id) DO NOTHING
"""


def handle(message: Message, producer) -> None:
    try:
        body = json.loads(message.value())
    except (json.JSONDecodeError, TypeError) as exc:
        send_dead_letter(
            producer, message.value(), f"invalid JSON: {exc}", message.topic(), message.partition(), message.offset()
        )
        return
    # Alerts are internal envelopes; validate the fields the writer needs instead
    # of reusing the ingress registry, which does not carry this event type.
    alert = body.get("data", body) if isinstance(body, dict) else {}
    required = ("event_id", "alert_type", "severity", "detected_at", "evidence")
    if not isinstance(alert, dict) or any(field not in alert for field in required):
        send_dead_letter(
            producer, message.value(), "alert is missing required fields", message.topic(), message.partition(), message.offset()
        )
        return
    try:
        event_id = uuid.UUID(str(alert["event_id"]))
    except ValueError:
        send_dead_letter(
            producer, message.value(), "alert event_id is not a UUID", message.topic(), message.partition(), message.offset()
        )
        return
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                INSERT_ALERT,
                (
                    event_id,
                    alert["alert_type"],
                    alert["severity"],
                    alert.get("vehicle_id"),
                    alert.get("route_id"),
                    json.dumps(alert.get("evidence", {})),
                    alert["detected_at"],
                ),
            )


def run() -> None:
    consume_forever("alert-writer", ["mobility.anomalies.v1"], handle)


if __name__ == "__main__":
    run()