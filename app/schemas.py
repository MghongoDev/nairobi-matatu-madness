"""Ingress request models. The envelope is strict; the payload is validated
against the JSON Schema in contracts/ so the schema files stay the source of
truth for producers."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

EventTypes = Literal[
    "vehicle.location.v1",
    "passenger.count.v1",
    "traffic.condition.v1",
    "trip.event.v1",
    "mobility.anomaly.v1",
]


class Envelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    event_type: EventTypes
    occurred_at: str
    producer: str
    schema_version: str
    data: dict[str, Any]


class IngestRequest(BaseModel):
    events: list[dict[str, Any]]