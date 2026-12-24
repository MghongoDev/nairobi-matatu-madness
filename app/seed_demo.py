"""Backfill synthetic history into Kafka so a fresh stack has data immediately.

Produces location events for the fleet over N minutes, ending with a snapshot per
vehicle so occupancy is populated. Consumers process it like any other event,
which also proves the replay path works.
"""

from __future__ import annotations

import argparse
import random
import uuid
from datetime import datetime, timedelta, timezone

from confluent_kafka import Producer

from app.config import settings
from simulators.simulator import load_routes

VEHICLES_PER_ROUTE = 10


def build_events(vehicles: list[tuple[str, object]], minutes: int, tick: float) -> list[dict]:
    """Return events oldest-first across the requested window."""
    routes = {route.spec["id"]: route for route in load_routes()}
    now = datetime.now(timezone.utc)
    events = []
    steps = int(minutes * 60 / tick)
    for step in range(steps, -1, -1):
        occurred = now - timedelta(seconds=step * tick)
        for vehicle_id, route_id in vehicles:
            route = routes[route_id]
            distance = (step * tick * 12 / 3600 * route.length_m) % route.length_m
            lat, lon = route.point_at_distance(distance)
            events.append(
                {
                    "event_id": str(uuid.uuid4()),
                    "event_type": "vehicle.location.v1",
                    "occurred_at": occurred.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                    "producer": "seed-demo",
                    "schema_version": "1",
                    "data": {
                        "vehicle_id": vehicle_id,
                        "route_id": route_id,
                        "lat": round(lat, 6),
                        "lon": round(lon, 6),
                        "speed_kph": 18,
                    },
                }
            )
    for vehicle_id, route_id in vehicles:
        events.append(
            {
                "event_id": str(uuid.uuid4()),
                "event_type": "passenger.count.v1",
                "occurred_at": now.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "producer": "seed-demo",
                "schema_version": "1",
                "data": {
                    "vehicle_id": vehicle_id,
                    "mode": "snapshot",
                    "count": random.randint(0, 8),
                    "capacity": routes[route_id].spec["capacity"],
                },
            }
        )
    return events


def run(minutes: int, tick: float) -> None:
    routes = load_routes()
    vehicles = [
        (f"veh-{index:03d}", route.spec["id"])
        for index, route in enumerate(
            [route for route in routes for _ in range(VEHICLES_PER_ROUTE)], start=1
        )
    ]
    events = build_events(vehicles, minutes, tick)
    producer = Producer(
        {
            "bootstrap.servers": settings.kafka_bootstrap,
            "acks": "all",
            "linger.ms": 20,
        }
    )
    for event in events:
        producer.produce(
            "mobility.vehicle-location.v1" if event["event_type"] == "vehicle.location.v1" else "mobility.passenger-count.v1",
            key=event["data"]["vehicle_id"],
            value=__import__("json").dumps(event).encode(),
        )
    producer.flush(30)
    print(f"seeded {len(events)} events across {len(vehicles)} vehicles ({minutes} minutes)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill synthetic events")
    parser.add_argument("--minutes", type=int, default=30)
    parser.add_argument("--tick", type=float, default=5.0)
    args = parser.parse_args()
    run(args.minutes, args.tick)


if __name__ == "__main__":
    main()