#!/usr/bin/env bash
# Protects this computer, with a way back. Started by ./install.sh --protect:
# the dashboard and the keeper can never run it, they are not administrator.
#
#   start      proves your key, shows the changes, asks, applies them
#   test-key   only waits for a connection with your key
#   confirm    keeps the changes, from a new connection
#   undo       puts everything back
#   apply, expire   run by the system itself, never by you
#
# The copy in /usr/local/lib/arr-stack needs no project and no option: "undo" and
# "confirm" work there when this folder is gone, or back to an older version.
#
# What changes is written in ansible/roles/hardening. This file only prepares the
# way back before, and takes it when nobody confirms: after the delay, after a
# restart, after a cut. It needs neither Ansible nor the network for that.
set -uo pipefail

KEPT=/var/lib/arr-stack/protect    # the files from before, for root only
LIB=/usr/local/lib/arr-stack       # a copy of this script, so that nobody else can change it, and that outlives the project
UNITS=/etc/systemd/system
WATCHED=(/etc/ssh/sshd_config /etc/ssh/sshd_config.d /etc/ufw /etc/default/ufw /etc/fail2ban /etc/apt/apt.conf.d)
SERVICES=(ufw.service fail2ban.service unattended-upgrades.service apt-daily.timer apt-daily-upgrade.timer)
OURS=(/etc/ssh/sshd_config.d/00-arr-stack.conf /etc/fail2ban/jail.d/arr-stack.local /etc/apt/apt.conf.d/52arr-stack)
INCLUDE="Include /etc/ssh/sshd_config.d/00-arr-stack.conf"
LONGEST=1800                       # seconds to download and apply, at most

PROJECT="" ACCOUNT="" SPOKEN="" YES=0 DELAY=600 SEEN_FROM=""

say() { if [ "$SPOKEN" = fr ]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi; }
die() { printf '\n' >&2; say "$1" "$2" >&2; exit 1; }
get() { cat "$KEPT/$1" 2>/dev/null; }
has() { grep -xF -- "$1" >/dev/null; }  # one whole line, read to the end
put() { printf '%s\n' "$2" >"$KEPT/$1.new" && sync "$KEPT/$1.new" && mv "$KEPT/$1.new" "$KEPT/$1" && sync "$KEPT"; }  # holds after a power cut

agree() {
  local answer
  [ "$YES" = 0 ] || return 0
  if [ "$SPOKEN" = fr ]; then printf '%s [o/N] ' "$1"; else printf '%s [y/N] ' "$2"; fi
  read -r answer || return 1
  case "$answer" in [oOyY]*) return 0 ;; *) return 1 ;; esac
}

one_at_a_time() {
  exec 9>/run/arr-stack-protect.lock
  flock -w "${1:-900}" 9 || die "Une autre commande de protection tourne déjà." "Another protection command is already running."
}

# ---- What the page shows ----

# Written with your account, never as root: root follows no link of yours.
publish() { # state [reason]
  local owner folder="$PROJECT/state/shown" port
  [ -d "$folder" ] || return 0
  owner="$(stat -c %U "$folder")"
  port="$(ssh_ports | head -n 1)"
  printf '{"state":"%s","why":"%s","until":%s,"when":%s,"key":%s,"port":%s,"exceptions":%s,"done":[%s]}\n' \
    "$1" "${2:-}" "$(get until || echo 0)" "$(date +%s)" "$(get key || echo "${KEY_SEEN:-0}")" "${port:-22}" "$(ssh_exceptions)" \
    "$(get 'done' | sed 's/.*/"&"/' | paste -sd, -)" |
    runuser -u "$owner" -- sh -c 'umask 077; cat >"$1.new" && mv "$1.new" "$1"' - "$folder/protect.json" || true
}

# ---- Looking, without changing anything ----

ssh_there() {
  local unit
  [ -x /usr/sbin/sshd ] || return 1
  for unit in ssh.service ssh.socket; do
    if systemctl is-active --quiet "$unit" || systemctl is-enabled --quiet "$unit" 2>/dev/null; then return 0; fi
  done
  return 1
}

ssh_says() { # the settings that really apply to a stranger
  mkdir -p /run/sshd
  /usr/sbin/sshd -T -C "user=${1:-nobody},host=outside,addr=203.0.113.1,laddr=192.0.2.1,lport=22" 2>/dev/null
}

ssh_ports() {
  ssh_there || return 0
  {
    ssh_says | awk '$1 == "port" { print $2 }'
    ss -Hltnp 2>/dev/null | awk '/"(sshd|dropbear)"/ { sub(/.*:/, "", $4); print $4 }'
    systemctl is-active --quiet ssh.socket &&
      systemctl show -p Listen --value ssh.socket | sed -n 's/^\(.*:\)*\([0-9]*\) (Stream).*/\2/p'
  } | grep -E '^[0-9]+$' | sort -un
}

ssh_exceptions() { # how many "Match" blocks of yours still take passwords
  cat /etc/ssh/sshd_config /etc/ssh/sshd_config.d/*.conf 2>/dev/null | awk '
    { word = tolower($1) }
    word == "match" { inside = 1; next }
    inside && (word == "passwordauthentication" || word == "kbdinteractiveauthentication") && tolower($2) == "yes" { n++; inside = 0 }
    END { print n + 0 }'
}

torrent_doors() { # the only port of the apps made for strangers, as Ansible wants it
  docker port qbittorrent 2>/dev/null | sed -n 's#^[0-9]*/udp -> .*:\([0-9]*\)$#"\1/tcp","\1/udp"#p' | head -n 1
}

