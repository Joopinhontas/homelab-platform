# The full platform

> Read this in: **English** | [Français](platform.fr.md)

The media stack stands on its own. This page is about the rest of the repository: how I run it in real conditions. You need to be comfortable with Docker and a terminal.

**Reverse proxy provisioned with Terraform.** The `terraform/` folder declares a Traefik reverse proxy (with automatic Let's Encrypt certificates) and Watchtower, through the Docker provider. No cloud account required, but the same HCL patterns (resources, variables, state, plan and apply) that carry over to AWS or GCP.

```bash
terraform -chdir=terraform init
terraform -chdir=terraform apply
```

**Monitoring.** Metrics (Prometheus, node-exporter) and logs (Loki, Alloy) of the computer and of every app, in Grafana, with a dashboard and four alerts. It is added to the media stack, from "Go further" in the dashboard or from here:

```bash
./install.sh --monitoring      # asks for your usual password: it opens Grafana too
./install.sh --no-monitoring   # keeps the measurements, --delete removes them
```

Grafana is the only one with a published port (3000, or 13000 when it is taken). Nothing is privileged: the keeper measures the apps, and Alloy reads the logs through a filter that only lets reading through. It takes about 450 MB of memory and 3.5 GB of disk, then 2 GB at most for the measurements (30 days, 7 days for the logs).

**Security checkup.** It reads settings, changes none, and says what it could not see.

```bash
./install.sh --checkup          # with sudo, it reads four more settings
./install.sh --checkup --flaws  # also compares the apps with a public list of flaws (1.9 GB of disk, deleted at the end)
```

**Host hardening.** The Ansible role in `ansible/` applies key-only SSH, fail2ban, a default-deny firewall and unattended security upgrades. Idempotent: a second run reports zero changes.

```bash
ansible-galaxy collection install -r ansible/requirements.yml
ansible-playbook ansible/playbook.yml -i ansible/inventory.example.ini
```

The `./scripts/bootstrap.sh` shortcut brings up the reverse proxy and the monitoring in one go. The two-layer architecture is explained in [`architecture.md`](architecture.md).

Security note: these compose files publish their ports on every network interface of the machine, and Docker does so ahead of ufw. That is fine at home behind a router. On a machine that is directly on the internet, bind them to your LAN or VPN interface, or put them behind the reverse proxy with authentication.

Continuous integration (`.github/workflows/ci.yml`) checks Terraform, Ansible, the compose files and the scripts, then installs the media stack for real and tests every connection.
