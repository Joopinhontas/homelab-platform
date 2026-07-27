# homelab-platform

> Read this in: **English** | [Français](README.fr.md)

A turnkey self-hosted media stack (the *arr suite plus Jellyfin), wrapped in the infrastructure-as-code I actually run on my own server: reverse proxy, observability, and host hardening.

The goal is simple. You clone this repo and get a working automated media library in one command, while it also shows how I run a self-hosted platform end to end (Terraform, Ansible, monitoring, CI).

Two ways to use it:

- **Just the media stack**, if you want a personal library that downloads and organizes your movies and shows on its own. One command, no Docker knowledge required.
- **The full platform**, if you also want the reverse proxy provisioned with Terraform, the monitoring stack, and the hardening playbook. That is the showcase layer, the part that demonstrates the infra patterns.

## What you get

| Service | Role |
|---|---|
| **qBittorrent** | The torrent client, it downloads the files. Can run behind a VPN (see below). |
| **Prowlarr** | Manages your indexers and syncs them to Radarr and Sonarr. |
| **Radarr / Sonarr** | Search, download and organize your movies and shows. |
| **Bazarr** | Fetches subtitles automatically. |
| **Jellyfin** | The player, your library with artwork, on PC, TV and phone. |
| **Jellyseerr** | The interface where you click "I want this movie" and the rest happens on its own. |
| **Recyclarr** | Applies clean quality profiles (based on the TRaSH Guides) into Radarr and Sonarr. Config included. |
| **Unpackerr** | Extracts archived downloads so Radarr and Sonarr can import them. |
| **FlareSolverr** | Gets past the Cloudflare protection some indexers use. |

Around it, the infrastructure layer:

