"""Installation assistant: a small web page that asks the questions.

It runs in a throwaway container without any access to Docker. When it needs
something done on the machine (create a folder, start the stack), it writes one
word in /run/setup and install.sh, which only knows a fixed list of words, does
it. What you type is never turned into a command.
"""

import hmac
import os
import re
import secrets
import sys
import threading
import time
import traceback
import urllib.parse

import folders
import guide
import links
import pages
import tools
from folders import Invalid
from monitoring import FILE as MONITORING
from stack import ApiError, StepError, bazarr_conf, parse_env, qbittorrent_conf

RUN = "/run/setup"
PORTS = {
    "seerr": 5055,
    "jellyfin": 8096,
    "prowlarr": 9696,
    "radarr": 7878,
    "sonarr": 8989,
    "bazarr": 6767,
    "qbittorrent": 8080,
    "torrent": 6881,
    "dashboard": 8090,
    # Options. Their ports are chosen now, so that adding one later is simple.
    "lire": 8160,
    "kavita": 5000,
    "audiobookshelf": 13378,
    "lidarr": 8686,
    "navidrome": 4533,
    "portainer": 9000,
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
    ("extras", "Outils en plus", "Extra tools"),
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


def wireguard_key(text):
    """Accepts the key alone, or the whole file given by ProtonVPN."""
    match = re.search(r"^\s*PrivateKey\s*=\s*(\S+)", text, re.M)
    key = (match.group(1) if match else text).strip()
    return key if re.fullmatch(r"[A-Za-z0-9+/]{43}=", key) else ""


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
    try:
        answers["tools"] = tools.chosen(raw.get("tools", tools.INCLUDED))
    except ValueError:
        raise Invalid("tools", "Outil inconnu.", "Unknown tool.") from None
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
    elif raw.get("vpn_ack") not in (True, "yes", "true"):
        raise Invalid(
            "vpn_ack",
            "Coche la case pour continuer sans VPN.",
            "Tick the box to go on without a VPN.",
        )
    return answers


def render_env(answers, host, keys, current):
    """Content of the .env file. The password is not in it, on purpose."""
    files = ["docker-compose.yml"]
    if answers["vpn"]:
        files.append("docker-compose.vpn.yml")
    if host.get("GPU") == "1":
        files.append("docker-compose.gpu.yml")
    layout = answers["layout"]
    if layout["SETUP_FOLDERS"] == "separate":
        files.append("docker-compose.folders.yml")
    if MONITORING in current.get("COMPOSE_FILE", "").split(":"):
        files.append(MONITORING)  # an option of the dashboard, kept as it is
    values = {
        "COMPOSE_FILE": ":".join(files),
        # Extra tools come last, in their own step: a problem with one of them
        # must not stop the installation.
        "COMPOSE_PROFILES": ",".join(
            name for name in tools.TOOLS
            if name in tools.chosen(current.get("COMPOSE_PROFILES", ())) or (name in answers["tools"] and name in tools.INCLUDED)
        ),
        "PUID": host["PUID"],
        "PGID": host["PGID"],
        "TZ": host["TZ"],
        **layout,
    }
    for name in PORTS:
        values[f"{name.upper()}_PORT"] = host[f"{name.upper()}_PORT"]
    for name in KEYS:
        values[f"{name.upper()}_API_KEY"] = keys[name]
    # For the dashboard only.
    values["BAZARR_API_KEY"] = keys.get("bazarr", "")
    # Options: made once, kept for ever, used only when they are turned on.
    for name in ("LIDARR_API_KEY", "LIRE_PASSWORD", "LIRE_SECRET", "PORTAINER_TOKEN"):
        values[name] = current.get(name) or secrets.token_hex(16)
    values["LAN_IP"] = host.get("LAN_IP", "")
    values["PROJECT_DIR"] = host.get("ROOT", "")
    values["DOCKER_SOCK"] = host.get("DOCKER_SOCK", "")
    values["DOCKER_GID"] = host.get("DOCKER_GID", "")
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
        self.steps = self.plan(tools.INCLUDED)
        self.before = self.current.get("COMPOSE_PROFILES")
        # Bazarr has no variable for its key: it is read from its settings, or
        # written there before the first start.
        self.bazarr_key = self.host.get("BAZARR_KEY") or secrets.token_hex(16)
        # Folders of a finished installation. Pointing the apps elsewhere would
        # make the whole library disappear from them.
        self.locked = None
        if self.host.get("FOLDERS_LOCKED") == "1":
            self.locked = folders.saved_layout(self.current, self.host["LOCKED_DIR"])
        self.checked = {}  # what was typed: the layout decided
        # Guided mode: the lessons, their checks, and what was saved last time.
        self.saved_guide = guide.from_save(read("guide.saved"))
        self.job = None  # answers, environment, stack and folders of this run
        self.lessons, self.done, self.busy, self.problems = [], set(), "", []

    @staticmethod
    def plan(chosen):
        """The steps, without those of the apps that were left out."""
        return [
            {"id": key, "fr": fr, "en": en, "status": "waiting", "note": ""}
            for key, fr, en in STEPS
            if (key not in tools.TOOLS or key in chosen) and (key != "extras" or set(chosen) - set(tools.INCLUDED))
        ]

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

    def check_folders(self, raw):
        """Looks at the folders for real. Returns the layout and what to tell."""
        home, root = self.host.get("HOME", ""), self.host.get("ROOT", "")
        if self.locked:
            asked = str(raw.get("data_dir", "")).strip().rstrip("/")
            if raw.get("folders") == "manual" or asked not in ("", self.locked["DATA_DIR"]):
                raise Invalid(
                    "data_dir",
                    "Cette installation a déjà ses dossiers. Pour les déplacer, suis le guide"
                    " « Disque plein » du tableau de bord.",
                    "This installation already has its folders. To move them, follow the"
                    ' "Disk full" guide of the dashboard.',
                )
            if self.locked["SETUP_FOLDERS"] in ("auto", "legacy"):
                wanted = {"mode": "auto", "paths": [self.locked["DATA_DIR"]]}
            else:
                names = ("MOVIES_DIR", "SHOWS_DIR", "DOWNLOADS_DIR")
                wanted = {"mode": "manual", "paths": [self.locked[name] for name in names]}
        else:
            wanted = folders.parse(raw, home, root)
        key = (wanted["mode"], *wanted["paths"])
        if key not in self.checked:
            self.checked[key] = self.look_at(wanted, home, root)
        return self.checked[key]

    def look_at(self, wanted, home, root):
        with self.lock:
            code, out = self.ask_host("folders", "\n".join(wanted["paths"]))
        if code:
            raise StepError(
                "Impossible de vérifier les dossiers.", "The folders could not be checked.", out
            )
        found, links, old = [], False, False
        for line in out.splitlines():
            parts = line.split("\t")
            if parts[0] == "links":
                links = parts[1] == "yes"
            elif parts[0] == "old":
                old = True
            elif parts[0] in ("ok", "closed", "file"):
                found.append(parts)
        fields = ["data_dir"] if wanted["mode"] == "auto" else folders.FIELDS
        for field, facts in zip(fields, found):
            if facts[0] == "file":
                raise Invalid(
                    field,
                    "Ce chemin est un fichier, pas un dossier.",
                    "This path is a file, not a folder.",
                )
            if facts[0] == "closed":
                raise Invalid(
                    field,
                    "Ton compte ne peut pas écrire à cet endroit. Choisis un autre dossier, ou"
                    " rends-toi propriétaire de celui-ci.",
                    "Your account cannot write there. Pick another folder, or make yourself"
                    " the owner of this one.",
                )
        # Real paths from here on: a symbolic link means nothing inside a container.
        paths = [facts[1] for facts in found]
        if self.locked:
            layout = self.locked
        else:
            for field, path in zip(fields, paths):
                folders.validate_path(path, field, home, root)
            if wanted["mode"] == "manual":
                folders.refuse_nested(paths)
            layout = folders.layout(wanted["mode"], paths, links, home, root, old)
        return {
            "layout": layout,
            "free_kb": int(found[-1][2]),
            "hardlinks": layout["HARDLINKS"] == "yes",
            "filled": [path for path, facts in zip(paths, found) if facts[4] == "yes"],
        }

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
            "pulled": read("pulled").split(),
            "error": self.error,
            "warnings": self.warnings,
            "host_alive": self.host_alive(),
            "disks": disks,
            "countries": COUNTRIES,
            "ports": {name: self.port(name) for name in PORTS},
            "lan_ip": self.host.get("LAN_IP", ""),
            "moved_ports": self.host.get("MOVED_PORTS", "").split(),
            "gpu": self.host.get("GPU") == "1",
            "root": self.host.get("ROOT", ""),
            "locked": self.locked,
            "tools": tools.catalogue(),
            "resume": self.saved_guide,
            "guide": self.phase == "guided" and {
                "lessons": self.lessons,
                "done": [one["id"] for one in self.lessons if one["id"] in self.done],
                "busy": self.busy,
                "problems": self.problems,
                "vpn": self.job["answers"]["vpn"],
            },
            "again": bool(saved.get("SETUP_USERNAME")),
            "saved": {
                "lang": saved.get("SETUP_LANG", ""),
                "audio": saved.get("SETUP_AUDIO", ""),
                "quality": saved.get("SETUP_QUALITY", ""),
                "username": saved.get("SETUP_USERNAME", ""),
                "folders": saved.get("SETUP_FOLDERS", ""),
                "data_dir": saved.get("DATA_DIR", ""),
                "movies_dir": saved.get("MOVIES_DIR", ""),
                "shows_dir": saved.get("SHOWS_DIR", ""),
                "downloads_dir": saved.get("DOWNLOADS_DIR", ""),
                "vpn": "vpn" in saved.get("COMPOSE_FILE", ""),
                # An installation from before this setting had all of them.
                "tools": tools.chosen(saved.get("COMPOSE_PROFILES", tools.INCLUDED)),
                "vpn_country": saved.get("VPN_COUNTRY", ""),
                "vpn_key_known": bool(saved.get("WIREGUARD_PRIVATE_KEY")),
            },
        }

    def port(self, name):
        return int(self.host.get(f"{name.upper()}_PORT", PORTS[name]))

    # ---- Installation ----

    def prepare(self, raw):
        """Checks the answers, then gets ready to install with them."""
        answers = validate(raw, self.current.get("WIREGUARD_PRIVATE_KEY", ""))
        answers["layout"] = self.check_folders(raw)["layout"]
        keys = {
            name: self.current.get(f"{name.upper()}_API_KEY") or secrets.token_hex(16)
            for name in KEYS
        }
        keys["bazarr"] = self.bazarr_key
        env = render_env(answers, self.host, keys, self.current)
        self.current = parse_env(env)
        ports = {name: self.port(name) for name in PORTS}
        stack = guide.Checks(answers, keys, ports, self.host.get("LAN_IP", ""))
        # The folders may still change until a first installation is complete.
        stack.movable = not self.locked
        return {"answers": answers, "env": env, "stack": stack}

    def start(self, raw):
        if self.phase in ("installing", "done"):
            return
        job = self.prepare(raw)
        with self.lock:
            if self.phase in ("installing", "done"):
                return
            self.begin(job)

    def begin(self, job):
        self.job, self.error, self.warnings = job, None, []
        self.steps = self.plan(job["answers"]["tools"])
        self.phase = "installing"
        write("guide", "")  # nothing left to go on with later
        threading.Thread(target=self.install, args=(job,), daemon=True).start()

    def note(self, step, fr, en):
        step["note"] = {"fr": fr, "en": en}

    def tell_terminal(self, answers, step, sign):
        line = f"{sign} {step[answers['lang']]}\n"
        with open(os.path.join(RUN, "progress"), "a", encoding="utf-8") as handle:
            handle.write(line)

    def install(self, job):
        answers, step = job["answers"], self.steps[0]
        try:
            for step in self.steps:
                step["status"] = "running"
                self.run_step(step, job["stack"], answers, job["env"])
                step["status"] = "done"
                self.tell_terminal(answers, step, "[ok]")
            self.tidy_tools(answers)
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

    # ---- Tools in addition to the usual ones ----

    def tidy_tools(self, answers):
        """Second run: removes the tools that you unticked."""
        if set(tools.chosen(self.before or ())) - set(answers["tools"]):
            self.ask_host("options", " ".join(answers["tools"]), timeout=1800)

    def extras(self, step, answers):
        """Never fails the installation: what is missing can be added later."""
        code, log = self.ask_host("options", " ".join(answers["tools"]), timeout=1800)
        wrong = [] if not code else ["installation"]
        added = [name for name in answers["tools"] if name in tools.EXTRAS] if not code else []
        for name in added:
            self.note(step, tools.TOOLS[name].name, tools.TOOLS[name].name)
            try:
                links.connect(name, answers["username"], answers["password"], self.setting, self.lend)
            except Exception:  # any app, any reason: the rest works
                traceback.print_exc()
                wrong.append(tools.TOOLS[name].name)
        if wrong:
            self.warnings = [{
                "fr": f"Tout marche, sauf les outils en plus ({', '.join(wrong)}). Termine dans l'onglet Outils du tableau de bord.",
                "en": f"Everything works, except the extra tools ({', '.join(wrong)}). Finish in the Tools tab of the dashboard.",
            }]
            self.note(step, "à finir dans Outils", "to finish in Tools")

    def lend(self, app, username, hashed):
        code, said = self.ask_host("login", f"{username}\n{hashed}")
        if code:
            raise StepError(f"{app} n'a pas pris ton mot de passe.", f"{app} did not take your password.", said)

    def setting(self, name, default=""):
        return self.current.get(name, default)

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

    # ---- Guided mode ----

    def start_guide(self, raw):
        """The same answers as the automatic mode, then one lesson at a time."""
        if self.locked:
            raise Invalid("", "Cette installation est déjà terminée.", "This installation is already complete.")
        if self.phase in ("guided", "installing", "done"):
            return
        resumed = self.saved_guide if raw.get("resume") else None
        if resumed:
            raw = {**resumed["answers"], "password": raw.get("password", ""),
                   "vpn_key": raw.get("vpn_key", ""), "vpn_ack": True}
        job = self.prepare(raw)
        # The guide teaches the usual tools. The others are added from the dashboard.
        job["answers"]["tools"] = [name for name in job["answers"]["tools"] if name in tools.INCLUDED]
        layout = job["answers"]["layout"]
        with self.lock:
            if self.phase in ("guided", "installing", "done"):
                return
            self.job, self.error, self.problems, self.done = job, None, [], set()
            self.kept = raw
            self.lessons = guide.lessons(
                job["stack"], layout, self.host.get("ROOT", ""), self.host.get("DOCKER", "docker")
            )
            self.write_settings(job["answers"], job["stack"], job["env"])
            self.steps = self.plan(job["answers"]["tools"])
            self.phase, self.busy = "guided", "resume" if resumed else ""
            self.save_guide()
        if resumed:
            threading.Thread(target=self.look_again, args=(resumed["done"],), daemon=True).start()

    def save_guide(self):
        write("guide", guide.to_save(self.kept, self.done))

    def look_again(self, before):
        """After a restart: trusts what is there, not what was written down."""
        try:
            for name in [one["id"] for one in self.lessons][:-1]:
                problems = self.look(name)
                if problems:
                    if name in before and not self.problems:
                        self.problems = problems
                    if name in ("folders", "env", "start"):
                        break  # nothing can answer without them
                elif name in before or name in ("folders", "env", "start"):
                    self.passed(name)
        finally:
            self.busy = ""

    def look(self, name):
        """The real check of a lesson: what is missing, or an empty list."""
        job = self.job
        if name in ("folders", "env"):
            code, facts = self.ask_host("inspect", "\n".join(guide.folder_list(job["answers"]["layout"])))
            if code:
                return [guide.missing("Le contrôle n'a pas abouti.", "The check could not finish.", facts)]
            problems = guide.read_facts(facts)[name]
            if name == "env" and not problems:
                # Keeps the lines you added by hand.
                self.current = {**parse_env(read("current.env")), **self.current}
            return problems
        if name == "start":
            code, facts = self.ask_host("state")
            if code:
                return [guide.missing("Docker ne lit pas encore ce projet.", "Docker does not read this project yet.", facts)]
            return guide.read_containers(facts)
        return job["stack"].verify(name)

    def passed(self, name):
        self.done.add(name)
        for step in self.steps:
            if step["id"] in dict(guide.LESSONS)[name]:
                step["status"] = "done"
        self.save_guide()

    def work(self, name, how):
        """Checks one lesson, or does it. The page follows in /api/state."""
        if name not in [one["id"] for one in self.lessons] or how not in ("verify", "do") or (name, how) == ("check", "do"):
            raise ValueError(name)
        with self.lock:
            if self.phase != "guided" or self.busy:
                return
            self.busy, self.problems = name, []
        threading.Thread(target=self.do_lesson, args=(name, how), daemon=True).start()

    def do_lesson(self, name, how):
        job = self.job
        steps = [step for step in self.steps if step["id"] in dict(guide.LESSONS)[name]]
        try:
            if how == "do":
                if name == "folders":
                    self.finish_folders()
                for step in steps:
                    step["status"] = "running"
                    self.run_step(step, job["stack"], job["answers"], job["env"])
                    step["status"] = "done"
            problems = self.look(name)
            if not problems and how == "verify":
                self.finish(name, steps)
            if problems:
                self.refuse(steps, problems)
                return
            self.passed(name)
            if name == "check":
                for step in self.steps:
                    if step["id"] == "extras":
                        self.extras(step, job["answers"])
                        step["status"] = "done"
                self.phase = "done"
                write("guide", "")
                write("result", "done")
        except (StepError, Invalid) as error:
            self.refuse(steps, [guide.missing(error.fr, error.en, getattr(error, "detail", ""))])
        except Exception as error:  # the page must always say what happened
            traceback.print_exc()
            said = f"{type(error).__name__}: {error}".replace(job["answers"]["password"], "***")[:400]
            self.refuse(steps, [guide.missing(f"Le contrôle a échoué. {said}", f"The check failed. {said}")])
        finally:
            self.busy = ""

    def refuse(self, steps, problems):
        for step in steps:
            step["status"] = "waiting"
        self.problems = problems

    def finish_folders(self):
        layout = self.job["answers"]["layout"]
        self.host_step(
            "folders_make",
            "Impossible de créer les dossiers.",
            "The folders could not be created.",
            60,
            argument="\n".join(guide.folder_list(layout)),
        )

    def finish(self, name, steps):
        """Adds the fine settings that nobody wants to type, with the functions
        of the automatic mode. They leave what is already right as it is."""
        if name == "env":
            self.finish_folders()
        elif name == "recyclarr":
            self.job["stack"].setup_language()
        elif name == "start":
            self.job["stack"].speak()
        elif name not in ("folders", "check"):
            for step in steps:
                self.run_step(step, self.job["stack"], self.job["answers"], self.job["env"])

    def go_automatic(self):
        """Leaves the guided mode. What was done by hand is found and kept."""
        with self.lock:
            if self.phase != "guided" or self.busy:
                return
            job = self.job
            job["env"] = render_env(job["answers"], self.host, job["stack"].keys, self.current)
            self.begin(job)

    def host_step(self, word, fr, en, timeout, watch=None, argument=""):
        code, log = self.ask_host(word, argument, timeout=timeout, watch=watch)
        if code:
            raise StepError(fr, en, log[-1200:])
        return log

    def write_settings(self, answers, stack, env):
        """The three files of the "files" step, for install.sh or for you."""
        layout = answers["layout"]
        write("env.new", env)
        write("folders.new", "\n".join(guide.folder_list(layout)) + "\n")
        write(
            "qBittorrent.conf",
            qbittorrent_conf(
                answers["username"], answers["password"], self.port("qbittorrent"), self.port("torrent"), layout
            ),
        )
        write("bazarr.yaml", bazarr_conf(stack.keys["bazarr"]))

    def run_step(self, step, stack, answers, env):
        name = step["id"]
        if name == "files":
            self.write_settings(answers, stack, env)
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
            missing = stack.check()
            if missing:
                raise StepError(
                    "Une liaison ne répond pas encore. Attends une minute et réessaie.",
                    "A connection does not answer yet. Wait a minute and try again.",
                    ", ".join(missing),
                )
        elif name == "extras":
            self.extras(step, answers)
        else:
            getattr(stack, f"setup_{name}")()


