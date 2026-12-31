#!/usr/bin/env bash
# Installs the media stack and connects the apps together.
#
#   ./install.sh              opens a page in your browser that guides you
#   ./install.sh --lan        same, opened from another computer at home
#   ./install.sh --terminal   asks the questions here, without a browser
#   ./install.sh --help       everything else
#
# Run it again at any time to change a setting: your data is kept.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"
ROOT="$PWD"
RUN="$ROOT/.setup"
ASSISTANT="arr-setup"
IMAGE="python:3-alpine"
NETWORK="arr-stack_default"
SERVICES="dashboard seerr jellyfin prowlarr radarr sonarr bazarr qbittorrent torrent lire kavita audiobookshelf lidarr navidrome portainer"

UI_LANG=""
MODE="web"
LAN=0
YES=0
WEB_PORT="${SETUP_PORT:-8899}"
DOCKER="docker"
BEAT_PID=""
JOB=""
JOB_NAME=""
GO=0
FLAWS=0
HTTPS_PART=""
PROTECT_PART=start

# The settings live in .env. A variable of the same name set in this terminal
# would silently win over it, so forget them.
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES DATA_DIR PUID PGID TZ
unset MOVIES_DIR SHOWS_DIR DOWNLOADS_DIR MOVIES_PATH SHOWS_PATH DOWNLOADS_PATH LAN_IP PROJECT_DIR
unset DOCKER_SOCK DOCKER_GID GRAFANA_PORT

# ---- Words ----

say() { if [ "$UI_LANG" = fr ]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi; }
die() { printf '\n' >&2; say "$1" "$2" >&2; exit 1; }

confirm() {
  local answer
  [ "$YES" = 1 ] && return 0
  if [ "$UI_LANG" = fr ]; then printf '%s [o/N] ' "$1"; else printf '%s [y/N] ' "$2"; fi
  read -r answer || return 1
  case "$answer" in [oOyY]*) return 0 ;; *) return 1 ;; esac
}

usage() {
  cat <<'TEXT'
Usage: ./install.sh [options]

  (nothing)       guided installation in your browser, on this computer
  --lan           let another computer or phone of your home network open the page
  --terminal      ask the questions in this terminal
  --yes           no question at all, answers come from variables (see below)
  --lang fr|en    language
  --help          this text

Once the stack is installed (the dashboard has the same buttons):
  --update        new version of this project, then of the apps, with a backup
                  and a way back if something breaks
  --undo          everything as it was before the last update: this project,
                  the apps it changed and their settings
  --restore FILE  put a backup of the settings back (no FILE: list them)
  --task NAME     disk, stuck, backup, heavy, seeded or orphans. The last two
                  only show what they would delete: add --delete to do it.

To go further (the same as in the dashboard):
  --checkup       security checkup: reads settings, changes none. Your password
                  lets it read four more of them. Add --flaws to look for the
                  known flaws of the apps too (230 MB to download, 1.9 GB of disk,
                  deleted at the end)
  --protect       SSH with a key only, a firewall that keeps the apps for your
                  home, and the security fixes every day. Shows the changes and
                  asks first. Everything goes back to before if you do not run
                  --protect --confirm from a new connection within 10 minutes.
                  --protect --test-key only checks that your key works
  --protect --undo
                  put everything back, even months later. Without this folder:
                  sudo /usr/local/lib/arr-stack/protect.sh undo
  --monitoring    add the charts, the logs and the alerts. Run it again to put
                  your password back in Grafana
  --no-monitoring remove them. The measurements are kept: add --delete to
                  delete them too
  --https         a name and a padlock for every app, at home only. Run it again
                  with the same name to change its key.
                  --https --token only stores the key and prepares the files, to
                  run Terraform yourself; --https --check looks at the name again
  --no-https      remove them. The usual addresses never stop working

Variables read by --yes:
  ARR_USERNAME, ARR_PASSWORD   login used for every app (required)
  ARR_DATA_DIR                 one folder for everything (default: ./data)
  ARR_MOVIES_DIR, ARR_SHOWS_DIR, ARR_DOWNLOADS_DIR
                               your own three folders instead
  ARR_AUDIO                    original or french        (default: original)
  ARR_QUALITY                  1080p or 4k               (default: 1080p)
  ARR_VPN_KEY                  ProtonVPN WireGuard key   (default: no VPN)
  ARR_VPN_COUNTRY              for example Switzerland
  ARR_VPN                      no: turn an existing VPN off
  ARR_TOOLS                    optional apps, separated by commas
                               (default: bazarr,recyclarr,unpackerr,flaresolverr,keeper)

Variables read by --https --yes:
  ARR_DNS                      duckdns, cloudflare, gandi or ovh
  ARR_DOMAIN                   for example myhome.duckdns.org
                               (at DuckDNS, a new name used for nothing else:
                               its address will be replaced)
  ARR_DNS_TOKEN                its token. For ovh: ARR_DNS_KEY, ARR_DNS_SECRET
                               and ARR_DNS_CONSUMER

A VPN is strongly advised. Without ARR_VPN_KEY, your internet address is
visible to everyone who shares the same file.

Other variables:
  SETUP_PORT                   port of the installation page (default: 8899)
  RADARR_PORT, JELLYFIN_PORT   and so on, to choose the port of an app
TEXT
}

detect_language() {
  [ -n "$UI_LANG" ] && return
  # Once installed, the terminal speaks the language that you chose.
  if [ -n "$JOB" ]; then UI_LANG="$(saved SETUP_LANG)"; fi
  [ -n "$UI_LANG" ] && return
  case "${LC_ALL:-${LC_MESSAGES:-${LANG:-en}}}" in fr*) UI_LANG=fr ;; *) UI_LANG=en ;; esac
}

# ---- Docker ----

offer_docker() {
  if [ "$(uname -s)" != Linux ]; then
    die "Docker n'est pas installé. Installe Docker Desktop, ouvre-le, puis relance ./install.sh :
https://www.docker.com/products/docker-desktop/" \
      "Docker is not installed. Install Docker Desktop, open it, then run ./install.sh again:
https://www.docker.com/products/docker-desktop/"
  fi
  if grep -qi microsoft /proc/version 2>/dev/null; then
    die "Docker n'est pas disponible ici. Installe Docker Desktop sur Windows, puis active
Settings > Resources > WSL integration pour ta distribution, et relance ./install.sh." \
      "Docker is not available here. Install Docker Desktop on Windows, then turn on
Settings > Resources > WSL integration for your distribution, and run ./install.sh again."
  fi
  say "Docker n'est pas installé. Je peux lancer l'installateur officiel (get.docker.com).
Il demandera ton mot de passe administrateur." \
    "Docker is not installed. I can run the official installer (get.docker.com).
It will ask for your administrator password."
  confirm "Installer Docker maintenant ?" "Install Docker now?" ||
    die "Installe Docker puis relance ./install.sh : https://docs.docker.com/engine/install/" \
      "Install Docker, then run ./install.sh again: https://docs.docker.com/engine/install/"
  command -v curl >/dev/null || die "Il manque la commande curl." "The curl command is missing."
  local script
  script="$(mktemp)"
  curl -fsSL https://get.docker.com -o "$script"
  as_root sh "$script"
  rm -f "$script"
  if [ "$(id -u)" != 0 ]; then
    as_root usermod -aG docker "$(id -un)"
    say "Ton compte pourra utiliser docker sans sudo à ta prochaine connexion." \
      "Your account will be able to use docker without sudo after you log in again."
  fi
}

as_root() { if [ "$(id -u)" = 0 ]; then "$@"; else sudo "$@"; fi; }

