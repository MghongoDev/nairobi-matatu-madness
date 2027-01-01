#!/usr/bin/env bash
# Resize the EC2 instance between t3.small and m7i-flex.large, keeping the Elastic IP.
# Run on the instance or over SSM:
#   ./ops/resize.sh m7i-flex.large
#   ./ops/resize.sh t3.small
set -euo pipefail

INSTANCE_ID="${INSTANCE_ID:-$(curl -fsS http://169.254.169.254/latest/meta-data/instance-id)}"
TARGET="${1:-m7i-flex.large}"
PROD_COMPOSE=(docker compose --env-file .env -f infra/docker-compose.prod.yml)
OBS_COMPOSE=(docker compose --env-file .env -f infra/docker-compose.prod.yml -f infra/docker-compose.obs.yml --profile obs)

current_type() {
  aws ec2 describe-instances --instance-ids "$INSTANCE_ID" \
    --query 'Reservations[0].Instances[0].InstanceType' --output text
}

current_ip() {
  aws ec2 describe-instances --instance-ids "$INSTANCE_ID" \
    --query 'Reservations[0].Instances[0].PublicIpAddress' --output text
}

echo "instance $INSTANCE_ID current type: $(current_type)"
if [ "$(current_type)" = "$TARGET" ]; then
  echo "already $TARGET"
  exit 0
fi

echo "stopping the stack"
"${PROD_COMPOSE[@]}" stop

echo "stopping the instance"
aws ec2 stop-instances --instance-ids "$INSTANCE_ID" \
  --query 'StoppingInstances[0].CurrentState.Name' --output text
aws ec2 wait instance-stopped --instance-ids "$INSTANCE_ID"

echo "changing the type to $TARGET"
aws ec2 modify-instance-attribute --instance-id "$INSTANCE_ID" --instance-type "$TARGET"

echo "starting the instance"
aws ec2 start-instances --instance-ids "$INSTANCE_ID" \
  --query 'StartingInstances[0].CurrentState.Name' --output text
aws ec2 wait instance-running --instance-ids "$INSTANCE_ID"

echo "bringing up the observability profile"
"${OBS_COMPOSE[@]}" up -d

for _ in $(seq 1 30); do
  if curl -fsS http://localhost/api/health >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

echo "instance $INSTANCE_ID is $TARGET, public IP $(current_ip)"
echo "done"