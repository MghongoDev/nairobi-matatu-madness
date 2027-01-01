# ADR-0002: Use PostgreSQL with PostGIS as the state store

Status: Accepted
Date: 2026-12-24

## Context

The system needs current vehicle positions, occupancy, route geometry, traffic conditions and five-minute aggregates. Queries return the latest row per vehicle and compute distances and route offsets.

## Decision

Use PostgreSQL 16 with PostGIS. Store positions as geography points, routes as LineStrings, and maintain latest-state tables plus a five-minute metrics table. Consumers upsert current state. The route-metrics consumer recomputes windows from positions.

## Alternatives Considered

- A time-series database: good for raw history, but less convenient for relational joins and spatial queries.
- Elasticsearch: strong for search, weaker for transactional state and geospatial updates.

## Consequences

- One relational store supports current state, aggregates and alerts.
- PostGIS supplies distance and geometry functions used by the anomaly rule and the API.
- The schema needs migrations. The API runs a retention job every 24 hours that deletes `vehicle_positions` rows older than 48 hours; other tables still grow until manual cleanup.