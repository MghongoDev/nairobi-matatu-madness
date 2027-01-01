# Observe and recover

## View the local dashboard

```
make up-obs
```

Prometheus is on port 9090. Grafana is on port 3000. Sign in as admin with the password admin. The login is local to this stack.

The overview dashboard shows:

- All scrape targets up, using `min(up)`.
- Consumer lag per group.
- Messages consumed per second per group.

Prometheus scrapes the five consumer endpoints on port 9102 and the Kafka exporter on 9308. The API does not expose a Prometheus metrics endpoint. Use `/api/pipeline/health` for API-level pipeline state.

## Read pipeline health

```
curl http://localhost:8000/api/pipeline/health
```

The response includes:

- `events_per_second`: positions in the last minute divided by 60.
- `lag_by_group`: total lag per consumer group, summed from the consumer metrics. A failed lookup reports -1.
- `dead_last_hour`: ingress rejections in the last hour.
- `newest_position_age_s`: age of the newest position.
- `stale`: true when the newest position is missing or older than 90 seconds.
- `checked_at`: the query time.

When origin verification is enabled, call this endpoint from a container or add the header. It is an `/api/*` route and is not exempt.

## Inspect alerts

```
curl "http://localhost:8000/api/alerts?limit=20"
```

The alert list includes the type, severity, vehicle, route, evidence and detection time. The detector applies five rules and raises these alert types:

- `stale_location`
- `impossible_speed`
- `off_route`
- `over_capacity`
- `implausible_fare`

## Trigger a scenario

Admin endpoints require the `X-Admin-Token` header:

```
curl -X POST "http://localhost:8000/api/admin/scenarios/overload?minutes=10" -H "X-Admin-Token: $ADMIN_TOKEN"
curl http://localhost:8000/api/admin/scenarios -H "X-Admin-Token: $ADMIN_TOKEN"
```

The available scenarios are `traffic-jam`, `off-route`, `fare-spike` and `overload`. Each accepts a duration in minutes, from 1 to 120. The scenario state is stored in one row and expires without a cleanup job.

The simulator reads the scenario state and changes the affected vehicles. The anomaly detector then produces alerts.

## Inspect dead letters

Use the psql command from [Troubleshooting](troubleshoot.md). The table shows ingress rejections. The Kafka topic `mobility.dead-letter.v1` holds consumer dead letters with their source.

The repository has no dead-letter skip or replay tool. To reprocess a message, produce the original value to the source topic with a Kafka client. Check the handler and the schema first. Consumers deduplicate by event ID where they have a unique key. `ops/drill-replay.sh` resets the location-writer group to the earliest offset as a replay drill; it does not read dead letters.

## Recover a stuck consumer

1. Check the consumer logs and the lag per partition.
2. If a handler fails repeatedly, the batch stays uncommitted. Inspect the dead-letter output and the handler.
3. Restart the consumer after the fix. The committed offset determines where it resumes.
4. If a partition is blocked by a poison message that the handler cannot skip, drain or rework the message. The repository includes no skip tool.

For restart order, consumer group reset, disk cleanup and resizing on the instance, use the [operations runbook](../../ops/runbook.md).

## Back up data

The local stack keeps Kafka and Postgres in Docker named volumes. `make reset` deletes them. There is no automated backup in the repository.

Before an upgrade or reset, take a Postgres dump:

```
docker compose -f infra/docker-compose.yml exec -T postgres sh -c 'PGPASSWORD=$POSTGRES_PASSWORD pg_dump -U $POSTGRES_USER -d $POSTGRES_DB' > matatu-backup.sql
```

Treat the dump as sensitive. It contains route and event data, not credentials, but keep it private.

The API runs a retention job every 24 hours and deletes `vehicle_positions` rows older than 48 hours, so the newest two days limit what a dump can restore for positions. Other tables grow until manual cleanup. Kafka does not have a comparable one-line dump in the repository. Topic retention bounds Kafka storage, and replication factor 1 means there is no replica on another broker.
