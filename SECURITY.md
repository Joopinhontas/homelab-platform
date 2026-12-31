# Security

## The media stack

### Services as powerful as root

- **`keeper`** updates the apps, adds or removes tools and runs the upkeep
  tasks. For that it holds the Docker socket, and **whoever controls the
  Docker socket controls this whole computer**, exactly like root.
- **Portainer**, if you add it, holds the same socket. Its account is your
  usual login: keep that password to yourself.

- **`docker-reader`** comes with monitoring only. It holds the socket too, but
  answers a single container (Alloy, which collects the logs) and only lets
  four questions through: is Docker there, the networks, the list of
  containers, and the details and logs of one. It can start, stop or change
  nothing. The details of a container include its settings, keys of the apps
  among them: Alloy does not store them, and has no published port.

No other service of this stack has the socket. The dashboard does not.

What limits `keeper`:

- It publishes no port and has no web page.
- It only reads small files that the dashboard leaves in `state/inbox`. Each
  one must name an action from a fixed list (look for updates, update, go back,
  back up, restore, add or remove a tool from a fixed list, run an upkeep
  task). There is no free command, image or path.
- The dashboard asks for your password again, and Jellyfin checks it, before
  an update, a way back, a restore or a change of tools.
- One job at a time, in a container that is removed at the end.

Prefer to do without it? Turn off "Keeper" in the tools of the installation
(or run `ARR_TOOLS=bazarr,recyclarr,unpackerr,flaresolverr ./install.sh --yes`).
The dashboard then shows the commands to type yourself.

### Security checkup and monitoring

- The checkup changes nothing. A container without network, without rights and
  under your account reads a short list of settings of the computer, and none
  of them is a key. What only the administrator can read is asked from the
  terminal (`./install.sh --checkup`), never from the page.
- The tool that looks for known flaws is pinned by its fingerprint, never gets
  the Docker socket and has no network while it reads your apps.
- Monitoring has no default password. Grafana starts with a random one, in a
  file that only you can read, replaced by yours within a minute. Prometheus,
  Loki and Alloy have no password of their own: that is why they publish no
  port. No container is privileged.
- Before a log line is stored, what looks like a key is replaced by `***`.

### Names and padlock (HTTPS)

- Nothing is opened on the router. The name leads to an address of your home
  network, and the certificate is proven by a line in your DNS. Anyone can read
  that line, and so learn that private address: it leads nowhere from outside.
- The key of your DNS provider can change the names of your domain. It is in
  `state/secrets/dns`, readable by your account only. Traefik and the jobs read
  it there. It is not in Terraform, its state, the logs or the backups.
- Give it only the rights listed in `docs/platform.md`.
- Traefik has no Docker socket, no admin page, no right of the system and a
  read-only disk. It only knows the apps written in `state/traefik/apps.yml`.
- The names of your apps are not in the public list of certificates: a single
  `*.your-name` covers them all.
- The usual addresses, without padlock, keep working.

### Protecting the server

- Only `./install.sh --protect` starts it, in a terminal, as administrator. The
  dashboard and the keeper only read one file that says where it stands.
- Passwords are turned off after a real connection with your key was seen in the
  log of SSH. Without a confirmation from a new connection, everything goes back.
- The way back is a copy of `scripts/protect.sh` that belongs to root, with the
  files from before in `/var/lib/arr-stack`, readable by root only.
- Ansible runs in a privileged container without network, removed at the end. Its
  packages are checked by their fingerprint once, when they are downloaded into
  `state/ansible`, not at each run.
- As with any `sudo`, whoever can edit this folder can change what it runs.

### Updates of this project

- The address of the releases is written in the code. No setting changes it.
- HTTPS only, and only GitHub, redirections included.
- The SHA-256 of the archive must match. It protects from a damaged or swapped
  file, not from someone who controls the GitHub account: both files come from
  the same place.
- The archive is read in memory. A link, a path that leaves the folder, or a
  file that is yours (`.env`, `state/`, settings of the apps) refuses it whole.
- Older versions are refused.
- Files that you edited are kept in `state/backups` before they are replaced.

### Your password and your keys

- Your password is never written down by this project. The apps keep their own
  hash of it. The dashboard asks Jellyfin, and only administrators get in.
- `.env` holds the keys of the apps, readable by your account only. The
  backups in `state/backups` contain a copy of it: same rights, never share one.
- The dashboard sends the keys only after the sign-in, over plain HTTP: fine
  at home, not on a network that you do not trust.

### Keep it at home

None of these apps should be open to the internet. Use a private tunnel, as in
the "Watch away from home" guide of the dashboard.

### Report a problem

Open an issue that only says that you found a security problem, without the
details. You will get a private way to send them.

## Checklist for the server

This is the checklist I actually run through before exposing any of this to
the internet. Adapt it to your own host.

- [ ] No service bound to `0.0.0.0` unless it's meant to be public. Admin
      UIs (Grafana, Portainer) go on a LAN/VPN-only bind address.
- [ ] Reverse proxy is the only thing touching ports 80/443. Everything else
      sits on an internal Docker network and gets reached through it.
- [ ] `PasswordAuthentication no`, and no password for root. `./install.sh
      --protect` does this line and the next three, `--checkup` checks them.
- [ ] fail2ban running with at least the sshd jail enabled.
- [ ] ufw (or your firewall of choice) default-deny on incoming, explicit
      allow list only.
- [ ] Unattended security upgrades enabled so the host doesn't sit on known
      CVEs between manual maintenance windows.
- [ ] Secrets (`.env`, `*.tfvars`, kubeconfigs, API keys) never committed:
      check `.gitignore` before your first push, not after.
- [ ] Container images are updated regularly: from the dashboard, or with
      `./install.sh --update`. You still need to patch the host OS yourself.

None of this is exotic. It's the same dozen items most breaches trace back
to skipping.
