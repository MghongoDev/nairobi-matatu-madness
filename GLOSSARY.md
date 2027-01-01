# Glossary

## Domain

- **Matatu**: a shared minibus service. The project uses the term for the simulated vehicles and routes.
- **Route**: a named line with a geometry, capacity, free-flow speed and fare band. The catalog has three illustrative routes.
- **Route segment**: a named fraction of a route used for traffic conditions. Segment IDs end in `-s1`, `-s2` or `-s3`.
- **Vehicle**: a simulated matatu. Vehicles have a stable ID and belong to a route.
- **Location event**: a vehicle position with latitude, longitude, speed and route ID.
- **Passenger count event**: a snapshot or a delta for the number of passengers on a vehicle.
- **Occupancy**: the current passenger count for a vehicle.
- **Capacity**: the designed seat and standing limit for a route or vehicle.
- **Occupancy ratio**: passenger count divided by capacity.
- **Occupancy band**: `low`, `medium` or `high`, from the ratio thresholds in the API.
- **Trip event**: a boarding or alighting record with a fare. The detector uses boarding fares to check the route fare band.
- **Fare band**: the minimum and maximum fare allowed for a route.
- **Anomaly**: a signal that an event or vehicle state violates a rule.
- **Alert**: a stored anomaly with a type, severity, vehicle or route, evidence and detection time.
- **Stale location**: a vehicle whose latest position is older than the staleness limit.

## Events and schemas

- **Envelope**: the common event wrapper with `event_id`, `event_type`, `occurred_at`, `producer`, `schema_version` and `data`.
- **Schema version**: the envelope version, currently `1`.
- **Payload schema**: the JSON Schema that validates the `data` object for one event type.
- **Ingress contract**: the set of event types the HTTP API accepts. It has four types.
- **Internal anomaly event**: the fifth event type, `mobility.anomaly.v1`, produced by the anomaly detector and consumed by the alert writer. The ingress contract does not accept it.
- **Dead-letter topic**: the Kafka topic `mobility.dead-letter.v1` that holds rejected or unprocessable messages with their original value and error.

## Kafka and delivery

- **Topic**: a named log of events. The platform has six topics.
- **Partition**: an ordered slice of a topic. Keyed events land on one partition.
- **Offset**: the position of a message inside a partition.
- **Consumer group**: a set of consumers that share a topic assignment and commit offsets.
- **Lag**: the difference between the newest log offset and the committed offset. The platform exposes it per partition.
- **Manual commit**: committing an offset only after the database transaction commits.
- **Idempotency**: the property that reprocessing a message does not duplicate its effect. Unique event IDs and processed-event rows provide it.
- **Replay**: reprocessing a message or a range of offsets. `ops/drill-replay.sh` resets the location-writer group to the earliest offset as a drill. The repository has no dead-letter skip or replay command.

## API and state

- **Latest row**: the most recent position or occupancy for a vehicle, kept in a current-state table.
- **Five-minute window**: an aggregate of positions and occupancy over a rolling five-minute period.
- **Route metrics**: active vehicles, mean speed, mean occupancy and estimated delay for a route window.
- **Origin verification**: the check that a request to `/api/*` or `/ingest/*` carries the shared CloudFront header when `ORIGIN_VERIFY` is set.
- **Health endpoint**: `/api/health`, which reports liveness and is exempt from origin verification.

## Infrastructure

- **CloudFront**: the CDN and HTTPS front door for the API and the static site.
- **Elastic IP**: the static public IPv4 address attached to the EC2 instance.
- **EC2**: the compute instance that runs the production containers.
- **SSM**: AWS Systems Manager, used here to run commands on the instance without opening SSH.
- **PostGIS**: the PostgreSQL spatial extension that stores and queries geographic data.
- **GHCR**: the GitHub Container Registry that hosts the app image.
- **Terraform**: the infrastructure-as-code tool that defines the AWS resources. The repository contains no Terraform state file.