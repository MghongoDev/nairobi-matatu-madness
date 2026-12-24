#!/usr/bin/env bash
# Roll the instance to a tag, writing its .env from SSM Parameter Store.
# Run on the instance or over SSM:
#   ./ops/deploy.sh latest
#   ./ops/deploy.sh sha-1234567
set -euo pipefail

cd /opt/matatu/app
TAG="${1:-latest}"
IMDS_TOKEN="$(curl -fsS -X PUT http://169.254.169.254/latest/api/token \
  -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')"
REGION="$(curl -fsS -H "X-aws-ec2-metadata-token: $IMDS_TOKEN" \
  http://169.254.169.254/latest/meta-data/placement/region)"

ssm_value() {
  aws ssm get-parameter --region "$REGION" --name "$1" --with-decryption \
    --query Parameter.Value --output text
}

POSTGRES_PASSWORD="$(ssm_value /matatu/postgres-password)"
ADMIN_TOKEN="$(ssm_value /matatu/admin-token)"
ORIGIN_VERIFY="$(ssm_value /matatu/origin-verify)"

{
  printf 'POSTGRES_DB=matatu\n'
  printf 'POSTGRES_USER=matatu\n'
  printf 'POSTGRES_PASSWORD=%s\n' "$POSTGRES_PASSWORD"
  printf 'DATABASE_URL=postgresql://matatu:%s@postgres:5432/matatu\n' "$POSTGRES_PASSWORD"
  printf 'ADMIN_TOKEN=%s\n' "$ADMIN_TOKEN"
  printf 'ORIGIN_VERIFY=%s\n' "$ORIGIN_VERIFY"
  printf 'IMAGE_TAG=%s\n' "$TAG"
} > .env
chmod 600 .env

COMPOSE=(docker compose --env-file .env -f infra/docker-compose.prod.yml)
"${COMPOSE[@]}" pull
"${COMPOSE[@]}" up -d --remove-orphans

for _ in $(seq 1 30); do
  if curl -fsS http://localhost:8000/api/health >/dev/null 2>&1; then
    echo "deployed $TAG and the API is healthy"
    exit 0
  fi
  sleep 2
done

echo "API did not become healthy after deploying $TAG" >&2
"${COMPOSE[@]}" logs --tail=50 api
exit 1
