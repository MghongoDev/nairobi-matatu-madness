# Getting started

This tutorial walks through a local run of the stack. You will start the services, generate simulated events, run the tests, and open the dashboard.

## What you need

- Git.
- Docker with Compose v2.
- GNU make.
- Python 3.12 only if you want to run the tests outside the containers. The stack itself runs in Docker.

Clone the repository:

```
git clone https://github.com/MghongoDev/nairobi-matatu-madness.git
cd nairobi-matatu-madness
```

For an isolated test environment:

```
python3 -m venv .venv
. .venv/bin/activate
pip install -r app/requirements.txt pytest
```

`make test` uses `.venv/bin/python` when that file exists. Otherwise it uses `python`, so activate the environment or install pytest globally.

## Start the stack

```
make up
```

The first run builds the app image and starts 11 services, including the one-shot `migrate` and `topic-init` containers. The Makefile copies `.env.example` to `.env` when `.env` is missing.

Wait for the API to report healthy. Then run:

```
curl http://localhost:8000/api/health
```

The response is `{"status":"ok"}`.

## Generate and inspect data

The simulator starts with the stack and produces events every few seconds. After about a minute, run:

```
curl http://localhost:8000/api/pipeline/health
curl http://localhost:8000/api/vehicles/latest
```

The pipeline payload shows an event rate, per-group lag, dead-letter count for the last hour, the newest position age and a stale flag. The vehicles endpoint returns one row per vehicle with position, speed, passenger count, capacity and occupancy ratio.

Run the tests:

```
make test
```

Expected: 9 passed, 1 skipped. `make test` runs 10 tests: 9 pass and 1 integration test skips unless `DATABASE_URL` points at a disposable Postgres. `make lint` compiles the Python packages, and `make docs-check` runs the documentation checks.

## Optional observability

```
make up-obs
```

Prometheus listens on port 9090 and Grafana on port 3000. Open http://localhost:3000 and sign in as admin with the password admin. This password is local to the observability stack. Do not reuse it anywhere else.

The overview dashboard shows whether scrape targets are up, consumer lag and the message consumption rate.

## Stop and reset

```
make down
```

`make down` stops the containers and keeps the volumes. `make reset` deletes the volumes and starts the stack again. The reset removes Kafka and Postgres data.

## Next steps

- Read [Run locally](../how-to/run-locally.md) for the Makefile targets.
- Read the [API reference](../reference/api.md) for the endpoints.
- Read [Troubleshooting](../how-to/troubleshoot.md) if a service stays unhealthy.
- Read the [operations runbook](../../ops/runbook.md) for recovery steps.
- Look up terms in the [Glossary](../../GLOSSARY.md).