check_docker() {
  command -v docker >/dev/null || offer_docker
  if ! docker info >/dev/null 2>&1; then
    if [ "$(uname -s)" = Linux ] && [ "$(id -u)" != 0 ] && command -v sudo >/dev/null &&
      sudo docker info >/dev/null 2>&1; then
      DOCKER="sudo docker"
    else
      die "Docker est installé mais ne répond pas. Démarre-le (ouvre Docker Desktop, ou
sudo systemctl start docker), puis relance ./install.sh." \
        "Docker is installed but does not answer. Start it (open Docker Desktop, or
sudo systemctl start docker), then run ./install.sh again."
    fi
  fi
  local version major minor
  version="$($DOCKER compose version --short 2>/dev/null | sed 's/^v//')" || version=""
  major="${version%%.*}"
  minor="${version#*.}"
  minor="${minor%%.*}"
  case "$major$minor" in '' | *[!0-9]*) major=0 minor=0 ;; esac
  if [ "$major" -lt 2 ] || { [ "$major" -eq 2 ] && [ "$minor" -lt 24 ]; }; then
    die "Docker Compose est trop ancien (${version:-absent}), il faut au moins la version 2.24.
Mets Docker à jour : https://docs.docker.com/engine/install/" \
      "Docker Compose is too old (${version:-missing}), version 2.24 or later is needed.
Update Docker: https://docs.docker.com/engine/install/"
  fi
}

compose() { $DOCKER compose --project-directory "$ROOT" "$@"; }

docker_socket() { # where the keeper reaches Docker, seen by Docker itself
  local address=""
  if [ "$(uname -s)" = Linux ]; then
    address="$($DOCKER context inspect --format '{{.Endpoints.docker.Host}}' 2>/dev/null | head -n 1)" || true
  fi
  case "$address" in unix:///*) printf '%s' "${address#unix://}" ;; *) printf /var/run/docker.sock ;; esac
}

docker_group() { # the group that may use that socket, seen from a container
  $DOCKER run --rm --network none -v "$(docker_socket):/socket" "$IMAGE" stat -c %g /socket 2>/dev/null || printf 0
}

# ---- What we know about this machine ----

saved() { # value of a setting already in .env
  [ -f "$ROOT/.env" ] || return 0
  sed -n "s/^$1=//p" "$ROOT/.env" | tail -n 1 | sed "s/^['\"]//; s/['\"]\$//"
}

time_zone() {
  local zone=""
  if [ -L /etc/localtime ]; then
    zone="$(readlink /etc/localtime | sed 's|.*zoneinfo/||')"
  fi
  [ -z "$zone" ] && [ -r /etc/timezone ] && zone="$(head -n 1 /etc/timezone)"
  case "$zone" in '' | *[!A-Za-z0-9_+/-]*) zone="Etc/UTC" ;; esac
  printf '%s' "$zone"
}

lan_address() {
  local address=""
  if grep -qi microsoft /proc/version 2>/dev/null; then
    # Inside WSL the Linux address is private to Windows: ask Windows for its own.
    # shellcheck disable=SC2016 # the variables belong to PowerShell
    address="$(powershell.exe -NoProfile -Command '(Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq "Up" } | Select-Object -First 1).IPv4Address.IPAddress' 2>/dev/null | tr -d '\r\n ')" || true
  elif command -v ip >/dev/null; then
    address="$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -n 1)" || true
  elif command -v ipconfig >/dev/null; then
    address="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null)" || true
  fi
  case "$address" in *[!0-9.]*) address="" ;; esac
  printf '%s' "$address"
}

port_busy() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }

default_port() {
  case "$1" in
    seerr) echo 5055 ;; jellyfin) echo 8096 ;; prowlarr) echo 9696 ;;
    radarr) echo 7878 ;; sonarr) echo 8989 ;; bazarr) echo 6767 ;;
    qbittorrent) echo 8080 ;; torrent) echo 6881 ;; dashboard) echo 8090 ;;
    lire) echo 8160 ;; kavita) echo 5000 ;; audiobookshelf) echo 13378 ;;
    lidarr) echo 8686 ;; navidrome) echo 4533 ;; portainer) echo 9000 ;;
  esac
}

choose_ports() {
  # Keeps the ports of a previous run. Otherwise takes the usual one, or the
  # same plus 10000 when another program already uses it.
  local name upper port kept moved="" running
  running="$($DOCKER ps --filter label=com.docker.compose.project=arr-stack --format '{{.Names}}')"
  for name in $SERVICES; do
    upper="$(printf '%s' "$name" | tr '[:lower:]' '[:upper:]')_PORT"
    port="${!upper:-}"
    unset "$upper"
    kept="$(saved "$upper")"
    [ -n "$port" ] || port="$kept"
    [ -n "$port" ] || port="$(default_port "$name")"
    # A port of our own running apps is busy, and that is fine.
    if [ -z "$running" ] || [ -z "$kept" ]; then
      while port_busy "$port"; do
        port=$((port + 10000))
        [ "$port" -le 65535 ] || die "Aucun port libre pour $name." "No free port for $name."
        moved="$moved $name"
      done
    fi
    printf "%s='%s'\n" "$upper" "$port"
  done
  printf "MOVED_PORTS='%s'\n" "${moved# }"
}

locked_dir() { # folder of an installation that already works: it does not move
  if grep -qs '"initialized": *true' "$ROOT/config/seerr/settings.json"; then
    local data
    data="$(saved DATA_DIR)"
    absolute "${data:-./data}"
  elif [ -f "$ROOT/config/radarr/radarr.db" ] && [ -z "$(saved DATA_DIR)" ]; then
    # Set up by hand with an older version of this project.
    absolute ./data
  fi
}

list_disks() { # path, free and total space (KB), one line per usable disk
  local mount free total
  printf '%s\t%s\n' "$ROOT/data" "$(space_of "$ROOT/data")"
  df_table | awk -F '\t' '$1 ~ /^\// { print $4 "\t" $2 "\t" $3 }' |
    sort -t "$(printf '\t')" -k2,2 -rn |
    while IFS="$(printf '\t')" read -r mount free total; do
      case "$mount" in
        / | /boot* | /snap* | /var/* | /etc/* | /usr/* | /opt/* | /private/* | /System/* | /run/* | /init | /tmp* | /dev* | /wsl* | /mnt/wsl* | "$HOME") continue ;;
      esac
      [ "$free" -gt 20000000 ] && [ -w "$mount" ] || continue
      printf '%s\t%s\t%s\n' "$mount/media-stack" "$free" "$total"
    done | head -n 6
}

absolute() { case "$1" in /*) printf '%s' "$1" ;; *) printf '%s/%s' "$ROOT" "${1#./}" ;; esac; }

existing_parent() {
  local path="$1"
  while [ ! -e "$path" ]; do path="$(dirname "$path")"; done
  printf '%s' "$path"
}

df_table() { # device, free KB, total KB, mount point. Names may hold spaces.
  # df complains about the mounts of other accounts, and still lists the rest.
  { df -Pk "$@" 2>/dev/null || true; } | awk 'NR > 1 {
    for (p = 2; p <= NF && $p !~ /^[0-9]+%$/; p++) ;
    if (p > NF) next
    mount = $(p + 1)
    for (i = p + 2; i <= NF; i++) mount = mount " " $i
    print $1 "\t" $(p - 1) "\t" $(p - 3) "\t" mount
  }'
}

space_of() { df_table "$(existing_parent "$1")" | cut -f 2,3 | head -n 1; }

# ---- Things the assistant may ask for (and nothing else) ----

apps_can_write() { # with the account of the apps, from a container, like them
  $DOCKER run --rm --network none --user "$OWNER" -v "$1:/target" "$IMAGE" test -w /target
}

can_link() { # do both folders accept two names for one file? (hardlink)
  local probe
  probe="$(mktemp "$1/.arr-link.XXXXXX" 2>/dev/null)" || return 1
  if ln "$probe" "$2/${probe##*/}.2" 2>/dev/null; then
    rm -f "$probe" "$2/${probe##*/}.2"
    return 0
  fi
  rm -f "$probe"
  return 1
}

