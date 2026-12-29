<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/banner-dark.svg">
    <img src="docs/readme/banner-light.svg" alt="Homelab Platform, par Joopin's Lab. Une chouette au milieu de onze outils reliés entre eux." width="100%">
  </picture>
</p>

<h1 align="center">Ta propre médiathèque à la maison, installée en une commande</h1>

<p align="center">Tu demandes un film ou une série. Il est trouvé, téléchargé, rangé, sous-titré, et il apparaît sur ta télé, ton ordinateur et ton téléphone.</p>

<p align="center">
  <a href="https://github.com/Joopinhontas/homelab-platform/actions/workflows/ci.yml"><img src="https://github.com/Joopinhontas/homelab-platform/actions/workflows/ci.yml/badge.svg" alt="État des tests automatiques"></a>
  <a href="https://github.com/Joopinhontas/homelab-platform/releases/latest"><img src="https://img.shields.io/github/v/release/Joopinhontas/homelab-platform?label=version&labelColor=0B0B0C&color=C23C00" alt="Dernière version"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Joopinhontas/homelab-platform?label=licence&labelColor=0B0B0C&color=C23C00" alt="Licence"></a>
</p>

<p align="center"><a href="README.md">English</a> · <b>Français</b></p>

## Installer

```bash
git clone https://github.com/Joopinhontas/homelab-platform.git
cd homelab-platform
./install.sh
```

Une page s'ouvre dans ton navigateur. Elle pose cinq questions, puis démarre les applications et les relie entre elles. Aucune clé d'API à copier, aucun fichier à modifier.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/readme/install-still.fr.png">
  <img src="docs/readme/install.fr.gif" alt="La page d'installation. Chaque étape de la liste se coche, et l'application correspondante s'allume autour de la chouette. À la fin, la page annonce : C'est prêt." width="100%">
</picture>

<sub>La vraie page, en accéléré, avec des données inventées. La durée dépend surtout de ta connexion : une installation complète a pris 1 min 35 sur une machine de test de GitHub, compte plus long chez toi.</sub>

### Avant de commencer

Il te faut un ordinateur qui reste allumé, avec de la place pour les films. Avec les limites de départ, un film de deux heures prend jusqu'à 15 Go environ en 1080p et 24 Go en 4K.

