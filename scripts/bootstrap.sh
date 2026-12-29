#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

echo "==> Provisioning edge network, Traefik and watchtower with Terraform"
terraform -chdir=terraform init -input=false
terraform -chdir=terraform apply -auto-approve

echo "==> Starting the monitoring stack (Prometheus, Loki, Grafana)"
./install.sh --monitoring

echo "==> Done. Traefik dashboard: http://localhost:8081 | Grafana: http://localhost:3000"
