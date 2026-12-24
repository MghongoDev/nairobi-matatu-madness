"""Pure tests for rule boundaries, schema validation and route offsets.

No database or Kafka is needed; these run against the repo and the real
contract schemas so a change to a threshold or a payload shape fails fast.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError
from shapely.geometry import LineString, Point

from app.events import build_envelope
from app.schemas import Envelope
from app.validator import parse_envelope, validate_payload
from consumers.rules import (
    OFF_ROUTE_METRES,
    fare_outside_band,
    impossible_speed,
    is_stale,
    off_route,
    over_capacity,
)
from simulators.simulator import load_routes

ROOT = Path(__file__).resolve().parents[1]

GOOD_LOCATION = {
    "vehicle_id": "veh-001",
    "route_id": "route-1",
    "lat": -1.28,
    "lon": 36.82,
    "speed_kph": 30,
}


def _route(route_id: str):
    for route in load_routes(str(ROOT / "config/routes.json")):
        if route.spec["id"] == route_id:
            return route
    raise AssertionError(f"route {route_id} not found in config/routes.json")


def test_off_route_boundary() -> None:
    assert not off_route(0)
    assert not off_route(OFF_ROUTE_METRES)
    assert off_route(OFF_ROUTE_METRES + 1)


def test_over_capacity_boundary() -> None:
    assert not over_capacity(14, 14)
    assert over_capacity(15, 14)


def test_speed_and_fare_boundaries() -> None:
    assert not impossible_speed(120)
    assert impossible_speed(120.1)
    assert not fare_outside_band(60, 50, 100)
    assert fare_outside_band(101, 50, 100)
    assert fare_outside_band(49, 50, 100)


def test_stale_boundary() -> None:
    now = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
    assert not is_stale(now - timedelta(seconds=59), now)
    assert is_stale(now - timedelta(seconds=61), now)


def test_location_payload_validation() -> None:
    assert validate_payload("vehicle.location.v1", GOOD_LOCATION) is None
    bad = {**GOOD_LOCATION, "lat": 999}
    assert validate_payload("vehicle.location.v1", bad) is not None


def test_envelope_validation_accepts_and_rejects() -> None:
    envelope = build_envelope("vehicle.location.v1", GOOD_LOCATION, "test")
    assert parse_envelope(envelope)[0] is not None
    bad_envelope = {**envelope, "data": {**GOOD_LOCATION, "lat": 999}}
    # The envelope shape is still valid; the payload schema rejects the coordinate.
    assert parse_envelope(bad_envelope)[0] is not None
    assert validate_payload("vehicle.location.v1", bad_envelope["data"]) is not None


def test_off_route_offset_is_perpendicular() -> None:
    route = _route("route-1")
    lat, lon = route.point_at_distance(route.length_m / 2, 300)
    line = LineString(route.coords)
    metres = Point(lon, lat).distance(line) * 111_320
    assert 150 < metres < 500, f"expected a perpendicular offset near 300m, got {metres:.1f}m"


def test_geojson_seed_matches_the_default_catalog() -> None:
    from app.load_routes import _route_dicts_from_source, routes_from_geojson, routes_from_json

    catalog = routes_from_json(ROOT / "config/routes.json")
    seed = routes_from_geojson(ROOT / "db/seeds/routes.geojson")
    assert len(seed) == 3
    assert [r["id"] for r in seed] == [r["id"] for r in catalog]
    assert [r["geometry"] for r in seed] == [r["geometry"] for r in catalog]
    assert [r["stops"] for r in seed] == [r["stops"] for r in catalog]
    assert [r["segments"] for r in seed] == [r["segments"] for r in catalog]
    assert all(r["note"] == "illustrative, not a real route" for r in seed)
    assert _route_dicts_from_source(ROOT / "config/routes.json") == catalog
    assert _route_dicts_from_source(ROOT / "db/seeds/routes.geojson") == seed


def test_envelope_model_rejects_internal_anomaly_type() -> None:
    envelope = build_envelope(
        "mobility.anomaly.v1",
        {"alert_id": "00000000-0000-0000-0000-000000000000"},
        "test",
    )
    with pytest.raises(ValidationError):
        Envelope.model_validate(envelope)