chosen() { printf '{"hardening_open":[%s]}' "$(torrent_doors)"; }

os_says() { sed -n "s/^$1=//p" /etc/os-release | tr -d '"' | head -n 1; }

our_rules() { # are they in front of Docker, for real?
  iptables -w -S DOCKER-USER 2>/dev/null | has '-A DOCKER-USER -j ARR-STACK' &&
    iptables -w -S ARR-STACK 2>/dev/null | has '-A ARR-STACK -m conntrack --ctstate DNAT -j DROP'
}

preflight() {
  local id version backend other
  id="$(os_says ID)"
  version="$(os_says VERSION_ID)"
  case "$id" in
    debian) [ "${version%%.*}" -ge 12 ] || id=old ;;
    ubuntu) [ "${version%%.*}" -ge 22 ] || id=old ;;
    *) id=other ;;
  esac
  case "$id" in
    old | other)
      die "Cette protection connaît seulement Debian 12, Ubuntu 22.04 et plus récents.
Ici : $(os_says PRETTY_NAME). Rien n'a été changé." \
        "This protection only knows Debian 12, Ubuntu 22.04 and later.
Here: $(os_says PRETTY_NAME). Nothing was changed."
      ;;
  esac
  [ -d /run/systemd/system ] || die "Il faut systemd pour préparer le retour en arrière. Rien n'a été changé." \
    "systemd is needed to prepare the way back. Nothing was changed."
  if interrupted; then
    die "Une installation de programme est en cours, ou a été coupée. Attends quelques minutes puis recommence. Rien n'a été changé.
Même message ensuite ? Lance : sudo dpkg --configure -a" \
      "A program is being installed, or its installation was cut. Wait a few minutes then try again. Nothing was changed.
Same message after that? Run: sudo dpkg --configure -a"
  fi
  for other in firewalld nftables netfilter-persistent; do
    if systemctl is-active --quiet "$other.service" || systemctl is-enabled --quiet "$other.service" 2>/dev/null; then
      die "Tu as déjà un pare-feu : $other. Deux à la fois se gênent. Garde le tien, ou retire-le puis recommence. Rien n'a été changé." \
        "You already have a firewall: $other. Two at once get in each other's way. Keep yours, or remove it then try again. Nothing was changed."
    fi
  done
  backend="$(docker info --format '{{.FirewallBackend.Driver}}' 2>/dev/null)" || backend=""
  case "$backend" in
    nftables*)
      die "Docker utilise ici son mode nftables, que cette protection ne sait pas encore garder. Rien n'a été changé.
Pour revenir au mode habituel : retire « firewall-backend » de /etc/docker/daemon.json, redémarre l'ordinateur, puis recommence." \
        "Docker uses its nftables mode here, and this protection cannot guard it yet. Nothing was changed.
To return to the usual mode: remove \"firewall-backend\" from /etc/docker/daemon.json, restart the computer, then try again."
      ;;
  esac
  iptables -w -S DOCKER-USER >/dev/null 2>&1 || die "Docker ne gère pas ses règles de pare-feu ici (« iptables » coupé, ou Docker sans administrateur). Je ne pourrais pas garder tes applications. Rien n'a été changé." \
    "Docker does not manage its firewall rules here (\"iptables\" turned off, or Docker without administrator). I could not guard your apps. Nothing was changed."
}

# ---- Your key ----

keys_seen() { # since when: "address port" of each connection with a key, this computer apart
  journalctl -q --no-pager -o cat -t sshd -t sshd-session --since "@$1" 2>/dev/null |
    awk -v who="$ACCOUNT" -v us="127.0.0.1 ::1 $(hostname -I 2>/dev/null)" '
      BEGIN { n = split(us, list, " "); for (i = 1; i <= n; i++) mine[list[i]] = 1 }
      $1 == "Accepted" && $2 == "publickey" && ($4 == who || $4 == "root") && !($6 in mine) { print $6, $8 }'
}

this_connection() { # "address port" of the SSH connection that we are in, if any
  local pid=$PPID found
  while [ "${pid:-0}" -gt 1 ]; do
    found="$(tr '\0' '\n' <"/proc/$pid/environ" 2>/dev/null | sed -n 's/^SSH_CONNECTION=\([^ ]* [^ ]*\) .*/\1/p')"
    if [ -n "$found" ]; then printf '%s' "$found"; return; fi
    pid="$(awk '$1 == "PPid:" { print $2 }' "/proc/$pid/status" 2>/dev/null)"
  done
}

at_home() { # the same addresses as in ansible/roles/hardening/defaults
  case "$1" in
    10.* | 192.168.* | 169.254.* | 172.1[6-9].* | 172.2[0-9].* | 172.3[01].*) return 0 ;;
    100.6[4-9].* | 100.[7-9][0-9].* | 100.1[01][0-9].* | 100.12[0-7].*) return 0 ;;
    f[cd]??:* | fe[89ab]?:*) return 0 ;;
  esac
  return 1
}

connect_line() { # what to type on your own computer
  local port
  port="$(ssh_ports | head -n 1)"
  printf 'ssh %s%s%s@%s' "$([ "${port:-22}" = 22 ] || printf -- '-p %s ' "$port")" "${1:-}" "$ACCOUNT" \
    "$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -n 1)"
}

