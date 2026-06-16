# homelab-platform

Infrastructure-as-code for a small self-hosted platform: reverse proxy,
auto-updates, and a full observability stack. Built from the same patterns
I run on my own homelab server, stripped of anything specific to it
(domains, IPs, real secrets) so it's safe to clone and run as-is.

Everything here actually runs. I provisioned it, broke a couple of things,
fixed them, and tore it down again before writing this README — see
[`docs/architecture.md`](docs/architecture.md) for the reasoning behind the
two-layer split.

## What's in it

| | |
|---|---|
| `terraform/` | Provisions network, Traefik (reverse proxy + Let's Encrypt) and watchtower via the Docker provider — no cloud account needed to run this |
| `docker-compose.monitoring.yml` | Prometheus + Loki + Promtail + Grafana + node-exporter + cAdvisor, fully provisioned (datasources and dashboards load automatically, no manual Grafana clicking) |
| `ansible/roles/hardening` | SSH hardening, fail2ban, ufw default-deny, unattended security upgrades — idempotent, tested against a throwaway container |
| `scripts/` | `bootstrap.sh` to stand the whole thing up, `backup.sh` to snapshot the named volumes on a schedule |
| `.github/workflows/ci.yml` | terraform fmt/validate, ansible-lint, compose config check, shellcheck — runs on every push |

## Quickstart

```bash
git clone https://github.com/Joopinhontas/homelab-platform.git
cd homelab-platform
./scripts/bootstrap.sh
```

That provisions the edge network + Traefik + watchtower with Terraform,
then brings up the monitoring stack. Grafana is reachable on `:3000`
(default login `admin` / `admin`, change it via `GRAFANA_ADMIN_PASSWORD`),
Traefik's dashboard on `:8081`.

Tear it down:

```bash
make down
```

Run the hardening playbook against a real host:

```bash
ansible-galaxy collection install -r ansible/requirements.yml
ansible-playbook ansible/playbook.yml -i ansible/inventory.example.ini
```

## Notes from actually running this

- Watchtower's bundled Docker client defaults to an API version old enough
  that recent dockerd versions reject it outright. `main.tf` pins
  `DOCKER_API_VERSION=1.44` — without it the container restart-loops with a
  client-too-old error.
- Loki's default ingestion rate limit is tuned for a host with no log
  history. Point Promtail at a server that's been running for weeks and
  it'll flood the limit on first start while it backfills. The Loki config
  here raises the rate limit and stops rejecting old samples for that
  reason.
- The Ansible role is idempotent — second run reports `changed=0` across
  the board. Tested against a disposable container, not against a
  production host directly.

## Why Docker provider instead of AWS/GCP

So this repo is actually runnable by whoever clones it, without a cloud
bill or credentials to manage. The Terraform code (resources, variables,
state, plan/apply) is the same shape you'd use against a real cloud
provider — swapping the provider block is most of the diff.

## License

MIT, see [LICENSE](LICENSE).