class Handler(pages.Handler):
    server_version = "arr-setup"
    assistant = None
    link_token = ""  # in the link, works once
    cli_token = ""  # for install.sh in terminal mode
    sessions = set()
    allowed_hosts = set()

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

    def do_POST(self):
        data = self.json_body()
        if data is None:
            return
        origin = self.headers.get("Origin")
        if not self.trusted_host() or not self.session():
            return self.reply(403, {"error": "session"})
        if origin is not None and urllib.parse.urlsplit(origin).netloc != self.headers["Host"]:
            return self.reply(403, {"error": "origin"})
        try:
            if self.path == "/api/folders":
                return self.reply(200, self.assistant.check_folders(data))
            if self.path == "/api/install":
                self.assistant.start(data)
                return self.reply(202, {"ok": True})
            if self.path == "/api/guide":
                self.assistant.start_guide(data)
                return self.reply(202, {"ok": True})
            if self.path == "/api/lesson":
                self.assistant.work(str(data.get("id")), str(data.get("how")))
                return self.reply(202, {"ok": True})
            if self.path == "/api/automatic":
                self.assistant.go_automatic()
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


def main():
    Handler.assistant = Assistant()
    Handler.link_token = read("link_token").strip()
    Handler.cli_token = read("cli_token").strip()
    if not Handler.link_token or not Handler.cli_token:
        sys.exit("missing token: start me with ./install.sh")
    Handler.allowed_hosts = set(Handler.assistant.host["WEB_HOSTS"].split())
    Handler.allowed_hosts.add("127.0.0.1:8000")
    server = pages.Server(("0.0.0.0", 8000), Handler)
    write("ready", "yes")
    server.serve_forever()


if __name__ == "__main__":
    main()
