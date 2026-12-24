#!/usr/bin/env bash
# Roll the instance to a tag. Run on the instance or over SSM:
#   ./ops/deploy.sh latest
#   ./ops/deploy.sh sha-1234567
set -euo pipefail

cd /opt/matatu/app
TAG="${1:-latest}"
export IMAGE_TAG="$TAG"

docker compose -f infra/docker-compose.prod.yml pull
docker compose -f infra/docker-compose.prod.yml up -d --remove-orphans

for _ in $(seq 1 30); do
  if curl -fsS http://localhost:8000/api/health >/dev/null 2>&1; then
    echo "deployed $TAG and the API is healthy"
    exit 0
  fi
  sleep 2
done

echo "API did not become healthy after deploying $TAG" >&2
docker compose -f infra/docker-compose.prod.yml logs --tail=50 api
exit 1