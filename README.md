# homelab-platform

> Read this in: **English** | [Français](README.fr.md)

**Your own media library, installed by one command.** You ask for a movie or a show on a web page. It is found, downloaded, filed, given subtitles, and it appears on your TV, computer and phone.

A page guides you through five questions. Then the installer starts ten apps and connects them together. No API key to copy, no settings file to edit.

![The installation page](docs/setup.png)

## Before you start

You need a computer that stays on, with room for movies (5 to 25 GB each).

- **Linux**: nothing else. If Docker is missing, the installer offers to install it.
- **Mac**: install [Docker Desktop](https://www.docker.com/products/docker-desktop/) and open it.
- **Windows**: install [Docker Desktop](https://www.docker.com/products/docker-desktop/) and keep WSL 2 checked. Then install Ubuntu from the Microsoft Store, and turn it on in Docker Desktop, Settings, Resources, WSL integration. Type the commands below in the Ubuntu window.

## Install

```bash
git clone https://github.com/Joopinhontas/homelab-platform.git
cd homelab-platform
./install.sh
```

Your browser opens on the installation page. If it does not, open the link shown in the terminal. Allow ten to thirty minutes, mostly downloading.

| Your situation | Command |
|---|---|
| The server is another machine, without a screen | `./install.sh --lan`, then open the link from your computer |
| You prefer the terminal | `./install.sh --terminal` |
| You automate | `./install.sh --yes`, see `./install.sh --help` |

## The one step left to you

The installer adds no source, so searching finds nothing yet. Open Prowlarr (http://localhost:9696), then **Indexers**, **Add Indexer**, and pick sites you are allowed to use. They reach Radarr and Sonarr by themselves.

If a site shows a Cloudflare page, give it the `flaresolverr` tag in Prowlarr.

## Every day

| I want to | Open |
|---|---|
| Ask for a movie or a show | Seerr, http://localhost:5055 |
| Watch | Jellyfin, http://localhost:8096 |

On a TV or a phone, install the Jellyfin app and enter `http://` followed by the address of your server and `:8096`. The installer shows it at the end.

Every app opens with the username and password you chose.

## What is inside

| App | What it does | Port |
|---|---|---|
| **Seerr** | The page where you ask for movies and shows | 5055 |
| **Jellyfin** | The player | 8096 |
| **Radarr**, **Sonarr** | Find and file movies (Radarr) and shows (Sonarr) | 7878, 8989 |
| **Prowlarr** | Holds your sources and shares them with Radarr and Sonarr | 9696 |
| **qBittorrent** | Downloads | 8080 |
| **Bazarr** | Subtitles | 6767 |
| **Recyclarr** | Applies good quality settings every night | none |
| **Unpackerr** | Unpacks archives | none |
| **FlareSolverr** | Gets past the Cloudflare page of some sites | none |

If a port is already taken on your machine, the installer picks another one and tells you.

## What the installer sets up for you

- **Picture quality** from the [TRaSH Guides](https://trash-guides.info), with a size limit so that one movie cannot fill your disk: about 15 GB for two hours in 1080p, 24 GB in 4K. Bad releases are refused.
- **Your language**: original version, or French audio first.
- **No space used twice**: the library and the downloads share the same files (hardlinks).
- **Video on the graphics chip**: with an Intel or AMD chip on Linux, Jellyfin uses it, with only the formats it supports.
- **One login everywhere**, and no app open without a password.
- **A final check**: each app tests its connections before the installer says it is ready.

## VPN

Without a VPN, others can see your internet address during a download. The installer can send the downloads, and only them, through [Proton VPN](https://protonvpn.com) (a paid plan is needed).

1. In your Proton VPN account, open **Downloads**, **WireGuard configuration**.
2. Turn on **NAT-PMP (port forwarding)** and create the file.
3. Paste its content when the installer asks.

If the VPN drops, the downloads stop: nothing goes out unprotected. To add it later, run `./install.sh` again.

## Change, update, stop

| I want to | Command |
|---|---|
| Change a setting (language, quality, VPN...) | `./install.sh` again, your data is kept |
| Update the apps | `docker compose pull && docker compose up -d` |
| Stop | `docker compose stop` |
| Start again | `docker compose up -d` |
| See why an app misbehaves | `docker compose logs radarr` |

Everything is in this folder: settings in `config/`, private keys in `.env`, movies in `data/` unless you chose another place. To save your installation, stop it and copy `config/` and `.env`.

Two folders matter, do not separate them: `torrents` (downloads) and `media` (library).

## Common problems

- **"Docker does not answer"**: open Docker Desktop, or run `sudo systemctl start docker`.
- **A step failed**: press **Try again**. Nothing is lost, the installer continues from what exists.
- **"This link has already been used"**: the link opens in one browser only. Stop with Ctrl+C and run `./install.sh` again.
- **The apps do not start with the VPN**: the key is wrong or expired. Create a new file on the Proton VPN site and run `./install.sh` again.
- **A movie stays "requested"**: no source has it, or you have not added one. Look in Radarr, then in Prowlarr.
- **You come from an older version of this repository**: use the same username and password as in your existing qBittorrent and Jellyfin.

## Security

- The installation page answers on this computer only, unless you ask for `--lan`. Its link works once, and it closes at the end.
- The page itself has no access to Docker. It asks `install.sh`, which knows a short list of actions.
- Your password is not written in `.env` or in any log.
- The apps are made for your home network. **Do not open their ports on your internet router.** To watch from outside, use a VPN to your home, such as WireGuard.

## The rest of the repository

This repository also shows how I run a self-hosted platform: Terraform, Ansible, monitoring and automated tests. See [the full platform](docs/platform.md).

## A word on legality

This stack is a neutral tool, like a web browser. You are responsible for what you download and share. Use sources and content you are allowed to access in your country. A VPN protects your privacy, it does not make legal what is not.

## License

MIT, see [LICENSE](LICENSE). The Archivo font of the installation page is under the [SIL Open Font License](setup/web/archivo-license.txt).
