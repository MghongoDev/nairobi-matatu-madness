"""Shared plumbing for the five consumer groups.

The rule that matters: offsets commit only after the database transaction
commits. A crash between the two can duplicate a message; the unique keys in
the schema make that harmless. Committing first would lose the message.
"""

from __future__ import annotations

import json
import signal
import threading
import time
from typing import Any, Callable

from confluent_kafka import Consumer, KafkaError, Producer, Message
from prometheus_client import Counter, Gauge, Histogram, start_http_server

from app.config import settings
from app.log import event, configure

configure()

messages_consumed = Counter("consumer_messages_consumed_total", "Messages consumed", ["group"])
messages_failed = Counter("consumer_messages_failed_total", "Messages routed to DLT", ["group"])
group_lag = Gauge("consumer_group_lag", "Committed-to-end lag", ["group", "topic", "partition"])
processing_seconds = Histogram(
    "consumer_processing_seconds", "Handler time", ["group"], buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5)
)

DLT_TOPIC = "mobility.dead-letter.v1"


def build_consumer(group: str, topics: list[str]) -> Consumer:
    """Manual commit, earliest reset, and a commit on partition revoke."""
    consumer = Consumer(
        {
            "bootstrap.servers": settings.kafka_bootstrap,
            "group.id": group,
            "enable.auto.commit": False,
            "auto.offset.reset": "earliest",
        }
    )
    consumer.subscribe(topics, on_revoke=lambda c, parts: c.commit(asynchronous=False, offsets=parts))
    return consumer


def subscribe(consumer: Consumer, topics: list[str]) -> None:
    consumer.subscribe(topics)


def dead_letter_producer() -> Producer:
    return Producer(
        {
            "bootstrap.servers": settings.kafka_bootstrap,
            "acks": "all",
            "enable.idempotence": True,
        }
    )


def send_dead_letter(
    producer: Producer,
    raw: bytes,
    error: str,
    source_topic: str,
    partition: int | None,
    offset: int | None,
) -> None:
    """Publish the poison message with its origin, so it can be replayed."""
    record = {
        "original": raw.decode("utf-8", errors="replace"),
        "error": error,
        "source_topic": source_topic,
        "partition": partition,
        "offset": offset,
        "received_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    producer.produce(DLT_TOPIC, value=json.dumps(record).encode())
    producer.flush(5)


def parse_raw(raw: bytes | None) -> tuple[dict | None, str | None]:
    """Decode and validate one Kafka value, returning the payload or an error."""
    if raw is None:
        return None, "empty value"
    try:
        body = json.loads(raw)
    except json.JSONDecodeError as exc:
        return None, f"invalid JSON: {exc}"
    if not isinstance(body, dict):
        return None, "event is not a JSON object"
    from app.validator import parse_envelope, validate_payload

    envelope, error = parse_envelope(body)
    if envelope is None:
        return None, error or "invalid envelope"
    payload_error = validate_payload(envelope.event_type, envelope.data)
    if payload_error:
        return None, payload_error
    return body, None


def consume_forever(
    group: str,
    topics: list[str],
    handle: Callable[[Message, Producer], None],
    on_tick: Callable[[], None] | None = None,
) -> None:
    """Run one consumer group until SIGTERM. Commits after the handler returns.

    on_tick, when supplied, runs on each idle second, which lets one group do
    periodic work (the stale sweep, the metrics refresh) while still consuming.
    """
    consumer = build_consumer(group, topics)
    producer = dead_letter_producer()
    stopping = threading.Event()

    def stop(_signum, _frame) -> None:
        stopping.set()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    subscribe(consumer, topics)
    event("consumer.started", group=group, topics=topics)

    def update_lag() -> None:
        """Expose per-partition lag so the API can show it without admin calls."""
        try:
            for partition in consumer.assignment():
                committed = consumer.committed([partition])[0].offset
                _, high = consumer.get_watermark_offsets(partition)
                lag = max(0, high - committed) if committed is not None and committed >= 0 else 0
                group_lag.labels(group, partition.topic, str(partition.partition)).set(lag)
        except Exception as exc:
            event("lag.update_failed", group=group, error=str(exc))

    start_http_server(settings.metrics_port)
    try:
        while not stopping.is_set():
            messages = consumer.consume(num_messages=200, timeout=1.0)
            if not messages:
                update_lag()
                if on_tick is not None:
                    on_tick()
                continue
            ready = [m for m in messages if m.error() is None]
            failed = [m for m in messages if m.error() is not None]
            for message in failed:
                if message.error().code() == KafkaError._PARTITION_EOF:
                    continue
                messages_failed.labels(group=group).inc()
                event("consumer.kafka_error", group=group, error=str(message.error()))
            if not ready:
                update_lag()
                continue

            started = time.perf_counter()
            try:
                for message in ready:
                    messages_consumed.labels(group=group).inc()
                    handle(message, producer)
                consumer.commit(asynchronous=False)
                update_lag()
                processing_seconds.labels(group=group).observe(time.perf_counter() - started)
            except Exception as exc:
                # No commit: the batch is redelivered. Handlers are idempotent.
                messages_failed.labels(group=group).inc()
                event("consumer.batch_failed", group=group, error=str(exc))
    finally:
        consumer.close()