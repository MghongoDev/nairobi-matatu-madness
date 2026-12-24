"""Produce validated events to Kafka, or the dead-letter topic.

The producer uses acks=all and enable.idempotence, and keys every event by its
entity so a vehicle's events stay in order. A batch is accepted only after the
producer confirms delivery; a confirmed produce that is lost in the response
would be retried by the simulator and absorbed by the consumers' unique keys.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from confluent_kafka import Producer

from app.config import settings
from app.log import event
from app.schemas import Envelope
from app.validator import parse_envelope, validate_payload

DLT_TOPIC = "mobility.dead-letter.v1"

TOPICS = {
    "vehicle.location.v1": "mobility.vehicle-location.v1",
    "passenger.count.v1": "mobility.passenger-count.v1",
    "traffic.condition.v1": "mobility.traffic-condition.v1",
    "trip.event.v1": "mobility.trip-events.v1",
}


def topic_for(event_type: str) -> str:
    """Map a contract type to its Kafka topic."""
    return TOPICS[event_type]


def event_key(envelope: Envelope) -> str | None:
    """Partition key: the entity whose order must be preserved."""
    data = envelope.data
    if envelope.event_type == "traffic.condition.v1":
        return data.get("route_segment_id")
    return data.get("vehicle_id")


@dataclass
class Result:
    index: int
    event_id: str | None
    status: str
    topic: str | None = None
    partition: int | None = None
    offset: int | None = None
    error: str | None = None


class IngestProducer:
    """One producer per process, flushed per request."""

    def __init__(self) -> None:
        self._producer = Producer(
            {
                "bootstrap.servers": settings.kafka_bootstrap,
                "acks": "all",
                "enable.idempotence": True,
                "linger.ms": 20,
                "batch.size": 65536,
            }
        )
        self._errors: dict[int, str] = {}
        self._meta: dict[int, tuple[int, int]] = {}

    def _on_delivery(self, index: int):
        def callback(err: Any, msg: Any) -> None:
            if err is not None:
                self._errors[index] = err.str()
            else:
                self._meta[index] = (msg.partition(), msg.offset())

        return callback

    def _reject(self, index: int, raw: Any, error: str) -> Result:
        self._send_dead_letter(index, raw, error, "ingress", None, None)
        return Result(index=index, event_id=_event_id(raw), status="rejected", error=error)

    def _send_dead_letter(
        self, index: int, raw: Any, error: str, source: str, partition: int | None, offset: int | None
    ) -> None:
        record = {
            "original": raw,
            "error": error,
            "source_topic": source,
            "partition": partition,
            "offset": offset,
            "received_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            self._producer.produce(
                DLT_TOPIC,
                key=_dead_letter_key(raw),
                value=json.dumps(record, default=str).encode(),
                on_delivery=self._on_delivery(index),
            )
            self._producer.flush(5)
        except Exception as exc:  # the rejection is still reported to the caller
            self._errors[index] = f"dead-letter produce failed: {exc}"

    def publish_many(self, raws: list[Any]) -> list[Result]:
        results: list[Result] = []
        pending: list[tuple[int, Envelope]] = []

        for index, raw in enumerate(raws):
            if not isinstance(raw, dict):
                results.append(self._reject(index, raw, "event is not a JSON object"))
                continue
            envelope, error = parse_envelope(raw)
            if envelope is None:
                results.append(self._reject(index, raw, error or "invalid envelope"))
                continue
            payload_error = validate_payload(envelope.event_type, envelope.data)
            if payload_error:
                results.append(self._reject(index, raw, payload_error))
                continue
            pending.append((index, envelope))

        for index, envelope in pending:
            try:
                self._producer.produce(
                    topic_for(envelope.event_type),
                    key=event_key(envelope),
                    value=envelope.model_dump_json().encode(),
                    on_delivery=self._on_delivery(index),
                )
            except Exception as exc:
                self._errors[index] = str(exc)

        self._producer.flush(10)

        for index, envelope in pending:
            if index in self._errors:
                results.append(
                    Result(index, envelope.event_id, "rejected", error=self._errors.pop(index))
                )
                continue
            partition, offset = self._meta.pop(index, (None, None))
            results.append(
                Result(
                    index=index,
                    event_id=envelope.event_id,
                    status="accepted",
                    topic=topic_for(envelope.event_type),
                    partition=partition,
                    offset=offset,
                )
            )
        event("ingest.flushed", accepted=len(pending) - len(self._errors), rejected=len(results) - len(pending))
        return results


def _event_id(raw: Any) -> str | None:
    if isinstance(raw, dict):
        value = raw.get("event_id")
        if isinstance(value, str):
            return value
    return None


def _dead_letter_key(raw: Any) -> str | None:
    """Keep the original key when we can read it, else null."""
    if not isinstance(raw, dict):
        return None
    data = raw.get("data")
    if isinstance(data, dict):
        for field in ("vehicle_id", "route_segment_id"):
            if data.get(field):
                return str(data[field])
    return None


def record_rejected(rejected: list[Result], raws: list[Any]) -> None:
    """Mirror rejections into a table so pipeline health can see the rate."""
    from app.db import transaction

    rows = [
        (
            r.error or "",
            "ingress",
            None,
            None,
            None,
            json.dumps(raws[r.index], default=str),
        )
        for r in rejected
        if r.status == "rejected"
    ]
    if not rows:
        return
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO dead_letter_events (error, source, topic, partition, kafka_offset, original) "
                "VALUES (%s, %s, %s, %s, %s, %s::jsonb)",
                rows,
            )


producer = IngestProducer()