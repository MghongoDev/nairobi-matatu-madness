#!/bin/bash
set -euo pipefail
exec > >(tee -a /var/log/user-data.log) 2>&1

dnf install -y docker git
systemctl enable --now docker

mkdir -p /opt/matatu
git clone https://github.com/MghongoDev/nairobi-matatu-madness.git /opt/matatu/app
cd /opt/matatu/app

cat > .env <<EOF
POSTGRES_DB=matatu
POSTGRES_USER=matatu
POSTGRES_PASSWORD=${postgres_password}
DATABASE_URL=postgresql://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/${POSTGRES_DB}
ADMIN_TOKEN=${admin_token}
ORIGIN_VERIFY=${origin_verify}
IMAGE_TAG=latest
EOF

chmod 600 .env

for i in 1 2 3 4 5 6 7 8 9 10; do
  if docker compose --env-file .env -f infra/docker-compose.prod.yml up -d; then
    exit 0
  fi
  sleep 15
done

echo "stack failed to start" >&2
exit 1