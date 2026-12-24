#!/usr/bin/env bash
# Replay drill: reset the location-writer group to the earliest offset while it
# is stopped, restart it, and prove the row count does not change.
set -euo pipefail

COMPOSE=(docker compose -f infra/docker-compose.yml)
GROUP="location-writer"
TOPIC="mobility.vehicle-location.v1"
HERE="$(cd "$(dirname "$0")" && pwd)"

count_positions() {
  docker exec matatu-postgres-1 psql -U matatu -d matatu -t -c \
    "SELECT count(*) FROM vehicle_positions" | tr -d ' '
}

"${COMPOSE[@]}" stop simulator

# Drain the writer so the baseline covers everything already in the topic.
for _ in $(seq 1 120); do
  if [ "$("$HERE/lag.sh" "$GROUP" "$TOPIC")" = "0" ]; then break; fi
  sleep 2
done

"${COMPOSE[@]}" stop location-writer
before="$(count_positions)"
echo "positions before replay: $before"

"${COMPOSE[@]}" run --rm --entrypoint bash kafka -c '
  /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:9092 \
    --group "$1" --topic "$2" --reset-offsets --to-earliest --execute
' _ "$GROUP" "$TOPIC"
"${COMPOSE[@]}" start location-writer

for _ in $(seq 1 120); do
  lag="$("$HERE/lag.sh" "$GROUP" "$TOPIC")"
  if [ "$lag" = "0" ]; then break; fi
  sleep 2
done

after="$(count_positions)"
"${COMPOSE[@]}" start simulator
echo "positions after replay:  $after"
if [ "$before" = "$after" ]; then
  echo "PASS: replay added no rows (idempotent writes)"
else
  echo "FAIL: row count changed from $before to $after"
  exit 1
fi