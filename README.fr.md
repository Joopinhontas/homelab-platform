# homelab-platform

> Lire en : [English](README.md) | **Français**

Une stack media self-hosted prête à l'emploi (le combo *arr plus Jellyfin), emballée dans l'infrastructure-as-code que j'utilise sur mon propre serveur : reverse proxy, observabilité, et durcissement système.

L'idée est simple. Tu clones ce dépôt et tu obtiens en une commande une médiathèque automatique qui tourne, tout en montrant comment je gère une plateforme self-hosted de bout en bout (Terraform, Ansible, monitoring, CI).

Deux façons de l'utiliser :

- **Juste la stack media**, si tu veux une médiathèque perso qui télécharge et range tes films et séries toute seule. Une commande, aucune connaissance Docker requise.
- **La plateforme complète**, si tu veux aussi le reverse proxy provisionné en Terraform, la stack de monitoring et le playbook de durcissement. C'est la partie vitrine, celle qui montre les patterns d'infra.

## Ce que tu obtiens

| Service | Rôle |
|---|---|
| **qBittorrent** | Le client torrent, il télécharge les fichiers. Peut passer par un VPN (voir plus bas). |
| **Prowlarr** | Gère tes indexers et les partage à Radarr et Sonarr. |
| **Radarr / Sonarr** | Cherchent, téléchargent et rangent tes films et tes séries. |
| **Bazarr** | Récupère les sous-titres automatiquement. |
| **Jellyfin** | Le lecteur, ta médiathèque avec les affiches, sur PC, TV et téléphone. |
| **Jellyseerr** | L'interface où tu cliques "je veux ce film" et le reste se fait tout seul. |
| **Recyclarr** | Applique des profils de qualité propres (basés sur les TRaSH Guides) dans Radarr et Sonarr. Config fournie. |
| **Unpackerr** | Extrait les archives des téléchargements pour que Radarr et Sonarr les importent. |
| **FlareSolverr** | Contourne les protections Cloudflare de certains indexers. |

Autour, la partie infrastructure :

