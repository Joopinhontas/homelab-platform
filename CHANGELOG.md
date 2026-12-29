# Changelog

What each version changes for you. Ce que chaque version change pour toi.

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
