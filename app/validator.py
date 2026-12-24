"""Schema registry and per-event validation.

The JSON Schema files under contracts/ are the contract. This module loads them
once and reports the first error as a short string the ingress can log and store
in the dead-letter topic.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from app.schemas import Envelope

PAYLOAD_SCHEMAS = {
    "vehicle.location.v1": "vehicle.location.v1.json",
    "passenger.count.v1": "passenger.count.v1.json",
    "traffic.condition.v1": "traffic.condition.v1.json",
    "trip.event.v1": "trip.event.v1.json",
    "mobility.anomaly.v1": "mobility.anomaly.v1.json",
}


class SchemaRegistry:
    """Loaded once per process. A broken schema fails at startup, not per event."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self._validators: dict[str, Any] = {}
        self._load()

    def _load(self) -> None:
        specs = {"envelope": "envelope.v1.json", **PAYLOAD_SCHEMAS}
        for name, filename in specs.items():
            try:
                schema = json.loads((self.directory / filename).read_text())
                Draft202012Validator.check_schema(schema)
            except (OSError, SchemaError) as exc:
                raise RuntimeError(f"schema {filename} is invalid: {exc}") from exc
            self._validators[name] = Draft202012Validator(schema)

    def envelope_errors(self, raw: dict[str, Any]) -> list[Any]:
        return sorted(self._validators["envelope"].iter_errors(raw), key=lambda e: e.path)

    def payload_errors(self, event_type: str, data: dict[str, Any]) -> list[Any]:
        validator = self._validators.get(event_type)
        if validator is None:
            return []
        return sorted(validator.iter_errors(data), key=lambda e: e.path)


_registry: SchemaRegistry | None = None


def registry(directory: Path | None = None) -> SchemaRegistry:
    """Return the process-wide registry, loading it on first use."""
    global _registry
    if _registry is None:
        from app.config import settings

        _registry = SchemaRegistry(directory or settings.contracts_dir)
    return _registry


def parse_envelope(raw: dict[str, Any]) -> tuple[Envelope | None, str | None]:
    """Validate the envelope shape, returning the model or a readable error."""
    try:
        envelope = Envelope.model_validate(raw)
    except Exception as exc:
        return None, str(exc).splitlines()[0][:300]
    errors = registry().envelope_errors(raw)
    if errors:
        return None, describe_errors(errors)
    return envelope, None


def validate_payload(event_type: str, data: dict[str, Any]) -> str | None:
    """Return None when the payload obeys its schema, else a first-error string."""
    errors = registry().payload_errors(event_type, data)
    return None if not errors else describe_errors(errors)


def describe_errors(errors: list[Any]) -> str:
    """One readable line per violation, capped for log and dead-letter sizes."""
    if not errors:
        return "ok"
    parts = [f"{'/'.join(str(p) for p in e.path) or '<root>'}: {e.message}" for e in errors[:3]]
    if len(errors) > 3:
        parts.append(f"... and {len(errors) - 3} more")
    return "; ".join(parts)