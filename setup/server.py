"""Installation assistant: a small web page that asks the questions.

It runs in a throwaway container without any access to Docker. When it needs
something done on the machine (create a folder, start the stack), it writes one
word in /run/setup and install.sh, which only knows a fixed list of words, does
it. What you type is never turned into a command.
"""

import hmac
import http.server
import json
import mimetypes
import os
import re
import secrets
import socket
import sys
import threading
import time
import traceback
import urllib.parse

from stack import ApiError, Stack, StepError, bazarr_conf, qbittorrent_conf

RUN = "/run/setup"
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
PORTS = {
    "seerr": 5055,
    "jellyfin": 8096,
    "prowlarr": 9696,
    "radarr": 7878,
    "sonarr": 8989,
    "bazarr": 6767,
    "qbittorrent": 8080,
    "torrent": 6881,
}
KEYS = ("radarr", "sonarr", "prowlarr", "recyclarr")
COUNTRIES = (
    "Switzerland", "Netherlands", "France", "Belgium", "Germany", "Sweden",
    "Spain", "Italy", "United Kingdom", "Canada", "United States",
)
STEPS = (
    ("files", "Préparer les dossiers", "Prepare the folders"),
    ("pull", "Télécharger les applications", "Download the apps"),
    ("up", "Démarrer", "Start"),
    ("qbittorrent", "qBittorrent : téléchargements", "qBittorrent: downloads"),
    ("radarr", "Radarr : films", "Radarr: movies"),
    ("sonarr", "Sonarr : séries", "Sonarr: shows"),
    ("recyclarr", "Recyclarr : qualité d'image", "Recyclarr: picture quality"),
    ("prowlarr", "Prowlarr : recherche", "Prowlarr: search"),
    ("bazarr", "Bazarr : sous-titres", "Bazarr: subtitles"),
    ("jellyfin", "Jellyfin : lecteur", "Jellyfin: player"),
    ("seerr", "Seerr : demandes", "Seerr: requests"),
    ("check", "Vérifier toutes les liaisons", "Check every connection"),
)


def read(name, default=""):
    try:
        with open(os.path.join(RUN, name), encoding="utf-8") as handle:
            return handle.read()
    except FileNotFoundError:
        return default


def write(name, text):
    """Writes in one go, readable by the owner only."""
    path = os.path.join(RUN, name)
    descriptor = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(path + ".tmp", path)


def parse_env(text):
    values = {}
    for line in text.splitlines():
        match = re.match(r"([A-Z][A-Z0-9_]*)=(.*)$", line)
        if match:
            value = match.group(2).strip()
            if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            values[match.group(1)] = value
    return values


class Invalid(Exception):
    def __init__(self, field, fr, en):
        super().__init__(en)
        self.field, self.fr, self.en = field, fr, en


def wireguard_key(text):
    """Accepts the key alone, or the whole file given by ProtonVPN."""
    match = re.search(r"^\s*PrivateKey\s*=\s*(\S+)", text, re.M)
    key = (match.group(1) if match else text).strip()
    return key if re.fullmatch(r"[A-Za-z0-9+/]{43}=", key) else ""


def validate_path(path):
    path = path.strip()
    if len(path) > 1:
        path = path.rstrip("/")
    if not path.startswith("/") or path == "/":
        raise Invalid(
            "data_dir",
            "Donne le chemin complet du dossier, il commence par /.",
            "Enter the full path of the folder, it starts with /.",
        )
    if len(path) > 400 or re.search(r"[\x00-\x1f:'\"$`\\]", path) or ".." in path.split("/"):
        raise Invalid(
            "data_dir",
            "Ce chemin contient un caractère que Docker n'accepte pas.",
            "This path has a character that Docker does not accept.",
        )
    return path


