"""The read API and the ingress.

Every read endpoint is cacheable for three seconds; the dashboard polls, so a
shared cache absorbs most of the load. The ingest endpoint is not cached.
"""

from __future__ import annotations

import hmac
import threading
import time
import urllib.request
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any

from confluent_kafka.admin import AdminClient
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import ingest, scenarios
from app.config import settings
from app.db import fetch_all, fetch_one, transaction
from app.log import configure, event
from app.retention import prune_vehicle_positions
from app.schemas import IngestRequest

configure()

RETENTION_INTERVAL_SECONDS = 24 * 60 * 60


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop = threading.Event()

    def retention_loop() -> None:
        while not stop.is_set():
            try:
                deleted = prune_vehicle_positions()
                if deleted:
                    event("retention.prune", deleted=deleted)
            except Exception:
                event("retention.prune.failed")
            stop.wait(RETENTION_INTERVAL_SECONDS)

    thread = threading.Thread(target=retention_loop, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=5)


app = FastAPI(
    title="Nairobi Matatu Madness API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

KAFKA_LAG_CACHE: tuple[float, dict[str, int]] = (0.0, {})


@app.middleware("http")
async def verify_origin(request: Request, call_next):
    """Refuse direct-to-instance traffic when CloudFront's secret header is set."""
    if settings.origin_verify and request.url.path.startswith(("/api/", "/ingest/")):
        if request.url.path == "/api/health":
            # Liveness is probeable by the simulator and the container healthcheck
            # without the secret header; the data routes still require it.
            return await call_next(request)
        client = request.client.host if request.client else ""
        if client in {"127.0.0.1", "::1"}:
            return await call_next(request)
        supplied = request.headers.get("x-origin-verify", "")
        if not hmac.compare_digest(supplied, settings.origin_verify):
            return JSONResponse({"detail": "forbidden origin"}, status_code=403)
    return await call_next(request)


@app.middleware("http")
async def cache_read_endpoints(request: Request, call_next):
    """Send a three-second Cache-Control on successful GET /api/ responses."""
    response = await call_next(request)
    if request.method == "GET" and request.url.path.startswith("/api/") and response.status_code == 200:
        response.headers["Cache-Control"] = "public, max-age=3"
    return response


@app.get("/api/health")
def health() -> dict[str, str]:
    """Liveness: the database is the only dependency worth failing on here."""
    from app.db import transaction

    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
    return {"status": "ok"}


@app.post("/ingest/events")
def ingest_endpoint(payload: IngestRequest) -> dict[str, Any]:
    """Accept a batch, validate each event, produce it or dead-letter it."""
    results = ingest.producer.publish_many(payload.events)
    rejected = [r for r in results if r.status == "rejected"]
    if rejected:
        ingest.record_rejected(rejected, payload.events)
    accepted = sum(1 for r in results if r.status == "accepted")
    event(
        "ingest.request",
        accepted=accepted,
        rejected=len(rejected),
        total=len(payload.events),
    )
    return {
        "accepted": accepted,
        "rejected": len(rejected),
        "results": [
            {
                "index": r.index,
                "event_id": r.event_id,
                "status": r.status,
                "topic": r.topic,
                "partition": r.partition,
                "offset": r.offset,
                "error": r.error,
            }
            for r in results
        ],
    }


@app.get("/api/vehicles/latest")
def vehicles_latest() -> list[dict[str, Any]]:
    """One row per vehicle: position, occupancy and capacity."""
    rows = fetch_all(
        """
        SELECT v.vehicle_id, v.route_id, r.name AS route_name, r.color, r.capacity,
               v.lat, v.lon, v.speed_kph, v.occurred_at,
               COALESCE(o.passenger_count, 0) AS passenger_count,
               ROUND(COALESCE(o.passenger_count, 0)::numeric / NULLIF(r.capacity, 0), 3)
                   AS occupancy_ratio
        FROM vehicle_latest v
        JOIN routes r ON r.id = v.route_id
        LEFT JOIN vehicle_occupancy_current o ON o.vehicle_id = v.vehicle_id
        ORDER BY v.vehicle_id
        """
    )
    return [_public_vehicle(row) for row in rows]


def _public_vehicle(row: dict[str, Any]) -> dict[str, Any]:
    """Shape a DB row for the browser and drop nothing the map needs."""
    return {
        "vehicle_id": row["vehicle_id"],
        "route_id": row["route_id"],
        "route_name": row["route_name"],
        "color": row["color"],
        "lat": row["lat"],
        "lon": row["lon"],
        "speed_kph": float(row["speed_kph"] or 0),
        "occurred_at": row["occurred_at"].isoformat(),
        "passenger_count": int(row["passenger_count"]),
        "capacity": int(row["capacity"]),
        "occupancy_ratio": float(row["occupancy_ratio"] or 0),
        "occupancy_band": band(float(row["occupancy_ratio"] or 0)),
    }


def band(ratio: float) -> str:
    """Low / medium / high, the colour rule the dashboard and tests share."""
    if ratio >= 0.9:
        return "high"
    if ratio >= 0.5:
        return "medium"
    return "low"


@app.get("/api/routes")
def routes() -> list[dict[str, Any]]:
    """Route geometry plus current congestion, for the map and the legend."""
    rows = fetch_all(
        """
        SELECT r.id, r.name, r.color, r.free_flow_kph, r.capacity, r.fare_min, r.fare_max,
               ST_AsGeoJSON(r.geom) AS geojson, r.stops,
               COALESCE(MAX(t.congestion), 0) AS congestion
        FROM routes r
        LEFT JOIN traffic_current t ON t.route_id = r.id
        GROUP BY r.id
        ORDER BY r.id
        """
    )
    return [
        {
            "id": row["id"],
            "name": row["name"],
            "color": row["color"],
            "free_flow_kph": float(row["free_flow_kph"]),
            "capacity": int(row["capacity"]),
            "fare_min": float(row["fare_min"]),
            "fare_max": float(row["fare_max"]),
            "geojson": row["geojson"],
            "stops": row["stops"],
            "congestion": float(row["congestion"] or 0),
        }
        for row in rows
    ]


@app.get("/api/routes/{route_id}/summary")
def route_summary(route_id: str, minutes: int = Query(5, ge=1, le=60)) -> dict[str, Any]:
    """Five-minute behaviour of one route, recomputed from positions."""
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    row = fetch_one(
        """
        SELECT COUNT(DISTINCT p.vehicle_id) AS active_vehicles,
               COALESCE(AVG(p.speed_kph), 0) AS mean_speed,
               COUNT(*) AS samples
        FROM vehicle_positions p
        WHERE p.route_id = %s AND p.occurred_at >= %s
        """,
        (route_id, since),
    )
    occupancy = fetch_one(
        """
        SELECT COALESCE(AVG(o.passenger_count::numeric / NULLIF(r.capacity, 0)), 0) AS mean_occupancy
        FROM vehicle_occupancy_current o
        JOIN routes r ON r.id = (SELECT route_id FROM vehicle_latest WHERE vehicle_id = o.vehicle_id)
        WHERE o.vehicle_id IN (SELECT vehicle_id FROM vehicle_latest WHERE route_id = %s)
        """,
        (route_id,),
    )
    route = fetch_one("SELECT free_flow_kph FROM routes WHERE id = %s", (route_id,))
    if route is None:
        raise HTTPException(status_code=404, detail="route not found")
    mean_speed = float(row["mean_speed"] or 0) if row else 0
    length_m = fetch_one("SELECT ST_Length(geom::geography) / 1000 AS km FROM routes WHERE id = %s", (route_id,))
    km = float(length_m["km"] or 0)
    delay_s = max(0.0, (km / mean_speed - km / float(route["free_flow_kph"])) * 3600) if mean_speed else 0
    return {
        "route_id": route_id,
        "window_minutes": minutes,
        "active_vehicles": int(row["active_vehicles"]) if row else 0,
        "mean_speed_kph": round(mean_speed, 2),
        "mean_occupancy": round(float((occupancy or {}).get("mean_occupancy") or 0), 3),
        "delay_estimate_s": int(round(delay_s)),
        "free_flow_kph": float(route["free_flow_kph"]),
    }


@app.get("/api/routes/{route_id}/metrics")
def route_metrics_history(route_id: str, limit: int = Query(30, ge=1, le=200)) -> list[dict[str, Any]]:
    """Recent five-minute windows for one route, oldest first, for a sparkline."""
    rows = fetch_all(
        "SELECT window_start, active_vehicles, mean_speed_kph, mean_occupancy, delay_estimate_s "
        "FROM route_metrics_5m WHERE route_id = %s ORDER BY window_start DESC LIMIT %s",
        (route_id, limit),
    )
    return [
        {
            "window_start": row["window_start"].isoformat(),
            "active_vehicles": int(row["active_vehicles"]),
            "mean_speed_kph": float(row["mean_speed_kph"]),
            "mean_occupancy": float(row["mean_occupancy"]),
            "delay_estimate_s": int(row["delay_estimate_s"]),
        }
        for row in reversed(rows)
    ]


@app.get("/api/vehicles/{vehicle_id}/track")
def vehicle_track(vehicle_id: str, minutes: int = Query(30, ge=1, le=1440)) -> dict[str, Any]:
    """The last N minutes of one vehicle, plus its alerts."""
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    positions = fetch_all(
        """
        SELECT event_id, occurred_at, lat, lon, speed_kph, route_id
        FROM vehicle_positions
        WHERE vehicle_id = %s AND occurred_at >= %s
        ORDER BY occurred_at
        """,
        (vehicle_id, since),
    )
    alerts = fetch_all(
        "SELECT alert_type, severity, detected_at, evidence FROM mobility_alerts "
        "WHERE vehicle_id = %s AND detected_at >= %s ORDER BY detected_at DESC LIMIT 100",
        (vehicle_id, since),
    )
    return {
        "vehicle_id": vehicle_id,
        "positions": [
            {
                "event_id": str(p["event_id"]),
                "occurred_at": p["occurred_at"].isoformat(),
                "lat": p["lat"],
                "lon": p["lon"],
                "speed_kph": float(p["speed_kph"] or 0),
                "route_id": p["route_id"],
            }
            for p in positions
        ],
        "alerts": [
            {
                "alert_type": a["alert_type"],
                "severity": a["severity"],
                "detected_at": a["detected_at"].isoformat(),
                "evidence": a["evidence"],
            }
            for a in alerts
        ],
    }


@app.get("/api/alerts")
def alerts(since: str | None = None, limit: int = Query(50, ge=1, le=500)) -> list[dict[str, Any]]:
    """Newest alerts first. since is an ISO timestamp."""
    when = datetime.now(timezone.utc) - timedelta(hours=24)
    if since:
        try:
            when = datetime.fromisoformat(since.replace("Z", "+00:00"))
        except ValueError:
            raise HTTPException(status_code=422, detail="since must be an ISO timestamp")
    rows = fetch_all(
        "SELECT event_id, alert_type, severity, vehicle_id, route_id, evidence, detected_at "
        "FROM mobility_alerts WHERE detected_at >= %s ORDER BY detected_at DESC LIMIT %s",
        (when, limit),
    )
    return [
        {
            "event_id": str(r["event_id"]),
            "alert_type": r["alert_type"],
            "severity": r["severity"],
            "vehicle_id": r["vehicle_id"],
            "route_id": r["route_id"],
            "evidence": r["evidence"],
            "detected_at": r["detected_at"].isoformat(),
        }
        for r in rows
    ]


LAG_CACHE_TTL = 10.0
_lag_cache: tuple[float, dict[str, int]] = (0.0, {})


def _group_lags() -> dict[str, int]:
    """Total lag per consumer group, read from each consumer's metrics.

    A failing lookup must not fail the dashboard, so it reports -1 and the
    pipeline panel says the lag is unknown.
    """
    global _lag_cache
    now = time.monotonic()
    if now - _lag_cache[0] < LAG_CACHE_TTL:
        return _lag_cache[1]
    lags: dict[str, int] = {}
    for group in CONSUMER_GROUPS:
        lags[group] = _scrape_lag(group)
    _lag_cache = (now, lags)
    return lags


def _scrape_lag(group: str) -> int:
    """Sum the lag gauges of one consumer container."""
    try:
        with urllib.request.urlopen(f"http://{group}:9102/metrics", timeout=3) as response:
            text = response.read().decode()
    except Exception as exc:
        event("lag.scrape_failed", group=group, error=str(exc))
        return -1
    total = 0.0
    for line in text.splitlines():
        if line.startswith("consumer_group_lag") and not line.startswith("#"):
            try:
                total += float(line.rsplit(" ", 1)[1])
            except ValueError:
                continue
    return int(total)


CONSUMER_GROUPS = (
    "location-writer",
    "occupancy-processor",
    "anomaly-detector",
    "alert-writer",
    "route-metrics",
)


@app.get("/api/pipeline/health")
def pipeline_health() -> dict[str, Any]:
    """What the dashboard's pipeline panel shows, in one payload."""
    newest = fetch_one("SELECT MAX(occurred_at) AS last_seen FROM vehicle_positions")
    dead = fetch_one(
        "SELECT COUNT(*) AS n FROM dead_letter_events WHERE received_at >= NOW() - INTERVAL '1 hour'"
    )
    samples = fetch_one(
        "SELECT COUNT(*) AS n FROM vehicle_positions WHERE occurred_at >= NOW() - INTERVAL '60 seconds'"
    ) or {"n": 0}
    last_seen = newest["last_seen"] if newest else None
    age_s = (datetime.now(timezone.utc) - last_seen).total_seconds() if last_seen else None
    return {
        "events_per_second": round(int(samples["n"]) / 60, 2) if samples else 0,
        "lag_by_group": _group_lags(),
        "dead_last_hour": int(dead["n"]) if dead else 0,
        "newest_position_age_s": round(age_s, 1) if age_s is not None else None,
        "stale": bool(age_s is None or age_s > 90),
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


def _require_admin(x_admin_token: str | None) -> None:
    if not x_admin_token or not hmac.compare_digest(x_admin_token, settings.admin_token):
        raise HTTPException(status_code=401, detail="admin token required")


@app.post("/api/admin/scenarios/{name}")
def trigger_scenario(
    name: str,
    minutes: int = Query(10, ge=1, le=120),
    x_admin_token: str | None = Header(default=None),
) -> dict[str, Any]:
    """Inject a fault for a few minutes. Returns the new scenario state."""
    _require_admin(x_admin_token)
    if name not in scenarios.SCENARIOS:
        raise HTTPException(status_code=404, detail="unknown scenario")
    state = scenarios.trigger(name, minutes)
    event("scenario.triggered", name=name, minutes=minutes)
    return {"scenario": name, "minutes": minutes, "state": state}


@app.get("/api/admin/scenarios")
def read_scenarios(x_admin_token: str | None = Header(default=None)) -> dict[str, Any]:
    _require_admin(x_admin_token)
    return {"state": scenarios.current_state()}