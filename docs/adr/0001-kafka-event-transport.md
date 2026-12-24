# ADR-0001: Use Kafka as the event transport

Status: Accepted
Date: 2026-12-24

## Context

The platform needs several independent consumers of the same events: positions, occupancy, anomaly detection, alerts and route metrics. A synchronous call from the simulator to each consumer would couple them and make replay difficult.

## Decision

Publish immutable events to Kafka topics keyed by the entity whose order matters. The API produces accepted events. Consumers use manual commits after their database transaction commits. A failed handler leaves the offset uncommitted and the batch is redelivered.

## Consequences

- Consumers can be added or scaled without changing producers.
- Ordering is guaranteed per partition, not globally.
- Poison messages must be isolated. The dead-letter topic and table handle that.
- Operators must manage topics, partitions and retention.