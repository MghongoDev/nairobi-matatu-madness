"""Load the route catalog from config/routes.json into the routes table.

Idempotent: re-running updates the routes in place. The geometry comes from the
same file the simulators read, so the map, the anomaly rule and the movement
cannot drift apart.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config import settings
from app.db import transaction


def load_routes(path: Path | None = None) -> int:
    """Upsert every route in the catalog and return the count."""
    catalog = json.loads((path or settings.routes_config).read_text())
    with transaction() as conn:
        with conn.cursor() as cur:
            for route in catalog["routes"]:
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
    return len(catalog["routes"])


if __name__ == "__main__":
    print(f"loaded {load_routes()} routes")