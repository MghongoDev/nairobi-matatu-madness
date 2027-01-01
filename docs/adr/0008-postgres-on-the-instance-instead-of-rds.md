# ADR-0008: PostgreSQL on the instance instead of RDS

Status: Accepted
Date: 2027-01-01

## Context

The project needs PostGIS for vehicle positions and route geometry. RDS is managed and adds a separate endpoint, a security group and a snapshot and backup setup for one small workload. The compose stack already runs PostGIS locally and on the instance.

## Decision

Run Postgres with PostGIS in the compose stack on the EC2 instance, with a named volume. Use RDS only if the database needs managed backups, multi-AZ failover or a separate backup boundary.

## Alternatives Considered

- Amazon RDS for Postgres with PostGIS: managed, but a separate service and cost for a single small instance.
- Aurora Serverless: a different engine and capacity model, with no free-tier match for this workload.
- Managed Postgres outside AWS: another provider and another network boundary.

## Consequences

- The instance is a single point of failure for the database. A lost volume loses the data.
- The database stays on the private compose network. It has no public listener.
- The retention job and the replay drills run against the same database the app uses.