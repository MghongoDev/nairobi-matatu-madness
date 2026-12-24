# Nairobi Matatu Madness

A Kafka-backed pipeline that simulates matatu trips in Nairobi. It ingests vehicle locations, passenger counts, traffic conditions and trip events, keeps current state in PostGIS, and serves a live map plus operational alerts. The routes are illustrative, not a real transit catalog.

The project is an event-driven reference implementation. A simulator produces events, an API validates and routes them, consumers update Postgres, and a read API serves the dashboard. Prometheus and Grafana add pipeline visibility. Terraform deploys the same pieces to EC2 behind CloudFront.

## Current state

- Local stack: 11 services, including the one-shot `migrate` and `topic-init` containers. `make up` builds and starts them. The API listens on http://localhost:8000/api/health.
- Tests: 8 pass with `make test`. `make lint` compiles the Python packages.
- Observability: Prometheus scrapes five consumer endpoints and the Kafka exporter. Grafana provisions one overview dashboard. The API has no Prometheus metrics endpoint; pipeline health comes from `/api/pipeline/health` and the consumer metrics.
- Infrastructure: `terraform plan` reports no changes when AWS credentials are available. CI builds and pushes the app image on pushes to main. Updating the running instance is a manual step documented in [Deploy to AWS](docs/how-to/deploy-to-aws.md).

## Quick start

1. Clone the repository.
2. Run `make up`. The Makefile copies `.env.example` to `.env` when `.env` is missing, then builds and starts the stack.
3. Run `make test`.
4. Open http://localhost:8000/api/health. The response is `{"status":"ok"}`.

The simulator produces events every few seconds. After about a minute, `/api/pipeline/health` shows a non-zero event rate and a small position age.

## Architecture

The simulator publishes JSON events to Kafka. The API validates each batch against the contracts and produces accepted events to the topic for their type. Rejected events go to the dead-letter topic and a table.

Five consumer groups update Postgres:

- `location-writer` appends positions and updates the latest row per vehicle.
- `occupancy-processor` applies snapshots and deltas. A processed-event log makes redelivery harmless.
- `anomaly-detector` checks locations, counts and trips, then publishes alerts to `mobility.anomalies.v1`.
- `alert-writer` stores alerts in Postgres.
- `route-metrics` applies traffic conditions and refreshes five-minute route windows every twenty seconds.

The read API queries those tables.

```
simulator --> Kafka --> location-writer ------+
simulator --> Kafka --> occupancy-processor --+
simulator --> Kafka --> anomaly-detector --> mobility.anomalies.v1 --> alert-writer --+
simulator --> Kafka --> route-metrics ----------------------------------------------------+ --> Postgres
client --> API ----------------------------------------------------------------------------+
```

## Documentation

- [Getting started](docs/tutorials/getting-started.md) is the tutorial for a first local run.
- [How-to guides](docs/how-to/) cover local runs, the AWS deployment, observation and recovery, and troubleshooting.
- [Reference](docs/reference/) covers the HTTP API and configuration.
- [Explanation](docs/explanation/) covers architecture and operations.
- [Glossary](GLOSSARY.md) defines domain and operations terms.
- [Architecture decision records](docs/adr/README.md) record the non-obvious choices.

Layout:

```
├── GLOSSARY.md
├── README.md
└── docs
    ├── adr
    │   ├── README.md
    │   ├── 0001-kafka-event-transport.md
    │   ├── 0002-postgis-state-store.md
    │   ├── 0003-cloudfront-origin-verification.md
    │   ├── 0004-ec2-eip-cloudfront-deployment.md
    │   ├── 0005-dead-letter-rejected-events.md
    │   └── 0006-health-endpoint-exemption.md
    ├── explanation
    │   ├── architecture.md
    │   └── operations.md
    ├── how-to
    │   ├── deploy-to-aws.md
    │   ├── observe-and-recover.md
    │   ├── run-locally.md
    │   └── troubleshoot.md
    ├── reference
    │   ├── api.md
    │   └── configuration.md
    └── tutorials
        └── getting-started.md
```

## Configuration

The stack reads settings from the environment. Copy `.env.example` to `.env` and edit it for local values. Production writes the same variables on the instance from Terraform secrets.

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Postgres connection string |
| `KAFKA_BOOTSTRAP` | Kafka bootstrap servers |
| `ADMIN_TOKEN` | Bearer token for admin endpoints |
| `ORIGIN_VERIFY` | Shared header expected from CloudFront |
| `API_BASE_URL` | Base URL used by the simulator |
| `SIM_SEED` | Simulator random seed |
| `SIM_TICK_SECONDS` | Simulator interval |
| `METRICS_PORT` | Prometheus metrics port for consumers |

[Configuration reference](docs/reference/configuration.md) lists every variable, the topics and the route catalog fields.

## Development

Run `make test` and `make lint` before pushing. The tests use the real contracts and do not need Kafka or Postgres.

The contract files under `contracts/` are the source of truth for event shapes. The ingress contract accepts four event types. The anomaly detector emits a fifth internal type, `mobility.anomaly.v1`, directly to Kafka; the alert writer consumes it and validates the fields it needs.

To add an ingress event type, add a payload schema, map the type to a topic in `app/ingest.py`, and update the tests. To add a consumer, add a module under `consumers/` and a service in the compose file.

## Cost

The production stack bills for one EC2 instance, its public IPv4 address, CloudFront requests and data transfer, and S3 storage for the static site. The repository does not include a price estimate. Check the AWS pricing pages for the region and instance type.

## Contributing

Create a branch, make a logical commit, run `make test` and `make lint`, and open a pull request. Do not commit secrets. The contract files are the source of truth for event shapes.

## Troubleshooting

Start with [Troubleshooting](docs/how-to/troubleshoot.md). It covers an unhealthy API, origin-header rejections, consumer lag, dead letters and Terraform credential problems.