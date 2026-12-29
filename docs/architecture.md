# Architecture

```
   a device at home
        │
        ├── http://192.168.x.x:8096, :5055 ...   always works
        │
        └── https://jellyfin.your-name           only with --https
                  │
                  ▼
          ┌───────────────┐   apps.yml: which name goes to which app
          │    Traefik    │   certificate proven by a line in your DNS
          │  :443, (:80)  │   no Docker socket, no admin page
          └───────┬───────┘
                  │  docker network: arr-stack_default
      ┌───────────┼───────────┬──────────────┐
      ▼           ▼           ▼              ▼
   dashboard   Jellyfin,   Radarr,        Grafana :3000
      │        Seerr ...   Sonarr ...        │  only with --monitoring
      │ small files                          │
      ▼                                      │  docker network: monitoring
    keeper ── Docker socket                  │  (no way out)
      │                       ┌──────────────┼─────────────┐
      ▼                       ▼              ▼             ▼
   one job at a time,     Prometheus       Loki          Alloy
   removed at the end     (metrics,      (log store)   (log shipper)
                           alerts)                         │
                              ▲                            ▼
                              │                      docker-reader
                        node-exporter,               (read-only filter in
                        and what the keeper           front of the socket)
                        measures per app
```

Three layers, on purpose:

- **`docker-compose.yml`** is the media stack. It stands on its own.
- **`docker-compose.monitoring.yml`** is added by `./install.sh --monitoring`
  and removed by `--no-monitoring`. Neither restarts an app.
- **`terraform/`** is one container, Traefik, added by `./install.sh --https`
  and removed by `--no-https`. The apps do not know that it exists: no label,
  no restart. Its state is in `state/terraform` and holds no secret.

Under them, the computer itself is guarded by the role in **`ansible/`**, put
in place by `./install.sh --protect` and taken back by `--undo`. Docker opens
the ports of the apps ahead of ufw, so one more rule, in the `DOCKER-USER`
chain that Docker always asks first, keeps them for the home.

Grafana is the only part of the monitoring with a published port. Traefik has
no admin page at all, and Portainer, if you add it, asks for your usual login.

## Why Terraform manages Docker resources instead of a cloud account

This repo is meant to be cloned and actually run, not just read. Pointing
Terraform at the Docker provider means `terraform apply` produces a real,
inspectable result on any machine with Docker: no cloud account, no
billing, no secrets to redact before pushing this publicly. The same HCL
patterns (resources, variables, state, plan/apply) carry over directly to
AWS/GCP/Azure providers if you fork this for a real cloud target.
