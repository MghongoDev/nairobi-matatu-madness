"""Simulate Nairobi matatus: movement, boardings, fares and congestion.

One process, three tasks per tick: vehicles advance along their routes, the
passenger task books and releases seats with a fare, and the traffic task sets
congestion per segment. Everything goes to the ingress in one batched request,
so the producers never touch Kafka directly and invalid-event handling stays in
one place.

All values are synthetic. Routes are illustrative, not real ones.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from typing import Any

from app import scenarios
from app.config import settings
from app.events import build_envelope

VEHICLES_PER_ROUTE = 10
FARE_NOISE = 0.15


def haversine_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance in metres for (lon, lat) pairs."""
    lon1, lat1 = math.radians(a[0]), math.radians(a[1])
    lon2, lat2 = math.radians(b[0]), math.radians(b[1])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


class Route:
    """A route line with cumulative lengths and the congestion segments."""

    def __init__(self, spec: dict[str, Any]) -> None:
        self.spec = spec
        self.coords: list[tuple[float, float]] = [
            (float(point["lon"]), float(point["lat"])) for point in _line_points(spec["geometry"])
        ]
        self.cumulative = [0.0]
        for start, end in zip(self.coords, self.coords[1:]):
            self.cumulative.append(self.cumulative[-1] + haversine_m(start, end))
        self.length_m = self.cumulative[-1]
        self.segments = spec["segments"]

    def point_at_distance(self, distance_m: float, offset_m: float = 0.0) -> tuple[float, float]:
        """(lat, lon) at a distance along the line, optionally offset perpendicular."""
        target = min(max(distance_m, 0.0), self.length_m)
        for index, (start, end) in enumerate(zip(self.cumulative, self.cumulative[1:])):
            if target <= end or index == len(self.cumulative) - 2:
                span = end - start
                ratio = 0.0 if span == 0 else (target - start) / span
                lon = lerp(self.coords[index][0], self.coords[index + 1][0], ratio)
                lat = lerp(self.coords[index][1], self.coords[index + 1][1], ratio)
                if offset_m:
                    lat, lon = self._offset(lat, lon, index, offset_m)
                return lat, lon
        return self.coords[-1][1], self.coords[-1][0]

    def _offset(self, lat: float, lon: float, index: int, metres: float) -> tuple[float, float]:
        """Shift a point perpendicular to the local leg, in metres."""
        lon2, lat2 = self.coords[min(index + 1, len(self.coords) - 1)]
        mean_lat = math.radians((lat + lat2) / 2)
        dx = (lon2 - lon) * math.cos(mean_lat)
        dy = lat2 - lat
        bearing = math.atan2(dx, dy) if (dx or dy) else 0.0
        east = -math.sin(bearing) * metres
        north = math.cos(bearing) * metres
        new_lat = lat + north / 111320
        new_lon = lon + east / (111320 * math.cos(math.radians(new_lat)))
        return new_lat, new_lon

    def segment_for(self, fraction: float) -> str:
        for segment in self.segments:
            start, end = segment["fraction"]
            if start <= fraction <= end:
                return segment["id"]
        return self.segments[-1]["id"]


def _line_points(geometry: dict[str, Any]) -> list[dict[str, float]]:
    """GeoJSON LineString coordinates are [lon, lat]; the catalog uses the same order."""
    return [{"lon": pair[0], "lat": pair[1]} for pair in geometry["coordinates"]]


class Vehicle:
    def __init__(self, vehicle_id: str, route: Route, rng: random.Random) -> None:
        self.vehicle_id = vehicle_id
        self.route = route
        self.distance_m = rng.uniform(0, route.length_m)
        self.speed_kph = rng.uniform(8, route.spec["free_flow_kph"])
        self.congestion = 0.0


def load_routes(path: str | None = None) -> list[Route]:
    import json
    from pathlib import Path

    source = Path(path or settings.routes_config)
    catalog = json.loads(source.read_text())
    return [Route(spec) for spec in catalog["routes"]]


def location_events(vehicles: list[Vehicle], dt_seconds: float, state: dict[str, Any],
                    off_route_vehicle: str | None) -> list[dict[str, Any]]:
    """Advance every vehicle and emit one location event each."""
    events = []
    jam = bool(state.get("jam_until"))
    for vehicle in vehicles:
        congestion = 0.95 if jam else vehicle.congestion
        speed = max(
            2.0,
            vehicle.route.spec["free_flow_kph"] * (1 - 0.7 * congestion) * random.uniform(0.85, 1.15),
        )
        vehicle.speed_kph = speed
        vehicle.distance_m = (vehicle.distance_m + speed * dt_seconds / 3600) % vehicle.route.length_m
        lat, lon = vehicle.route.point_at_distance(
            vehicle.distance_m,
            300 if vehicle.vehicle_id == off_route_vehicle else 0.0,
        )
        events.append(
            build_envelope(
                "vehicle.location.v1",
                {
                    "vehicle_id": vehicle.vehicle_id,
                    "route_id": vehicle.route.spec["id"],
                    "lat": round(lat, 6),
                    "lon": round(lon, 6),
                    "speed_kph": round(speed, 2),
                },
                "vehicle-simulator",
            )
        )
        vehicle.congestion = congestion
    return events


