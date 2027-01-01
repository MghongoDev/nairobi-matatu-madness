# Troubleshooting

## The API is unhealthy

1. Check the stack:

```
docker compose -f infra/docker-compose.yml ps
```

2. Read the API logs:

```
docker compose -f infra/docker-compose.yml logs --tail=100 api
```

3. Check the one-shot services. `migrate` and `topic-init` must exit 0. If they failed, the API will not start. Their logs usually show the schema or Kafka error.

4. Confirm that the API has a database URL:

```
docker compose -f infra/docker-compose.yml exec api python -c "from app.config import settings; print('database configured:', bool(settings.database_url))"
```

This prints only whether the value is present, not the connection string.

## The API returns 403 on /api/vehicles/latest

When `ORIGIN_VERIFY` is set, `/api/*` and `/ingest/*` require the `x-origin-verify` header. `/api/health` is exempt. Check:

- The API has the same `ORIGIN_VERIFY` value as CloudFront.
- The request carries the header. Header names are case-insensitive.
- A direct request to the instance without CloudFront needs the header. A request from another container on the compose network also needs it.

For a local test, set the variable on the API and on every producer that calls it. The simulator sends the header when `ORIGIN_VERIFY` is set in its environment. If you set it only on the API, the simulator receives 403 and exits. Set it on both services in a compose override, then recreate both.

## The simulator stops with a 403

This is the same origin-check problem. The simulator exits instead of retrying forever. Restore the local default by unsetting `ORIGIN_VERIFY`, or set it consistently on the API and the simulator.

## Consumer lag grows

1. Read the lag per group from `/api/pipeline/health` or the Grafana dashboard.
2. Check the consumer logs for a repeated exception. A handler that fails leaves its batch uncommitted and the lag grows.
3. Check the dead-letter topic and `dead_letter_events` for poison messages.
4. Confirm that the consumer has memory and CPU. The compose files set memory limits.

A single partition with lag can be caused by a hot key. The platform keys events by vehicle or route segment. Rebalancing or adding partitions changes the key layout, so plan that change with the consumers.

## Dead letters contain a bad event

Inspect the table or the topic. A consumer dead letter includes the original value, the error and the source topic, partition and offset. An ingress dead letter includes the original value and the error.

For a local inspection:

```
docker compose -f infra/docker-compose.yml exec -T postgres sh -c 'PGPASSWORD=$POSTGRES_PASSWORD psql -U $POSTGRES_USER -d $POSTGRES_DB -c "select id, received_at, source, error from dead_letter_events order by id desc limit 20;"'
```

The repository has no dead-letter skip or replay tool. To replay, produce the original value back to the source topic with a Kafka client. Consumers deduplicate by event ID where their schema has a unique key. Check the handler before reprocessing. `ops/drill-replay.sh` resets the location-writer group as a replay drill and does not read dead letters.

## Terraform commands fail without credentials

The Terraform provider needs credentials from the standard AWS chain. Your laptop has no instance role, so export credentials or configure a profile. Do not print secret values. If you use temporary credentials, export the variables in the same shell that runs Terraform.

The repository contains no Terraform state file, so even with credentials `terraform plan` does not describe the live stack. Use the AWS CLI steps in [Deploy to AWS](deploy-to-aws.md) for live changes. For resets, restarts and resize steps, use the [operations runbook](../../ops/runbook.md).

## Grafana does not show the dashboard

Check that the provisioning files are mounted and that the Grafana logs show the dashboard provisioned. The datasource must be reachable at `http://prometheus:9090` from the Grafana container. The local login is admin with the password admin.

## Ports are already in use

Change `API_PORT` for the API, or stop the conflicting service. The observability ports are 9090, 3000 and 9308.

## Reset the local stack

```
make reset
```

This deletes the Kafka and Postgres volumes. It is the quickest way to clear a corrupted local state.