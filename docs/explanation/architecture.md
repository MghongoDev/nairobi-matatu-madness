# Architecture

## Overview

The platform has four layers: simulation, event transport, stream processing and serving. Postgres with PostGIS is the state store. Terraform files define the AWS topology for a fresh deployment. The repository contains no Terraform state file, so changes to the running account use the AWS CLI.

The simulator is the only producer in the default local stack. It runs 30 vehicles across three routes and emits location, passenger-count, trip-event and traffic-condition events on a five-second tick. It also reads the scenario state so an admin trigger can change the traffic.

## Components

- **Simulator**: generates events, posts batches to `/ingest/events`, and reads the scenario state. It exits after five failed ingest attempts.
- **API**: validates ingest batches, produces accepted events, serves read endpoints, and exposes admin scenario routes.
- **Kafka**: six topics. Keyed events keep each vehicle or route segment in order within a partition.
- **Consumers**: five groups. Each group has a database side effect and a manual offset commit.
- **Postgres/PostGIS**: current state, immutable positions, aggregates, alerts, dead letters and scenario state.
- **Observability**: Prometheus, Grafana and the Kafka exporter in the local profile. The production compose does not include them.
- **Deployment**: EC2, an Elastic IP, CloudFront, S3 for the static site, GHCR images and SSM for operations.

## Data flow

```
simulator --> Kafka --> location-writer ------+
simulator --> Kafka --> occupancy-processor --+
simulator --> Kafka --> anomaly-detector --> mobility.anomalies.v1 --> alert-writer --+
simulator --> Kafka --> route-metrics ----------------------------------------------------+ --> Postgres
client --> API ----------------------------------------------------------------------------+
```

The API produces accepted events to the topic for their type. Rejected events go to `mobility.dead-letter.v1` and `dead_letter_events`. The anomaly detector reads locations, passenger counts and trip events, evaluates its rules, and publishes alerts to `mobility.anomalies.v1`. The alert writer stores them. The route metrics consumer applies traffic conditions and recomputes five-minute windows every twenty seconds.

## State model

| Store | Contents |
| --- | --- |
| `vehicle_positions` | Immutable positions keyed by event ID, with a geography point |
| `vehicle_latest` | Latest position per vehicle, updated only when the new event is newer |
| `vehicle_occupancy_current` | Current passenger count and capacity per vehicle |
| `processed_events` | Occupancy processor idempotency log |
| `traffic_current` | Latest congestion per route segment |
| `route_metrics_5m` | Five-minute aggregates per route |
| `mobility_alerts` | Stored alerts, unique by trigger event ID |
| `dead_letter_events` | Ingress rejections with the original value |
| `scenario_state` | One row with active scenario windows |

The schema uses PostGIS geography for points and geometry for route lines. Distance and offset calculations use PostGIS functions.

The API runs a retention job every 24 hours that deletes `vehicle_positions` rows older than 48 hours. `python -m app.retention --older-than-hours 48` runs the same prune by hand. Other tables grow until manual cleanup.

## Delivery and idempotency

Delivery is at-least-once. Consumers use manual commits. They process a batch, commit the database transaction, and then commit the Kafka offset. A crash between the database commit and the offset commit can duplicate a message. Unique event IDs, processed-event rows and conditional upserts make that duplicate harmless.

The API producer uses `acks=all` and idempotence. A confirmed produce whose response is lost can be retried by the simulator. The consumers absorb the duplicate.

## Scenarios

The four scenarios are `traffic-jam`, `off-route`, `fare-spike` and `overload`. The admin API stores their expiry windows in `scenario_state`. The simulator reads the state and changes the affected vehicles. The anomaly detector evaluates the resulting traffic. Expired windows are cleared on read; no cleanup job runs.

## Deployment topology

CloudFront has two origins: the EC2 API on port 80 and an S3 bucket for the static site. The distribution serves a custom domain, `matmadness.mwandairodavid.cv`, with an ACM certificate, and keeps the generated CloudFront name as a fallback. The EC2 instance runs the production compose stack. An Elastic IP gives the instance a stable address. The instance pulls the `latest` app image from GHCR during a manual update. SSM runs commands and reads secrets; SSH is not required.

The security group allows port 80 only from the CloudFront origin-facing managed prefix list. The API origin check protects `/api/*` and `/ingest/*` when `ORIGIN_VERIFY` is set. `/api/health` is exempt.

## Observability

Prometheus scrapes the five consumer endpoints on port 9102 and the Kafka exporter on 9308. Grafana provisions one overview dashboard. The API does not expose a Prometheus metrics endpoint. `/api/pipeline/health` provides event rate, lag, dead-letter count, newest position age and staleness.

The production stack does not run Prometheus or Grafana. Operators use container health, logs and the API endpoints there.

## Failure modes

- A consumer handler fails. The batch stays uncommitted, lag grows and Kafka redelivers after restart. The dead-letter path handles poison messages that the consumer explicitly routes.
- The API cannot reach Postgres or Kafka. The health endpoint fails when the database query fails. Ingest returns errors and the simulator retries.
- The simulator cannot reach the API. It retries five times and exits. Restart the stack to resume.
- CloudFront cannot reach the origin. Requests return a CloudFront error. Check the instance, the security group and the origin configuration.
- The single instance fails. There is no standby. Restart or rebuild the instance and rerun the update step.

## Known gaps

- One instance, no autoscaling and no standby.
- No automated database backups or restore drill.
- No dead-letter skip or replay tool. `ops/drill-replay.sh` resets the location-writer group to the earliest offset as a replay drill.
- Only `vehicle_positions` is pruned; other tables and Kafka topic growth need operator attention. Each topic uses replication factor 1.
- Production has no Prometheus or Grafana stack.
- The API has no Prometheus metrics endpoint.
- The GHCR package is public so the instance can pull it without credentials.
- The repository contains no Terraform state file. Live infrastructure changes use the AWS CLI.
