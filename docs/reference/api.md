# API reference

Base URLs:

- Local: http://localhost:8000
- Production: https://matmadness.mwandairodavid.cv/ (generated fallback: https://d3cpzyf95joz0v.cloudfront.net/)

All responses are JSON. Errors use `{"detail": "..."}`.

## Auth and origin checks

- Read routes do not require a token. In production, CloudFront adds the shared header and the API requires it for `/api/*` and `/ingest/*` when `ORIGIN_VERIFY` is set.
- `/api/health` is exempt from the origin check.
- `/ingest/events` follows the same origin rule as the rest of `/ingest/*`.
- Admin routes require the `X-Admin-Token` header with the value of `ADMIN_TOKEN`. A missing or wrong token returns 401.

## Envelope

Every ingest event is an object with these fields:

| Field | Type | Notes |
| --- | --- | --- |
| `event_id` | UUID string | Unique event identifier |
| `event_type` | string | One of the ingress types |
| `occurred_at` | date-time | ISO 8601. Producers normally send a trailing `Z` |
| `producer` | string | Producer name, 1 to 64 characters |
| `schema_version` | string | Must be `1` |
| `data` | object | Type-specific payload |

The envelope forbids extra properties. The payload is validated against the schema for the event type. A failure rejects the event. Ingress rejections are written to the dead-letter topic and the `dead_letter_events` table.

Ingress event types:

| Event type | Topic | Payload summary |
| --- | --- | --- |
| `vehicle.location.v1` | `mobility.vehicle-location.v1` | `vehicle_id`, `route_id`, `lat`, `lon`, `speed_kph` |
| `passenger.count.v1` | `mobility.passenger-count.v1` | `vehicle_id`, `mode` (`snapshot` or `delta`), `count` or `delta`, `capacity` |
| `traffic.condition.v1` | `mobility.traffic-condition.v1` | `route_segment_id`, `congestion` |
| `trip.event.v1` | `mobility.trip-events.v1` | `trip_id`, `vehicle_id`, `route_id`, `event_type`, `fare_kes` |

The internal anomaly type `mobility.anomaly.v1` is not accepted by ingress. The anomaly detector produces it directly to `mobility.anomalies.v1`.

## Ingest

`POST /ingest/events`

Request body:

```json
{"events": [<envelope>, <envelope>]}
```

Response:

```json
{
  "accepted": 1,
  "rejected": 1,
  "results": [
    {"index": 0, "event_id": "...", "status": "rejected", "error": "..."},
    {"index": 1, "event_id": "...", "status": "accepted", "topic": "...", "partition": 0, "offset": 12}
  ]
}
```

The endpoint returns 200 even when individual events are rejected. A malformed request body returns 422.

## Read routes

### GET /api/vehicles/latest

One object per vehicle with `vehicle_id`, `route_id`, `route_name`, `color`, `lat`, `lon`, `speed_kph`, `occurred_at`, `passenger_count`, `capacity`, `occupancy_ratio` and `occupancy_band`.

### GET /api/routes

One object per route with `id`, `name`, `color`, `free_flow_kph`, `capacity`, `fare_min`, `fare_max`, `geojson`, `stops` and `congestion`.

### GET /api/routes/{route_id}/summary?minutes=5

Returns `route_id`, `window_minutes`, `active_vehicles`, `mean_speed_kph`, `mean_occupancy`, `delay_estimate_s` and `free_flow_kph`.

`minutes` ranges from 1 to 60. The route must exist; otherwise the response is 404.

### GET /api/routes/{route_id}/metrics?limit=30

Returns a list of five-minute windows, oldest first. Each window has `window_start`, `active_vehicles`, `mean_speed_kph`, `mean_occupancy` and `delay_estimate_s`.

`limit` ranges from 1 to 200.

### GET /api/vehicles/{vehicle_id}/track?minutes=30

Returns the vehicle ID, its positions in the window and its alerts.

Each position has `event_id`, `occurred_at`, `lat`, `lon`, `speed_kph` and `route_id`. Each alert has `alert_type`, `severity`, `detected_at` and `evidence`.

`minutes` ranges from 1 to 1440.

### GET /api/alerts?since=<iso>&limit=50

Returns alerts newest first. Each alert has `event_id`, `alert_type`, `severity`, `vehicle_id`, `route_id`, `evidence` and `detected_at`.

`since` is an ISO timestamp. Omit it to use the last 24 hours. `limit` ranges from 1 to 500. An invalid `since` returns 422.

### GET /api/pipeline/health

Returns `events_per_second`, `lag_by_group`, `dead_last_hour`, `newest_position_age_s`, `stale` and `checked_at`.

`lag_by_group` maps each consumer group to its total lag. A failed consumer lookup reports -1. `stale` is true when the newest position is missing or older than 90 seconds.

## Admin routes

### GET /api/admin/scenarios

Returns the current scenario state. Requires the admin token.

### POST /api/admin/scenarios/{name}?minutes=10

Applies a scenario for the requested duration. Returns `scenario`, `minutes` and the new state.

The names are `traffic-jam`, `off-route`, `fare-spike` and `overload`. `minutes` ranges from 1 to 120. An unknown name returns 404.

## Origin check details

When `ORIGIN_VERIFY` is set:

- `/api/*` and `/ingest/*` require the `x-origin-verify` header.
- `/api/health` is exempt.
- A request from `127.0.0.1` or `::1` is exempt.
- A missing or wrong header returns 403 with `{"detail":"forbidden origin"}`.

CloudFront attaches the configured secret to origin requests. Outside CloudFront, the security group allows origin port 80 only from the CloudFront origin-facing managed prefix list. Traffic that reaches the API inside that path still needs the shared header or receives 403.

## Example

A location event:

```json
{
  "event_id": "44444444-4444-4444-4444-444444444444",
  "event_type": "vehicle.location.v1",
  "occurred_at": "2026-12-24T17:40:00Z",
  "producer": "test",
  "schema_version": "1",
  "data": {
    "vehicle_id": "veh-900",
    "route_id": "route-1",
    "lat": -1.28,
    "lon": 36.82,
    "speed_kph": 30
  }
}
```

Post it to `/ingest/events` inside a JSON `events` array. The response marks it accepted with the topic, partition and offset, or rejected with an error.