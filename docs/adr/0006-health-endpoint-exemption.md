# ADR-0006: Exempt the health endpoint from the origin check

Status: Accepted
Date: 2026-12-24

## Context

The container health check and the simulator need to reach the API without carrying the CloudFront secret. Data routes must still be protected.

## Decision

Exempt `/api/health` and loopback callers from the origin check. Require the shared header for every other `/api/*` and `/ingest/*` path when `ORIGIN_VERIFY` is set. The health endpoint checks the database with a simple query.

## Consequences

- The API exposes liveness without authentication. It does not return vehicle or alert data.
- Container probes and local health checks work without the secret.
- The health endpoint is not a deep readiness probe. It checks the database, not downstream topics or consumers.
- Loopback callers bypass the check. That is acceptable inside the Docker network but must not be treated as a public trust boundary.