# One path per line. Says what is there, without creating anything:
#   ok|closed|file, real path, free KB, total KB, already holds files (yes|no)
do_folders() {
  local path parent real state filled links=yes places=""
  while IFS= read -r path; do
    [ -n "$path" ] || continue
    parent="$(existing_parent "$path")"
    if [ ! -d "$parent" ]; then
      printf 'file\t%s\t0\t0\tno\n' "$path"
      links=no
      continue
    fi
    real="$(cd "$parent" 2>/dev/null && pwd -P)" || real=""
    state=ok
    if [ -z "$real" ] || ! apps_can_write "$real" >&2; then
      state=closed
      real="$parent"
      links=no
    fi
    filled=no
    if [ -d "$path" ] && [ -n "$(ls -A "$path" 2>/dev/null)" ]; then filled=yes; fi
    printf '%s\t%s\t%s\t%s\n' "$state" "${real%/}${path#"${parent%/}"}" "$(space_of "$real")" "$filled"
    places="$places$real
"
  done <<<"$1"
  # The last folder is the one that receives the downloads.
  if [ "$links" = yes ]; then
    parent="$(printf '%s' "$places" | tail -n 1)"
    while IFS= read -r path; do
      [ -z "$path" ] || can_link "$parent" "$path" || links=no
    done <<<"$places"
  fi
  printf 'links\t%s\n' "$links"
  path="$(printf '%s\n' "$1" | head -n 1)"
  if [ -d "$path/media/tv" ] && [ ! -d "$path/media/tv-shows" ]; then printf 'old\n'; fi
}

make_folder() { # creates what is missing. A folder that exists is left as it is.
  [ ! -d "$1" ] || return 0
  make_folder "$(dirname "$1")"
  mkdir "$1"
  if [ "$(id -u)" = 0 ]; then chown "$OWNER" "$1"; fi
}

# One path per line, the movies and shows first. Existing folders stay as they are.
do_folders_make() {
  local folder app count=0
  while IFS= read -r folder; do
    [ -n "$folder" ] || continue
    make_folder "$folder"
    count=$((count + 1))
    # Jellyfin ignores a library whose folder is empty: without this file, the
    # very first movie would show up hours later.
    if [ "$count" -le 2 ] && [ -z "$(ls -A "$folder")" ]; then
      touch "$folder/.keep"
      if [ "$(id -u)" = 0 ]; then chown "$OWNER" "$folder/.keep"; fi
    fi
  done <<<"$1"
  (umask 077 && mkdir -p "$ROOT/state/inbox" "$ROOT/state/shown" "$ROOT/state/private" "$ROOT/state/backups")
  if [ "$(id -u)" = 0 ]; then chown -R "$OWNER" "$ROOT/state"; fi
  for app in qbittorrent/qBittorrent prowlarr radarr sonarr bazarr/config jellyfin seerr recyclarr; do
    mkdir -p "$ROOT/config/$app"
  done
  if [ "$(id -u)" = 0 ]; then chown -R "$OWNER" "$ROOT/config"; fi
}

do_files() {
  if [ -f "$ROOT/.env" ]; then cp -p "$ROOT/.env" "$ROOT/.env.previous"; fi
  install -m 600 "$RUN/env.new" "$ROOT/.env"
  do_folders_make "$(cat "$RUN/folders.new")"
  if [ ! -f "$ROOT/config/qbittorrent/qBittorrent/qBittorrent.conf" ]; then
    install -m 600 "$RUN/qBittorrent.conf" "$ROOT/config/qbittorrent/qBittorrent/qBittorrent.conf"
  fi
  if [ ! -f "$ROOT/config/bazarr/config/config.yaml" ]; then
    install -m 600 "$RUN/bazarr.yaml" "$ROOT/config/bazarr/config/config.yaml"
  fi
  rm -f "$RUN/env.new" "$RUN/folders.new" "$RUN/qBittorrent.conf" "$RUN/bazarr.yaml"
  if [ "$(id -u)" = 0 ]; then
    # Started with sudo: give our own files back to the right account.
    chown "$OWNER" "$ROOT/.env"
    chown -R "$OWNER" "$ROOT/config"
  fi
}

# For the guided mode: says what is missing, never what a setting holds.
do_inspect() {
  local folder index=0 file
  local -a mounts=() there=()
  while IFS= read -r folder; do
    [ -n "$folder" ] || continue
    if [ -d "$folder" ]; then
      there+=("$folder")
      mounts+=(-v "$folder:/look/${#there[@]}")
    else
      printf 'nofolder\t%s\n' "$folder"
    fi
  done <<<"$1"
  if [ "${#there[@]}" -gt 0 ]; then
    # shellcheck disable=SC2016 # read by the shell of the container
    for index in $($DOCKER run --rm --network none --user "$OWNER" "${mounts[@]}" "$IMAGE" \
      sh -c 'for d in /look/*; do [ -w "$d" ] || echo "${d##*/}"; done'); do
      printf 'closed\t%s\n' "${there[$((index - 1))]}"
    done
  fi
  if [ ! -f "$ROOT/.env" ]; then
    echo noenv
  else
    cp "$ROOT/.env" "$RUN/current.env"
    [ -z "$(find "$ROOT/.env" -perm -004 -o -perm -040)" ] || echo openenv
    if [ -f "$RUN/env.new" ]; then
      { grep -vxF -f "$ROOT/.env" "$RUN/env.new" || true; } | sed -n 's/^\([A-Z_]*\)=.*/line\t\1/p'
    fi
  fi
  for file in config/qbittorrent/qBittorrent/qBittorrent.conf config/bazarr/config/config.yaml; do
    [ -f "$ROOT/$file" ] || printf 'noconf\t%s\n' "$file"
  done
}

do_state() { # every app of the stack, and whether it runs
  local service now
  now="$(compose ps -a --format '{{.Service}} {{.State}}')"
  for service in $(compose config --services); do
    printf '%s\t%s\n' "$service" "$(printf '%s\n' "$now" | sed -n "s/^$service //p" | head -n 1)"
  done
  $DOCKER network connect "$NETWORK" "$ASSISTANT" 2>/dev/null || true
}

# Registries sometimes refuse a download for a minute or two: try again, slower
# and slower. What is already downloaded is kept. An app that is already on this
# computer is enough to carry on.
pull_one() {
  local pause
  for pause in 3 5 8 12 20 30 40 0; do
    compose pull --quiet "$1" && return 0
    sleep "$pause"
  done
  $DOCKER image inspect "$(compose config --images "$1" | head -n 1)" >/dev/null 2>&1
}

do_pull() {
  local services total service pids="" failed=0
  services="$(compose config --services)"
  total="$(printf '%s\n' "$services" | wc -l | tr -d ' ')"
  : >"$RUN/pulled"
  echo "0/$total" >"$RUN/pull.progress"
  for service in $services; do
    (
      pull_one "$service" || exit 1
      echo "$service" >>"$RUN/pulled"
      echo "$(wc -l <"$RUN/pulled" | tr -d ' ')/$total" >"$RUN/pull.progress"
    ) &
    pids="$pids $!"
  done
  for service in $pids; do wait "$service" || failed=1; done
  # Used by the keeper to run compose. It is downloaded later if this fails.
  case "$(saved COMPOSE_PROFILES)" in *keeper*) $DOCKER pull --quiet docker:cli >/dev/null 2>&1 || true ;; esac
  return "$failed"
}

