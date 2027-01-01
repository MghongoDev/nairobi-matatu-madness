# Operations

## Service inventory

The base app stack has 11 services:

- `kafka`, `postgres`
- one-shot `migrate` and `topic-init`
- `api`, `location-writer`, `occupancy-processor`, `anomaly-detector`, `alert-writer`, `route-metrics`, `simulator`

The observability profile adds Prometheus, Grafana and the Kafka exporter. That makes 14 services in total.

The production stack runs the app services on EC2. It does not run the observability profile.

## Logs and metrics

Read logs with Docker or through SSM on the instance:

```
docker compose --env-file .env -f infra/docker-compose.prod.yml logs --tail=100 api
```

The consumers expose Prometheus metrics on port 9102. The API does not expose a metrics endpoint. Use `/api/pipeline/health` for pipeline state.

The local Prometheus configuration scrapes the five consumers and the Kafka exporter. Grafana runs the overview dashboard. These services are local-only in the repository.

## Deployment

The application image is built by CI and pushed to GHCR with `latest` and the commit SHA. The instance runs `IMAGE_TAG=latest`.

Update the instance with the SSM steps in [Deploy to AWS](../how-to/deploy-to-aws.md). The update resets the instance clone to `origin/main`, pulls images and restarts the stack.

Terraform files define the AWS resources for a fresh deployment. The repository contains no Terraform state file, and the running deployment was changed with the AWS CLI, including the port 80 origin and the custom domain. See ADR-0010, ADR-0011 and ADR-0012. Do not run `terraform apply` against the live account without importing or adopting its resources. If you run Terraform in another account, its state contains the generated secret values; keep that state private and configure a remote backend with locking for a team.

For instance recovery, restart order, disk cleanup, consumer group reset and resizing, follow the [operations runbook](../../ops/runbook.md).

## Data and backups

Postgres and Kafka keep data in Docker named volumes locally. The production volumes live on the instance. There is no automated backup or restore drill in the repository.

The API runs a retention job every 24 hours and deletes `vehicle_positions` rows older than 48 hours. Other tables grow until manual cleanup. Topic retention bounds Kafka storage; each topic uses replication factor 1, so there is no replica on another broker.

Before a reset or upgrade, take a Postgres dump:

```
docker compose -f infra/docker-compose.yml exec -T postgres sh -c 'PGPASSWORD=$POSTGRES_PASSWORD pg_dump -U $POSTGRES_USER -d $POSTGRES_DB' > matatu-backup.sql
```

Treat the dump as private. The producer uses `acks=all` and consumers commit after their database writes.

## Cost

The deployed stack uses pay-as-you-go pricing. On 2027-01-01 the CloudFront distribution had an empty `WebACLId` and the account held no CloudFront web ACLs, so WAF is not attached. The CloudFront flat-rate plan requires a web ACL, so that plan is not in use. `aws pricing-plan-manager list-subscriptions` is denied by the organization service control policy for `pricingplanmanager:ListSubscriptions`, so no subscription is part of this setup.

The billable resources are one EC2 instance, its public IPv4 address, CloudFront requests and data transfer, and S3 storage for the static site. The instance type defaults to t3.small in the eu-north-1 region; the resize runbook moves it to m7i-flex.large. The repository does not include a price estimate. Check the AWS pricing pages for current rates.

## Security

- The API checks the CloudFront shared header on `/api/*` and `/ingest/*` when `ORIGIN_VERIFY` is set. `/api/health` is exempt.
- Admin routes require `X-Admin-Token`.
- The security group allows port 80 only from the CloudFront origin-facing managed prefix list.
- SSH is not required. SSM provides command execution and secret reads.
- Terraform generates the secrets and stores them in SSM SecureString parameters under `/matatu/`. `ops/deploy.sh` writes them to the instance `.env` file. A Terraform state for a fresh apply would also hold those values; keep both private.
- The GHCR package is public so the instance can pull it. The image contains application code, not production secrets.
- Do not commit `.env`, any Terraform state or the dashboard credentials.

## Operational checklist

- Check `/api/health` through CloudFront and the origin.
- Check `/api/pipeline/health` for event rate, lag, dead letters and position age.
- Check consumer logs for repeated exceptions and the dead-letter topic for poison messages.
- Check CloudFront and the origin after an image update.
- Confirm the instance disk and the Postgres volume before a long running test.
- Keep the instance `.env` and any Terraform state private.

## Known gaps

- Single instance, no autoscaling or standby.
- No automated backups or restore drill.
- No dead-letter skip or replay tool. `ops/drill-replay.sh` resets the location-writer group as a replay drill.
- Only `vehicle_positions` is pruned by the retention job; other tables and Kafka topics grow.
- No Prometheus or Grafana in production.
- No API metrics endpoint.
- The GHCR package is public.
- The repository contains no Terraform state file.
