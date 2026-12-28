# La plateforme complète

> Lire en : [English](platform.md) | **Français**

La stack média se suffit à elle-même. Cette page parle du reste du dépôt : la façon dont je l'exploite en conditions réelles. Il faut être à l'aise avec Docker et un terminal.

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

Le raccourci `./scripts/bootstrap.sh` monte le reverse proxy et le monitoring d'un coup. L'architecture des deux couches est détaillée dans [`architecture.md`](architecture.md).

Note de sécurité : ces fichiers compose publient leurs ports sur toutes les interfaces réseau de la machine, et Docker passe devant ufw. Chez toi, derrière une box, c'est sans conséquence. Sur une machine directement sur Internet, lie-les à ton interface LAN ou VPN, ou mets-les derrière le reverse proxy avec une authentification.

L'intégration continue (`.github/workflows/ci.yml`) vérifie Terraform, Ansible, les fichiers compose et les scripts, puis installe la stack média pour de vrai et teste chaque liaison.