do_up() {
  local name list=""
  for name in $(saved COMPOSE_PROFILES | tr ',' ' '); do list="$list${list:+, }\"$name\""; done
  printf '[%s]\n' "$list" >"$ROOT/state/shown/tools.json" # read by the dashboard
  if [ "$(id -u)" = 0 ]; then chown "$OWNER" "$ROOT/state/shown/tools.json"; fi
  compose up -d --remove-orphans || return 1
  # They read their files at their start: a second run may bring new ones.
  case "$(saved COMPOSE_PROFILES)" in *keeper*) compose restart -t 3 dashboard keeper ;; *) compose restart -t 3 dashboard ;; esac
  # The assistant joins the apps, to talk to them by name.
  $DOCKER network connect "$NETWORK" "$ASSISTANT" 2>/dev/null || true
}

# The same job as the Tools tab of the dashboard. Only known names get through.
do_options() {
  local name list=""
  for name in $1; do
    case "$name" in *[!a-z]*) return 1 ;; esac
    list="$list${list:+, }\"$name\""
  done
  job options "{\"tools\": [$list]}"
}

do_login() { # Lire takes a hash of your password: see setup/lire_login.py
  local name hashed
  { read -r name; read -r hashed; } <<<"$1"
  compose exec -T lire python -c "$(cat "$ROOT/setup/lire_login.py")" "$name" "$hashed"
}

do_recyclarr() {
  # Recyclarr downloads the quality guides from GitHub when it starts, and does
  # not answer before that. When the download fails, a fresh start mends it.
  local attempt second
  for attempt in 1 2 3; do
    for ((second = 0; second < 50; second++)); do
      case "$(docker inspect --format '{{.State.Health.Status}}' recyclarr 2>/dev/null)" in
        starting) sleep 1 ;;
        *) break ;;
      esac
    done
    if compose exec -T recyclarr recyclarr sync; then return 0; fi
    if [ "$attempt" -lt 3 ]; then compose restart --timeout 5 recyclarr; fi
  done
  return 1
}

do_vainfo() {
  compose exec -T jellyfin /usr/lib/jellyfin-ffmpeg/vainfo --display drm --device /dev/dri/renderD128
}

serve_request() {
  local word argument code=0
  [ -f "$RUN/request" ] || return 0
  word="$(head -c 40 "$RUN/request")"
  argument="$(cat "$RUN/argument" 2>/dev/null || true)"
  rm -f "$RUN/request" "$RUN/argument"
  case "$word" in
    folders | folders_make | files | inspect | state | pull | up | options | login | recyclarr | vainfo) ;;
    *) return 0 ;;
  esac
  # In a subshell of its own, so that the first command that fails stops it.
  set +e
  (
    set -e
    "do_$word" "$argument"
  ) >"$RUN/$word.log" 2>&1
  code=$?
  set -e
  hand_over
  echo "$code" >"$RUN/$word.rc.tmp"
  mv "$RUN/$word.rc.tmp" "$RUN/$word.rc"
}

hand_over() { # files written by root must stay readable by the assistant
  if [ "$(id -u)" = 0 ]; then chown -R "$OWNER" "$RUN"; fi
}

# ---- The assistant ----

# Where you are in the guided mode, to go on later. Lesson names and answers
# only: no password, no key.
keep_guide() {
  [ -f "$RUN/guide" ] && [ "$RUN/guide" -nt "$ROOT/.guide" ] || return 0
  if [ -s "$RUN/guide" ]; then
    install -m 600 "$RUN/guide" "$ROOT/.guide"
    if [ "$(id -u)" = 0 ]; then chown "$OWNER" "$ROOT/.guide"; fi
  else
    rm -f "$ROOT/.guide" "$RUN/guide"
  fi
}

cleanup() {
  trap '' INT TERM HUP # a second Ctrl+C must not leave files behind
  keep_guide || true
  if [ -n "$BEAT_PID" ]; then
    kill "$BEAT_PID" 2>/dev/null || true
    wait "$BEAT_PID" 2>/dev/null || true
  fi
  $DOCKER rm -f "$ASSISTANT" >/dev/null 2>&1 || true
  clear_run
}

clear_run() { # only the files of .setup, never a folder below it
  [ -d "$RUN" ] || return 0
  rm -f "${RUN:?}"/*
  rmdir "$RUN"
}

random_token() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom 2>/dev/null | head -c 40 || true; }

prepare_run() {
  local gpu=0 hosts bind=127.0.0.1 locked
  locked="$(locked_dir)"
  clear_run
  (umask 077 && mkdir "$RUN")
  LINK_TOKEN="$(random_token)"
  LAN_IP="$(lan_address)"
  if [ "$LAN" = 1 ]; then bind=0.0.0.0; fi
  while port_busy "$WEB_PORT"; do WEB_PORT=$((WEB_PORT + 1)); done
  hosts="127.0.0.1:$WEB_PORT localhost:$WEB_PORT"
  if [ "$LAN" = 1 ] && [ -n "$LAN_IP" ]; then hosts="$hosts $LAN_IP:$WEB_PORT"; fi
  if [ -e /dev/dri/renderD128 ]; then gpu=1; fi
  (
    umask 077
    printf '%s' "$LINK_TOKEN" >"$RUN/link_token"
    random_token >"$RUN/cli_token"
    if [ -f "$ROOT/.env" ]; then cp "$ROOT/.env" "$RUN/current.env"; fi
    if [ -f "$ROOT/.guide" ]; then cp "$ROOT/.guide" "$RUN/guide.saved"; fi
    {
      printf "PUID='%s'\nPGID='%s'\n" "${OWNER%%:*}" "${OWNER##*:}"
      printf "TZ='%s'\nLAN_IP='%s'\nGPU='%s'\n" "$(time_zone)" "$LAN_IP" "$gpu"
      printf "DOCKER='%s'\n" "$DOCKER"
      printf "DOCKER_SOCK='%s'\nDOCKER_GID='%s'\n" "$(docker_socket)" "$(docker_group)"
      printf "WEB_HOSTS='%s'\nHOME='%s'\nROOT='%s'\n" "$hosts" "${HOME:-}" "$ROOT"
      if [ -n "$locked" ]; then printf "FOLDERS_LOCKED='1'\nLOCKED_DIR='%s'\n" "$locked"; fi
      if [ -f "$ROOT/config/bazarr/config/config.yaml" ]; then
        printf "BAZARR_KEY='%s'\n" "$(sed -n '/^auth:/,/^[a-z]*:$/s/^ *apikey: *//p' "$ROOT/config/bazarr/config/config.yaml" | tr -d "'\"" | head -n 1)"
      fi
      choose_ports
    } >"$RUN/host.env"
    list_disks >"$RUN/disks.tsv"
  )
  touch "$RUN/alive" "$RUN/progress"
  hand_over
  $DOCKER rm -f "$ASSISTANT" >/dev/null 2>&1 || true
  $DOCKER image inspect "$IMAGE" >/dev/null 2>&1 || $DOCKER pull --quiet "$IMAGE" >/dev/null ||
    die "Impossible de télécharger l'assistant. Vérifie la connexion à Internet." \
      "The assistant could not be downloaded. Check the internet connection."
  $DOCKER run -d --name "$ASSISTANT" --user "$OWNER" --read-only --cap-drop ALL \
    --security-opt no-new-privileges -e PYTHONDONTWRITEBYTECODE=1 \
    -p "$bind:$WEB_PORT:8000" -v "$ROOT/setup:/app:ro" -v "$RUN:/run/setup" \
    "$IMAGE" python /app/server.py >/dev/null
  # Tells the assistant that this script is still there.
  (while kill -0 $$ 2>/dev/null; do touch "$RUN/alive" 2>/dev/null || exit 0; sleep 3; done) &
  BEAT_PID=$!
  local tries=0
  # Docker opens the port before the program is ready, so wait for its signal.
  until [ -f "$RUN/ready" ]; do
    tries=$((tries + 1))
    [ "$tries" -lt 60 ] || die "L'assistant ne démarre pas : $($DOCKER logs "$ASSISTANT" 2>&1 | tail -n 5)" \
      "The assistant does not start: $($DOCKER logs "$ASSISTANT" 2>&1 | tail -n 5)"
    sleep 0.5
  done
}

