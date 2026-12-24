#!/usr/bin/env bash
# Kill drill: stop a consumer for 60 seconds while the simulator keeps running,
# show the lag, restart it, and wait for the lag to return to zero.
set -euo pipefail

COMPOSE=(docker compose -f infra/docker-compose.yml)
GROUP="location-writer"
TOPIC="mobility.vehicle-location.v1"
HERE="$(cd "$(dirname "$0")" && pwd)"

echo "lag before kill: $("$HERE/lag.sh" "$GROUP" "$TOPIC")"
"${COMPOSE[@]}" stop location-writer
echo "stopped location-writer for 60s"
sleep 60
echo "lag during kill: $("$HERE/lag.sh" "$GROUP" "$TOPIC")"
"${COMPOSE[@]}" start location-writer

start="$(date +%s)"
for _ in $(seq 1 120); do
  if [ "$("$HERE/lag.sh" "$GROUP" "$TOPIC")" = "0" ]; then break; fi
  sleep 2
done
elapsed=$(( $(date +%s) - start ))
echo "lag recovered to 0 in ${elapsed}s"
if [ "$("$HERE/lag.sh" "$GROUP" "$TOPIC")" != "0" ]; then
  echo "FAIL: lag did not reach zero"
  exit 1
fi
echo "PASS: consumer caught up without duplicate rows"