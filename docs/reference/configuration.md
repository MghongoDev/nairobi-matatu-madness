# Configuration reference

## Environment variables

The application reads these variables. The compose files supply the rest.

| Variable | Used by | Default | Notes |
| --- | --- | --- | --- |
| `DATABASE_URL` | API and consumers | Local compose derives it from `POSTGRES_*`; production requires it | Postgres connection string |
| `KAFKA_BOOTSTRAP` | API and consumers | `localhost:9092` locally, `kafka:9092` in Compose | Kafka bootstrap servers |
| `ADMIN_TOKEN` | API and producers | `dev-admin-token` locally, required in production | Protects admin routes |
| `ORIGIN_VERIFY` | API and simulator | Empty locally, set in production | Shared header value; empty disables the check |
| `API_BASE_URL` | Simulator | `http://localhost:8000` locally, `http://api:8000` in Compose | Simulator ingest URL |
| `SIM_SEED` | Simulator | `7` | Random seed |
| `SIM_TICK_SECONDS` | Simulator | `5` | Seconds between simulator ticks |
| `METRICS_PORT` | Consumers | `9102` | Prometheus metrics port |
| `POSTGRES_DB` | Postgres and local compose | `matatu` | Database name |
| `POSTGRES_USER` | Postgres and local compose | `matatu` | Database user |
| `POSTGRES_PASSWORD` | Postgres and local compose | `matatu_local_only` in `.env.example`, required in production | Database password |
| `API_PORT` | Compose API mapping | `8000` | Host port for the API |

Terraform generates the admin, origin-verify and database secrets and stores them in SSM SecureString parameters under `/matatu/`. Production `ops/deploy.sh` writes `DATABASE_URL`, `POSTGRES_*`, `ADMIN_TOKEN`, `ORIGIN_VERIFY` and `IMAGE_TAG` in `/opt/matatu/app/.env` from those parameters. Do not commit that file.

Do not print connection strings or passwords in logs or tickets.

## Contracts

The files under `contracts/` are the source of truth. The envelope requires:

`event_id` (UUID), `event_type` (enum), `occurred_at` (date-time), `producer` (1 to 64 characters), `schema_version` (must be `1`) and `data` (object). The envelope rejects extra properties.

Payload rules:

- `vehicle.location.v1`: `vehicle_id` matches `veh-` plus three or four digits; `route_id` is one of `route-1`, `route-2`, `route-3`; latitude is -90 to 90; longitude is -180 to 180; speed is 0 to 200.
- `passenger.count.v1`: `vehicle_id` uses the same pattern; `mode` is `snapshot` or `delta`; a snapshot requires `count` and forbids `delta`; a delta requires `delta` and forbids `count`; count is 0 to 200; delta is -50 to 50; capacity is 1 to 200.
- `traffic.condition.v1`: `route_segment_id` matches `route-<n>-s1`, `-s2` or `-s3`; congestion is 0 to 1.
- `trip.event.v1`: `trip_id` matches `trp-` plus eight hexadecimal characters; `vehicle_id` uses the vehicle pattern; `route_id` is one of the three routes; `event_type` is `boarding`, `alighting` or `arrival`; fare is 0 to 500.

The internal anomaly payload `mobility.anomaly.v1` is not part of the ingress contract. It is produced by the anomaly detector and consumed by the alert writer.

## Topics

The topic script creates six topics.

| Topic | Partitions | Retention | Cleanup | Consumers |
| --- | --- | --- | --- | --- |
| `mobility.vehicle-location.v1` | 3 | 6 hours | delete | location-writer, anomaly-detector |
| `mobility.passenger-count.v1` | 3 | 24 hours | delete | occupancy-processor, anomaly-detector |
| `mobility.traffic-condition.v1` | 1 | 24 hours | delete | route-metrics |
| `mobility.trip-events.v1` | 1 | 7 days | delete | anomaly-detector |
| `mobility.anomalies.v1` | 1 | 7 days | delete | alert-writer |
| `mobility.dead-letter.v1` | 1 | 7 days | delete | operators |

## Route catalog

The catalog lives in `config/routes.json` and is loaded by the `migrate` service. It contains three illustrative routes:

| Route | Name | Capacity | Free-flow speed | Fare band |
| --- | --- | --- | --- | --- |
| `route-1` | CBD - Kilimani Loop | 14 | 32 kph | 20 to 45 KES |
| `route-2` | Kileleshwa - Kahawa Wendens | 12 | 28 kph | 25 to 60 KES |
| `route-3` | Eastlands - Embakasi Loop | 16 | 26 kph | 15 to 40 KES |

Each route has a LineString geometry and three segments. `route-1` has 8 stops, `route-2` has 9 stops and `route-3` has 10 stops. The catalog is data, not a real transit map.

## Database tables

| Table | Purpose |
| --- | --- |
| `routes` | Route catalog, geometry, capacity and fare band |
| `vehicle_positions` | Immutable position events with a geography point; the API prunes rows older than 48 hours every 24 hours |
| `vehicle_latest` | Latest position per vehicle |
| `vehicle_occupancy_current` | Current passenger count and capacity per vehicle |
| `processed_events` | Idempotency log for the occupancy processor |
| `traffic_current` | Latest congestion per route segment |
| `route_metrics_5m` | Five-minute route aggregates |
| `mobility_alerts` | Stored alerts |
| `dead_letter_events` | Ingress rejections and their original values |
| `scenario_state` | One row holding the active scenario windows |

## Compose profiles

The base stack has 11 services, including the one-shot `migrate` and `topic-init` containers. The observability profile adds Prometheus, Grafana and the Kafka exporter, for 14 services in total.