| Folder | Role |
|---|---|
| `terraform/` | Provisions a Traefik reverse proxy (with Let's Encrypt) and Watchtower through the Docker provider. The same HCL patterns you would use on a real cloud, without a cloud account to manage. |
| `docker-compose.monitoring.yml` | Prometheus, Loki, Promtail, Grafana, node-exporter and cAdvisor. Datasources and dashboards load automatically, no manual clicking in Grafana. |
| `ansible/` | SSH hardening, fail2ban, ufw default-deny, unattended security upgrades. Idempotent, tested against a throwaway container. |
| `.github/workflows/ci.yml` | terraform fmt and validate, ansible-lint, compose config check, shellcheck. Runs on every push. |

## Before you start

You need Docker and Docker Compose.

- **Windows or Mac**: install [Docker Desktop](https://www.docker.com/products/docker-desktop/). During the Windows install, keep WSL 2 checked and reboot at the end. Launch Docker Desktop and wait until the whale icon settles.
- **Linux**: install Docker Engine and the Compose plugin from the [official guide](https://docs.docker.com/engine/install/).

Keep an eye on disk space too. Movies and shows add up to hundreds of GB quickly.

## Quickstart (the media stack)

```bash
git clone https://github.com/Joopinhontas/homelab-platform.git
cd homelab-platform
cp .env.example .env
docker compose up -d
```

That is it. Docker pulls the images (a few minutes the first time) and starts the stack. On Windows, replace `cp` with `copy`.

To stop everything: `docker compose down`. To start again: `docker compose up -d`. Your data stays on disk, nothing is lost.

### Service addresses

| Service | Address |
|---|---|
| qBittorrent | http://localhost:8080 |
| Prowlarr | http://localhost:9696 |
| Radarr | http://localhost:7878 |
| Sonarr | http://localhost:8989 |
| Bazarr | http://localhost:6767 |
| Jellyfin | http://localhost:8096 |
| Jellyseerr | http://localhost:5055 |

### How the folders are laid out

The stack uses a single `data` folder, split in two:

- `data/torrents`: where qBittorrent downloads.
- `data/media/movies` and `data/media/tv`: the clean library, organized by Radarr and Sonarr.

This layout lets Radarr and Sonarr use hardlinks instead of copying files. The result is no duplicates, no wasted space, and instant moves. Do not change this structure, everything is already set up for it.

Each service keeps its config in `config/`. That folder is not versioned (it holds your keys and passwords), except for the Recyclarr config shipped as an example.

## Configuration, in order

Follow the steps in this order, each service depends on the previous one.

### 1. qBittorrent

qBittorrent generates a temporary password on first boot. You need to read it.

1. In Docker Desktop, Containers tab, click `qbittorrent` then Logs. Find the line `A temporary password is provided for this session: xxxxxxxx` and copy it. (From the command line: `docker logs qbittorrent`.)
2. Go to http://localhost:8080. Username `admin`, password the one you just copied.
3. Tools, Options, Web UI: change the username and password to something you will remember.
4. Options, Downloads: set the default save path to `/data/torrents`.

### 2. Prowlarr

1. Go to http://localhost:9696 and create a login.
2. Indexers tab, Add Indexer. Add a few, test them, keep the ones that respond.
3. Settings, Apps, plus button. Add **Radarr**:
   - Prowlarr Server: `http://prowlarr:9696`
   - Radarr Server: `http://radarr:7878`
   - API Key: Radarr's (http://localhost:7878, Settings, General, at the top).
   - Test, then Save.
4. Repeat for **Sonarr**: Sonarr Server `http://sonarr:8989`, with Sonarr's API Key.
5. Optional, for Cloudflare-protected indexers: Settings, Indexers, add a FlareSolverr proxy at `http://flaresolverr:8191`.

Your indexers now show up on their own in Radarr and Sonarr.

### 3. Radarr and Sonarr

For each one (Radarr on 7878, Sonarr on 8989):

1. Create a login on first launch.
2. Settings, Media Management, enable Use Hardlinks, then Add Root Folder: `/data/media/movies` for Radarr, `/data/media/tv` for Sonarr.
3. Settings, Download Clients, plus button, qBittorrent:
   - Host: `qbittorrent`, Port: `8080`
   - Username and Password: qBittorrent's
   - Category: `radarr` for Radarr, `sonarr` for Sonarr
   - Test, then Save.

### 4. Recyclarr (quality profiles)

The config is already provided in `config/recyclarr/recyclarr.yml`. It applies clean profiles based on the TRaSH Guides (WEB-1080p for shows, HD Bluray plus WEB for movies). You just need to add your API keys:

1. Open `config/recyclarr/recyclarr.yml`.
2. Replace the two `METS_TA_CLE_API_ICI` placeholders with Sonarr's and Radarr's API keys (Settings, General of each app).
3. Apply it: `docker compose exec recyclarr recyclarr sync`.

Your quality profiles and custom formats are now set up, without hours of clicking.

### 5. Bazarr

1. Go to http://localhost:6767.
2. Settings, Sonarr and Settings, Radarr: fill in the address (`http://sonarr:8989`, `http://radarr:7878`) and each API key.
3. Settings, Languages: pick your subtitle languages and create a profile.
4. Settings, Providers: add subtitle providers (OpenSubtitles and others).

### 6. Jellyfin

1. Go to http://localhost:8096, follow the wizard and create your admin account.
2. Add two libraries: type Movies, folder `/data/media/movies`, and type Shows, folder `/data/media/tv`.

### 7. Jellyseerr

1. Go to http://localhost:5055, choose Sign in with Jellyfin, server `http://jellyfin:8096`.
2. Connect Radarr (`radarr`, port 7878, API key) and Sonarr (`sonarr`, port 8989, API key), with the right Root Folder for each.

Search for a movie or show in Jellyseerr, click Request, and the machine handles the rest.

## The full flow

1. You request a movie in Jellyseerr.
2. Jellyseerr tells Radarr.
3. Radarr searches through Prowlarr's indexers, picks the best release according to the Recyclarr profiles, and sends it to qBittorrent.
4. qBittorrent downloads into `data/torrents`.
5. Radarr hardlinks the file into `data/media/movies`, Bazarr adds subtitles.
6. Jellyfin sees the new movie and displays it with its artwork.

Services talk to each other by name (`radarr`, `sonarr`, `qbittorrent`). Docker handles that internally, you have no DNS or network to configure.

## Adding a ProtonVPN

By default qBittorrent downloads directly. Once you get a ProtonVPN subscription, you can route all of its traffic through the VPN. The `docker-compose.vpn.yml` file is ready for it.

1. On your ProtonVPN account, generate a WireGuard configuration.
2. Find the `PrivateKey` line in the generated file and copy its value.
3. Open `docker-compose.vpn.yml`, replace `WIREGUARD_PRIVATE_KEY=A_REMPLIR` with your key, and pick a country on the `SERVER_COUNTRIES` line.
4. Stop the normal stack, then start the VPN version:

```bash
docker compose down
docker compose -f docker-compose.vpn.yml up -d
```

qBittorrent can then only reach the internet through the VPN. If the VPN drops, qBittorrent loses network access, so there is no IP leak.

## Going further: the full platform

The media stack above stands on its own. The rest of the repo shows how I run it in real conditions.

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

The `./scripts/bootstrap.sh` shortcut brings up the reverse proxy and the monitoring in one go. The two-layer architecture is explained in [`docs/architecture.md`](docs/architecture.md).

Security note: admin surfaces (Traefik dashboard, Grafana, the *arr apps) should never be exposed on `0.0.0.0` in production. The compose files here use localhost ports for testing. Put them behind the reverse proxy with an auth middleware, or bind them to your LAN or VPN interface, before you expose the host.

## Common issues

- **An address does not respond right away.** Some services take a minute to start the first time. Wait and refresh.
- **qBittorrent rejects the password.** Read the temporary password from the logs again, or just restart that container to generate a new one.
- **The test fails with Host `qbittorrent`.** Use `qbittorrent` as the host, not `localhost`. Between containers, you call each other by service name.
- **A port is already taken.** Change the first number of the port in the compose file (for example `8096:8096` becomes `18096:8096`) and use the new address.

## A word on legality

This stack is a neutral tool, like a web browser. You are responsible for what you download and share. Use sources and content you are allowed to access in your country. A VPN protects your privacy, it does not make legal what is not.

## License

MIT, see [LICENSE](LICENSE).