- **Linux** : git, et rien d'autre. Si Docker manque, l'installateur propose de l'installer.
- **Mac** : installe [Docker Desktop](https://www.docker.com/products/docker-desktop/) et ouvre-le.
- **Windows** : passe par Docker Desktop avec WSL 2.

Mac et Windows sont prévus, mais [pas encore testés](#ce-qui-nest-pas-testé).

<details>
<summary><b>Windows, étape par étape</b></summary>

1. Installe [Docker Desktop](https://www.docker.com/products/docker-desktop/) en laissant WSL 2 coché.
2. Installe Ubuntu depuis le Microsoft Store.
3. Dans Docker Desktop, ouvre **Settings**, **Resources**, **WSL integration**, et active Ubuntu.
4. Tape les trois commandes ci-dessus dans la fenêtre Ubuntu.

</details>

<details>
<summary><b>Un serveur sans écran, ou sans navigateur</b></summary>

| Ta situation | Commande |
|---|---|
| Le serveur est une autre machine de la maison | `./install.sh --lan`, puis ouvre le lien depuis ton ordinateur |
| Tu préfères le terminal | `./install.sh --terminal` |
| Tu automatises | `./install.sh --yes`, voir `./install.sh --help` |

</details>

## Deux façons d'installer

À la fin des questions, tu choisis.

![Le récapitulatif de tes réponses, avec deux choix : Tout installer pour moi, recommandé, ou Guide-moi, je veux apprendre](docs/setup.fr.png)

**Tout installer pour moi** fait tout le travail pendant que tu regardes.

**Guide-moi, je veux apprendre** te confie le travail en douze étapes, en expliquant l'intérêt de chacune. Tu tapes les commandes et tu remplis les pages toi-même, puis le bouton **Vérifier** contrôle le résultat et dit ce qui manque. Si tu bloques, **Fais cette étape pour moi** prend le relais, et **Finir automatiquement** s'occupe du reste.

<details>
<summary><b>Voir une étape du mode guidé</b></summary>

![Première étape du mode guidé : trois commandes pour créer les dossiers, avec un bouton Copier pour chacune, puis les boutons Vérifier et Fais cette étape pour moi](docs/readme/guide.fr.png)

</details>

## La seule chose qui te reste

L'installateur n'ajoute aucune source, donc la recherche ne trouve rien au début. Ouvre **Prowlarr** (http://localhost:9696), puis **Indexers**, **Add Indexer**, et choisis des sites auxquels tu as le droit d'accéder. Ils arrivent tout seuls dans Radarr et Sonarr.

Si un site contrôle d'abord ses visiteurs, donne-lui l'étiquette `flaresolverr` dans Prowlarr.

## Ton tableau de bord

Il est à l'adresse http://localhost:8090. **Accueil** te dit si tout marche et t'emmène vers tes applications. Survole une application pour lire à quoi elle sert.

![La page Accueil : Tout va bien, un bouton pour demander un film ou une série, un bouton pour regarder, et la carte des applications reliées](docs/readme/home.fr.png)

**Entretien** met à jour, sauvegarde et prévient. Chaque tâche a un interrupteur pour qu'elle tourne toute seule, et un bouton pour la lancer maintenant.

![La page Entretien : un bouton pour tout mettre à jour, puis les tâches automatiques : mises à jour, sauvegarde des réglages, place sur le disque, téléchargements bloqués](docs/readme/upkeep.fr.png)

**Outils** ajoute ce que tu veux, quand tu veux.

![La page Outils : Lire et Kavita, Audiobookshelf, Lidarr et Navidrome, Portainer, chacun avec un bouton Ajouter](docs/readme/tools.fr.png)

**Apprendre** contient les guides (sources, télé et téléphone, sous-titres, comptes de la famille) et un aide-mémoire des adresses et des dossiers.

**Aller plus loin** propose quatre options pour plus tard : un bilan, un serveur protégé, des courbes, et des noms avec le cadenas. [Voir plus bas](#aller-plus-loin).

<sub>Ces pages montrent des données inventées.</sub>

## Le parcours d'une demande

```mermaid
flowchart TD
    toi([Toi]) -->|demande un film ou une série| seerr[Seerr]
    seerr --> arr[Radarr pour les films<br>Sonarr pour les séries]
    arr <-->|quelle source l'a ?| prowlarr[Prowlarr]
    arr -->|télécharge celui-ci| qbit[qBittorrent<br>par le VPN si tu l'as activé]
    qbit -->|terminé| mediatheque[(Ta médiathèque)]
    bazarr[Bazarr] -->|sous-titres| mediatheque
    mediatheque --> jellyfin[Jellyfin]
    jellyfin -->|télé, ordinateur, téléphone| toi
```

Radarr et Sonarr choisissent la version selon la qualité, la langue et la taille. La médiathèque et les téléchargements partagent ensuite le même fichier sur le disque (un *hardlink*) : rien ne prend deux fois la place quand les deux dossiers sont sur le même disque.

## Ce que tu obtiens

| Application | Son rôle | Port |
|---|---|---|
| **Seerr** | La page où tu demandes films et séries | [5055](http://localhost:5055) |
| **Jellyfin** | Le lecteur | [8096](http://localhost:8096) |
| **Radarr** | Cherche et range les films | [7878](http://localhost:7878) |
| **Sonarr** | Cherche et range les séries | [8989](http://localhost:8989) |
| **Prowlarr** | Garde tes sources | [9696](http://localhost:9696) |
| **qBittorrent** | Télécharge | [8080](http://localhost:8080) |

Chaque port est un lien qui marche sur l'ordinateur de l'installation. Depuis un autre appareil, remplace `localhost` par l'adresse de cet ordinateur.

Ces quatre-là sont inclus aussi, et tu peux t'en passer :

| Application | Son rôle |
|---|---|
| **Bazarr** | Trouve les sous-titres, http://localhost:6767 |
| **Recyclarr** | Applique chaque nuit de bons réglages de qualité |
| **Unpackerr** | Décompresse les archives |
| **FlareSolverr** | Aide avec les sources qui contrôlent leurs visiteurs |

Si un port est déjà pris, l'installateur en choisit un autre et te le dit. Sur une télé ou un téléphone, installe l'application Jellyfin et donne l'adresse affichée à la fin de l'installation.

<details>
<summary><b>Ce que l'installateur règle pour toi</b></summary>

- **La qualité d'image**, d'après les [TRaSH Guides](https://trash-guides.info), en 1080p ou en 4K, avec une limite de taille pour qu'un film ne remplisse pas ton disque.
- **Ta langue** : version française d'abord, ou version originale.
- **La vidéo sur la puce graphique** : avec une puce Intel ou AMD sous Linux, Jellyfin l'utilise. Les cartes NVIDIA ne sont pas configurées.
- **Un identifiant et un mot de passe**, les tiens, pour toutes les applications.
- **Une vérification finale** : les liaisons entre les applications sont testées avant que la page annonce que c'est prêt.

</details>

### Outils facultatifs

Ils sont désactivés au départ. Ajoute-les sur le récapitulatif de l'installation automatique, ou plus tard dans **Outils**.

| Outil | À quoi il sert | Mémoire | Disque |
|---|---|---|---|
| [**Lire**](https://github.com/Joopinhontas/lire) + **Kavita** | Demander des mangas, des BD et des livres, puis les lire | 530&nbsp;Mo | 985&nbsp;Mo |
| **Audiobookshelf** | Écouter livres audio et podcasts. Tu ajoutes les fichiers toi-même, rien n'est téléchargé pour toi | 120&nbsp;Mo | 653&nbsp;Mo |
| **Lidarr** + **Navidrome** | Demander des albums, puis les écouter | 130&nbsp;Mo | 784&nbsp;Mo |
| **Portainer** | Voir et piloter les conteneurs, pour apprendre Docker. Son compte a [tous les pouvoirs sur l'ordinateur](#sécurité) | 25&nbsp;Mo | 202&nbsp;Mo |

<sub>Mémoire mesurée au repos, avec des bibliothèques vides. Le disque est la taille de l'application elle-même, avant tes fichiers.</sub>

Les comptes, les bibliothèques et les liaisons sont créés pour toi. Retirer un outil garde ses réglages et tes fichiers. Effacer ses réglages est un geste séparé.

En bas de la page **Outils**, **Habillage Joopin's Lab** donne un style cinéma à Jellyfin et le mode sombre à Portainer. Il est désactivé au départ, et un bouton le retire. Celui de Jellyfin charge un fichier et des polices depuis Internet.

## VPN

Sans VPN, tous ceux qui partagent le même fichier peuvent voir ton adresse Internet. L'installateur peut faire passer les téléchargements, et eux seuls, par [Proton VPN](https://protonvpn.com). Il faut un abonnement payant. Si le VPN se coupe, qBittorrent n'a plus de réseau : rien ne sort sans protection.

<details>
<summary><b>Obtenir la clé chez Proton VPN</b></summary>

1. Dans ton compte Proton VPN, ouvre **Téléchargements**, **Configuration WireGuard**.
2. Active **NAT-PMP (redirection de port)** et crée le fichier.
3. Colle son contenu quand l'installateur le demande.

Pour ajouter le VPN plus tard, relance `./install.sh`.

</details>

## Mettre à jour et revenir en arrière

Dans **Entretien**, appuie sur **Tout mettre à jour**. La mise à jour peut aussi attendre que plus personne ne regarde ni ne télécharge.

1. Tes réglages sont sauvegardés d'abord.
2. Les nouvelles versions sont téléchargées, puis démarrées.
3. Chaque application et chaque liaison est contrôlée.
4. Si quelque chose a cassé, les applications et les réglages d'avant reviennent tout seuls.

Tu peux aussi annuler plus tard la dernière mise à jour : ce projet, les applications changées et leurs réglages reviennent ensemble. Ce que tu as réglé depuis dans ces applications est perdu. Tes films ne bougent pas.

Les nouvelles versions de ce projet viennent de ses releases GitHub, et une archive qui ne correspond pas à sa somme de contrôle SHA-256 est refusée.

<details>
<summary><b>La même chose dans le terminal</b></summary>

| Je veux | Commande |
|---|---|
| Changer un réglage (langue, qualité, VPN...) | `./install.sh` à nouveau, tes données sont gardées |
| Tout mettre à jour | `./install.sh --update` |
| Annuler la dernière mise à jour | `./install.sh --undo` |
| Sauvegarder les réglages maintenant | `./install.sh --task backup` |
| Lister les sauvegardes | `./install.sh --restore` |
| Remettre une sauvegarde | `./install.sh --restore FICHIER` |
| Arrêter, redémarrer | `docker compose stop`, `docker compose up -d` |
| Comprendre pourquoi une application va mal | `docker compose logs radarr` |

</details>

<details>
<summary><b>Ce que font les tâches d'entretien</b></summary>

- **Recherche de mises à jour** : regarde une fois par jour et te prévient. Elle n'installe rien. C'est la seule tâche active au départ.
- **Sauvegarde des réglages** : garde les sept dernières copies. Tes films n'y sont pas.
- **Place sur le disque** : prévient quand le disque est rempli à 85 %, puis à 95 %.
- **Téléchargements bloqués** : liste ceux qui n'avancent plus.
- **Films très lourds** : les liste, ne remplace rien.
- **Partages terminés** et **Fichiers oubliés** suppriment des téléchargements devenus inutiles. Elles montrent toujours la liste exacte d'abord, et s'arrêtent toutes seules au-delà d'un plafond.

</details>

<details>
<summary><b>Où se trouve chaque chose</b></summary>

- `config/` : les réglages des applications
- `state/backups/` : les sauvegardes
- `.env` : tes choix et les clés privées, lisible par ton compte seulement
- `data/` : films, séries et téléchargements, sauf si tu as choisi un autre endroit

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

`media` est la médiathèque, `torrents` les téléchargements. Garde les deux sur le même disque, sinon chaque film prend deux fois sa place.

</details>

## Sécurité

- **Reste à la maison.** Ces applications sont faites pour ton réseau domestique. N'ouvre pas leurs ports sur ta box. Pour regarder de l'extérieur, passe par un VPN vers chez toi, comme WireGuard.
- **La page d'installation** ne répond que sur cet ordinateur, sauf si tu demandes `--lan`. Son lien marche une fois, et la page se ferme à la fin.
- **Ton mot de passe** n'est pas écrit dans `.env`. Chaque application garde son propre compte, comme d'habitude.
- **Le tableau de bord** montre l'état des applications à toute la maison. L'entretien, les outils et les clés demandent le compte d'un administrateur Jellyfin.

**Un service a un grand pouvoir : le keeper.** C'est lui qui met à jour et sauvegarde, il peut donc parler à Docker (par son *socket*). Qui contrôle Docker contrôle tout l'ordinateur, comme le compte administrateur (*root*). C'est pour ça qu'il est séparé des autres, sans page et sans port. Le tableau de bord lui laisse des demandes, et il ne lance que ce qui figure sur une liste fixe. Tu peux le désactiver : relance `./install.sh` et retire-le sur le récapitulatif. Le tableau de bord continue de marcher, et tu tapes toi-même les commandes de mise à jour.

Portainer a le même pouvoir, avec une page à lui. Ne l'ajoute que si tu en as besoin, avec un mot de passe que tu ne donnes à personne.

## Questions fréquentes

<details>
<summary><b>C'est gratuit ?</b></summary>

Oui, et toutes les applications aussi. Seul le VPN est payant, et il est facultatif.

</details>

<details>
<summary><b>J'ai déjà des films. Je peux les garder ?</b></summary>

Oui. Choisis **Manuel** à la question des dossiers et donne les tiens. L'installateur ne déplace et ne supprime pas tes fichiers. Le guide **Importer ma bibliothèque** du tableau de bord explique ensuite comment les ajouter.

</details>

<details>
<summary><b>Un film reste « demandé »</b></summary>

Aucune source ne l'a, ou tu n'en as pas encore ajouté. Regarde dans Radarr, puis dans Prowlarr.

</details>

<details>
<summary><b>« Docker ne répond pas »</b></summary>

Ouvre Docker Desktop, ou lance `sudo systemctl start docker` sous Linux.

</details>

<details>
<summary><b>Une étape de l'installation a échoué</b></summary>

Appuie sur **Réessayer**. L'installateur repart de ce qui existe déjà.

</details>

<details>
<summary><b>« Ce lien a déjà servi »</b></summary>

Le lien ne s'ouvre que dans un seul navigateur. Arrête avec Ctrl+C et relance `./install.sh`.

</details>

<details>
<summary><b>Les applications ne démarrent pas avec le VPN</b></summary>

La clé est fausse ou a expiré. Crée un nouveau fichier sur le site de Proton VPN et relance `./install.sh`.

</details>

<details>
<summary><b>Je viens d'une ancienne version de ce dépôt</b></summary>

Donne l'identifiant et le mot de passe de tes qBittorrent et Jellyfin existants.

</details>

## Aller plus loin

Tout ce qui précède marche sans ça. Quand l'envie vient, la page **Aller plus loin** du tableau de bord propose quatre cartes. Chacune dit ce qu'elle change, quel est le risque, et comment revenir en arrière. **Fais-le pour moi** fait le travail, **Guide-moi** t'apprend à le faire.

| Carte | Ce qu'elle apporte | Dans le terminal |
|---|---|---|
| **Bilan de sécurité** | Dit ce qui va et ce qui est à améliorer. Il ne change rien | `./install.sh --checkup` |
| **Protéger le serveur** | SSH par clé seulement, un pare-feu qui garde les applications pour ta maison, les correctifs de sécurité chaque jour. Debian et Ubuntu | `./install.sh --protect` |
| **Surveillance** | Des courbes, les journaux et des alertes, dans Grafana. Environ 450&nbsp;Mo de mémoire et 3,5&nbsp;Go de disque | `./install.sh --monitoring` |
| **Nom de domaine et HTTPS** | Des adresses simples avec le cadenas, à la maison seulement. Rien ne s'ouvre sur ta box | `./install.sh --https` |

**Protéger le serveur** ne se lance que du terminal, jamais depuis une page. La commande vérifie d'abord que ta clé marche. Si tu ne confirmes pas depuis une nouvelle connexion en 10 minutes, tout revient comme avant.

Sous le capot, c'est Ansible, Prometheus, Grafana, Loki, Terraform et Traefik. Pour les lire, ou les lancer toi-même : [la plateforme complète](docs/platform.fr.md).

## Ce qui n'est pas testé

L'installation est testée sous Linux, sur des processeurs de PC classiques (x86-64). Chaque changement du code installe toute la stack sur une machine neuve, relance l'installateur avec d'autres réponses, et contrôle chaque liaison. Ceci n'a pas été essayé :

- macOS, et Windows avec WSL 2
- l'installation automatique de Docker
- une vraie clé Proton VPN (une mauvaise clé bloque bien les téléchargements, comme prévu)
- la vidéo sur une puce graphique AMD
- les ordinateurs ARM, comme un Raspberry Pi
- les distributions Linux avec SELinux, comme Fedora
- Safari et l'iPhone

Et dans **Aller plus loin** :

- **Nom de domaine et HTTPS** n'a été essayé que face à des fournisseurs simulés (DuckDNS, Cloudflare, Gandi, OVHcloud) et une autorité de certification de test. Pas encore de vrai domaine ni de vrai certificat.
- **Protéger le serveur** a été essayé dans des machines virtuelles : Debian 12 et 13, Ubuntu 22.04 et 24.04. Pas sur un serveur loué, ni derrière une vraie box.

Si tu en essaies un, [dis-moi comment ça s'est passé](https://github.com/Joopinhontas/homelab-platform/issues).

## Un mot sur la légalité

Cette stack est un outil neutre, comme un navigateur. Tu es responsable de ce que tu télécharges et partages. Utilise des sources et des contenus que tu as le droit d'obtenir dans ton pays. Un VPN protège ta vie privée, il ne rend pas légal ce qui ne l'est pas.

## Ce qui a changé

Le [journal des versions](CHANGELOG.md) dit ce que chaque version apporte.

## Merci

Ce projet ne fait que relier le travail des autres :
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
les images de [LinuxServer.io](https://www.linuxserver.io) et les [TRaSH Guides](https://trash-guides.info).
Aucun n'est affilié à ce dépôt.

## Licence

[MIT](LICENSE), par [Joopin's Lab](https://joopinslab.com). Chaque application garde sa propre licence. La police Archivo des pages est sous [licence SIL Open Font](setup/web/archivo-license.txt).