prove_key() {
  local here began end last
  # The connection you are typing in may already be the proof.
  here="$(this_connection)"
  if [ -n "$here" ] && keys_seen "$(($(date +%s) - 30 * 86400))" | has "$here"; then
    KEY_SEEN="$(date +%s)" SEEN_FROM="${here% *}"
    say "[ok] Tu es déjà connecté avec ta clé." "[ok] You are already connected with your key."
    return 0
  fi
  last="$(keys_seen "$(($(date +%s) - 3600))" | tail -n 1)"
  if [ -n "$last" ]; then
    KEY_SEEN="$(date +%s)" SEEN_FROM="${last% *}"
    say "[ok] Connexion par clé vue il y a moins d'une heure, depuis ${last% *}." "[ok] Connection with a key seen less than an hour ago, from ${last% *}."
    return 0
  fi
  case "$(ssh_says | awk '$1 == "loglevel" { print $2 }')" in
    QUIET | FATAL | ERROR)
      die "SSH n'écrit pas les connexions (LogLevel) : je ne peux pas voir ta clé. Retire cette ligne de ses réglages, puis recommence. Rien n'a été changé." \
        "SSH does not write the connections down (LogLevel): I cannot see your key. Remove that line from its settings, then try again. Nothing was changed."
      ;;
  esac
  say "J'attends une connexion avec ta clé. Dans un autre terminal, sur TON ordinateur :

  $(connect_line '-o PasswordAuthentication=no ')

Pas encore de clé ? Ctrl+C, puis suis « Guide-moi » dans le tableau de bord." \
    "I am waiting for a connection with your key. In another terminal, on YOUR computer:

  $(connect_line '-o PasswordAuthentication=no ')

No key yet? Ctrl+C, then follow \"Guide me\" in the dashboard."
  began="$(date +%s)"
  end=$((began + 300))
  while [ "$(date +%s)" -lt "$end" ]; do
    last="$(keys_seen "$began" | tail -n 1)"
    if [ -n "$last" ]; then
      KEY_SEEN="$(date +%s)" SEEN_FROM="${last% *}"
      say "[ok] Connexion par clé vue, depuis ${last% *}." "[ok] Connection with a key seen, from ${last% *}."
      return 0
    fi
    sleep 1
  done
  die "Aucune connexion par clé en 5 minutes. Sans cette preuve, je ne coupe pas les mots de passe. Rien n'a été changé." \
    "No connection with a key in 5 minutes. Without that proof, I do not turn passwords off. Nothing was changed."
}

# ---- The way back ----

photo() { # fingerprint, rights and name of every file that we may touch
  local path
  find "${WATCHED[@]}" -type f 2>/dev/null | LC_ALL=C sort | while IFS= read -r path; do
    printf '%s %s %s\n' "$(sha256sum <"$path" | cut -d ' ' -f 1)" "$(stat -c %a:%u:%g "$path")" "$path"
  done
}
# Present, even half: a power cut may have stopped its installation.
packages() { dpkg-query -W -f '${db:Status-Status} ${Package}\n' | grep -vE "^(not-installed|${1:-config-files}) " | cut -d ' ' -f 2 | LC_ALL=C sort -u; }
interrupted() { # an installation is running, or was cut
  local one
  for one in /var/lib/dpkg/updates/[0-9]*; do [ ! -e "$one" ] || return 0; done
  return 1
}
line_of() { awk -v path="$2" 'substr($0, length($0) - length(path)) == " " path' "$1" 2>/dev/null; }

save_before() {
  local path unit there=()
  [ ! -f "$KEPT/ready" ] || return 0
  for path in "${WATCHED[@]}"; do [ ! -e "$path" ] || there+=("${path#/}"); done
  tar -C / --xattrs -cpf "$KEPT/before.tar" "${there[@]}" || return 1
  photo >"$KEPT/before.list"
  packages >"$KEPT/packages.before"
  # Removed one day, with its settings still there: they stay.
  dpkg-query -W -f '${db:Status-Status} ${Package}\n' | sed -n 's/^config-files //p' | LC_ALL=C sort -u >"$KEPT/packages.settings"
  for unit in "${SERVICES[@]}"; do
    printf '%s %s %s\n' "$unit" "$(systemctl is-enabled "$unit" 2>/dev/null || true)" "$(systemctl is-active "$unit" 2>/dev/null || true)"
  done | awk 'NF == 3' >"$KEPT/units.before"
  for path in iptables ip6tables; do
    "$path" -w -S FORWARD 2>/dev/null | sed -n 's/^-P FORWARD //p' >"$KEPT/forward.$path"
    if "$path" -w -S DOCKER-USER >/dev/null 2>&1; then put "chain.$path" yes; else put "chain.$path" no; fi
  done
  case "$(LC_ALL=C ufw status 2>/dev/null)" in *"Status: active"*) put ufw on ;; *) put ufw off ;; esac
  put ready yes
  sync
}

arm() { # until when
  put until "$1"
  cat >"$UNITS/arr-stack-undo.service" <<UNIT
# Written by ./install.sh --protect. Puts everything back if nobody confirmed.
[Unit]
Description=Way back of the protection
# Not after Docker: if it never starts, you must still be let in.
After=ssh.service arr-stack-firewall.service

[Service]
Type=oneshot
ExecStart=$LIB/protect.sh expire
Restart=on-failure
RestartSec=20

[Install]
WantedBy=multi-user.target
UNIT
  cat >"$UNITS/arr-stack-undo.timer" <<UNIT
[Unit]
Description=Way back of the protection

[Timer]
OnCalendar=$(date -u -d "@$1" '+%Y-%m-%d %H:%M:%S') UTC
AccuracySec=1s
Persistent=true

[Install]
WantedBy=timers.target
UNIT
  systemctl daemon-reload
  systemctl enable --quiet arr-stack-undo.service arr-stack-undo.timer && systemctl restart arr-stack-undo.timer || return 1
  sync
}

