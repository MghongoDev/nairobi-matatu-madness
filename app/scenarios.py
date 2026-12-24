"""Scenario triggers written by the admin endpoints and read by the simulators.

One row holds a small JSON document, so a scenario is one update and every
simulator sees the same state. Each scenario carries an expiry; the read side
drops expired fields without a cleanup job.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.db import fetch_one, transaction

SCENARIOS = {
    "traffic-jam": "jam_until",
    "off-route": "off_route_until",
    "fare-spike": "fare_spike_until",
    "overload": "overload_until",
}

DEFAULT_STATE: dict[str, Any] = {
    "jam_vehicle": None,
    "off_route_vehicle": None,
    "overload_vehicle": None,
    "jam_until": None,
    "off_route_until": None,
    "fare_spike_until": None,
    "overload_until": None,
}


def current_state() -> dict[str, Any]:
    """Return the live state, with expired windows cleared."""
    row = fetch_one("SELECT value, updated_at FROM scenario_state WHERE id = 1")
    state = {**DEFAULT_STATE, **(row["value"] if row else DEFAULT_STATE)}
    now = datetime.now(timezone.utc)
    for field in ("jam_until", "off_route_until", "fare_spike_until", "overload_until"):
        deadline = state.get(field)
        if deadline and datetime.fromisoformat(deadline) < now:
            state[field] = None
    state["active"] = [
        name for name, field in SCENARIOS.items() if state.get(field)
    ]
    return state


def _write(mutator) -> dict[str, Any]:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO scenario_state (id, value) VALUES (1, '{}'::jsonb) "
                "ON CONFLICT (id) DO NOTHING"
            )
            cur.execute("SELECT value FROM scenario_state WHERE id = 1 FOR UPDATE")
            state = {**DEFAULT_STATE, **cur.fetchone()[0]}
            mutator(state)
            cur.execute(
                "UPDATE scenario_state SET value = %s::jsonb, updated_at = NOW() WHERE id = 1",
                (json_dumps(state),),
            )
    return current_state()


def json_dumps(state: dict[str, Any]) -> str:
    import json

    return json.dumps(state, default=str)


def trigger(name: str, minutes: int) -> dict[str, Any]:
    """Apply one scenario for the requested number of minutes."""
    field = SCENARIOS[name]
    target = datetime.now(timezone.utc) + timedelta(minutes=minutes)

    def mutate(state: dict[str, Any]) -> None:
        state[field] = target.isoformat()
        if name == "traffic-jam":
            state["jam_vehicle"] = None
        elif name == "off-route":
            state["off_route_vehicle"] = state.get("off_route_vehicle") or "veh-001"
        elif name == "fare-spike":
            state["fare_spike_vehicle"] = None
        elif name == "overload":
            state["overload_vehicle"] = state.get("overload_vehicle") or "veh-003"

    return _write(mutate)