# Changelog

What each version changes for you. Ce que chaque version change pour toi.

## 1.1.0

A new page in the dashboard, **Go further**, with four options for later. If you use none of them, your apps, your addresses and your settings stay exactly as they are.

### New

- **Security checkup.** One button says what is fine and what to improve, the most important first. It reads settings and changes none. It can also look for the known flaws of your apps, if you ask.
- **Protect the server** (Debian and Ubuntu). SSH accepts your key only, a firewall keeps the apps for your home, those who keep trying are blocked, and security fixes are installed every day. It starts from the terminal only, with `./install.sh --protect`, and first checks that your key works. Without your confirmation within 10 minutes, everything goes back to before, even after a power cut. `--protect --undo` brings the earlier settings back, months later too.
- **Monitoring.** Charts, logs and four alerts, for the computer and for each app, in Grafana, with your usual password.
- **Domain name and HTTPS.** Addresses such as `https://jellyfin.myhome.duckdns.org`, with the padlock, at home only. Nothing is opened on your router. Works with DuckDNS, Cloudflare, Gandi and OVHcloud.
- **Do it for me, or Guide me**: each option can also be done by hand, one step at a time, and each step is checked.

### Better

- **Undo the last update** now brings back this project too, with the apps it changed and their settings. Updates made by version 1.0 can be undone as well.

### Good to know

- Domain name and HTTPS was only tested against simulated providers and a test certificate authority, not yet with a real domain.
- Protect the server was tested in virtual machines: Debian 12 and 13, Ubuntu 22.04 and 24.04.
- After Protect the server, an app that you had opened to the internet on your router stops answering from outside. Use a tunnel.

### If you used the Terraform, monitoring or Ansible files of this repository

If you only used `./install.sh`, this part does not concern you.

