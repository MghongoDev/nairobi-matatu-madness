# Run locally

## Makefile targets

| Target | What it does |
| --- | --- |
| `make up` | Copies `.env.example` to `.env` if needed, builds and starts the stack |
| `make down` | Stops the stack and keeps the volumes |
| `make reset` | Deletes the volumes and restarts the stack |
| `make logs` | Shows the last 100 log lines and follows |
| `make topics` | Lists Kafka topics |
| `make seed` | Runs the demo backfill inside the API container |
| `make test` | Runs the test suite, using `.venv/bin/python` when present |
| `make lint` | Compiles the Python packages |
| `make docs-check` | Runs the documentation and relative-link checks |
| `make up-obs` | Starts Prometheus, Grafana and the Kafka exporter with the obs profile |
| `make ps` | Lists container status |

## Seed data

`make seed` runs `python -m app.seed_demo` with the defaults: 30 minutes of history at a 5-second tick, 10 vehicles per route. It produces location and passenger-count events. It does not produce trip events or traffic conditions. Consumers process the backfill like live traffic.

The backfill is useful when a fresh stack has no history. The simulator already produces live data.

## Logs

Follow all services:

```
make logs
```

Follow one service:

```
docker compose -f infra/docker-compose.yml logs -f --tail=100 api
```

Common service names are `api`, `location-writer`, `occupancy-processor`, `anomaly-detector`, `alert-writer`, `route-metrics`, `simulator`, `kafka` and `postgres`.

## Ports

| Port | Service | Exposure |
| --- | --- | --- |
| 8000 | API | Host |
| 9090 | Prometheus | Host, obs profile |
| 3000 | Grafana | Host, obs profile |
| 9308 | Kafka exporter | Host, obs profile |
| 9092 | Kafka | Internal compose network only |
| 5432 | Postgres | Internal compose network only |

Set `API_PORT` before `make up` to change the API host port. The compose file reads the same variable.

## Tests and lint

```
make test
make lint
make docs-check
```

`make test` runs 10 tests: 9 pass and 1 integration test skips unless `DATABASE_URL` points at a disposable Postgres. The unit tests use the contracts and pure rule functions and need neither Kafka nor Postgres. The lint target compiles `app`, `consumers` and `simulators`. `make docs-check` checks the Markdown files and relative links.

## Clean restart

```
make reset
```

This runs `docker compose down -v` and then `make up`. It deletes Kafka and Postgres data. Use it only when you do not need the local data.

If a service stays unhealthy, see [Troubleshooting](troubleshoot.md).