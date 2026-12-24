"""JSON logging to stdout. One line per event makes `docker logs` readable."""

from __future__ import annotations

import json
import logging
import sys
from typing import Any

log = logging.getLogger("matatu")


def configure(level: str = "INFO") -> None:
    logging.basicConfig(
        stream=sys.stdout,
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(message)s",
    )


def event(event: str, level: int = logging.INFO, **fields: Any) -> None:
    """Emit one JSON record. The event name is the first field for grepping."""
    record = {"event": event, **fields}
    log.log(level, json.dumps(record, default=str))