disarm() {
  systemctl disable --quiet arr-stack-undo.service arr-stack-undo.timer 2>/dev/null
  systemctl stop arr-stack-undo.timer 2>/dev/null
  rm -f "$UNITS/arr-stack-undo.service" "$UNITS/arr-stack-undo.timer" /var/lib/systemd/timers/stamp-arr-stack-undo.timer
  systemctl daemon-reload
  sync
}

file_back() { # whole or not at all, even if the power goes in the middle
  local new="$1.arr-stack-new"
  mkdir -p "${1%/*}"
  rm -f "$new"
  cp -a "$KEPT/files$1" "$new" && sync "$new" && mv -f "$new" "$1"
}

put_files_back() {
  local path was left now
  if [ ! -f "$KEPT/now.list" ]; then
    mkdir -p "$KEPT/files"
    tar -C "$KEPT/files" --xattrs -xpf "$KEPT/before.tar"
    # Looked at once: after a cut, what we already put back must not pass for a change of yours.
    # What we left at the end. If we never got there, it is what is there now.
    photo >"$KEPT/now"
    [ -f "$KEPT/after.list" ] || cp "$KEPT/now" "$KEPT/after.list"
    sync
    mv "$KEPT/now" "$KEPT/now.list"
  fi
  CHANGED_SINCE=()
  while IFS= read -r path; do
    was="$(line_of "$KEPT/before.list" "$path")" left="$(line_of "$KEPT/after.list" "$path")" now="$(line_of "$KEPT/now.list" "$path")"
    [ "$was" != "$left" ] && [ "$was" != "$now" ] || continue
    case " ${OURS[*]} " in *" $path "*) rm -f "$path"; continue ;; esac
    if [ "$now" != "$left" ]; then
      # You changed it since: only our own lines go away.
      case "$path" in
        /etc/ssh/sshd_config) sed -i "\\#^$INCLUDE\$#d" "$path" ;;
        /etc/ufw/*.rules) OUR_DOORS=1 ;;
      esac
      [ -z "$was" ] || CHANGED_SINCE+=("$path")
    elif [ -n "$was" ]; then
      file_back "$path"
    fi
  done < <(cat "$KEPT/before.list" "$KEPT/after.list" "$KEPT/now.list" | cut -d ' ' -f 3- | LC_ALL=C sort -u)
}

exact_ufw_files() {
  local path
  cut -d ' ' -f 3- "$KEPT/before.list" | grep -E '^/etc/(default/)?ufw(/|$)' | while IFS= read -r path; do
    file_back "$path"
  done
}

remove_packages() {
  local added more settings rest broken
  # Cut in the middle, the package manager refuses everything until this.
  if interrupted; then sleep 5; dpkg --configure -a >/dev/null 2>&1; fi
  [ -f "$KEPT/packages.after" ] || packages >"$KEPT/packages.after"
  # Those that we brought, and that are still there, even if only their settings are left.
  added="$(LC_ALL=C comm -13 "$KEPT/packages.before" "$KEPT/packages.after" | LC_ALL=C comm -12 - <(packages none))"
  [ -n "$added" ] || return 0
  if ! dpkg --configure -a >/dev/null 2>&1; then sleep 5; dpkg --configure -a >/dev/null 2>&1; fi
  # Cut while its files were being written: apt refuses to touch such a package.
  # Complete, it can go cleanly. Without a network, it goes as it is.
  broken="$(dpkg-query -W -f '${db:Status-Eflag} ${Package}\n' | sed -n 's/^reinstreq //p' | LC_ALL=C sort -u | LC_ALL=C comm -12 - <(printf '%s\n' "$added"))"
  # shellcheck disable=SC2086 # one word per package
  [ -z "$broken" ] || {
    DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 -o Dpkg::Options::=--force-confold -qq -y --no-install-recommends --reinstall install $broken || {
      dpkg --purge --force-remove-reinstreq $broken
      say "Installation coupée au milieu : quelques fichiers de ces programmes peuvent rester, sans effet : ${broken//$'\n'/ }" \
        "Installation cut in the middle: a few files of these programs may remain, without effect: ${broken//$'\n'/ }" >&3
    }
  } 3>&1 >/dev/null 2>&1
  # shellcheck disable=SC2086
  more="$(LC_ALL=C apt-get -s purge $added 2>/dev/null | awk '$1 == "Purg" || $1 == "Remv" { print $2 }' | LC_ALL=C sort -u | LC_ALL=C comm -23 - <(printf '%s\n' "$added"))"
  if [ -n "$more" ]; then
    say "Gardés, car d'autres programmes en ont besoin depuis :" "Kept, because other programs need them since then:"
    printf '  %s\n' "$added"
    systemctl disable --quiet --now fail2ban.service 2>/dev/null
    return 0
  fi
  # Ubuntu 22.04 removes it without stopping it: it would go on blocking addresses.
  if has fail2ban <<<"$added"; then systemctl stop fail2ban.service 2>/dev/null; fi
  settings="$(LC_ALL=C comm -12 - "$KEPT/packages.settings" <<<"$added")"
  rest="$(LC_ALL=C comm -23 - "$KEPT/packages.settings" <<<"$added")"
  # shellcheck disable=SC2086
  {
    [ -z "$settings" ] || DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 -qq -y remove $settings
    DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 -qq -y purge $rest
    # Cut during a removal, apt ends that one and forgets the settings.
    rest="$(LC_ALL=C comm -12 - <(packages none) <<<"$rest")"
    [ -z "$rest" ] || DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 -qq -y purge $rest
  } >/dev/null 2>&1
  [ -z "$(LC_ALL=C comm -12 - <(packages) <<<"$added")" ] ||
    say "Ces programmes n'ont pas pu être retirés, ils sont arrêtés : ${added//$'\n'/ }" "These programs could not be removed, they are stopped: ${added//$'\n'/ }"
}

forget_ufw_chains() { # ufw is off again, or gone: so are its empty lists
  local tool rule
  for tool in iptables ip6tables; do
    while read -r _ rule; do
      # shellcheck disable=SC2086 # a rule is several words
      "$tool" -w -D $rule
    done < <("$tool" -w -S 2>/dev/null | grep -E '^-A (INPUT|OUTPUT|FORWARD) -j ufw')
    for _ in 1 2; do
      while read -r _ rule; do
        "$tool" -w -F "$rule"
        "$tool" -w -X "$rule" 2>/dev/null
      done < <("$tool" -w -S 2>/dev/null | grep -E '^-N ufw')
    done
  done
}

# In order: first what lets you in again, then the rest. Each part goes on even if
# another one fails. Cut in the middle, it starts again from the top.
go_back() { # reason: asked, expired or failed
  local tool unit enabled active policy reason="$1"
  trap '' HUP
  put state undoing
  put why "$reason"
  if [ "$command" != apply ]; then systemctl stop arr-stack-protect.service 2>/dev/null; fi
  timeout 10 docker kill arr-ansible >/dev/null 2>&1

  OUR_DOORS=0
  put_files_back
  find "${WATCHED[@]}" -name '*.arr-stack-new' -delete 2>/dev/null
  sync
  if [ -x /usr/sbin/sshd ] && ssh_says >/dev/null; then systemctl try-reload-or-restart ssh.service 2>/dev/null; fi

  for tool in iptables ip6tables; do
    while "$tool" -w -D DOCKER-USER -j ARR-STACK 2>/dev/null; do :; done
    "$tool" -w -F ARR-STACK 2>/dev/null
    "$tool" -w -X ARR-STACK 2>/dev/null
    if [ "$(get "chain.$tool")" = no ]; then "$tool" -w -X DOCKER-USER 2>/dev/null; fi
  done
  systemctl disable --quiet arr-stack-firewall.service 2>/dev/null
  systemctl stop arr-stack-firewall.service 2>/dev/null
  rm -f "$UNITS/arr-stack-firewall.service" /etc/arr-stack/iptables.rules /etc/arr-stack/ip6tables.rules "$LIB/firewall.sh"
  rmdir /etc/arr-stack 2>/dev/null

  if command -v ufw >/dev/null; then
    if [ "$OUR_DOORS" = 1 ]; then
      LC_ALL=C ufw show added 2>/dev/null | sed -n "s/^ufw \(allow .*\) comment 'arr-stack'\$/\1/p" | while read -r unit; do
        # shellcheck disable=SC2086 # a rule is several words
        ufw delete $unit >/dev/null
      done
    fi
    if [ "$(get ufw)" = on ]; then
      ufw reload >/dev/null
    else
      # It writes its settings when it stops: the exact files go back after.
      ufw --force disable >/dev/null
      if [ "$OUR_DOORS" = 0 ]; then exact_ufw_files; sync; fi
    fi
  fi
  for tool in iptables ip6tables; do
    policy="$(get "forward.$tool")"
    [ -z "$policy" ] || "$tool" -w -P FORWARD "$policy" 2>/dev/null
  done

  remove_packages
  if [ "$(get ufw)" = off ] || ! command -v ufw >/dev/null; then forget_ufw_chains; fi
  # Cut during its installation, a program forgets the link that starts it.
  for unit in "${SERVICES[@]}"; do find /etc/systemd/system -mindepth 2 -maxdepth 2 -name "$unit" -xtype l -delete; done
  for unit in "${SERVICES[@]}"; do systemctl cat "$unit" >/dev/null 2>&1 || systemctl reset-failed "$unit" 2>/dev/null; done
  while read -r unit enabled active; do
    systemctl cat "$unit" >/dev/null 2>&1 || continue
    case "$enabled" in
      enabled) systemctl enable --quiet "$unit" ;;
      disabled) systemctl disable --quiet "$unit" ;;
      masked) systemctl mask --quiet "$unit" ;;
    esac
    if [ "$unit" = ufw.service ]; then continue; fi
    if [ "$active" = active ]; then systemctl restart "$unit"; else systemctl stop "$unit"; fi
  done <"$KEPT/units.before" 2>/dev/null

  # Nothing above depends on what follows.
  if [ "$reason" = failed ]; then cp "$KEPT/log" /var/log/arr-stack-protect.log 2>/dev/null; fi
  : >"$KEPT/done"
  put until 0
  if [ "$reason" = asked ]; then publish off; else publish back "$reason"; fi
  disarm
  rm -f "$LIB/protect.sh"
  rmdir "$LIB" 2>/dev/null
  find "$KEPT" -mindepth 1 -delete
  rmdir -p "$KEPT" 2>/dev/null
  return 0
}

# ---- Applying: a service of the system, so that a cut connection changes nothing ----

changed_count() { sed -n 's/^this-computer .*changed=\([0-9]*\).*/\1/p' "$1" | tail -n 1; }