- **Traefik.** The older Terraform made a Traefik that could talk to Docker, with an open admin page on port 8081. The new one can do neither. Updating leaves the older one running, and `./install.sh --https` stops until it is gone: [the commands to remove it](https://github.com/Joopinhontas/homelab-platform/blob/main/docs/platform.md) are in the first part of that page. If other apps of yours go through it, keep a copy of version 1.0.1 in another folder.
- **Watchtower** is gone. The apps of this project are updated from the dashboard, or with `./install.sh --update`. Your other containers are up to you now.
- **Monitoring** is no longer a separate file to start. Remove the older containers first: `docker rm -f prometheus grafana loki promtail node-exporter cadvisor`. Their measurements are not taken over. Alloy replaces Promtail, the keeper replaces cAdvisor, and Prometheus and Loki have no published port any more.
- **`scripts/bootstrap.sh`** is gone: use `./install.sh --https` and `./install.sh --monitoring`.
- **Ansible.** What the older role did to your computer stays in place, and `--protect --undo` goes back to that state, not further. What left the role:
  - `ansible/requirements.yml` and the `community.general` collection are no longer needed.
  - The `ssh_port` variable no longer moves the port of SSH. The port you already use is kept.
  - Ports 80 and 443 are no longer opened to everyone.
  - `/etc/ssh/sshd_config` is no longer edited line by line. The settings are in a file of their own, `/etc/ssh/sshd_config.d/00-arr-stack.conf`.

### En français

Une nouvelle page dans le tableau de bord, **Aller plus loin**, avec quatre options pour plus tard. Si tu n'en utilises aucune, tes applications, tes adresses et tes réglages restent exactement comme ils sont.

- **Bilan de sécurité** : dit ce qui va et ce qui est à améliorer, sans rien changer.
- **Protéger le serveur** (Debian et Ubuntu) : SSH par clé seulement, un pare-feu qui garde les applications pour ta maison, les correctifs de sécurité chaque jour. Du terminal seulement, avec `./install.sh --protect`. Sans ta confirmation en 10 minutes, tout revient comme avant. `--protect --undo` remet les réglages d'avant, même des mois plus tard.
- **Surveillance** : des courbes, les journaux et quatre alertes, dans Grafana.
- **Nom de domaine et HTTPS** : des adresses simples avec le cadenas, à la maison seulement. Rien ne s'ouvre sur ta box. Essayé face à des fournisseurs simulés, pas encore avec un vrai domaine.
- **Annuler la dernière mise à jour** ramène maintenant aussi ce projet, avec les applications changées et leurs réglages.
- Tu utilisais les fichiers Terraform, de surveillance ou Ansible de ce dépôt ? L'ancien Traefik, Watchtower et l'ancienne surveillance sont à retirer à la main : les commandes sont dans [la plateforme complète](https://github.com/Joopinhontas/homelab-platform/blob/main/docs/platform.fr.md). Le rôle Ansible ne déplace plus le port SSH, n'ouvre plus 80 et 443 à tous, et n'a plus besoin de `community.general`.

## 1.0.1

### New

- **Lire 3.5** replaces 3.3 in the optional reading tools. New: send your reading to AniList, find the other series of the same universe, and tick the volumes you already own on paper. Your library and your requests are kept.

### Better

- **Downloads are more patient.** When the servers that hold the apps refuse for a minute or two, the installation and the updates wait and try again instead of stopping.
- **Every optional tool is now tested automatically** before each release: installed, connected, then checked, login included.

## 1.0.0

The first release: a media library that a beginner can install with one command.

### New

- **Guided installation.** `./install.sh` opens a page in your browser, in English or French. It asks five questions, then starts the apps and connects them together.
- **Two ways to install.** Let it do everything, or do the twelve steps yourself: each one is explained, then checked.
- **A dashboard** on port 8090: the state of your apps, shortcuts, upkeep, tools, guides and a cheat sheet.
- **Upkeep in one click**: backup of the settings, disk space, stuck downloads, very large movies, cleaning. A task that deletes always shows its list first.
- **Updates from the dashboard**, for the apps and for this project. Your settings are saved first, and the previous version comes back if something breaks.
- **Optional tools**, connected for you: Lire and Kavita (manga, comics, books), Audiobookshelf (audiobooks, podcasts), Lidarr and Navidrome (music), Portainer (containers).
- **An optional look** for Jellyfin and Portainer, built on ElegantFin, that one button puts on or takes off.
- **Two quality profiles**, 1080p and 4K, with a size limit so that one movie cannot fill your disk.
- **Your own folders**: keep the movies you already have, wherever they are.

### Changed

- Seerr replaces Jellyseerr.
- With the VPN on, Radarr and Sonarr now reach qBittorrent.
- Terraform, Ansible and monitoring moved to their own page, `docs/platform.md`.

### If you come from an older version of this repository

Run `./install.sh` and give the username and password of your existing qBittorrent and Jellyfin. Save your `config` folder and your `.env` file before.

### Good to know

- The service that updates your apps can control Docker, so it has the same power as the administrator of the computer. You can turn it off.
- macOS, Windows, ARM computers and a real Proton VPN key have not been tested yet.

### En français

La première version : une médiathèque qu'un débutant installe en une commande.

- **Installation guidée** : `./install.sh` ouvre une page, pose cinq questions, puis démarre les applications et les relie. Tu peux aussi faire les douze étapes toi-même, expliquées puis vérifiées.
- **Tableau de bord** sur le port 8090 : état, raccourcis, entretien, outils, guides et aide-mémoire.
- **Mises à jour et entretien en un clic**, avec sauvegarde des réglages avant chaque mise à jour.
- **Outils facultatifs**, reliés pour toi : Lire et Kavita, Audiobookshelf, Lidarr et Navidrome, Portainer.
- Seerr remplace Jellyseerr. Si tu viens d'une ancienne version, sauvegarde `config` et `.env`, puis lance `./install.sh` avec l'identifiant et le mot de passe de tes qBittorrent et Jellyfin.
- Pas encore testés : macOS, Windows, les ordinateurs ARM et une vraie clé Proton VPN.
