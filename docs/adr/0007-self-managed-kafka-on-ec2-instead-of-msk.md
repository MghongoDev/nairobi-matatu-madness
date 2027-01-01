# ADR-0007: Self-managed Kafka on EC2 instead of MSK

Status: Accepted
Date: 2027-01-01

## Context

The project needs a durable event log for simulated vehicle locations. MSK is a managed Kafka service, but it has no free-tier allowance and adds a cluster, broker and networking setup for a single broker. The compose stack already runs Kafka locally and on the instance.

## Decision

Run one Apache Kafka broker in the compose stack on the EC2 instance, with a named volume for the log. Use MSK only if the workload grows beyond a single broker or a compliance requirement appears.

## Alternatives Considered

- Amazon MSK: managed brokers, but no free tier and more setup for one small workload.
- MSK Serverless: no free tier and a different capacity model.
- Redpanda or a lighter log: a different API and operational surface.

## Consequences

- The instance is a single point of failure for the log. A lost volume loses the log.
- Replay and idempotency drills prove the data path, not high availability.
- The broker stays on the private compose network. It has no public listener.