# Runbook

## Restart order

Use ops/restart.sh. It stops the consumers, starts the database and topics, starts the API, waits for the health endpoint, then starts the consumers and the simulator. Manual recovery follows the same order. Do not start a consumer before the API is healthy.

## Disk-full recovery

Check the host and the Docker volume:

df -h /
docker system df

The nightly job deletes vehicle_positions rows older than 48 hours. If the disk is full and the job has not run:

docker compose --env-file .env -f infra/docker-compose.prod.yml exec api python -m app.retention --older-than-hours 48
docker compose --env-file .env -f infra/docker-compose.prod.yml exec postgres psql -U matatu -d matatu -c "SELECT count(*), min(occurred_at), max(occurred_at) FROM vehicle_positions;"

If Kafka is the cause, stop the stack, remove unused images and build cache, then restart with ops/restart.sh. If the database is the cause, run the retention job and check the table size. If the disk is still full, resize the instance with ops/resize.sh m7i-flex.large.

## Consumer group reset

Use ops/drill-replay.sh for the full replay drill. To reset one group to the earliest offset while the consumer is stopped:

docker compose --env-file .env -f infra/docker-compose.prod.yml stop location-writer
docker compose --env-file .env -f infra/docker-compose.prod.yml run --rm --entrypoint bash kafka -c '/opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:9092 --group location-writer --topic mobility.vehicle-location.v1 --reset-offsets --to-earliest --execute'
docker compose --env-file .env -f infra/docker-compose.prod.yml start location-writer

## Resize

Run ops/resize.sh m7i-flex.large to move from t3.small to the larger type, or ops/resize.sh t3.small to move back. The script stops the stack, stops the instance, changes the type, starts it, brings up the observability profile, and waits for the API health. The Elastic IP stays attached, so the CloudFront origin stays valid. Grafana listens on port 3000 inside the instance and is not public.

## Grafana over SSM

Grafana listens on 3000 inside the instance. Open a port-forward to it from your laptop:

aws ssm start-session --target i-... --document-name AWS-StartPortForwardingSessionToRemoteHost --parameters '{"host":["172.31.15.203"],"portNumber":["3000"],"localPortNumber":["3000"]}'

Then open http://localhost:3000. Replace i-... with the instance ID and 172.31.15.203 with the instance private IP. SSM rejects localhost and 127.0.0.1 as the host, so use the private address. The security group does not allow 3000 from the internet.