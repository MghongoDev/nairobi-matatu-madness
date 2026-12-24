#!/usr/bin/env bash
# Restart order for the stack: consumers stop before producers and start again
# after the API is healthy. Used by the runbook and by manual recovery.
set -euo pipefail

COMPOSE=(docker compose -f infra/docker-compose.yml)

echo "stopping consumers"
"${COMPOSE[@]}" stop alert-writer anomaly-detector route-metrics occupancy-processor location-writer

echo "ensuring the database and topics are up"
"${COMPOSE[@]}" up -d postgres kafka topic-init migrate

echo "starting the API"
"${COMPOSE[@]}" up -d api
for _ in $(seq 1 30); do
  if curl -fsS http://localhost:8000/api/health >/dev/null 2>&1; then break; fi
  sleep 2
done

echo "starting consumers"
"${COMPOSE[@]}" up -d location-writer occupancy-processor anomaly-detector alert-writer route-metrics
"${COMPOSE[@]}" up -d simulator

echo "done"