def validate(raw, saved_key=""):
    """Turns what the page sent into safe settings, or explains the problem."""
    get = lambda name: str(raw.get(name, ""))
    answers = {}
    for name, allowed in (
        ("lang", ("fr", "en")),
        ("audio", ("french", "original")),
        ("quality", ("1080p", "4k")),
    ):
        answers[name] = get(name)
        if answers[name] not in allowed:
            raise Invalid(name, "Choisis une réponse.", "Pick an answer.")
    answers["data_dir"] = validate_path(get("data_dir"))
    answers["username"] = get("username").strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{2,31}", answers["username"]):
        raise Invalid(
            "username",
            "Entre 3 et 32 caractères : lettres sans accent, chiffres, point, tiret.",
            "3 to 32 characters: plain letters, digits, dot, hyphen.",
        )
    answers["password"] = get("password")
    password = answers["password"]
    if not 8 <= len(password) <= 128:
        raise Invalid(
            "password", "Il faut au moins 8 caractères.", "Use at least 8 characters."
        )
    if not (password.isascii() and password.isprintable()):
        # Radarr and Sonarr cannot sign in to qBittorrent with an accent.
        raise Invalid(
            "password",
            "Pas d'accent ni d'emoji : Radarr ne les transmet pas correctement.",
            "No accent or emoji: Radarr does not pass them on correctly.",
        )
    answers["vpn"] = raw.get("vpn") in (True, "yes", "true")
    answers["vpn_key"], answers["vpn_country"] = "", COUNTRIES[0]
    if answers["vpn"]:
        typed = get("vpn_key")
        answers["vpn_key"] = wireguard_key(typed) if typed.strip() else saved_key
        if not answers["vpn_key"]:
            raise Invalid(
                "vpn_key",
                "Clé introuvable. Colle le fichier WireGuard entier, ou sa ligne PrivateKey.",
                "No key found. Paste the whole WireGuard file, or its PrivateKey line.",
            )
        answers["vpn_country"] = get("vpn_country") or COUNTRIES[0]
        if answers["vpn_country"] not in COUNTRIES:
            raise Invalid("vpn_country", "Pays inconnu.", "Unknown country.")
    return answers


def render_env(answers, host, keys, current):
    """Content of the .env file. The password is not in it, on purpose."""
    files = ["docker-compose.yml"]
    if answers["vpn"]:
        files.append("docker-compose.vpn.yml")
    if host.get("GPU") == "1":
        files.append("docker-compose.gpu.yml")
    values = {
        "COMPOSE_FILE": ":".join(files),
        "PUID": host["PUID"],
        "PGID": host["PGID"],
        "TZ": host["TZ"],
        "DATA_DIR": answers["data_dir"],
    }
    for name in PORTS:
        values[f"{name.upper()}_PORT"] = host[f"{name.upper()}_PORT"]
    for name in KEYS:
        values[f"{name.upper()}_API_KEY"] = keys[name]
    if answers["vpn"]:
        values["WIREGUARD_PRIVATE_KEY"] = answers["vpn_key"]
        values["VPN_COUNTRY"] = answers["vpn_country"]
    elif current.get("WIREGUARD_PRIVATE_KEY"):
        # Turning the VPN off keeps its key, to turn it on again later.
        values["WIREGUARD_PRIVATE_KEY"] = current["WIREGUARD_PRIVATE_KEY"]
        values["VPN_COUNTRY"] = current.get("VPN_COUNTRY", COUNTRIES[0])
    values.update(
        SETUP_LANG=answers["lang"],
        SETUP_AUDIO=answers["audio"],
        SETUP_QUALITY=answers["quality"],
        SETUP_USERNAME=answers["username"],
    )
    extra = {k: v for k, v in current.items() if k not in values}
    lines = [
        "# Written by ./install.sh. Holds private keys: never share this file.",
        "# To change something, run ./install.sh again: it keeps your data.",
    ]
    lines += [f"{name}='{value}'" for name, value in values.items()]
    if extra:
        lines += ["", "# Your own settings"]
        lines += [f"{name}='{value}'" for name, value in extra.items()]
    return "\n".join(lines) + "\n"


