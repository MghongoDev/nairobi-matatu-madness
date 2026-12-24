"""Load routes from config/routes.json or a GeoJSON seed into the routes table.

Implements #11. The catalog remains the default source; the GeoJSON seed is an
alternative for new clones. The seed geometry matches the catalog, so the map,
the anomaly rule and the movement cannot drift.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from app.config import settings
from app.db import transaction

REQUIRED_ROUTE_FIELDS = (
    "id",
    "name",
    "color",
    "free_flow_kph",
    "capacity",
    "fare_min",
    "fare_max",
    "geometry",
)


def routes_from_json(path: str | Path) -> list[dict[str, Any]]:
    """Return the route list from a route catalog JSON file."""
    return _routes_from_catalog_payload(json.loads(Path(path).read_text()))


def _routes_from_catalog_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return payload["routes"]


def _routes_from_geojson_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    routes = []
    for feature in payload["features"]:
        geometry = feature["geometry"]
        if geometry["type"] != "LineString":
            route_id = feature["properties"].get("id", "unknown")
            raise ValueError(f"route {route_id} is not a LineString")
        route = dict(feature["properties"])
        route["geometry"] = geometry
        routes.append(route)
    return routes


def routes_from_geojson(path: str | Path) -> list[dict[str, Any]]:
    """Return the route list from a GeoJSON FeatureCollection of LineStrings."""
    return _routes_from_geojson_payload(json.loads(Path(path).read_text()))


def _route_dicts_from_source(path: str | Path) -> list[dict[str, Any]]:
    """Return routes from either a catalog or a GeoJSON seed."""
    payload = json.loads(Path(path).read_text())
    if payload.get("type") == "FeatureCollection":
        return _routes_from_geojson_payload(payload)
    return _routes_from_catalog_payload(payload)


def _validate_route(route: dict[str, Any]) -> None:
    missing = [field for field in REQUIRED_ROUTE_FIELDS if field not in route]
    if missing:
        route_id = route.get("id", "<unknown>")
        raise ValueError(f"route {route_id} is missing required fields: {', '.join(missing)}")


def load_routes(path: str | Path | None = None) -> int:
    """Upsert every route from a catalog or GeoJSON seed and return the count."""
    source = Path(path or settings.routes_config)
    routes = _route_dicts_from_source(source)
    for route in routes:
        _validate_route(route)
    with transaction() as conn:
        with conn.cursor() as cur:
            for route in routes:
                cur.execute(
                    """
                    INSERT INTO routes (
                        id, name, color, free_flow_kph, capacity, fare_min, fare_max, geom, stops
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s,
                              ST_GeomFromGeoJSON(%s)::geometry(LineString,4326), %s::jsonb)
                    ON CONFLICT (id) DO UPDATE SET
                        name = EXCLUDED.name,
                        color = EXCLUDED.color,
                        free_flow_kph = EXCLUDED.free_flow_kph,
                        capacity = EXCLUDED.capacity,
                        fare_min = EXCLUDED.fare_min,
                        fare_max = EXCLUDED.fare_max,
                        geom = EXCLUDED.geom,
                        stops = EXCLUDED.stops
                    """,
                    (
                        route["id"],
                        route["name"],
                        route["color"],
                        route["free_flow_kph"],
                        route["capacity"],
                        route["fare_min"],
                        route["fare_max"],
                        json.dumps(route["geometry"]),
                        json.dumps(route.get("stops", [])),
                    ),
                )
    return len(routes)


def main() -> None:
    parser = argparse.ArgumentParser(description="Load routes into the database.")
    parser.add_argument(
        "path",
        nargs="?",
        default=settings.routes_config,
        help="Route catalog JSON or GeoJSON seed (default: config/routes.json)",
    )
    args = parser.parse_args()
    print(f"loaded {load_routes(args.path)} routes")


if __name__ == "__main__":
    main()