apply() {
  local passed=() wait
  one_at_a_time
  load
  [ "$(get state)" = applying ] || exit 0
  docker rm -f arr-ansible >/dev/null 2>&1
  if ! "$PROJECT/scripts/ansible.sh" --way-back-ready -e "$(get chosen)" >"$KEPT/log" 2>&1 </dev/null; then
    go_back failed
    exit 1
  fi
  # Look for real, whatever Ansible says.
  if ssh_there; then
    if ssh_says | has 'passwordauthentication no'; then passed+=(ssh); else go_back failed; exit 1; fi
  fi
  case "$(LC_ALL=C ufw status)" in *"Status: active"*) passed+=(firewall) ;; *) go_back failed; exit 1 ;; esac
  if our_rules; then passed+=(docker); else go_back failed; exit 1; fi
  if ssh_there; then
    for wait in 1 2 3 4 5 6 7 8 9 10; do
      if fail2ban-client status sshd >/dev/null 2>&1; then passed+=(bans); break; fi
      sleep "$((wait > 0))"
    done
    # It reads the last ten minutes: wrong passwords of yours, before the key worked, do not count.
    if [ -n "$(get from)" ]; then sleep 3; fail2ban-client set sshd unbanip "$(get from)" >/dev/null 2>&1; fi
  fi
  if apt-config dump APT::Periodic::Unattended-Upgrade | has 'APT::Periodic::Unattended-Upgrade "1";'; then passed+=(fixes); fi
  printf '%s\n' "${passed[@]}" >"$KEPT/done"
  photo >"$KEPT/after.list"
  packages >"$KEPT/packages.after"
  put applied "$(date +%s)"
  arm $(($(date +%s) + $(get delay))) || { go_back failed; exit 1; }
  put state waiting
  publish waiting
}