class Assistant:
    def __init__(self):
        self.lock = threading.Lock()
        self.host = parse_env(read("host.env"))
        self.current = parse_env(read("current.env"))
        self.phase, self.error, self.warnings = "questions", None, []
        self.steps = [
            {"id": key, "fr": fr, "en": en, "status": "waiting", "note": ""}
            for key, fr, en in STEPS
        ]
        # Bazarr has no variable for its key: it is read from its settings, or
        # written there before the first start.
        self.bazarr_key = self.host.get("BAZARR_KEY") or secrets.token_hex(16)

    # ---- Requests to install.sh ----

    def ask_host(self, word, argument="", timeout=60, watch=None):
        """Asks install.sh to run one of its known actions."""
        for name in (f"{word}.rc", f"{word}.log"):
            try:
                os.remove(os.path.join(RUN, name))
            except FileNotFoundError:
                pass
        write("argument", argument)
        write("request", word)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            code = read(f"{word}.rc").strip()
            if code:
                return int(code), read(f"{word}.log").strip()
            if watch:
                watch()
            if not self.host_alive():
                raise StepError(
                    "La fenêtre du terminal a été fermée. Relance ./install.sh.",
                    "The terminal window was closed. Run ./install.sh again.",
                )
            time.sleep(0.3)
        raise StepError(
            "L'action a pris trop de temps. Regarde le terminal.",
            "This took too long. Look at the terminal.",
        )

    @staticmethod
    def host_alive():
        try:
            return time.time() - os.stat(os.path.join(RUN, "alive")).st_mtime < 20
        except FileNotFoundError:
            return False

    def check_folder(self, path):
        path = validate_path(path)
        with self.lock:
            code, out = self.ask_host("folder", path)
        if code:
            raise Invalid(
                "data_dir",
                "Je ne peux pas écrire à cet endroit avec ton compte. Choisis un autre"
                " dossier, ou rends-toi propriétaire de celui-ci.",
                "Your account cannot write there. Pick another folder, or make yourself"
                " the owner of this one.",
            )
        free, total = (int(value) for value in out.split()[:2])
        return {"path": path, "free_kb": free, "total_kb": total}

    # ---- What the page shows ----

    def describe(self):
        disks = []
        for line in read("disks.tsv").splitlines():
            path, free, total = line.split("\t")
            disks.append({"path": path, "free_kb": int(free), "total_kb": int(total)})
        saved = self.current
        return {
            "phase": self.phase,
            "steps": self.steps,
            "error": self.error,
            "warnings": self.warnings,
            "host_alive": self.host_alive(),
            "disks": disks,
            "countries": COUNTRIES,
            "ports": {name: self.port(name) for name in PORTS},
            "lan_ip": self.host.get("LAN_IP", ""),
            "moved_ports": self.host.get("MOVED_PORTS", "").split(),
            "gpu": self.host.get("GPU") == "1",
            "again": bool(saved.get("SETUP_USERNAME")),
            "saved": {
                "lang": saved.get("SETUP_LANG", ""),
                "audio": saved.get("SETUP_AUDIO", ""),
                "quality": saved.get("SETUP_QUALITY", ""),
                "username": saved.get("SETUP_USERNAME", ""),
                "data_dir": saved.get("DATA_DIR", ""),
                "vpn": "vpn" in saved.get("COMPOSE_FILE", ""),
                "vpn_country": saved.get("VPN_COUNTRY", ""),
                "vpn_key_known": bool(saved.get("WIREGUARD_PRIVATE_KEY")),
            },
        }

    def port(self, name):
        return int(self.host.get(f"{name.upper()}_PORT", PORTS[name]))

    # ---- Installation ----

    def start(self, raw):
        answers = validate(raw, self.current.get("WIREGUARD_PRIVATE_KEY", ""))
        with self.lock:
            if self.phase in ("installing", "done"):
                return
            self.phase, self.error, self.warnings = "installing", None, []
            for step in self.steps:
                step.update(status="waiting", note="")
        threading.Thread(target=self.install, args=(answers,), daemon=True).start()

    def note(self, step, fr, en):
        step["note"] = {"fr": fr, "en": en}

    def tell_terminal(self, answers, step, sign):
        line = f"{sign} {step[answers['lang']]}\n"
        with open(os.path.join(RUN, "progress"), "a", encoding="utf-8") as handle:
            handle.write(line)

    def install(self, answers):
        step = self.steps[0]
        try:
            keys = {
                name: self.current.get(f"{name.upper()}_API_KEY") or secrets.token_hex(16)
                for name in KEYS
            }
            env = render_env(answers, self.host, keys, self.current)
            self.current = parse_env(env)
            keys["bazarr"] = self.bazarr_key
            ports = {name: self.port(name) for name in PORTS}
            stack = Stack(answers, keys, ports, self.host.get("LAN_IP", ""))
            for step in self.steps:
                step["status"] = "running"
                self.run_step(step, stack, answers, env)
                step["status"] = "done"
                self.tell_terminal(answers, step, "[ok]")
            self.phase = "done"
            write("result", "done")
        except (StepError, Invalid) as error:
            self.fail(step, answers, error.fr, error.en, getattr(error, "detail", ""))
        except Exception as error:  # the page must always say what happened
            # Only our own frames and the message: never the answers.
            traceback.print_exc()
            self.fail(
                step,
                answers,
                "Cette étape a échoué. Tu peux réessayer sans risque.",
                "This step failed. You can safely try again.",
                f"{type(error).__name__}: {error}",
            )

    def fail(self, step, answers, fr, en, detail):
        secret = answers["password"]
        step["status"] = "failed"
        self.error = {
            "step": step["id"], "fr": fr, "en": en,
            "detail": detail.replace(secret, "***")[:1200],
        }
        self.tell_terminal(answers, step, "[!!]")
        self.phase = "failed"
        write("result", "failed\n" + self.error[answers["lang"]] + "\n" + self.error["detail"])

    def host_step(self, word, fr, en, timeout, watch=None):
        code, log = self.ask_host(word, timeout=timeout, watch=watch)
        if code:
            raise StepError(fr, en, log[-1200:])
        return log

    def run_step(self, step, stack, answers, env):
        name = step["id"]
        if name == "files":
            write("env.new", env)
            write(
                "qBittorrent.conf",
                qbittorrent_conf(
                    answers["username"],
                    answers["password"],
                    self.port("qbittorrent"),
                    self.port("torrent"),
                ),
            )
            write("bazarr.yaml", bazarr_conf(stack.keys["bazarr"]))
            self.host_step(
                "files",
                "Impossible de créer les dossiers.",
                "The folders could not be created.",
                60,
            )
        elif name == "pull":

            def watch():
                done, _, total = read("pull.progress", "0/0").strip().partition("/")
                if total not in ("", "0"):
                    self.note(step, f"{done} sur {total}", f"{done} of {total}")

            self.host_step(
                "pull",
                "Le téléchargement a échoué. Vérifie la connexion à Internet et réessaie.",
                "The download failed. Check the internet connection and try again.",
                3600,
                watch,
            )
            watch()
        elif name == "up":
            hint = ("", "")
            if answers["vpn"]:
                hint = (
                    " Le VPN a peut-être refusé la clé.",
                    " The VPN may have refused the key.",
                )
            self.host_step(
                "up",
                "Les applications n'ont pas démarré." + hint[0],
                "The apps did not start." + hint[1],
                600,
            )
        elif name == "recyclarr":
            self.host_step(
                "recyclarr",
                "Les réglages de qualité n'ont pas pu être appliqués.",
                "The quality settings could not be applied.",
                300,
            )
            stack.setup_language()
        elif name == "jellyfin":
            stack.setup_jellyfin()
            if self.host.get("GPU") == "1":
                _, vainfo = self.ask_host("vainfo", timeout=60)
                if stack.setup_transcoding(vainfo):
                    self.note(
                        step,
                        "conversion vidéo par la puce graphique",
                        "video conversion on the graphics chip",
                    )
        elif name == "check":
            self.warnings = stack.check()
            if self.warnings:
                raise StepError(
                    "Une liaison ne répond pas encore. Attends une minute et réessaie.",
                    "A connection does not answer yet. Wait a minute and try again.",
                    ", ".join(self.warnings),
                )
        else:
            getattr(stack, f"setup_{name}")()