| Dossier | Rôle |
|---|---|
| `terraform/` | Provisionne un reverse proxy Traefik (avec Let's Encrypt) et Watchtower via le provider Docker. Les mêmes patterns HCL que sur un vrai cloud, sans compte cloud à gérer. |
| `docker-compose.monitoring.yml` | Prometheus, Loki, Promtail, Grafana, node-exporter et cAdvisor. Datasources et dashboards chargés automatiquement, aucun clic manuel dans Grafana. |
| `ansible/` | Durcissement SSH, fail2ban, ufw en refus par défaut, mises à jour de sécurité automatiques. Idempotent, testé contre un conteneur jetable. |
| `.github/workflows/ci.yml` | terraform fmt et validate, ansible-lint, vérification des fichiers compose, shellcheck. Tourne à chaque push. |

## Avant de commencer

Il te faut Docker et Docker Compose.

- **Windows ou Mac** : installe [Docker Desktop](https://www.docker.com/products/docker-desktop/). Pendant l'installation sur Windows, laisse coché WSL 2 et redémarre à la fin. Lance Docker Desktop et attends que l'icône baleine soit stable.
- **Linux** : installe Docker Engine et le plugin Compose depuis le [guide officiel](https://docs.docker.com/engine/install/).

Prévois aussi de la place disque. Les films et séries prennent vite plusieurs centaines de Go.

## Démarrage rapide (la stack media)

```bash
git clone https://github.com/Joopinhontas/homelab-platform.git
cd homelab-platform
cp .env.example .env
docker compose up -d
```

C'est tout. Docker télécharge les images (quelques minutes la première fois) et démarre la stack. Sur Windows, remplace `cp` par `copy`.

Pour tout arrêter : `docker compose down`. Pour relancer : `docker compose up -d`. Tes données restent sur le disque, rien ne se perd.

### Les adresses de tes services

| Service | Adresse |
|---|---|
| qBittorrent | http://localhost:8080 |
| Prowlarr | http://localhost:9696 |
| Radarr | http://localhost:7878 |
| Sonarr | http://localhost:8989 |
| Bazarr | http://localhost:6767 |
| Jellyfin | http://localhost:8096 |
| Jellyseerr | http://localhost:5055 |

### Comment les dossiers sont rangés

La stack utilise un seul dossier `data`, découpé en deux :

- `data/torrents` : là où qBittorrent télécharge.
- `data/media/movies` et `data/media/tv` : la médiathèque propre, rangée par Radarr et Sonarr.

Cette organisation permet à Radarr et Sonarr de faire des liens physiques (hardlinks) au lieu de copier les fichiers. Résultat : pas de doublons, pas d'espace gaspillé, et le rangement est instantané. Ne change pas cette structure, tout est déjà réglé pour.

Les configs de chaque service vivent dans `config/`. Ce dossier n'est pas versionné (il contient tes clés et mots de passe), sauf la config Recyclarr fournie en exemple.

## Configuration, dans l'ordre

Fais les étapes dans cet ordre, chaque service a besoin du précédent.

### 1. qBittorrent

qBittorrent génère un mot de passe temporaire au premier démarrage. Il faut aller le lire.

1. Dans Docker Desktop, onglet Containers, clique sur `qbittorrent` puis Logs. Cherche la ligne `A temporary password is provided for this session: xxxxxxxx` et copie ce mot de passe. (En ligne de commande : `docker logs qbittorrent`.)
2. Va sur http://localhost:8080. Identifiant `admin`, mot de passe celui que tu viens de copier.
3. Outils, Options, Interface Web : change le nom d'utilisateur et le mot de passe pour quelque chose que tu retiens.
4. Options, Téléchargements : mets le dossier de sauvegarde par défaut sur `/data/torrents`.

### 2. Prowlarr

1. Va sur http://localhost:9696 et crée un identifiant.
2. Onglet Indexers, bouton Add Indexer. Ajoute quelques indexers, teste les avec Test, garde ceux qui répondent.
3. Settings, Apps, bouton plus. Ajoute **Radarr** :
   - Prowlarr Server : `http://prowlarr:9696`
   - Radarr Server : `http://radarr:7878`
   - API Key : celle de Radarr (http://localhost:7878, Settings, General, tout en haut).
   - Test, puis Save.
4. Refais pour **Sonarr** : Sonarr Server `http://sonarr:8989`, avec l'API Key de Sonarr.
5. Optionnel, pour les indexers protégés par Cloudflare : Settings, Indexers, ajoute un proxy FlareSolverr avec l'adresse `http://flaresolverr:8191`.

Tes indexers apparaissent maintenant tout seuls dans Radarr et Sonarr.

### 3. Radarr et Sonarr

Pour chacun (Radarr sur 7878, Sonarr sur 8989) :

1. Crée un identifiant au premier lancement.
2. Settings, Media Management, active Use Hardlinks, puis Add Root Folder : `/data/media/movies` pour Radarr, `/data/media/tv` pour Sonarr.
3. Settings, Download Clients, bouton plus, qBittorrent :
   - Host : `qbittorrent`, Port : `8080`
   - Username et Password : ceux de qBittorrent
   - Category : `radarr` pour Radarr, `sonarr` pour Sonarr
   - Test, puis Save.

### 4. Recyclarr (profils de qualité)

La config est déjà fournie dans `config/recyclarr/recyclarr.yml`. Elle applique des profils propres basés sur les TRaSH Guides (WEB-1080p pour les séries, HD Bluray plus WEB pour les films). Il te reste juste à mettre tes clés API :

1. Ouvre `config/recyclarr/recyclarr.yml`.
2. Remplace les deux `METS_TA_CLE_API_ICI` par les clés API de Sonarr et Radarr (Settings, General de chaque appli).
3. Applique la config : `docker compose exec recyclarr recyclarr sync`.

Tes profils de qualité et formats sont maintenant configurés, sans passer des heures à cliquer.

### 5. Bazarr

1. Va sur http://localhost:6767.
2. Settings, Sonarr et Settings, Radarr : renseigne l'adresse (`http://sonarr:8989`, `http://radarr:7878`) et la clé API de chacun.
3. Settings, Languages : choisis tes langues de sous-titres et crée un profil.
4. Settings, Providers : ajoute des fournisseurs de sous-titres (OpenSubtitles et autres).

### 6. Jellyfin

1. Va sur http://localhost:8096, suis l'assistant et crée ton compte administrateur.
2. Ajoute deux bibliothèques : type Movies, dossier `/data/media/movies`, et type Shows, dossier `/data/media/tv`.

### 7. Jellyseerr

1. Va sur http://localhost:5055, choisis Sign in with Jellyfin, serveur `http://jellyfin:8096`.
2. Relie Radarr (`radarr`, port 7878, clé API) et Sonarr (`sonarr`, port 8989, clé API), avec le bon Root Folder pour chacun.

Tu cherches un film ou une série dans Jellyseerr, tu cliques Request, et la machine s'occupe du reste.

## Le déroulé complet

1. Tu demandes un film dans Jellyseerr.
2. Jellyseerr prévient Radarr.
3. Radarr cherche via les indexers de Prowlarr, choisit la meilleure version selon les profils Recyclarr, et l'envoie à qBittorrent.
4. qBittorrent télécharge dans `data/torrents`.
5. Radarr range le fichier dans `data/media/movies` par lien physique, Bazarr ajoute les sous-titres.
6. Jellyfin voit le nouveau film et l'affiche avec son affiche.

Les services se parlent entre eux par leur nom (`radarr`, `sonarr`, `qbittorrent`). Docker gère ça en interne, tu n'as aucun DNS ni réseau à configurer.

## Ajouter un VPN ProtonVPN

Par défaut qBittorrent télécharge en direct. Le jour où tu prends un abonnement ProtonVPN, tu peux faire passer tout son trafic par le VPN. Le fichier `docker-compose.vpn.yml` est déjà prêt.

1. Sur ton compte ProtonVPN, génère une configuration WireGuard.
2. Repère la ligne `PrivateKey` dans le fichier généré et copie sa valeur.
3. Ouvre `docker-compose.vpn.yml`, remplace `WIREGUARD_PRIVATE_KEY=A_REMPLIR` par ta clé, et choisis un pays sur la ligne `SERVER_COUNTRIES`.
4. Arrête la stack normale, puis lance la version VPN :

```bash
docker compose down
docker compose -f docker-compose.vpn.yml up -d
```

qBittorrent ne peut alors sortir que par le VPN. Si le VPN tombe, qBittorrent perd le réseau, il n'y a pas de fuite d'adresse IP.

## Aller plus loin : la plateforme complète

La stack media ci-dessus se suffit à elle-même. Le reste du dépôt montre comment je l'exploite en conditions réelles.

**Reverse proxy provisionné en Terraform.** Le dossier `terraform/` déclare un reverse proxy Traefik (avec certificats Let's Encrypt automatiques) et Watchtower, via le provider Docker. Aucun compte cloud requis, mais les mêmes patterns HCL (resources, variables, state, plan et apply) que sur AWS ou GCP.

```bash
terraform -chdir=terraform init
terraform -chdir=terraform apply
```

**Observabilité.** La stack de monitoring donne les métriques (Prometheus, node-exporter, cAdvisor) et les logs (Loki, Promtail) de tout ce qui tourne, dans Grafana, avec dashboards préchargés.

```bash
docker compose -f docker-compose.monitoring.yml up -d
```

Grafana est ensuite sur http://localhost:3000 (login `admin` / `admin`, à changer via `GRAFANA_ADMIN_PASSWORD`).

**Durcissement système.** Le rôle Ansible dans `ansible/` applique SSH sans mot de passe, fail2ban, un pare-feu en refus par défaut et les mises à jour de sécurité automatiques. Idempotent : un second passage rapporte zéro changement.

```bash
ansible-galaxy collection install -r ansible/requirements.yml
ansible-playbook ansible/playbook.yml -i ansible/inventory.example.ini
```

Le raccourci `./scripts/bootstrap.sh` monte le reverse proxy et le monitoring d'un coup. L'architecture des deux couches est détaillée dans [`docs/architecture.md`](docs/architecture.md).

Note de sécurité : les interfaces d'administration (dashboard Traefik, Grafana, les *arr) ne devraient jamais être exposées sur `0.0.0.0` en production. Les fichiers compose de ce dépôt utilisent des ports localhost pour les tests. Mets les derrière le reverse proxy avec une authentification, ou lie les à ton interface LAN ou VPN, avant d'ouvrir l'hôte.

## Petits problèmes courants

- **Une adresse ne répond pas tout de suite.** Certains services mettent une minute à démarrer la première fois. Attends et rafraîchis.
- **qBittorrent refuse le mot de passe.** Relis le mot de passe temporaire dans les logs, ou redémarre juste ce conteneur pour en générer un nouveau.
- **Le test échoue avec Host `qbittorrent`.** Utilise bien `qbittorrent` comme host, pas `localhost`. Entre conteneurs, on s'appelle par le nom du service.
- **Un port est déjà pris.** Change le premier chiffre du port dans le compose (par exemple `8096:8096` devient `18096:8096`) et utilise la nouvelle adresse.

## Un mot sur la légalité

Cette stack est un outil neutre, comme un navigateur. Tu es responsable de ce que tu télécharges et partages. Utilise des sources et des contenus que tu as le droit d'obtenir dans ton pays. Un VPN protège ta vie privée, il ne rend pas légal ce qui ne l'est pas.

## Licence

MIT, voir [LICENSE](LICENSE).
