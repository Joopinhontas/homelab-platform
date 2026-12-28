# homelab-platform

> Lire en : [English](README.md) | **Français**

**Ta propre médiathèque, installée en une commande.** Tu demandes un film ou une série sur une page web. Il est trouvé, téléchargé, rangé, sous-titré, et il apparaît sur ta télé, ton ordinateur et ton téléphone.

Une page te guide en cinq questions. Ensuite, l'installateur démarre dix applications et les relie entre elles. Aucune clé d'API à copier, aucun fichier à modifier.

![La page d'installation](docs/setup.fr.png)

## Avant de commencer

Il te faut un ordinateur qui reste allumé, avec de la place pour les films (5 à 25 Go chacun).

- **Linux** : rien d'autre. Si Docker manque, l'installateur propose de l'installer.
- **Mac** : installe [Docker Desktop](https://www.docker.com/products/docker-desktop/) et ouvre-le.
- **Windows** : installe [Docker Desktop](https://www.docker.com/products/docker-desktop/) en laissant WSL 2 coché. Installe ensuite Ubuntu depuis le Microsoft Store, et active-le dans Docker Desktop, Settings, Resources, WSL integration. Tape les commandes ci-dessous dans la fenêtre Ubuntu.

## Installer

```bash
git clone https://github.com/Joopinhontas/homelab-platform.git
cd homelab-platform
./install.sh
```

Ton navigateur s'ouvre sur la page d'installation. Sinon, ouvre le lien affiché dans le terminal. Compte dix à trente minutes, surtout du téléchargement.

| Ta situation | Commande |
|---|---|
| Le serveur est une autre machine, sans écran | `./install.sh --lan`, puis ouvre le lien depuis ton ordinateur |
| Tu préfères le terminal | `./install.sh --terminal` |
| Tu automatises | `./install.sh --yes`, voir `./install.sh --help` |

## La seule étape qui te reste

L'installateur n'ajoute aucune source, donc la recherche ne trouve encore rien. Ouvre Prowlarr (http://localhost:9696), puis **Indexers**, **Add Indexer**, et choisis des sites auxquels tu as le droit d'accéder. Ils arrivent tout seuls dans Radarr et Sonarr.

Si un site affiche une page Cloudflare, ajoute-lui l'étiquette `flaresolverr` dans Prowlarr.

## Tous les jours

| Je veux | J'ouvre |
|---|---|
| Demander un film ou une série | Seerr, http://localhost:5055 |
| Regarder | Jellyfin, http://localhost:8096 |

Sur une télé ou un téléphone, installe l'application Jellyfin et donne `http://` suivi de l'adresse de ton serveur et de `:8096`. L'installateur l'affiche à la fin.

Toutes les applications s'ouvrent avec l'identifiant et le mot de passe que tu as choisis.

## Ce qu'il y a dedans

| Application | Son rôle | Port |
|---|---|---|
| **Seerr** | La page où tu demandes films et séries | 5055 |
| **Jellyfin** | Le lecteur | 8096 |
| **Radarr**, **Sonarr** | Cherchent et rangent les films (Radarr) et les séries (Sonarr) | 7878, 8989 |
| **Prowlarr** | Garde tes sources et les partage à Radarr et Sonarr | 9696 |
| **qBittorrent** | Télécharge | 8080 |
| **Bazarr** | Les sous-titres | 6767 |
| **Recyclarr** | Applique chaque nuit de bons réglages de qualité | aucun |
| **Unpackerr** | Décompresse les archives | aucun |
| **FlareSolverr** | Passe la page Cloudflare de certains sites | aucun |

Si un port est déjà pris sur ta machine, l'installateur en choisit un autre et te le dit.

## Ce que l'installateur règle pour toi

- **La qualité d'image**, d'après les [TRaSH Guides](https://trash-guides.info), avec une limite de taille pour qu'un film ne remplisse pas ton disque : environ 15 Go pour deux heures en 1080p, 24 Go en 4K. Les mauvaises versions sont refusées.
- **Ta langue** : version française d'abord, ou version originale.
- **Pas de place prise deux fois** : la médiathèque et les téléchargements partagent les mêmes fichiers (hardlinks).
- **La vidéo sur la puce graphique** : avec une puce Intel ou AMD sous Linux, Jellyfin l'utilise, seulement pour les formats qu'elle gère.
- **Un seul identifiant partout**, et aucune application ouverte sans mot de passe.
- **Une vérification finale** : chaque application teste ses liaisons avant que l'installateur annonce que c'est prêt.

## VPN

Sans VPN, les autres peuvent voir ton adresse Internet pendant un téléchargement. L'installateur peut faire passer les téléchargements, et eux seuls, par [Proton VPN](https://protonvpn.com) (il faut un abonnement payant).

1. Dans ton compte Proton VPN, ouvre **Téléchargements**, **Configuration WireGuard**.
2. Active **NAT-PMP (redirection de port)** et crée le fichier.
3. Colle son contenu quand l'installateur le demande.

Si le VPN se coupe, les téléchargements s'arrêtent : rien ne sort sans protection. Pour l'ajouter plus tard, relance `./install.sh`.

## Modifier, mettre à jour, arrêter

| Je veux | Commande |
|---|---|
| Changer un réglage (langue, qualité, VPN...) | `./install.sh` à nouveau, tes données sont gardées |
| Mettre à jour les applications | `docker compose pull && docker compose up -d` |
| Arrêter | `docker compose stop` |
| Redémarrer | `docker compose up -d` |
| Comprendre pourquoi une application va mal | `docker compose logs radarr` |

Tout est dans ce dossier : les réglages dans `config/`, les clés privées dans `.env`, les films dans `data/` sauf si tu as choisi un autre endroit. Pour sauvegarder ton installation, arrête-la et copie `config/` et `.env`.

Deux dossiers vont ensemble, ne les sépare pas : `torrents` (téléchargements) et `media` (médiathèque).

## Problèmes courants

- **« Docker ne répond pas »** : ouvre Docker Desktop, ou lance `sudo systemctl start docker`.
- **Une étape a échoué** : appuie sur **Réessayer**. Rien n'est perdu, l'installateur repart de ce qui existe.
- **« Ce lien a déjà servi »** : le lien ne s'ouvre que dans un seul navigateur. Arrête avec Ctrl+C et relance `./install.sh`.
- **Les applications ne démarrent pas avec le VPN** : la clé est fausse ou expirée. Crée un nouveau fichier sur le site de Proton VPN et relance `./install.sh`.
- **Un film reste « demandé »** : aucune source ne l'a, ou tu n'en as pas ajouté. Regarde dans Radarr, puis dans Prowlarr.
- **Tu viens d'une ancienne version de ce dépôt** : donne l'identifiant et le mot de passe de tes qBittorrent et Jellyfin existants.

## Sécurité

- La page d'installation ne répond que sur cet ordinateur, sauf si tu demandes `--lan`. Son lien marche une fois, et elle se ferme à la fin.
- La page n'a aucun accès à Docker. Elle demande à `install.sh`, qui connaît une courte liste d'actions.
- Ton mot de passe n'est écrit ni dans `.env` ni dans un journal.
- Ces applications sont faites pour ton réseau à la maison. **N'ouvre pas leurs ports sur ta box.** Pour regarder de l'extérieur, passe par un VPN vers chez toi, comme WireGuard.

## Le reste du dépôt

Ce dépôt montre aussi comment j'exploite une plateforme self-hosted : Terraform, Ansible, monitoring et tests automatiques. Voir [la plateforme complète](docs/platform.fr.md).

## Un mot sur la légalité

Cette stack est un outil neutre, comme un navigateur. Tu es responsable de ce que tu télécharges et partages. Utilise des sources et des contenus que tu as le droit d'obtenir dans ton pays. Un VPN protège ta vie privée, il ne rend pas légal ce qui ne l'est pas.

## Licence

MIT, voir [LICENSE](LICENSE). La police Archivo de la page d'installation est sous [licence SIL Open Font](setup/web/archivo-license.txt).
