"""Envelope construction shared by producers and the anomaly detector.

Every event the platform understands has this shape. Keeping it in one place
prevents the simulator and the consumers from drifting apart.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def build_envelope(event_type: str, data: dict[str, Any], producer: str) -> dict[str, Any]:
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "occurred_at": utc_now(),
        "producer": producer,
        "schema_version": "1",
        "data": data,
    }