open_browser() {
  if grep -qi microsoft /proc/version 2>/dev/null; then
    powershell.exe -NoProfile Start-Process "'$1'" >/dev/null 2>&1 || true
  elif [ "$(uname -s)" = Darwin ]; then
    open "$1" 2>/dev/null || true
  elif [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && command -v xdg-open >/dev/null; then
    (xdg-open "$1" >/dev/null 2>&1 &)
  fi
}

show_link() {
  local host=127.0.0.1
  if [ "$LAN" = 1 ] && [ -n "$LAN_IP" ]; then host="$LAN_IP"; fi
  printf '\n'
  say "Ouvre cette adresse dans ton navigateur (elle ne marche qu'une fois) :" \
    "Open this address in your browser (it works only once):"
  printf '\n  http://%s:%s/?token=%s\n\n' "$host" "$WEB_PORT" "$LINK_TOKEN"
  if [ "$LAN" = 1 ]; then
    say "Mode --lan : la page passe sans chiffrement sur ton réseau. À éviter sur un Wi-Fi partagé." \
      "--lan mode: the page is not encrypted on your network. Avoid it on a shared Wi-Fi."
  elif [ -n "${SSH_CONNECTION:-}" ]; then
    say "Tu es connecté à distance ? Arrête avec Ctrl+C et lance ./install.sh --lan" \
      "Connected from another computer? Stop with Ctrl+C and run ./install.sh --lan"
  fi
  say "Laisse cette fenêtre ouverte pendant l'installation. Ctrl+C pour arrêter." \
    "Keep this window open during the installation. Ctrl+C to stop."
  printf '\n'
  [ "$LAN" = 1 ] || open_browser "http://127.0.0.1:$WEB_PORT/?token=$LINK_TOKEN"
}

ask() { # ask VARIABLE "question" "default"
  local answer
  printf '%s [%s] ' "$2" "$3"
  read -r answer || die "Réponse manquante." "Missing answer."
  printf -v "$1" '%s' "${answer:-$3}"
}

vpn_warning() {
  printf '\n'
  say "IMPORTANT : protège-toi derrière un VPN.
Sans VPN, ton adresse Internet est visible par tous ceux qui partagent le même
fichier. Le développeur de ce projet utilise lui-même Proton VPN.
Un VPN protège ta vie privée, il ne change pas ce qui est légal ou non." \
    "IMPORTANT: protect yourself behind a VPN.
Without a VPN, your internet address is visible to everyone who shares the same
file. The developer of this project uses Proton VPN too.
A VPN protects your privacy, it does not change what is legal or not."
  printf '\n'
}

folder_answers() {
  local best way=1
  if [ -n "$(locked_dir)" ]; then
    A_DIR="${ARR_DATA_DIR:-}"
    return
  fi
  if [ -n "${ARR_MOVIES_DIR:-}${ARR_SHOWS_DIR:-}${ARR_DOWNLOADS_DIR:-}" ]; then
    A_FOLDERS=manual
    A_MOVIES="${ARR_MOVIES_DIR:-}" A_SHOWS="${ARR_SHOWS_DIR:-}" A_DOWNLOADS="${ARR_DOWNLOADS_DIR:-}"
    return
  fi
  A_DIR="$(absolute "${ARR_DATA_DIR:-./data}")"
  [ "$YES" = 0 ] || return 0
  best="$(list_disks | sort -t "$(printf '\t')" -k2,2 -rn | head -n 1 | cut -f 1)"
  if [ "$UI_LANG" = fr ]; then
    say "Où ranger les films et les séries ?
  1  Automatique (recommandé) : un seul dossier, tout est créé et rangé dedans
  2  Manuel : tes propres dossiers" ""
    ask way "Ton choix" 1
  else
    say "" "Where should movies and shows go?
  1  Automatic (recommended): one folder, everything is created and sorted inside
  2  Manual: your own folders"
    ask way "Your choice" 1
  fi
  if [ "$way" = 2 ]; then
    A_FOLDERS=manual
    say "Tes fichiers ne sont jamais déplacés, renommés ni supprimés pendant l'installation." \
      "Your files are never moved, renamed or deleted during the installation."
    if [ "$UI_LANG" = fr ]; then
      ask A_MOVIES "Dossier des films" "$best/films"
      ask A_SHOWS "Dossier des séries" "$best/series"
      ask A_DOWNLOADS "Dossier des téléchargements" "$best/telechargements"
    else
      ask A_MOVIES "Movies folder" "$best/movies"
      ask A_SHOWS "Shows folder" "$best/shows"
      ask A_DOWNLOADS "Downloads folder" "$best/downloads"
    fi
  elif [ "$UI_LANG" = fr ]; then
    ask A_DIR "Dossier (celui proposé a le plus de place)" "${ARR_DATA_DIR:-$best}"
  else
    ask A_DIR "Folder (this one has the most space)" "${ARR_DATA_DIR:-$best}"
  fi
}

terminal_answers() {
  local again sure
  A_FOLDERS=auto A_DIR="" A_MOVIES="" A_SHOWS="" A_DOWNLOADS=""
  A_AUDIO="${ARR_AUDIO:-$(saved SETUP_AUDIO)}"
  A_QUALITY="${ARR_QUALITY:-$(saved SETUP_QUALITY)}"
  A_USER="${ARR_USERNAME:-$(saved SETUP_USERNAME)}"
  A_PASS="${ARR_PASSWORD:-}"
  A_KEY="${ARR_VPN_KEY:-}"
  A_COUNTRY="${ARR_VPN_COUNTRY:-$(saved VPN_COUNTRY)}"
  A_TOOLS="${ARR_TOOLS-bazarr,recyclarr,unpackerr,flaresolverr,keeper}"
  if [ -z "${ARR_TOOLS+set}" ] && grep -qs '^COMPOSE_PROFILES=' "$ROOT/.env"; then
    A_TOOLS="$(saved COMPOSE_PROFILES)"
  fi
  A_VPN=no
  if [ -n "$A_KEY" ]; then A_VPN=yes; fi
  case "$(saved COMPOSE_FILE)" in *vpn*) A_VPN=yes ;; esac
  if [ -n "${ARR_VPN:-}" ]; then A_VPN="$ARR_VPN"; fi
  if [ "$UI_LANG" = fr ]; then A_AUDIO="${A_AUDIO:-french}"; fi
  A_AUDIO="${A_AUDIO:-original}"
  A_QUALITY="${A_QUALITY:-1080p}"
  A_COUNTRY="${A_COUNTRY:-Switzerland}"
  if [ "$YES" = 1 ]; then
    [ -n "$A_USER" ] && [ -n "$A_PASS" ] ||
      die "Avec --yes, il faut ARR_USERNAME et ARR_PASSWORD." "--yes needs ARR_USERNAME and ARR_PASSWORD."
    folder_answers
    if [ "$A_VPN" = no ]; then vpn_warning; fi
    return
  fi
  if [ "$UI_LANG" = fr ]; then
    ask A_AUDIO "Langue des films : french (VF d'abord) ou original (VO) ?" "$A_AUDIO"
    folder_answers
    ask A_QUALITY "Qualité : 1080p (conseillé) ou 4k ?" "$A_QUALITY"
    ask A_USER "Identifiant, le même pour toutes les applications" "${A_USER:-admin}"
  else
    ask A_AUDIO "Movie language: original, or french (French audio first)?" "$A_AUDIO"
    folder_answers
    ask A_QUALITY "Quality: 1080p (recommended) or 4k?" "$A_QUALITY"
    ask A_USER "Username, the same for every app" "${A_USER:-admin}"
  fi
  while :; do
    say "Mot de passe (8 caractères au moins, rien ne s'affiche) :" "Password (8 characters or more, nothing is shown):"
    read -rs A_PASS || die "Réponse manquante." "Missing answer."
    say "Encore une fois :" "Once more:"
    read -rs again || die "Réponse manquante." "Missing answer."
    [ "$A_PASS" != "$again" ] || break
    say "Les deux sont différents." "They are different."
  done
  vpn_warning
  if [ "$UI_LANG" = fr ]; then
    ask A_VPN "Faire passer les téléchargements par Proton VPN (recommandé) : oui ou non ?" oui
  else
    ask A_VPN "Send the downloads through Proton VPN (recommended): yes or no?" yes
  fi
  case "$A_VPN" in
    [oOyY]*)
      A_VPN=yes
      say "Clé privée WireGuard de ProtonVPN (vide : garder celle déjà enregistrée) :" \
        "ProtonVPN WireGuard private key (empty: keep the saved one):"
      read -rs A_KEY || true
      if [ "$UI_LANG" = fr ]; then ask A_COUNTRY "Pays" "$A_COUNTRY"; else ask A_COUNTRY "Country" "$A_COUNTRY"; fi
      ;;
    *)
      A_VPN=no
      if [ "$UI_LANG" = fr ]; then
        ask sure "J'ai compris que mon adresse IP sera visible : oui ou non ?" non
      else
        ask sure "I understand that my IP address will be visible: yes or no?" no
      fi
      case "$sure" in
        [oOyY]*) ;;
        *) die "Relance ./install.sh quand tu as ta clé Proton VPN." "Run ./install.sh again once you have your Proton VPN key." ;;
      esac
      ;;
  esac
}

