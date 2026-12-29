# La plateforme complète

> Lire en : [English](platform.md) | **Français**

La stack média se suffit à elle-même. Cette page parle du reste du dépôt : la façon dont je l'exploite en conditions réelles. Il faut être à l'aise avec Docker et un terminal.

**Un nom et un cadenas, avec Terraform.** `terraform/` déclare un seul conteneur, Traefik, via le provider Docker. Aucun compte cloud requis, mais les mêmes patterns HCL (resources, variables, state, plan et apply) que sur AWS ou GCP. Chaque application reçoit un nom, comme `https://jellyfin.mamaison.duckdns.org`, qui ne marche qu'à la maison : le certificat est prouvé par une ligne dans ton DNS, donc rien n'est ouvert sur la box. Traefik ne peut pas parler à Docker et n'a pas de page d'administration.

```bash
./install.sh --https            # demande ton nom et sa clé, puis fait tout
./install.sh --https --check    # regarde à nouveau le nom
./install.sh --no-https         # retire tout, la ligne DNS comprise
```

Pour lancer Terraform toi-même, à la version choisie par le projet et sans l'installer :

```bash
./install.sh --https --token    # range la clé et écrit terraform/terraform.tfvars
scripts/terraform.sh init
scripts/terraform.sh plan
scripts/terraform.sh apply
./install.sh --https --check    # attend le certificat
```

La clé n'est jamais dans Terraform : elle reste dans `state/secrets/dns`, un fichier par clé, lisible par ton compte seulement. Ses droits, et rien de plus :

| Fournisseur | Quoi créer | Droits |
| --- | --- | --- |
| DuckDNS | le token en haut de [duckdns.org](https://www.duckdns.org) | il vaut pour tous les noms du compte. Crée un nom nouveau, qui ne sert à rien d'autre : son adresse sera remplacée |
| Cloudflare | un [jeton d'API](https://dash.cloudflare.com/profile/api-tokens) | Zone / DNS / Edit et Zone / Zone / Read, sur ton domaine seulement |
| Gandi | un jeton d'accès personnel, limité à ton domaine | gérer la configuration technique du domaine. Il a une date de fin : change-le avant |
| OVHcloud | [trois clés](https://auth.eu.ovhcloud.com/api/createToken?GET=/domain/zone/*&POST=/domain/zone/*&DELETE=/domain/zone/*) | GET, POST et DELETE sur `/domain/zone/*`, validité Unlimited |

Si la clé n'a pas le droit d'écrire l'adresse, le tableau de bord te donne la ligne à ajouter à la main. Chez Cloudflare, Gandi et OVHcloud, une ligne `*` qui mène déjà ailleurs n'est jamais touchée. Si tu as ton propre `terraform/terraform.tfvars`, il attend sous le nom `before-https.tfvars` et revient avec `--no-https`. Les ports 443 et, s'il est libre, 80 sont utilisés.

<details>
<summary>Tu avais appliqué le Terraform de la version 1.0 ?</summary>

Il créait un autre Traefik (avec le socket Docker et une page d'administration ouverte sur le port 8081) et Watchtower. La mise à jour du projet les laisse tourner, et `--https` s'arrête tant qu'ils sont là. Si d'autres applications à toi passent par ce Traefik, garde une copie de la version 1.0.1 dans un autre dossier et restes-y. Sinon :

```bash
docker rm -f traefik watchtower
docker network rm edge
docker volume rm traefik_acme
rm terraform/terraform.tfstate*
```

Les applications de ce projet se mettent à jour depuis le tableau de bord, ou avec `./install.sh --update`. Watchtower mettait aussi à jour tes autres conteneurs : c'est à toi de voir maintenant.
</details>

**Surveillance.** Les métriques (Prometheus, node-exporter) et les journaux (Loki, Alloy) de l'ordinateur et de chaque application, dans Grafana, avec un tableau et quatre alertes. Elle s'ajoute à la stack média, depuis « Aller plus loin » dans le tableau de bord ou d'ici :

```bash
./install.sh --monitoring      # demande ton mot de passe habituel : il ouvre aussi Grafana
./install.sh --no-monitoring   # garde les mesures, --delete les efface
```

Seule Grafana publie un port (3000, ou 13000 s'il est pris). Rien n'est privilégié : keeper mesure les applications, et Alloy lit les journaux à travers un filtre qui ne laisse passer que la lecture. Compte environ 450 Mo de mémoire et 3,5 Go de disque, puis 2 Go au plus pour les mesures (30 jours, 7 jours pour les journaux).

**Bilan de sécurité.** Il lit des réglages, n'en change aucun, et dit ce qu'il n'a pas pu voir.

```bash
./install.sh --checkup          # avec sudo, il lit quatre réglages de plus
./install.sh --checkup --flaws  # compare aussi les applications à une liste publique de failles (1,9 Go de disque, effacés à la fin)
```

**Durcissement système.** Le rôle Ansible dans `ansible/` applique SSH sans mot de passe, fail2ban, un pare-feu en refus par défaut et les mises à jour de sécurité automatiques. Idempotent : un second passage rapporte zéro changement.

```bash
ansible-galaxy collection install -r ansible/requirements.yml
ansible-playbook ansible/playbook.yml -i ansible/inventory.example.ini
```

Les couches sont dessinées dans [`architecture.md`](architecture.md).

Note de sécurité : ces fichiers compose publient leurs ports sur toutes les interfaces réseau de la machine, et Docker passe devant ufw. Chez toi, derrière une box, c'est sans conséquence. Sur une machine directement sur Internet, lie-les à ton interface LAN ou VPN, ou ferme-les avec un pare-feu que Docker respecte. Les noms ci-dessus ajoutent un cadenas, ils ne ferment pas les ports habituels.

L'intégration continue (`.github/workflows/ci.yml`) vérifie Terraform, Ansible, les fichiers compose et les scripts, puis installe la stack média pour de vrai et teste chaque liaison.
