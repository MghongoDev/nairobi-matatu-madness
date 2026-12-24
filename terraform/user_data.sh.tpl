#!/bin/bash
set -euo pipefail
exec > >(tee -a /var/log/user-data.log) 2>&1

dnf install -y docker git
systemctl enable --now docker

if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

mkdir -p /opt/matatu
if [ ! -d /opt/matatu/app/.git ]; then
  git clone https://github.com/MghongoDev/nairobi-matatu-madness.git /opt/matatu/app
fi