send_answers() {
  local sender ready=0
  # The answers travel through a pipe: the password never shows up in the list
  # of running programs. Meanwhile the assistant may ask to look at a folder.
  printf '%s\n' "lang=$UI_LANG" "audio=$A_AUDIO" "folders=$A_FOLDERS" "data_dir=$A_DIR" \
    "movies_dir=$A_MOVIES" "shows_dir=$A_SHOWS" "downloads_dir=$A_DOWNLOADS" \
    "quality=$A_QUALITY" "tools=$A_TOOLS" "username=$A_USER" "password=$A_PASS" "vpn=$A_VPN" "vpn_ack=yes" \
    "vpn_key=$A_KEY" "vpn_country=$A_COUNTRY" |
    $DOCKER exec -i "$ASSISTANT" python /app/submit.py &
  sender=$!
  A_PASS=""
  A_KEY=""
  while kill -0 "$sender" 2>/dev/null; do
    serve_request
    sleep 0.3
  done
  wait "$sender" || ready=$?
  [ "$ready" = 0 ] || exit 1
}

print_links() {
  local host="${LAN_IP:-127.0.0.1}"
  printf '\n'
  say "C'est prêt. Garde cette adresse en favori, tout part de là :" \
    "It is ready. Bookmark this address, everything starts there:"
  printf '\n  http://%s:%s\n\n' "$host" "$(saved DASHBOARD_PORT)"
  say "Tu y trouves tes applications, un aide-mémoire et les guides. Dernière étape, à
faire toi-même : ajouter tes sources. Le premier guide t'y emmène." \
    "It has your apps, a cheat sheet and the guides. Last step, yours to do: add your
sources. The first guide takes you there."
  printf '\n'
}

main_loop() {
  local shown=0 total result waited=0
  while :; do
    serve_request
    keep_guide
    total="$(wc -l <"$RUN/progress" | tr -d ' ')"
    if [ "$total" -gt "$shown" ]; then
      sed -n "$((shown + 1)),${total}p" "$RUN/progress"
      shown="$total"
    fi
    if [ -f "$RUN/result" ]; then
      result="$(head -n 1 "$RUN/result")"
      if [ "$result" = "done" ] && [ "$waited" = 0 ]; then
        print_links
        [ "$MODE" = web ] || return 0
      fi
      if [ "$result" = failed ]; then
        printf '\n'
        sed 1d "$RUN/result"
        rm -f "$RUN/result"
        [ "$MODE" = web ] || return 1
        say "Tu peux réessayer depuis la page." "You can try again from the page."
      else
        # Leaves the page the time to show the end, then stops.
        waited=$((waited + 1))
        if [ -f "$RUN/seen" ] || [ "$waited" -gt 3600 ]; then return 0; fi
      fi
    fi
    if [ -z "$($DOCKER ps -q --filter "name=^$ASSISTANT\$")" ]; then
      die "L'assistant s'est arrêté : $($DOCKER logs "$ASSISTANT" 2>&1 | tail -n 5)" \
        "The assistant stopped: $($DOCKER logs "$ASSISTANT" 2>&1 | tail -n 5)"
    fi
    sleep 0.5
  done
}

# ---- Updates and upkeep, from the terminal ----

# The same code as the buttons of the dashboard, in a container of its own.
job() {
  $DOCKER run --rm --label arr-stack=terminal --user "$OWNER" --group-add "$(docker_group)" --read-only --cap-drop ALL \
    --security-opt no-new-privileges -e PYTHONDONTWRITEBYTECODE=1 -e "PROJECT_DIR=$ROOT" \
    -v "$(docker_socket):/var/run/docker.sock" -v "$ROOT:$ROOT" \
    "$IMAGE" python "$ROOT/setup/jobs.py" start "$@"
}

# ---- Security checkup, with the rights of the administrator ----

# Do the rules in front of Docker stop what nobody allowed? Reads "iptables -S DOCKER-USER".
# true: one rule stops everything left. false: no rule. "some": rules, but none that stops it all for sure.
docker_held() {
  awk -v cards="$(tr '\n' ' ' <<<"$1")" '
    BEGIN { n = split(cards, list, " "); for (i = 1; i <= n; i++) known[list[i]] = 1 }
    $1 != "-A" || done { next }
    {
      narrow = 0; target = ""
      for (i = 3; i <= NF; i++) {
        if ($i == "-j") { target = $(i + 1); break }
        if ($i == "-i" && $(i - 1) != "!") { card = $(i + 1); if (card !~ /\+$/ && !(card in known)) narrow = 1; i++ }
        else if ($i == "-i") i++
        else if ($i == "!" && $(i + 1) == "-s") i += 2
        else if ($i == "!") continue
        else if ($i == "-m" && $(i + 1) == "conntrack") i++
        else if ($i == "--ctstate" && $(i + 1) ~ /^(.*NEW.*|DNAT)$/) i++
        else if ($i == "-m" && $(i + 1) == "comment") i++
        else if ($i == "--comment") { i++; if ($i ~ /^"/) while ($i !~ /"$/ && i < NF) i++ }
        else narrow = 1
      }
      if (!narrow && (target == "RETURN" || target == "ACCEPT") && NF == 4) { done = 1; next }
      some = 1
      if (!narrow && (target == "DROP" || target == "REJECT")) { held = 1; done = 1 }
    }
    END { print held ? "true" : some ? "\"some\"" : "false" }'
}

