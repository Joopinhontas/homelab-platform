<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/banner-dark.svg">
    <img src="docs/readme/banner-light.svg" alt="Homelab Platform, by Joopin's Lab. An owl in the middle of eleven connected tools." width="100%">
  </picture>
</p>

<h1 align="center">Your own media library at home, installed by one command</h1>

<p align="center">You ask for a movie or a show. It is found, downloaded, filed, given subtitles, and it appears on your TV, computer and phone.</p>

<p align="center">
  <a href="https://github.com/Joopinhontas/homelab-platform/actions/workflows/ci.yml"><img src="https://github.com/Joopinhontas/homelab-platform/actions/workflows/ci.yml/badge.svg" alt="State of the automated tests"></a>
  <a href="https://github.com/Joopinhontas/homelab-platform/releases/latest"><img src="https://img.shields.io/github/v/release/Joopinhontas/homelab-platform?label=release&labelColor=0B0B0C&color=C23C00" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Joopinhontas/homelab-platform?label=license&labelColor=0B0B0C&color=C23C00" alt="License"></a>
</p>

<p align="center"><b>English</b> · <a href="README.fr.md">Français</a></p>

## Install

```bash
git clone https://github.com/Joopinhontas/homelab-platform.git
cd homelab-platform
./install.sh
```

A page opens in your browser. It asks five questions, then starts the apps and connects them together. No API key to copy, no settings file to edit.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/readme/install-still.en.png">
  <img src="docs/readme/install.en.gif" alt="The installation page. Each step of the list gets a check mark, and the matching app lights up around the owl. At the end, the page says: It is ready." width="100%">
</picture>

<sub>The real page, sped up, with made-up data. The time depends mostly on your connection: a full installation took 1 min 35 on a GitHub test machine, expect longer at home.</sub>

### Before you start

You need a computer that stays on, with room for movies. With the default limits, a two hour movie takes up to about 15 GB in 1080p and 24 GB in 4K.

