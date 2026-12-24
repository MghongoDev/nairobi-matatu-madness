"""Each anomaly rule is a pure function so its boundaries are testable.

Thresholds come from the implementation guide. None of these functions touch
the network or the database.
"""

from __future__ import annotations

from datetime import datetime, timedelta

IMPOSSIBLE_SPEED_KPH = 120
OFF_ROUTE_METRES = 150
STALE_SECONDS = 60


def impossible_speed(speed_kph: float) -> bool:
    """A matatú cannot exceed this on a straight line between pings."""
    return speed_kph > IMPOSSIBLE_SPEED_KPH


def off_route(distance_metres: float) -> bool:
    """Beyond this distance from the route line, the position is not on it."""
    return distance_metres > OFF_ROUTE_METRES


def over_capacity(passenger_count: int, capacity: int) -> bool:
    """More passengers than the vehicle was built for."""
    return passenger_count > capacity


def fare_outside_band(fare_kes: float, fare_min: float, fare_max: float) -> bool:
    """A fare below the minimum or above the maximum for the route."""
    return fare_kes < fare_min or fare_kes > fare_max


def is_stale(last_seen: datetime, now: datetime, stale_seconds: int = STALE_SECONDS) -> bool:
    """No ping for longer than the threshold. Both times must be aware."""
    if last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=None)
    if now.tzinfo is None:
        now = now.replace(tzinfo=None)
    return (now - last_seen) > timedelta(seconds=stale_seconds)