# Four things that only the administrator can read. Nothing is changed. Prints
# one line of JSON, or nothing when the password was not given.
admin_facts() {
  local listening line name port ports="" sockets="" system ssh=null firewall=null held=null fixes runs=false key
  system="$(sed -n 's/^ID=//p' /etc/os-release 2>/dev/null | tr -d '"')" || true
  case "$system" in debian | ubuntu) ;; *) return 0 ;; esac
  if [ "$(id -u)" != 0 ]; then
    command -v sudo >/dev/null || return 0
    if [ "$YES" = 1 ] || [ ! -t 0 ]; then
      sudo -n true 2>/dev/null || return 0
    else
      say "Le mot de passe de cet ordinateur permet de lire quatre réglages de plus.
Rien n'est modifié. Ctrl+C pour tout arrêter." \
        "The password of this computer lets me read four more settings.
Nothing is changed. Ctrl+C to stop everything." >&2
      sudo -v || return 0
    fi
  fi

  # Who can get in: the settings that really apply, all files read.
  if as_root sh -c 'command -v sshd' >/dev/null 2>&1; then
    if pgrep -x sshd >/dev/null 2>&1 || systemctl is-active --quiet ssh.socket 2>/dev/null; then runs=true; fi
    # As a stranger from outside: the settings may differ from one person to the next.
    ssh="$(as_root sh -c 'sshd -T -C user=nobody,host=outside,addr=203.0.113.1,laddr=192.0.2.1,lport=22' 2>/dev/null | awk '
      $1 == "passwordauthentication" || $1 == "kbdinteractiveauthentication" || $1 == "permitrootlogin" { printf ",\"%s\":\"%s\"", $1, $2; n++ }
      END { exit n != 3 }')" && ssh="{\"there\":$runs$ssh}" || ssh=null
  else
    ssh='{"there":false}'
  fi

  # The firewall, and whether it holds back the ports opened by Docker.
  if as_root sh -c 'command -v ufw' >/dev/null 2>&1; then
    case "$(as_root env LC_ALL=C ufw status 2>/dev/null)" in *"Status: active"*) firewall=true ;; *) firewall=false ;; esac
  fi
  if line="$(as_root iptables -S DOCKER-USER 2>/dev/null)"; then
    # Our own rules live in a chain of their own: read them where they are called.
    if name="$(as_root iptables -S ARR-STACK 2>/dev/null)"; then
      line="${line/-A DOCKER-USER -j ARR-STACK/$(sed -n 's/^-A ARR-STACK /-A DOCKER-USER /p' <<<"$name")}"
    fi
    held="$(docker_held "$(ls /sys/class/net)" <<<"$line")"
  fi

  # Security fixes already announced by the system, and not installed yet.
  fixes="$(LC_ALL=C apt-get -s upgrade 2>/dev/null | grep -ci '^Inst .*security')" || true

  # Programs open to the network, apart from SSH and the apps of Docker.
  sockets="$(systemctl show -p Listen --value ssh.socket 2>/dev/null | sed -n 's/^\(.*:\)*\([0-9]*\) (Stream).*/\2/p' | tr '\n' ' ')" || true
  listening="$(as_root ss -Htlnp 2>/dev/null | awk '{ print $4 "\t" $6 }')" || true
  while IFS="$(printf '\t')" read -r key line; do
    case "$key" in '' | 127.* | '[::1]'* | '[::ffff:127.'*) continue ;; esac
    port="${key##*:}"
    name="$(printf '%s' "$line" | sed -n 's/^users:(("\([^"]*\)".*/\1/p' | tr -cd 'A-Za-z0-9._ -')"
    case "$name" in docker-proxy | rootlessport | sshd) continue ;; systemd) case " $sockets " in *" $port "*) continue ;; esac ;; esac
    case "$port" in '' | *[!0-9]*) continue ;; esac
    line="{\"name\":\"${name:-?}\",\"port\":$port}"
    case ",$ports," in *",$line,"*) ;; *) ports="$ports${ports:+,}$line" ;; esac
  done <<<"$listening"

  printf '{"ssh":%s,"ufw":%s,"docker_rules":%s,"fixes":%s,"ports":[%s]}' "$ssh" "$firewall" "$held" "${fixes:-0}" "$ports"
}

run_checkup() {
  local facts flaws=false
  facts="$(admin_facts)"
  if [ "$FLAWS" = 1 ]; then flaws=true; fi
  job checkup "{\"flaws\": $flaws, \"admin\": ${facts:-null}}"
}

# ---- Protect the server ----

# Only from here, never from a page. The work is in scripts/protect.sh, as administrator.
run_protect() {
  local account options=()
  if [ "$(uname -s)" != Linux ] || grep -qi microsoft /proc/version 2>/dev/null; then
    die "Cette protection est faite pour un ordinateur sous Debian ou Ubuntu. Rien n'a été changé." \
      "This protection is made for a computer that runs Debian or Ubuntu. Nothing was changed."
  fi
  if [ "$(id -u)" != 0 ] && ! command -v sudo >/dev/null; then
    die "Il manque sudo. Passe en administrateur avec « su - », puis relance la même commande." \
      "sudo is missing. Become administrator with \"su -\", then run the same command again."
  fi
  account="$(id -un)"
  if [ "$account" = root ]; then account="${SUDO_USER:-$(stat -c %U "$ROOT")}"; fi
  [ "$YES" = 0 ] || options+=(--yes)
  as_root bash "$ROOT/scripts/protect.sh" "$PROTECT_PART" --project "$ROOT" --account "$account" --lang "$UI_LANG" ${options[@]+"${options[@]}"}
}

# ---- Monitoring ----

# Your password goes through a pipe, to a container that lives for this only.
account() {
  $DOCKER run --rm -i --user "$OWNER" --read-only --cap-drop ALL --security-opt no-new-privileges \
    --network "$NETWORK" -e PYTHONDONTWRITEBYTECODE=1 -e "PROJECT_DIR=$ROOT" \
    -v "$ROOT/setup:$ROOT/setup:ro" -v "$ROOT/state:$ROOT/state" "$IMAGE" python "$ROOT/setup/account.py" "$@"
}

run_monitoring() {
  local name password="${ARR_PASSWORD:-}" answer linker code=0
  name="$(saved SETUP_USERNAME)"
  while :; do
    if [ -z "$password" ]; then
      [ "$YES" = 0 ] || die "Avec --yes, il faut ARR_PASSWORD." "--yes needs ARR_PASSWORD."
      say "Ton mot de passe habituel ($name). Il ouvrira aussi Grafana. Rien ne s'affiche :" \
        "Your usual password ($name). It will open Grafana too. Nothing is shown:"
      read -rs password || die "Réponse manquante." "Missing answer."
    fi
    answer="$(printf '%s\n%s\n' "$name" "$password" | account check)" || true
    case "$answer" in
      ok) break ;;
      offline) die "Jellyfin ne répond pas, il vérifie les mots de passe. Attends qu'il soit en ligne." \
        "Jellyfin does not answer, and it checks the passwords. Wait until it is online." ;;
      refused | not_admin) ;;
      *) die "Le mot de passe n'a pas pu être vérifié. Regarde si les applications tournent." \
        "The password could not be checked. See if the apps are running." ;;
    esac
    [ "$YES" = 0 ] && [ -z "${ARR_PASSWORD:-}" ] || die "Mot de passe refusé." "Wrong password."
    say "Mot de passe refusé." "Wrong password."
    password=""
  done
  printf '%s\n%s\n' "$name" "$password" | account link &
  linker=$!
  password=""
  job monitoring || code=$?
  wait "$linker" || true
  [ "$code" = 0 ] || exit "$code"
  printf '\n  http://%s:%s\n\n' "$(lan_address)" "$(saved GRAFANA_PORT)"
}