expire() { # by the timer, and at each start of the computer until you confirm
  load
  [ -d "$KEPT" ] || exit 0
  if [ "$(get state)" = applying ] && systemctl is-active --quiet arr-stack-protect.service && [ "$(($(date +%s) + 2))" -lt "$(get until)" ]; then exit 0; fi
  if [ "$(get state)" = applying ]; then systemctl stop arr-stack-protect.service 2>/dev/null; fi
  one_at_a_time
  [ -d "$KEPT" ] || exit 0
  case "$(get state)" in
    waiting) if [ "$(($(date +%s) + 2))" -ge "$(get until)" ]; then go_back expired; else publish waiting; fi ;;
    applying) go_back failed ;;
    undoing) go_back "$(get why)" ;;
    on) disarm; publish on ;;
  esac
  exit 0
}

load() {
  PROJECT="$(get project)" ACCOUNT="$(get account)" SPOKEN="$(get spoken)"
}

# ---- What you type ----

list_changes() {
  local ports open doors exceptions missing one
  ports="$(ssh_ports | paste -sd ' ' -)"
  open="$(torrent_doors | sed 's#"\([0-9]*\)/.*#\1#')"
  exceptions="$(ssh_exceptions)"
  missing="$(for one in ufw ${ports:+fail2ban} unattended-upgrades; do dpkg-query -W -f '${db:Status-Status}' "$one" 2>/dev/null | has installed || printf ' %s' "$one"; done)"
  say "
Voici ce qui va changer :" "
Here is what will change:"
  if [ -n "$ports" ]; then
    say "  - SSH (port $ports) n'accepte plus que les clés. Cinq mauvais essais : dix minutes dehors." \
      "  - SSH (port $ports) only accepts keys. Five wrong tries: ten minutes outside."
    if [ "$exceptions" != 0 ]; then
      say "    Attention : $exceptions exception(s) « Match » de tes réglages SSH acceptent encore un mot de passe. Je n'y touche pas." \
        "    Careful: $exceptions \"Match\" exception(s) of your SSH settings still accept a password. I leave them alone."
    fi
  else
    say "  - Pas de serveur SSH ici : cette partie est sautée." "  - No SSH server here: this part is skipped."
  fi
  case "${ports:+ssh}${open:+open}" in
    sshopen) doors="$(say ", sauf SSH et le port des téléchargements ($open)" ", except SSH and the port of the downloads ($open)")" ;;
    ssh) doors="$(say ", sauf SSH" ", except SSH")" ;;
    open) doors="$(say ", sauf le port des téléchargements ($open)" ", except the port of the downloads ($open)")" ;;
    *) doors="" ;;
  esac
  say "  - Un pare-feu garde l'ordinateur et les applications. Ta maison entre partout, comme avant.
    Depuis Internet, rien n'entre$doors.
    Si tu ouvres une application depuis Internet, elle ne répondra plus : passe par un tunnel." \
    "  - A firewall guards the computer and the apps. Your home gets in everywhere, as before.
    From the internet, nothing gets in$doors.
    If you open an app from the internet, it will no longer answer: use a tunnel."
  if [ -n "$SEEN_FROM" ] && ! at_home "$SEEN_FROM"; then
    say "    Attention : ta connexion vient d'Internet ($SEEN_FROM). Depuis là-bas, les applications ne répondront plus." \
      "    Careful: your connection comes from the internet ($SEEN_FROM). From there, the apps will no longer answer."
  fi
  say "  - Les correctifs de sécurité s'installent chaque jour." "  - Security fixes are installed every day."
  [ -z "$missing" ] || say "  - Ces programmes sont ajoutés :$missing." "  - These programs are added:$missing."
  printf '\n'
}

