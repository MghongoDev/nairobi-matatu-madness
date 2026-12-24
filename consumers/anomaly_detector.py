"""Anomaly rules applied to live events, plus the periodic stale sweep.

The detector consumes all three event topics. Each rule produces one alert with
the triggering event_id and the evidence a reviewer would ask for. Alerts go to
mobility.anomalies.v1; the alert-writer persists them.
"""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from confluent_kafka import Message, Producer

from app import scenarios
from app.config import settings
from app.events import build_envelope
from app.db import fetch_all, fetch_one
from consumers.common import consume_forever, parse_raw, send_dead_letter
from consumers.rules import (
    IMPOSSIBLE_SPEED_KPH,
    OFF_ROUTE_METRES,
    STALE_SECONDS,
    fare_outside_band,
    impossible_speed,
    is_stale,
    off_route,
    over_capacity,
)

ANOMALIES_TOPIC = "mobility.anomalies.v1"
CATALOG_TTL_S = 60
STALE_TICK_S = 30

_catalog: dict[str, dict[str, Any]] = {}
_catalog_loaded = 0.0
_last_stale_check = 0.0


def _alert(
    trigger_id: str,
    alert_type: str,
    severity: str,
    vehicle_id: str,
    route_id: str | None,
    evidence: dict[str, Any],
) -> dict[str, Any]:
    return {
        "alert_id": str(uuid.uuid4()),
        "event_id": trigger_id,
        "alert_type": alert_type,
        "severity": severity,
        "vehicle_id": vehicle_id,
        "route_id": route_id,
        "evidence": evidence,
        "detected_at": datetime.now(timezone.utc).isoformat(),
    }


def _publish(producer: Producer, alert: dict[str, Any]) -> None:
    envelope = build_envelope("mobility.anomaly.v1", alert, "anomaly-detector")
    producer.produce(
        ANOMALIES_TOPIC,
        key=alert["vehicle_id"],
        value=json.dumps(envelope).encode(),
    )
    producer.flush(2)


def _catalog_refresh(force: bool = False) -> None:
    """Load route capacities and fare bands; they change rarely."""
    global _catalog, _catalog_loaded
    now = time.monotonic()
    if not force and _catalog and now - _catalog_loaded < CATALOG_TTL_S:
        return
    _catalog = {
        row["id"]: row
        for row in fetch_all(
            "SELECT id, capacity, fare_min, fare_max FROM routes"
        )
    }
    _catalog_loaded = now


def _capacity(vehicle_id: str, route_id: str) -> int:
    state = scenarios.current_state()
    if state.get("overload_vehicle") == vehicle_id:
        return 1
    route = _catalog.get(route_id)
    return int(route["capacity"]) if route else 0


def _nearest_distance(lat: float, lon: float) -> float:
    """Metres from the point to the nearest route line, in PostGIS."""
    row = fetch_one(
        """
        SELECT MIN(ST_Distance(
            ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
            geom::geography
        )) AS metres
        FROM routes
        """,
        (lon, lat),
    )
    return float(row["metres"]) if row and row["metres"] is not None else 0.0


def _check_location(data: dict[str, Any], trigger_id: str) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    vehicle_id = data["vehicle_id"]
    route_id = data["route_id"]
    if impossible_speed(data["speed_kph"]):
        alerts.append(
            _alert(
                trigger_id, "impossible_speed", "critical", vehicle_id, route_id,
                {"speed_kph": data["speed_kph"], "limit_kph": IMPOSSIBLE_SPEED_KPH},
            )
        )
    distance = _nearest_distance(data["lat"], data["lon"])
    if off_route(distance):
        alerts.append(
            _alert(
                trigger_id, "off_route", "warning", vehicle_id, route_id,
                {"distance_metres": round(distance, 1), "limit_metres": OFF_ROUTE_METRES},
            )
        )
    occupancy = fetch_one(
        "SELECT passenger_count FROM vehicle_occupancy_current WHERE vehicle_id = %s",
        (vehicle_id,),
    )
    capacity = _capacity(vehicle_id, route_id)
    count = int(occupancy["passenger_count"]) if occupancy else 0
    if over_capacity(count, capacity):
        alerts.append(
            _alert(
                trigger_id, "over_capacity", "warning", vehicle_id, route_id,
                {"passenger_count": count, "capacity": capacity},
            )
        )
    return alerts


