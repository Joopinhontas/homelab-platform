# La plateforme complète

> Lire en : [English](platform.md) | **Français**

La stack média se suffit à elle-même. Cette page parle du reste du dépôt : la façon dont je l'exploite en conditions réelles. Il faut être à l'aise avec Docker et un terminal.

**Reverse proxy provisionné en Terraform.** Le dossier `terraform/` déclare un reverse proxy Traefik (avec certificats Let's Encrypt automatiques) et Watchtower, via le provider Docker. Aucun compte cloud requis, mais les mêmes patterns HCL (resources, variables, state, plan et apply) que sur AWS ou GCP.

```bash
terraform -chdir=terraform init
terraform -chdir=terraform apply
```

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

Le raccourci `./scripts/bootstrap.sh` monte le reverse proxy et le monitoring d'un coup. L'architecture des deux couches est détaillée dans [`architecture.md`](architecture.md).

Note de sécurité : ces fichiers compose publient leurs ports sur toutes les interfaces réseau de la machine, et Docker passe devant ufw. Chez toi, derrière une box, c'est sans conséquence. Sur une machine directement sur Internet, lie-les à ton interface LAN ou VPN, ou mets-les derrière le reverse proxy avec une authentification.

L'intégration continue (`.github/workflows/ci.yml`) vérifie Terraform, Ansible, les fichiers compose et les scripts, puis installe la stack média pour de vrai et teste chaque liaison.