def passenger_events(
    vehicles: list[Vehicle],
    counts: dict[str, int],
    state: dict[str, Any],
    rng: random.Random,
) -> list[dict[str, Any]]:
    """One boarding or alighting per tick, plus fares and trip ids."""
    events = []
    overload = state.get("overload_vehicle")
    targets = [overload] if overload else [rng.choice(vehicles).vehicle_id]
    vehicle_id = rng.choice(targets)
    vehicle = next(v for v in vehicles if v.vehicle_id == vehicle_id)
    capacity = 1 if overload else vehicle.route.spec["capacity"]
    count = counts.get(vehicle_id, 0)
    boarding = count < capacity or overload == vehicle_id
    if rng.random() < 0.35 and count > 0:
        boarding = False
    delta = 1 if boarding else -1
    counts[vehicle_id] = max(0, min(capacity if not overload else capacity + 4, count + delta))
    fare = 0.0
    if boarding:
        low = vehicle.route.spec["fare_min"]
        high = vehicle.route.spec["fare_max"]
        fare = rng.uniform(low, high)
        if state.get("fare_spike_until"):
            fare = max(high + 20, round(fare * 2.5, 2))
        else:
            fare = min(max(round(fare * (1 + rng.uniform(-FARE_NOISE, FARE_NOISE)), 2), low), high)
        trip_id = "trp-" + uuid.uuid4().hex[:8]
        events.append(
            build_envelope(
                "trip.event.v1",
                {
                    "trip_id": trip_id,
                    "vehicle_id": vehicle_id,
                    "route_id": vehicle.route.spec["id"],
                    "event_type": "boarding",
                    "fare_kes": fare,
                },
                "passenger-simulator",
            )
        )
    events.append(
        build_envelope(
            "passenger.count.v1",
            {
                "vehicle_id": vehicle_id,
                "mode": "delta",
                "delta": delta,
                "capacity": capacity,
            },
            "passenger-simulator",
        )
    )
    return events


def traffic_events(routes: list[Route], state: dict[str, Any]) -> list[dict[str, Any]]:
    """Congestion for every segment, or a jam across all of them."""
    jam = bool(state.get("jam_until"))
    events = []
    for route in routes:
        for segment in route.spec["segments"]:
            congestion = 0.95 if jam else max(0.05, min(0.85, random.gauss(0.28, 0.12)))
            events.append(
                build_envelope(
                    "traffic.condition.v1",
                    {"route_segment_id": segment["id"], "congestion": round(congestion, 3)},
                    "traffic-simulator",
                )
            )
    return events


def snapshot_events(vehicles: list[Vehicle], counts: dict[str, int]) -> list[dict[str, Any]]:
    """Full counts every five minutes, so the processor can detect drift."""
    events = []
    for vehicle in vehicles:
        events.append(
            build_envelope(
                "passenger.count.v1",
                {
                    "vehicle_id": vehicle.vehicle_id,
                    "mode": "snapshot",
                    "count": counts.get(vehicle.vehicle_id, 0),
                    "capacity": vehicle.route.spec["capacity"],
                },
                "passenger-simulator",
            )
        )
    return events


def post_batch(base_url: str, events: list[dict[str, Any]], timeout: float = 5.0) -> None:
    """POST one batch, retrying with backoff. Never swallow a failed batch."""
    body = json.dumps({"events": events}).encode()
    headers = {"Content-Type": "application/json"}
    origin_verify = os.environ.get("ORIGIN_VERIFY", "")
    if origin_verify:
        headers["X-Origin-Verify"] = origin_verify
    last_error: Exception | None = None
    for attempt in range(5):
        request = urllib.request.Request(
            base_url + "/ingest/events",
            data=body,
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                if response.status >= 300:
                    last_error = RuntimeError(f"ingest returned {response.status}")
                else:
                    return
        except urllib.error.URLError as exc:
            last_error = exc
        time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"ingest unreachable: {last_error}")


def wait_for_api(base_url: str, timeout_s: float = 60.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(base_url + "/api/health", timeout=2) as response:
                if response.status == 200:
                    return
        except urllib.error.URLError:
            pass
        time.sleep(2)
    raise RuntimeError("API did not become ready")


def run(seed: int, tick: float, base_url: str, vehicle_count: int) -> None:
    rng = random.Random(seed)
    routes = load_routes()
    vehicles: list[Vehicle] = []
    index = 1
    for route in routes:
        for _ in range(VEHICLES_PER_ROUTE):
            vehicles.append(Vehicle(f"veh-{index:03d}", route, rng))
            index += 1
    vehicles = vehicles[:vehicle_count]
    while len(vehicles) < vehicle_count:
        vehicles.append(Vehicle(f"veh-{len(vehicles) + 1:03d}", routes[0], rng))
    counts = {vehicle.vehicle_id: rng.randint(0, 3) for vehicle in vehicles}
    print(f"simulator: {len(vehicles)} vehicles on {len(routes)} routes, tick={tick}s", flush=True)

    wait_for_api(base_url)
    next_snapshot = time.monotonic() + 300
    while True:
        started = time.monotonic()
        state = scenarios.current_state()
        off_route = state.get("off_route_vehicle") if state.get("off_route_until") else None
        events = location_events(vehicles, tick, state, off_route)
        events.extend(passenger_events(vehicles, counts, state, rng))
        events.extend(traffic_events(routes, state))
        if time.monotonic() >= next_snapshot:
            events.extend(snapshot_events(vehicles, counts))
            next_snapshot = time.monotonic() + 300
        if events:
            post_batch(base_url, events)
        elapsed = time.monotonic() - started
        time.sleep(max(0.0, tick - elapsed))


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate matatus and post events to the API")
    parser.add_argument("--seed", type=int, default=int(os.environ.get("SIM_SEED", "7")))
    parser.add_argument("--tick", type=float, default=float(os.environ.get("SIM_TICK_SECONDS", "5")))
    parser.add_argument("--base-url", default=settings.api_base_url)
    parser.add_argument("--vehicles", type=int, default=30)
    args = parser.parse_args()
    run(args.seed, args.tick, args.base_url.rstrip("/"), args.vehicles)


if __name__ == "__main__":
    main()