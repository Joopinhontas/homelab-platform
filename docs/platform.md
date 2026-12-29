# The full platform

> Read this in: **English** | [Français](platform.fr.md)

The media stack stands on its own. This page is about the rest of the repository: how I run it in real conditions. You need to be comfortable with Docker and a terminal.

**A name and a padlock, with Terraform.** `terraform/` declares one container, Traefik, through the Docker provider. No cloud account required, but the same HCL patterns (resources, variables, state, plan and apply) that carry over to AWS or GCP. Every app gets a name, such as `https://jellyfin.myhome.duckdns.org`, that only works at home: the certificate is proven by a line in your DNS, so nothing is opened on the router. Traefik cannot talk to Docker and has no admin page.

```bash
./install.sh --https            # asks for your name and its key, then does everything
./install.sh --https --check    # looks at the name again
./install.sh --no-https         # removes it all, the DNS line included
```

To run Terraform yourself, at the version chosen by the project and without installing it:

```bash
./install.sh --https --token    # stores the key and writes terraform/terraform.tfvars
scripts/terraform.sh init
scripts/terraform.sh plan
scripts/terraform.sh apply
./install.sh --https --check    # waits for the certificate
```

The key is never in Terraform: it stays in `state/secrets/dns`, one file per key, readable by your account only. Its rights, and nothing more:

| Provider | What to create | Rights |
| --- | --- | --- |
| DuckDNS | the token at the top of [duckdns.org](https://www.duckdns.org) | it covers all the names of the account. Create a new name for this, that you use for nothing else: its address will be replaced |
| Cloudflare | an [API token](https://dash.cloudflare.com/profile/api-tokens) | Zone / DNS / Edit and Zone / Zone / Read, on your domain only |
| Gandi | a Personal Access Token, limited to your domain | manage the technical configurations of the domain. It has an end date: change it before |
| OVHcloud | [three keys](https://auth.eu.ovhcloud.com/api/createToken?GET=/domain/zone/*&POST=/domain/zone/*&DELETE=/domain/zone/*) | GET, POST and DELETE on `/domain/zone/*`, validity Unlimited |

If the key may not write the address, the dashboard gives you the line to add by hand. At Cloudflare, Gandi and OVHcloud, a `*` line that already leads elsewhere is never touched. If you have your own `terraform/terraform.tfvars`, it waits under the name `before-https.tfvars` and comes back with `--no-https`. Ports 443 and, if it is free, 80 are used.

<details>
<summary>You applied the Terraform of version 1.0?</summary>

It made another Traefik (with the Docker socket and an open admin page on port 8081) and Watchtower. Updating the project leaves both running, and `--https` stops until they are gone. If other apps of yours go through that Traefik, keep a copy of version 1.0.1 in another folder and stay on it. Otherwise:

```bash
docker rm -f traefik watchtower
docker network rm edge
docker volume rm traefik_acme
rm terraform/terraform.tfstate*
```

The apps of this project are updated from the dashboard, or with `./install.sh --update`. Watchtower also updated your other containers: that is up to you now.
</details>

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

The layers are drawn in [`architecture.md`](architecture.md).

Security note: these compose files publish their ports on every network interface of the machine, and Docker does so ahead of ufw. That is fine at home behind a router. On a machine that is directly on the internet, bind them to your LAN or VPN interface, or close them with a firewall that Docker respects. The names above add a padlock, they do not close the usual ports.

Continuous integration (`.github/workflows/ci.yml`) checks Terraform, Ansible, the compose files and the scripts, then installs the media stack for real and tests every connection.
