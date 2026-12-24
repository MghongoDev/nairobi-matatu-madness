#!/usr/bin/env bash
# Print the total lag of one consumer group on one topic (sum over partitions).
# Used by the drills and the runbook instead of scraping admin APIs.
set -euo pipefail

GROUP="${1:?usage: lag.sh GROUP TOPIC}"
TOPIC="${2:?usage: lag.sh GROUP TOPIC}"
COMPOSE_FILE="$(cd "$(dirname "$0")/.." && pwd)/infra/docker-compose.yml"

docker compose -f "$COMPOSE_FILE" run --rm --entrypoint bash kafka -c "
  /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:9092 \
    --describe --group '$GROUP' \
    | awk 'NF>=6 {for (i=1;i<=NF;i++) if (\$i ~ /^[0-9]+$/) last=\$i} END {print last+0}'
"