settled() { # until the way back is over
  say "... Je remets tout comme avant" "... Putting everything back to before"
  while [ "$(get state)" = undoing ]; do sleep 1; done
}

follow() { # the work goes on without us: this only shows it
  local shown="" now fr en state minutes
  while :; do
    state="$(get state)"
    now="$(sed -n 's/^TASK \[hardening : \([A-Za-z]*\) |.*/\1/p' "$KEPT/log" 2>/dev/null | tail -n 1)"
    case "$now" in SSH | Bans) ssh_there || now="" ;; esac  # skipped
    if [ -n "$now" ] && [ "$now" != "$shown" ] && [ "$state" = applying ]; then
      case "$now" in
        Look) fr="Je regarde l'ordinateur" en="Looking at the computer" ;;
        Packages) fr="J'ajoute les programmes" en="Adding the programs" ;;
        SSH) fr="SSH par clé" en="SSH with a key" ;;
        Firewall) fr="Pare-feu" en="Firewall" ;;
        Docker) fr="Les applications derrière lui" en="The apps behind it" ;;
        Bans) fr="Ceux qui insistent" en="Those who keep trying" ;;
        *) fr="Correctifs de sécurité" en="Security fixes" ;;
      esac
      say "... $fr" "... $en"
      shown="$now"
    fi
    case "$state" in
      applying) systemctl is-active --quiet arr-stack-protect.service || [ "$(get state)" != applying ] || return 2 ;;
      waiting) break ;;
      undoing) settled; return 1 ;;
      *) return 1 ;;
    esac
    sleep 0.5
  done
  minutes=$(($(get delay) / 60))
  if ssh_there; then
    say "
En place. Maintenant, confirme que tu peux encore entrer. Tu as $minutes minutes.

  1. Garde ce terminal ouvert.
  2. Sur TON ordinateur, ouvre un NOUVEAU terminal :
       $(connect_line)
  3. Dans ce nouveau terminal :
       cd \"$PROJECT\" && ./install.sh --protect --confirm

Tu n'y arrives pas ? Ne fais rien : tout revient comme avant, même si l'ordinateur redémarre." \
      "
In place. Now confirm that you can still get in. You have $minutes minutes.

  1. Keep this terminal open.
  2. On YOUR computer, open a NEW terminal:
       $(connect_line)
  3. In that new terminal:
       cd \"$PROJECT\" && ./install.sh --protect --confirm

It does not work? Do nothing: everything goes back to before, even if the computer restarts."
  else
    say "
En place. Ouvre une application depuis un autre appareil de la maison. Elle répond ? Tu as $minutes minutes pour confirmer :
  cd \"$PROJECT\" && ./install.sh --protect --confirm
Sinon, ne fais rien : tout revient comme avant." \
      "
In place. Open an app from another device at home. Does it answer? You have $minutes minutes to confirm:
  cd \"$PROJECT\" && ./install.sh --protect --confirm
If not, do nothing: everything goes back to before."
  fi
  [ -t 1 ] && ssh_there || return 0
  while [ "$(get state)" = waiting ]; do sleep 1; done
  if [ "$(get state)" = undoing ]; then settled; fi
  if [ "$(get state)" = on ]; then
    say "
[ok] Confirmé. Ton serveur est protégé." "
[ok] Confirmed. Your server is protected."
  else
    say "
Personne n'a confirmé : tout est revenu comme avant." "
Nobody confirmed: everything is back to before."
  fi
}

start() {
  local count
  preflight
  case "$(get state)" in
    waiting) die "C'est déjà en place, et ça attend ta confirmation. Depuis une NOUVELLE connexion :
  cd \"$PROJECT\" && ./install.sh --protect --confirm" "It is already in place, and waits for you to confirm. From a NEW connection:
  cd \"$PROJECT\" && ./install.sh --protect --confirm" ;;
    applying | undoing) die "C'est déjà en cours. Attends une minute." "It is already running. Wait a minute." ;;
  esac
  one_at_a_time 5
  say "Je prépare Ansible, dans un conteneur..." "Preparing Ansible, in a container..."
  "$PROJECT/scripts/ansible.sh" --prepare ||
    die "Ansible n'a pas pu être téléchargé. Vérifie ta connexion Internet. Rien n'a été changé." "Ansible could not be downloaded. Check your internet connection. Nothing was changed."
  if [ "$(get state)" = on ]; then
    "$PROJECT/scripts/ansible.sh" --check -e "$(chosen)" >"$KEPT/check" 2>&1 </dev/null
    count="$(changed_count "$KEPT/check")"
    if [ "$count" = 0 ]; then
      say "[ok] Déjà en place. Rien à changer." "[ok] Already in place. Nothing to change."
      put project "$PROJECT"
      publish on
      return 0
    fi
    say "Certains réglages ont changé depuis. Je les remets en place." "Some settings have changed since. I put them back in place."
  fi
  if ssh_there; then prove_key; fi
  list_changes
  if [ "$(get state)" = on ]; then # there is only one copy of the files: the one from before the first time
    say "Attention : cette fois aussi, il faudra confirmer dans les $((DELAY / 60)) minutes. Sinon, tout revient comme avant la PREMIÈRE protection : ton serveur n'en aura plus aucune.
