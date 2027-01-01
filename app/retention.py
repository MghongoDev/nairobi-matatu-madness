"""Retention job for vehicle position history (#10).

The API container runs this every 24 hours. It deletes positions older than
48 hours so disk use stays bounded.
"""

from __future__ import annotations

import argparse

from app.db import transaction

RETENTION_HOURS = 48


def prune_vehicle_positions(older_than_hours: int = RETENTION_HOURS) -> int:
    """Delete vehicle_positions rows older than the retention window."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM vehicle_positions "
                "WHERE occurred_at < now() - make_interval(hours => %s)",
                (older_than_hours,),
            )
            return cur.rowcount


def main() -> None:
    parser = argparse.ArgumentParser(description="Prune old vehicle positions.")
    parser.add_argument(
        "--older-than-hours",
        type=int,
        default=RETENTION_HOURS,
        help="Retention window in hours (default: 48).",
    )
    args = parser.parse_args()
    deleted = prune_vehicle_positions(args.older_than_hours)
    print(f"deleted {deleted} vehicle_positions rows older than {args.older_than_hours}h")


if __name__ == "__main__":
    main()