# Security checklist

This is the checklist I actually run through before exposing any of this to
the internet. Adapt it to your own host.

- [ ] No service bound to `0.0.0.0` unless it's meant to be public. Admin
      UIs (Traefik dashboard, Grafana, Portainer) go on a LAN/VPN-only bind
      address.
- [ ] Reverse proxy is the only thing touching ports 80/443. Everything else
      sits on an internal Docker network and gets reached through it.
- [ ] `PasswordAuthentication no` and `PermitRootLogin no` in
      `/etc/ssh/sshd_config` — see `ansible/roles/hardening`.
- [ ] fail2ban running with at least the sshd jail enabled.
- [ ] ufw (or your firewall of choice) default-deny on incoming, explicit
      allow list only.
- [ ] Unattended security upgrades enabled so the host doesn't sit on known
      CVEs between manual maintenance windows.
- [ ] Secrets (`.env`, `*.tfvars`, kubeconfigs, API keys) never committed —
      check `.gitignore` before your first push, not after.
- [ ] Watchtower (or equivalent) keeps container images patched
      automatically; you still need to patch the host OS yourself.

None of this is exotic. It's the same dozen items most breaches trace back
to skipping.
