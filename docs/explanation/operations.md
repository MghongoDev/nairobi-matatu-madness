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

Terraform owns the AWS infrastructure. Run `plan` before `apply`. The state is local and contains secrets. Keep it out of shared locations.

## Data and backups

Postgres and Kafka keep data in Docker named volumes locally. The production volumes live on the instance. There is no automated backup in the repository.

Before a reset or upgrade, take a Postgres dump. Kafka has no one-line dump in the repository; topic retention is the durability control. The producer uses `acks=all` and consumers commit after their database writes.

## Cost

The billable resources are one EC2 instance, its public IPv4 address, CloudFront requests and data transfer, and S3 storage for the static site. The instance type defaults to t3.small in the eu-north-1 region. The repository does not include a price estimate. Check the AWS pricing pages for current rates.

## Security

- The API checks the CloudFront shared header on `/api/*` and `/ingest/*` when `ORIGIN_VERIFY` is set. `/api/health` is exempt.
- Admin routes require `X-Admin-Token`.
- The security group allows port 8000 from any address. The origin check, not the security group, is the data-route control.
- SSH is not required. SSM provides command execution and secret reads.
- Secrets live in Terraform-managed SSM parameters and the instance `.env`. The Terraform state also contains secret values. Keep both private.
- The GHCR package is public so the instance can pull it. The image contains application code, not production secrets.
- Do not commit `.env`, the Terraform state or the dashboard credentials.

## Operational checklist

- Check `/api/health` through CloudFront and the origin.
- Check `/api/pipeline/health` for event rate, lag, dead letters and position age.
- Check consumer logs for repeated exceptions and the dead-letter topic for poison messages.
- Check CloudFront and the origin after an image update.
- Confirm the instance disk and the Postgres volume before a long running test.
- Keep the Terraform state and the instance `.env` private.

## Known gaps

- Single instance, no autoscaling or standby.
- No automated backups or restore drill.
- No replay or skip command for Kafka messages.
- No automatic data pruning.
- No Prometheus or Grafana in production.
- No API metrics endpoint.
- The GHCR package is public.