- **Linux**: git, and nothing else. If Docker is missing, the installer offers to install it.
- **Mac**: install [Docker Desktop](https://www.docker.com/products/docker-desktop/) and open it.
- **Windows**: use Docker Desktop with WSL 2.

Mac and Windows are written for but [not tested yet](#what-is-not-tested).

<details>
<summary><b>Windows, step by step</b></summary>

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) and keep WSL 2 checked.
2. Install Ubuntu from the Microsoft Store.
3. In Docker Desktop, open **Settings**, **Resources**, **WSL integration**, and turn Ubuntu on.
4. Type the three commands above in the Ubuntu window.

</details>

<details>
<summary><b>A server without a screen, or without a browser</b></summary>

| Your situation | Command |
|---|---|
| The server is another machine at home | `./install.sh --lan`, then open the link from your computer |
| You prefer the terminal | `./install.sh --terminal` |
| You automate | `./install.sh --yes`, see `./install.sh --help` |

</details>

## Two ways to install

At the end of the questions, you choose.

![The summary of your answers, with two choices: Install everything for me, recommended, or Guide me, I want to learn](docs/setup.png)

**Install everything for me** does the whole job while you watch.

**Guide me, I want to learn** gives you the work in twelve steps, with the reason for each one. You type the commands and fill in the pages yourself, then the **Check** button looks at the result and says what is missing. If you get stuck, **Do this step for me** takes over, and **Finish automatically** does the rest.

<details>
<summary><b>See a step of the guided mode</b></summary>

![First step of the guided mode: three commands to create the folders, with a Copy button for each, then the Check and Do this step for me buttons](docs/readme/guide.en.png)

</details>

## The one thing left to you

The installer adds no source, so searching finds nothing at first. Open **Prowlarr** (http://localhost:9696), then **Indexers**, **Add Indexer**, and pick sites you are allowed to use. They reach Radarr and Sonarr by themselves.

If a site first checks its visitors, give it the `flaresolverr` tag in Prowlarr.

## Your dashboard

It lives at http://localhost:8090. **Home** tells you if everything works and takes you to your apps. Point at an app to read what it is for.

![The Home page: All is well, a button to ask for a movie or a show, a button to watch, and the map of the connected apps](docs/readme/home.en.png)

**Upkeep** updates, backs up and warns you. Each task has a switch to run it by itself, and a button to run it now.

![The Upkeep page: a button to update everything, then the automatic tasks: updates, backup of the settings, disk space, stuck downloads](docs/readme/upkeep.en.png)

**Tools** adds what you want, when you want.

![The Tools page: Lire and Kavita, Audiobookshelf, Lidarr and Navidrome, Portainer, each with an Add button](docs/readme/tools.en.png)

**Learn** holds the guides (sources, TV and phone, subtitles, family accounts) and a cheat sheet of addresses and folders.

**Go further** has four options for later: a checkup, a protected server, charts, and names with a padlock. [See below](#go-further).

<sub>These pages show made-up data.</sub>

## How a request travels

```mermaid
flowchart TD
    you([You]) -->|ask for a movie or a show| seerr[Seerr]
    seerr --> arr[Radarr for movies<br>Sonarr for shows]
    arr <-->|which source has it?| prowlarr[Prowlarr]
    arr -->|download this one| qbit[qBittorrent<br>through the VPN if you turned it on]
    qbit -->|finished| library[(Your library)]
    bazarr[Bazarr] -->|subtitles| library
    library --> jellyfin[Jellyfin]
    jellyfin -->|TV, computer, phone| you
```

Radarr and Sonarr choose the version by quality, language and size. The library and the downloads then share the same file on the disk (a *hardlink*), so nothing takes space twice when both folders are on the same disk.

## What you get

| App | What it does | Port |
|---|---|---|
| **Seerr** | The page where you ask for movies and shows | [5055](http://localhost:5055) |
| **Jellyfin** | The player | [8096](http://localhost:8096) |
| **Radarr** | Finds and files movies | [7878](http://localhost:7878) |
| **Sonarr** | Finds and files shows | [8989](http://localhost:8989) |
| **Prowlarr** | Holds your sources | [9696](http://localhost:9696) |
| **qBittorrent** | Downloads | [8080](http://localhost:8080) |

Each port is a link that works on the computer of the installation. From another device, replace `localhost` with the address of that computer.

These four are included too, and you can leave them out:

| App | What it does |
|---|---|
| **Bazarr** | Finds subtitles, http://localhost:6767 |
| **Recyclarr** | Applies good quality settings every night |
| **Unpackerr** | Unpacks archives |
| **FlareSolverr** | Helps with the sources that check their visitors |

If a port is already taken, the installer picks another one and tells you. On a TV or a phone, install the Jellyfin app and enter the address shown at the end of the installation.

<details>
<summary><b>What the installer sets up for you</b></summary>

- **Picture quality** from the [TRaSH Guides](https://trash-guides.info), in 1080p or 4K, with a size limit so that one movie cannot fill your disk.
- **Your language**: original version, or French audio first.
- **Video on the graphics chip**: with an Intel or AMD chip on Linux, Jellyfin uses it. NVIDIA cards are not set up.
- **One username and one password**, yours, for every app.
- **A final check**: the connections between the apps are tested before the page says it is ready.

</details>

### Optional tools

They are off by default. Add them on the summary page of the automatic installation, or later in **Tools**.

| Tool | What it is for | Memory | Disk |
|---|---|---|---|
| [**Lire**](https://github.com/Joopinhontas/lire) + **Kavita** | Ask for manga, comics and books, then read them | 530&nbsp;MB | 985&nbsp;MB |
| **Audiobookshelf** | Listen to audiobooks and podcasts. You add the files yourself, nothing is downloaded for you | 120&nbsp;MB | 653&nbsp;MB |
| **Lidarr** + **Navidrome** | Ask for albums, then listen to them | 130&nbsp;MB | 784&nbsp;MB |
| **Portainer** | See and control the containers, to learn Docker. Its account has [full power over the computer](#security) | 25&nbsp;MB | 202&nbsp;MB |

<sub>Memory measured at rest, with empty libraries. Disk is the size of the app itself, before your files.</sub>

Accounts, libraries and connections are made for you. Removing a tool keeps its settings and your files. Deleting its settings is a separate action.

At the bottom of the **Tools** page, **Joopin's Lab look** gives Jellyfin a cinema style and Portainer its dark mode. It is off at first, and one button removes it. The Jellyfin one loads a file and fonts from the internet.

## VPN

Without a VPN, everyone who shares the same file can see your internet address. The installer can send the downloads, and only them, through [Proton VPN](https://protonvpn.com). A paid plan is needed. If the VPN drops, qBittorrent has no network left, so nothing goes out unprotected.

<details>
<summary><b>Get the key from Proton VPN</b></summary>

1. In your Proton VPN account, open **Downloads**, **WireGuard configuration**.
2. Turn on **NAT-PMP (port forwarding)** and create the file.
3. Paste its content when the installer asks.

To add the VPN later, run `./install.sh` again.

</details>

## Update and go back

In **Upkeep**, press **Update everything**. The update can also wait until nobody is watching or downloading.

1. Your settings are saved first.
2. The new versions are downloaded, then started.
3. Every app and connection is checked.
4. If something broke, the previous apps and settings come back by themselves.

You can also undo the last update later: this project, the apps it changed and their settings go back together. What you set in those apps since then is lost. Your movies do not move.

New versions of this project come from its GitHub releases, and an archive that does not match its SHA-256 checksum is refused.

<details>
<summary><b>The same thing in the terminal</b></summary>

| I want to | Command |
|---|---|
| Change a setting (language, quality, VPN...) | `./install.sh` again, your data is kept |
| Update everything | `./install.sh --update` |
| Undo the last update | `./install.sh --undo` |
| Save the settings now | `./install.sh --task backup` |
| List the backups | `./install.sh --restore` |
| Put a backup back | `./install.sh --restore FILE` |
| Stop, start | `docker compose stop`, `docker compose up -d` |
| See why an app misbehaves | `docker compose logs radarr` |

</details>

<details>
<summary><b>What the upkeep tasks do</b></summary>

- **Updates**: looks once a day and tells you. It installs nothing. This is the only task that is on from the start.
- **Settings backup**: keeps the last seven copies. Your movies are not in it.
- **Disk space**: warns when the disk is 85% full, then 95%.
- **Stuck downloads**: lists the ones that no longer move.
- **Very large movies**: lists them, replaces nothing.
- **Finished sharing** and **Forgotten files** delete downloads that are no longer needed. They always show the exact list first, and stop by themselves above a limit.

</details>

<details>
<summary><b>Where everything is</b></summary>

- `config/`: the settings of the apps
- `state/backups/`: the backups
- `.env`: your choices and the private keys, readable by your account only
- `data/`: movies, shows and downloads, unless you chose another place

```text
data/
├── media/
│   ├── movies/
│   └── tv-shows/
└── torrents/
    ├── movies/
    ├── tv-shows/
    └── incomplete/
```

`media` is the library and `torrents` the downloads. Keep both on the same disk, or each movie takes its space twice.

</details>

## Security

- **Stay at home.** These apps are made for your home network. Do not open their ports on your internet router. To watch from outside, use a VPN to your home, such as WireGuard.
- **The installation page** answers on this computer only, unless you ask for `--lan`. Its link works once, and the page closes at the end.
- **Your password** is not written in `.env`. Each app keeps its own login, as usual.
- **The dashboard** shows the state of the apps to everyone at home. Upkeep, tools and keys ask for the login of a Jellyfin administrator.

**One service has great power: the keeper.** It is the one that updates and backs up, so it can talk to Docker (through its *socket*). Whoever controls Docker controls the whole computer, like the administrator account (*root*). That is why it is a separate service, with no page and no port. The dashboard leaves it requests, and it only runs what is on a fixed list. You can turn it off: run `./install.sh` again and remove it on the summary page. The dashboard keeps working, and you type the update commands yourself.

Portainer has the same power, through a page of its own. Add it only if you need it, with a password you share with nobody.

## Questions

<details>
<summary><b>Is it free?</b></summary>

Yes, and so are all the apps. Only the VPN is paid, and it is optional.

</details>

<details>
<summary><b>I already have movies. Can I keep them?</b></summary>

Yes. Choose **Manual** at the folder question and give your own folders. The installer does not move or delete your files. The **Import my library** guide of the dashboard then shows how to add them.

</details>

<details>
<summary><b>A movie stays "requested"</b></summary>

No source has it, or you have not added one yet. Look in Radarr, then in Prowlarr.

</details>

<details>
<summary><b>"Docker does not answer"</b></summary>

Open Docker Desktop, or run `sudo systemctl start docker` on Linux.

</details>

<details>
<summary><b>A step of the installation failed</b></summary>

Press **Try again**. The installer continues from what already exists.

</details>

<details>
<summary><b>"This link has already been used"</b></summary>

The link opens in one browser only. Stop with Ctrl+C and run `./install.sh` again.

</details>

<details>
<summary><b>The apps do not start with the VPN</b></summary>

The key is wrong or has expired. Create a new file on the Proton VPN site and run `./install.sh` again.

</details>

<details>
<summary><b>I come from an older version of this repository</b></summary>

Give the username and password of your existing qBittorrent and Jellyfin.

</details>

## Go further

Everything above works without this. When you feel like it, the **Go further** page of the dashboard has four cards. Each one says what it changes, what the risk is, and how to go back. **Do it for me** does the work, **Guide me** teaches you to do it.

| Card | What it brings | In the terminal |
|---|---|---|
| **Security checkup** | Says what is fine and what to improve. It changes nothing | `./install.sh --checkup` |
| **Protect the server** | SSH with a key only, a firewall that keeps the apps for your home, security fixes every day. Debian and Ubuntu | `./install.sh --protect` |
| **Monitoring** | Charts, logs and alerts, in Grafana. About 450&nbsp;MB of memory and 3.5&nbsp;GB of disk | `./install.sh --monitoring` |
| **Domain name and HTTPS** | Simple addresses with the padlock, at home only. Nothing is opened on your router | `./install.sh --https` |

**Protect the server** only starts from the terminal, never from a page. It first checks that your key works. If you do not confirm from a new connection within 10 minutes, everything goes back to before.

Under the hood, these are Ansible, Prometheus, Grafana, Loki, Terraform and Traefik. To read them, or to run them yourself: [the full platform](docs/platform.md).

## What is not tested

The installation is tested on Linux, on ordinary PC processors (x86-64). Each change to the code installs the whole stack on a fresh machine, runs the installer again with other answers, and checks every connection. These have not been tried:

- macOS, and Windows with WSL 2
- the automatic installation of Docker
- a real Proton VPN key (a wrong key does stop the downloads, as it should)
- video on an AMD graphics chip
- ARM computers, such as a Raspberry Pi
- Linux distributions with SELinux, such as Fedora
- Safari and the iPhone

And in **Go further**:

- **Domain name and HTTPS** was only tested against simulated providers (DuckDNS, Cloudflare, Gandi, OVHcloud) and a test certificate authority. No real domain and no real certificate yet.
- **Protect the server** was tested in virtual machines: Debian 12 and 13, Ubuntu 22.04 and 24.04. Not on a rented server, nor behind a real router.

If you try one of them, [tell me how it went](https://github.com/Joopinhontas/homelab-platform/issues).

## A word on legality

This stack is a neutral tool, like a web browser. You are responsible for what you download and share. Use sources and content you are allowed to access in your country. A VPN protects your privacy, it does not make legal what is not.

## What changed

The [changelog](CHANGELOG.md) says what each version brings.

## Thanks

This project only connects the work of others:
[Jellyfin](https://github.com/jellyfin/jellyfin),
[Seerr](https://github.com/seerr-team/seerr),
[Radarr](https://github.com/Radarr/Radarr),
[Sonarr](https://github.com/Sonarr/Sonarr),
[Prowlarr](https://github.com/Prowlarr/Prowlarr),
[qBittorrent](https://github.com/qbittorrent/qBittorrent),
[Bazarr](https://github.com/morpheus65535/bazarr),
[Recyclarr](https://github.com/recyclarr/recyclarr),
[Unpackerr](https://github.com/Unpackerr/unpackerr),
[FlareSolverr](https://github.com/FlareSolverr/FlareSolverr),
[Gluetun](https://github.com/qdm12/gluetun),
[Kavita](https://github.com/Kareadita/Kavita),
[Audiobookshelf](https://github.com/advplyr/audiobookshelf),
[Lidarr](https://github.com/Lidarr/Lidarr),
[Navidrome](https://github.com/navidrome/navidrome),
[Portainer](https://github.com/portainer/portainer),
[ElegantFin](https://github.com/lscambo13/ElegantFin),
the images of [LinuxServer.io](https://www.linuxserver.io) and the [TRaSH Guides](https://trash-guides.info).
None of them is affiliated with this repository.

## License

[MIT](LICENSE), by [Joopin's Lab](https://joopinslab.com). Each app keeps its own license. The Archivo font of the pages is under the [SIL Open Font License](setup/web/archivo-license.txt).
