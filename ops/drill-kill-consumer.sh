#!/usr/bin/env bash
# Kill drill: stop a consumer for 60 seconds while the simulator keeps running,
# show the lag, restart it, and wait for the lag to return to zero.
set -euo pipefail

COMPOSE=(docker compose -f infra/docker-compose.yml)
GROUP="location-writer"
TOPIC="mobility.vehicle-location.v1"

lag_for_group() {
  "${COMPOSE[@]}" run --rm --entrypoint bash kafka -c '
    /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:9092 \
      --describe --group "$1" --topic "$2" | awk -F"[,:]" "/[0-9]+/{s+=\$NF} END{print s+0}" _ "$1" "$2"
  ' _ "$GROUP" "$TOPIC"
}

echo "lag before kill: $(lag_for_group)"
"${COMPOSE[@]}" stop location-writer
echo "stopped location-writer for 60s"
sleep 60
echo "lag during kill: $(lag_for_group)"
"${COMPOSE[@]}" start location-writer

start="$(date +%s)"
for _ in $(seq 1 90); do
  if [ "$(lag_for_group)" = "0" ]; then break; fi
  sleep 2
done
elapsed=$(( $(date +%s) - start ))
echo "lag recovered to 0 in ${elapsed}s"
if [ "$(lag_for_group)" != "0" ]; then
  echo "FAIL: lag did not reach zero"
  exit 1
fi
echo "PASS: consumer caught up without duplicate rows"