class Handler(http.server.BaseHTTPRequestHandler):
    server_version, sys_version = "arr-setup", ""
    protocol_version = "HTTP/1.1"
    assistant = None
    link_token = ""  # in the link, works once
    cli_token = ""  # for install.sh in terminal mode
    sessions = set()
    allowed_hosts = set()

    def log_message(self, *args):
        """Silent: the link contains the token."""

    def reply(self, status, body=b"", kind="application/json", headers=()):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self';"
            " img-src 'self' data:; connect-src 'self'; base-uri 'none';"
            " form-action 'none'; frame-ancestors 'none'",
        )
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def session(self):
        for part in self.headers.get("Cookie", "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "arr_setup" and value in self.sessions:
                return True
        given = self.headers.get("Authorization", "")
        return hmac.compare_digest(given.encode(), f"Bearer {self.cli_token}".encode())

    def trusted_host(self):
        """Refuses other names pointing here (DNS rebinding)."""
        return self.headers.get("Host", "") in self.allowed_hosts

    def do_GET(self):
        if not self.trusted_host():
            return self.reply(403, {"error": "host"})
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/" and url.query:
            return self.open_link(url.query)
        if not self.session():
            return self.page("locked.html", 403)
        if url.path == "/api/state":
            return self.reply(200, self.assistant.describe())
        return self.page("index.html" if url.path == "/" else url.path[1:])

    def open_link(self, query):
        given = urllib.parse.parse_qs(query).get("token", [""])[0]
        # The same browser may open the link twice.
        if self.session():
            return self.reply(303, headers=[("Location", "/")])
        with self.assistant.lock:
            token = Handler.link_token
            if not token or not hmac.compare_digest(given.encode(), token.encode()):
                return self.page("locked.html", 403)
            Handler.link_token = ""
            session = secrets.token_urlsafe(32)
            self.sessions.add(session)
        cookie = f"arr_setup={session}; HttpOnly; SameSite=Strict; Path=/"
        return self.reply(303, headers=[("Location", "/"), ("Set-Cookie", cookie)])

    def page(self, name, status=200):
        if not re.fullmatch(r"[a-z0-9-]+\.(html|css|js|woff2|svg)", name):
            return self.reply(404, {"error": "not found"})
        try:
            with open(os.path.join(WEB, name), "rb") as handle:
                body = handle.read()
        except FileNotFoundError:
            return self.reply(404, {"error": "not found"})
        kind = mimetypes.guess_type(name)[0] or "font/woff2"
        if kind.startswith("text/"):
            kind += "; charset=utf-8"
        return self.reply(status, body, kind)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > 64000:
            self.close_connection = True
            return self.reply(413, {"error": "too big"})
        body = self.rfile.read(length)
        origin = self.headers.get("Origin")
        if not self.trusted_host() or not self.session():
            return self.reply(403, {"error": "session"})
        if origin is not None and urllib.parse.urlsplit(origin).netloc != self.headers["Host"]:
            return self.reply(403, {"error": "origin"})
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self.reply(415, {"error": "json only"})
        try:
            data = json.loads(body or b"{}")
            if not isinstance(data, dict):
                raise ValueError
            if self.path == "/api/folder":
                return self.reply(200, self.assistant.check_folder(str(data.get("path", ""))))
            if self.path == "/api/install":
                self.assistant.start(data)
                return self.reply(202, {"ok": True})
            if self.path == "/api/seen":
                if self.assistant.phase == "done":
                    write("seen", "yes")
                return self.reply(200, {"ok": True})
        except Invalid as error:
            return self.reply(422, {"field": error.field, "fr": error.fr, "en": error.en})
        except StepError as error:
            return self.reply(503, {"field": "", "fr": error.fr, "en": error.en})
        except (ValueError, ApiError):
            return self.reply(400, {"error": "bad request"})
        return self.reply(404, {"error": "not found"})


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    address_family = socket.AF_INET


def main():
    Handler.assistant = Assistant()
    Handler.link_token = read("link_token").strip()
    Handler.cli_token = read("cli_token").strip()
    if not Handler.link_token or not Handler.cli_token:
        sys.exit("missing token: start me with ./install.sh")
    Handler.allowed_hosts = set(Handler.assistant.host["WEB_HOSTS"].split())
    Handler.allowed_hosts.add("127.0.0.1:8000")
    server = Server(("0.0.0.0", 8000), Handler)
    write("ready", "yes")
    server.serve_forever()


if __name__ == "__main__":
    main()
