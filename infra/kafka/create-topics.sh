#!/usr/bin/env bash
# Create the six topics from the implementation guide. Safe to re-run.
set -euo pipefail

BOOTSTRAP="${BOOTSTRAP:-localhost:9092}"
KAFKA_BIN="${KAFKA_BIN:-/opt/kafka/bin}"

create_topic() {
  local name="$1" partitions="$2" retention_ms="$3" cleanup="$4"
  if "$KAFKA_BIN/kafka-topics.sh" --bootstrap-server "$BOOTSTRAP" --describe --topic "$name" >/dev/null 2>&1; then
    echo "exists  $name"
    return 0
  fi
  "$KAFKA_BIN/kafka-topics.sh" --bootstrap-server "$BOOTSTRAP" \
    --create --topic "$name" --partitions "$partitions" --replication-factor 1 \
    --config "retention.ms=$retention_ms" \
    --config "cleanup.policy=$cleanup" \
    --config "retention.bytes=-1" >/dev/null
  echo "created $name (partitions=$partitions, retention=${retention_ms}ms)"
}

# topic name | partitions | retention ms | cleanup
create_topic mobility.vehicle-location.v1    3  21600000  delete
create_topic mobility.passenger-count.v1     3  86400000  delete
create_topic mobility.traffic-condition.v1   1  86400000  delete
create_topic mobility.trip-events.v1         1  604800000 delete
create_topic mobility.anomalies.v1           1  604800000 delete
create_topic mobility.dead-letter.v1         1  604800000 delete