" "Careful: this time too, you will have to confirm within $((DELAY / 60)) minutes. If not, everything goes back to before the FIRST protection: your server will have none left.
"
  fi
  agree "D'accord ?" "Do you agree?" || die "Rien n'a été changé." "Nothing was changed."

  mkdir -p "$KEPT" "$LIB" || exit 1
  chmod 700 "$KEPT"
  if ! { put project "$PROJECT" && put account "$ACCOUNT" && put spoken "$SPOKEN" && put delay "$DELAY" && put chosen "$(chosen)" && put key "${KEY_SEEN:-0}" && put from "$SEEN_FROM"; }; then
    die "Impossible d'écrire sur le disque. Rien n'a été changé." "The disk cannot be written. Nothing was changed."
  fi
  rm -f "$KEPT/log"
  save_before || die "Les réglages actuels n'ont pas pu être copiés. Rien n'a été changé." "The current settings could not be copied. Nothing was changed."
  install -m 755 "${BASH_SOURCE[0]}" "$LIB/protect.sh"
  put state applying
  arm $(($(date +%s) + LONGEST)) || { go_back failed; die "Le retour en arrière n'a pas pu être préparé. Rien n'a été changé." "The way back could not be prepared. Nothing was changed."; }
  say "[ok] Réglages actuels copiés, retour en arrière prêt." "[ok] Current settings copied, way back ready."
  flock -u 9
  systemd-run --quiet --collect --unit=arr-stack-protect "$LIB/protect.sh" apply || { go_back failed; die "Rien n'a été changé." "Nothing was changed."; }
  follow
  case "$?" in
    0) return 0 ;;
    2) # it stopped without a word
      one_at_a_time
      [ "$(get state)" != applying ] || go_back failed
      ;;
  esac
  die "Ça n'a pas marché. Tout est revenu comme avant. Le détail est dans /var/log/arr-stack-protect.log" \
    "It did not work. Everything is back to before. The details are in /var/log/arr-stack-protect.log"
}

confirm() {
  local here
  one_at_a_time 5
  case "$(get state)" in
    waiting) ;;
    on) say "C'est déjà confirmé." "It is already confirmed."; return 0 ;;
    applying) die "Attends la fin de l'installation, puis confirme." "Wait until it is in place, then confirm." ;;
    *) die "Il n'y a rien à confirmer. Si le délai est passé, tout est revenu comme avant." "There is nothing to confirm. If the time has run out, everything is back to before." ;;
  esac
  if ssh_there; then
    here="$(this_connection)"
    if [ -z "$here" ] || ! ACCOUNT="$(get account)" keys_seen "$(get applied)" | has "$here"; then
      die "Cette connexion n'est pas la preuve : elle doit être NOUVELLE, avec ta clé. Sur TON ordinateur, ouvre un autre terminal :
  $(connect_line '-o ControlPath=none ')
Puis relance cette commande dedans." \
        "This connection is not the proof: it must be a NEW one, with your key. On YOUR computer, open another terminal:
  $(connect_line '-o ControlPath=none ')
Then run this command again in it."
    fi
  fi
  put state on
  put until 0
  disarm
  publish on
  say "[ok] Confirmé. Ton serveur est protégé.
Pour revenir en arrière un jour : ./install.sh --protect --undo
Si ce dossier n'est plus là : sudo $LIB/protect.sh undo" "[ok] Confirmed. Your server is protected.
To go back one day: ./install.sh --protect --undo
If this folder is gone: sudo $LIB/protect.sh undo"
}

undo() {
  local state
  state="$(get state)"
  [ -n "$state" ] || die "La protection n'est pas en place." "The protection is not in place."
  agree "Tout remettre comme avant ? SSH acceptera à nouveau les mots de passe, si c'était le cas." \
    "Put everything back to before? SSH will accept passwords again, if it did." || exit 1
  if [ "$state" = applying ]; then systemctl stop arr-stack-protect.service 2>/dev/null; fi
  one_at_a_time
  [ -d "$KEPT" ] || return 0
  put state undoing
  put why asked
  arm $(($(date +%s) + 300))  # finishes the work if we are cut
  go_back asked
  say "[ok] Tout est revenu comme avant." "[ok] Everything is back to before."
  if [ "${#CHANGED_SINCE[@]}" -gt 0 ]; then
    say "Tu avais modifié ces fichiers depuis. J'y ai seulement retiré mes lignes :" "You had changed these files since. I only took my own lines out:"
    printf '  %s\n' "${CHANGED_SINCE[@]}"
  fi
}

[ "$(id -u)" = 0 ] || { echo "Use ./install.sh --protect" >&2; exit 2; }
command="${1:-}"
[ $# -eq 0 ] || shift
while [ $# -gt 0 ]; do
  case "$1" in
    --project) PROJECT="$2"; shift ;;
    --account) ACCOUNT="$2"; shift ;;
    --lang) SPOKEN="$2"; shift ;;
    --delay) DELAY="$2"; shift ;;
    --yes) YES=1 ;;
    *) exit 2 ;;
  esac
  shift
done
CHANGED_SINCE=()
if [ -z "$PROJECT" ]; then load; fi  # the copy, started by hand
case "$command" in
  start | confirm | undo | apply | expire) "$command" ;;
  test-key)
    ssh_there || die "Pas de serveur SSH ici : pas besoin de clé." "No SSH server here: no key is needed."
    prove_key
    publish "$(get state || echo off)"
    ;;
  *) exit 2 ;;
esac