# ---- Domain name and HTTPS ----

secret() { # secret VARIABLE "question": nothing is shown while you type
  local typed=""
  while [ -z "$typed" ]; do
    printf '%s : ' "$2"
    read -rs typed || die "Réponse manquante." "Missing answer."
    printf '\n'
  done
  printf -v "$1" '%s' "$typed"
}

run_https() {
  local provider="${ARR_DNS:-}" name="${ARR_DOMAIN:-}" token="${ARR_DNS_TOKEN:-}" key="${ARR_DNS_KEY:-}" secret="${ARR_DNS_SECRET:-}" consumer="${ARR_DNS_CONSUMER:-}" options
  if [ "$HTTPS_PART" = check ]; then job names; return; fi
  if [ "$YES" = 0 ]; then
    if [ -z "$provider" ]; then
      say "D'où vient ton nom ? duckdns (gratuit), cloudflare, gandi ou ovh. Les droits à donner à la clé
sont listés dans le tableau de bord, page Aller plus loin, et dans docs/platform.fr.md." \
        "Where does your name come from? duckdns (free), cloudflare, gandi or ovh. The rights that the key needs
are listed in the dashboard, Go further page, and in docs/platform.md."
      ask provider "$(say Fournisseur Provider)" duckdns
    fi
    if [ "$provider" = duckdns ] && [ -z "$name" ]; then
      say "Crée sur duckdns.org un nom nouveau, qui ne sert à rien d'autre : son adresse sera remplacée." \
        "On duckdns.org, create a new name for this, that you use for nothing else: its address will be replaced."
    fi
    [ -n "$name" ] || ask name "$(say "Ton nom" "Your name")" "$(say mamaison.duckdns.org myhome.duckdns.org)"
    say "Colle ce que ton fournisseur t'a donné. Rien ne s'affiche." "Paste what your provider gave you. Nothing is shown."
    if [ "$provider" = ovh ]; then
      [ -n "$key" ] || secret key "Application key"
      [ -n "$secret" ] || secret secret "Application secret"
      [ -n "$consumer" ] || secret consumer "Consumer key"
    else
      [ -n "$token" ] || secret token Token
    fi
  fi
  # Through a pipe, to a container without network that lives for this only.
  options="$(printf '%s\n' "lang=$UI_LANG" "provider=$provider" "domain=$name" "token=$token" "key=$key" "secret=$secret" "consumer=$consumer" |
    $DOCKER run --rm -i --user "$OWNER" --read-only --cap-drop ALL --security-opt no-new-privileges --network none \
      -e PYTHONDONTWRITEBYTECODE=1 -e "PROJECT_DIR=$ROOT" -v "$ROOT/setup:$ROOT/setup:ro" -v "$ROOT/state:$ROOT/state" \
      "$IMAGE" python "$ROOT/setup/https.py")" || exit 1
  token="" key="" secret="" consumer=""
  if [ "$HTTPS_PART" = token ]; then options="${options%\}}, \"prepare\": true}"; fi
  job https "$options"
}

run_job() {
  [ -f "$ROOT/.env" ] || die "La stack n'est pas encore installée." "The stack is not installed yet."
  case "$JOB" in
    update)
      job project
      job apps
      ;;
    restore)
      case "$JOB_NAME" in
        config-*.tar.gz) ;;
        *)
          say "Tes sauvegardes :" "Your backups:"
          find "$ROOT/state/backups" -name 'config-*.tar.gz' -exec basename {} \; | sort -r
          exit 2
          ;;
      esac
      confirm "Remettre $JOB_NAME ? Les réglages actuels sont sauvegardés avant." \
        "Restore $JOB_NAME? The current settings are saved first." || exit 1
      job restore "{\"backup\": \"${JOB_NAME//[!a-z0-9.-]/}\"}"
      ;;
    undo) job undo ;;
    checkup) run_checkup ;;
    protect) run_protect ;;
    monitoring) run_monitoring ;;
    https) run_https ;;
    no-https) job unhttps ;;
    no-monitoring)
      if [ "$GO" = 1 ]; then
        confirm "Retirer la surveillance et effacer ses mesures ?" "Remove monitoring and delete its measurements?" || exit 1
        job unmonitoring '{"keep": false}'
      else
        job unmonitoring
      fi
      ;;
    task)
      case "$JOB_NAME" in
        check | disk | stuck | backup | seeded | orphans | heavy) ;;
        *) usage >&2; exit 2 ;;
      esac
      if [ "$GO" = 1 ]; then
        job "$JOB_NAME" '{"go": true}'
      else
        job "$JOB_NAME"
      fi
      ;;
  esac
}

# ---- Start ----

while [ $# -gt 0 ]; do
  case "$1" in
    --lan) LAN=1 ;;
    --terminal | --cli) MODE=terminal ;;
    --yes | -y) MODE=terminal YES=1 ;;
    --lang)
      shift
      case "${1:-}" in fr | en) UI_LANG="$1" ;; *) usage >&2; exit 2 ;; esac
      ;;
    --update) JOB=update ;;
    --protect)
      if [ "$JOB" = undo ]; then PROTECT_PART=undo; fi
      JOB=protect
      ;;
    --confirm | --test-key) PROTECT_PART="${1#--}" ;;
    --undo) if [ "$JOB" = protect ]; then PROTECT_PART=undo; else JOB=undo; fi ;;
    --checkup | --monitoring | --no-monitoring | --https | --no-https) JOB="${1#--}" ;;
    --token | --check) HTTPS_PART="${1#--}" ;;
    --flaws) FLAWS=1 ;;
    --restore | --task)
      JOB="${1#--}"
      JOB_NAME="${2:-}"
      [ $# -lt 2 ] || shift
      ;;
    --delete) GO=1 ;;
    --help | -h) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
  shift
done

detect_language
case "$ROOT" in
  *[\'\":\$\`\\]*)
    die "Le chemin de ce dossier contient un caractère que Docker n'accepte pas : $ROOT" \
      "The path of this folder has a character that Docker does not accept: $ROOT"
    ;;
esac
OWNER="$(id -u):$(id -g)"
if [ "$(id -u)" = 0 ]; then OWNER="${SUDO_UID:-1000}:${SUDO_GID:-1000}"; fi

# Never in the way of --protect: confirming cannot wait.
if [ "$JOB" != protect ] && [ -n "$(find "$RUN/alive" -mmin -1 2>/dev/null)" ]; then
  die "L'installation est déjà ouverte dans une autre fenêtre. Ferme-la, attends une minute et recommence." \
    "The installation is already open in another window. Close it, wait a minute and try again."
fi
check_docker
if [ -n "$JOB" ]; then
  run_job
  exit 0
fi
if [ "$MODE" = terminal ]; then terminal_answers; fi
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
prepare_run
if [ "$MODE" = web ]; then show_link; else send_answers; fi
main_loop