def _check_passenger(data: dict[str, Any], trigger_id: str) -> list[dict[str, Any]]:
    vehicle_id = data["vehicle_id"]
    occupancy = fetch_one(
        "SELECT vehicle_id, passenger_count, capacity FROM vehicle_occupancy_current "
        "WHERE vehicle_id = %s",
        (vehicle_id,),
    )
    current = int(occupancy["passenger_count"]) if occupancy else 0
    if data["mode"] == "snapshot":
        count, capacity = int(data["count"]), int(data["capacity"])
    else:
        capacity = int(data["capacity"])
        route = fetch_one("SELECT route_id FROM vehicle_latest WHERE vehicle_id = %s", (vehicle_id,))
        if route is None:
            return []
        capacity = _capacity(vehicle_id, route["route_id"])
        count = current + int(data["delta"])
    if over_capacity(count, capacity):
        return [
            _alert(
                trigger_id, "over_capacity", "warning", vehicle_id, None,
                {"passenger_count": count, "capacity": capacity, "mode": data["mode"]},
            )
        ]
    return []


def _check_trip(data: dict[str, Any], trigger_id: str) -> list[dict[str, Any]]:
    if data["event_type"] != "boarding":
        return []
    route = _catalog.get(data["route_id"])
    if route is None:
        return []
    fare = float(data["fare_kes"])
    if fare_outside_band(fare, float(route["fare_min"]), float(route["fare_max"])):
        return [
            _alert(
                trigger_id, "implausible_fare", "info", data["vehicle_id"], data["route_id"],
                {"fare_kes": fare, "fare_min": float(route["fare_min"]), "fare_max": float(route["fare_max"])},
            )
        ]
    return []


def _handle(message: Message, producer: Producer) -> None:
    body, error = parse_raw(message.value())
    if error:
        send_dead_letter(
            producer, message.value(), error, message.topic(), message.partition(), message.offset()
        )
        return
    assert body is not None
    _catalog_refresh()
    data = body["data"]
    if body["event_type"] == "vehicle.location.v1":
        alerts = _check_location(data, body["event_id"])
    elif body["event_type"] == "passenger.count.v1":
        alerts = _check_passenger(data, body["event_id"])
    else:
        alerts = _check_trip(data, body["event_id"])
    for alert in alerts:
        _publish(producer, alert)


def _check_stale(producer: Producer) -> None:
    """One alert per stale vehicle per minute, keyed by a stable id."""
    global _last_stale_check
    now = time.monotonic()
    if now - _last_stale_check < STALE_TICK_S:
        return
    _last_stale_check = now
    rows = fetch_all(
        "SELECT vehicle_id, route_id, occurred_at FROM vehicle_latest "
        f"WHERE occurred_at < NOW() - INTERVAL '{STALE_SECONDS} seconds'"
    )
    for row in rows:
        bucket = int(row["occurred_at"].timestamp() // 60)
        alert_id = uuid.uuid5(uuid.NAMESPACE_URL, f"stale:{row['vehicle_id']}:{bucket}")
        _publish(
            producer,
            _alert(
                str(alert_id),
                "stale_location",
                "critical",
                row["vehicle_id"],
                row["route_id"],
                {"last_seen": row["occurred_at"].isoformat(), "limit_seconds": STALE_SECONDS},
            ),
        )


def run() -> None:
    producer = Producer(
        {
            "bootstrap.servers": settings.kafka_bootstrap,
            "acks": "all",
        }
    )

    def tick() -> None:
        _check_stale(producer)

    consume_forever(
        "anomaly-detector",
        ["mobility.vehicle-location.v1", "mobility.passenger-count.v1", "mobility.trip-events.v1"],
        _handle,
        on_tick=tick,
    )


if __name__ == "__main__":
    run()