# The full platform

> Read this in: **English** | [Français](platform.fr.md)

The media stack stands on its own. This page is about the rest of the repository: how I run it in real conditions. You need to be comfortable with Docker and a terminal.

**Reverse proxy provisioned with Terraform.** The `terraform/` folder declares a Traefik reverse proxy (with automatic Let's Encrypt certificates) and Watchtower, through the Docker provider. No cloud account required, but the same HCL patterns (resources, variables, state, plan and apply) that carry over to AWS or GCP.

```bash
terraform -chdir=terraform init
terraform -chdir=terraform apply
```

**Observability.** The monitoring stack gives you metrics (Prometheus, node-exporter, cAdvisor) and logs (Loki, Promtail) for everything running, in Grafana, with preloaded dashboards.

```bash
docker compose -f docker-compose.monitoring.yml up -d
```

Grafana is then on http://localhost:3000 (login `admin` / `admin`, change it via `GRAFANA_ADMIN_PASSWORD`).

**Host hardening.** The Ansible role in `ansible/` applies key-only SSH, fail2ban, a default-deny firewall and unattended security upgrades. Idempotent: a second run reports zero changes.

```bash
ansible-galaxy collection install -r ansible/requirements.yml
ansible-playbook ansible/playbook.yml -i ansible/inventory.example.ini
```

The `./scripts/bootstrap.sh` shortcut brings up the reverse proxy and the monitoring in one go. The two-layer architecture is explained in [`architecture.md`](architecture.md).

Security note: these compose files publish their ports on every network interface of the machine, and Docker does so ahead of ufw. That is fine at home behind a router. On a machine that is directly on the internet, bind them to your LAN or VPN interface, or put them behind the reverse proxy with authentication.

Continuous integration (`.github/workflows/ci.yml`) checks Terraform, Ansible, the compose files and the scripts, then installs the media stack for real and tests every connection.
