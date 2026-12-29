# Architecture

```
                         Internet
                            │
                            ▼
                    ┌───────────────┐
                    │   Traefik     │  :80 / :443
                    │ (reverse proxy│  auto Let's Encrypt
                    │  + routing)   │  via Docker labels
                    └───────┬───────┘
                            │  docker network: edge
              ┌─────────────┼─────────────┐
              ▼             ▼             ▼
         (your apps)   Grafana :3000  (future services,
        labelled for                  just add labels)
        Traefik

                    docker network: monitoring (no way out)
              ┌─────────────┬─────────────┬──────────────┐
              ▼             ▼             ▼              ▼
         Prometheus      Loki          Alloy        node-exporter
         (metrics,     (log store)  (log shipper)   (host metrics, and
          alerts)                        │           what the keeper
                                         ▼           measures per app)
                                   docker-reader
                                   (read-only filter in
                                    front of the socket)
```

Two layers, on purpose:

- **`terraform/`** provisions the stuff that rarely changes: the edge
  network, Traefik, watchtower. Run once per host, re-applied only when the
  base layer changes.
- **`docker-compose.monitoring.yml`** is added to the media stack by
  `./install.sh --monitoring`, and removed by `--no-monitoring`. Neither
  restarts an app.

Admin surfaces (Traefik dashboard, Grafana, Portainer if you add it) are
never bound to `0.0.0.0`. Bind them to your LAN/VPN interface, put them
behind Traefik with an auth middleware, or both: the compose files in this
repo default to localhost-friendly ports for testing, tighten them before
you expose the host.

## Why Terraform manages Docker resources instead of a cloud account

This repo is meant to be cloned and actually run, not just read. Pointing
Terraform at the Docker provider means `terraform apply` produces a real,
inspectable result on any machine with Docker: no cloud account, no
billing, no secrets to redact before pushing this publicly. The same HCL
patterns (resources, variables, state, plan/apply) carry over directly to
AWS/GCP/Azure providers if you fork this for a real cloud target.
