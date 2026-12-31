"""One job at a time, in a container of its own: updates, backups, upkeep.

    python /app/jobs.py start ACTION   starts it and follows it (terminal)
    python /app/jobs.py run ACTION     the job itself, inside its container

The job is separate from the keeper and from the dashboard, because an update
replaces both of them while it runs.
"""

import concurrent.futures
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tarfile
import time
import traceback

import backup
import checkup
import further
import https
import monitoring
import release
import store
import tools
import upkeep
from engine import CLI, SOCKET, Engine, EngineError
from folders import saved_layout
from stack import ApiError, Stack, StepError, parse_env
from store import ROOT, both

NAME = "arr-job"
IMAGE = "python:3-alpine"
FILES = re.compile(r"files-\d{8}-\d{6}\.tar\.gz")
PREVIOUS = "arr-previous"  # images kept for a way back
SPARE = 2_000_000_000  # bytes that an update must leave free
MAX_SECONDS = 2 * 3600
SAME_RUN = 900  # an app update this soon after a project update belongs to it
# Everything that can be asked for. Nothing else is ever run.
ACTIONS = ("check", "apps", "project", "undo", "restore", "repair", "options", "forget",
           "checkup", "monitoring", "unmonitoring", "https", "unhttps", "names", *upkeep.TASKS)

STEPS = {
    "space": ("Vérifier la place libre", "Check the free space"),
    "release": ("Télécharger et vérifier la version", "Download and verify the version"),
    "before": ("Contrôler les liaisons", "Check the connections"),
    "pull": ("Télécharger les nouvelles images", "Download the new images"),
    "backup": ("Sauvegarder les réglages", "Back up the settings"),
    "files": ("Remplacer les fichiers du projet", "Replace the files of the project"),
    "restart": ("Redémarrer", "Restart"),
    "check": ("Vérifier chaque application", "Check every app"),
    "restore": ("Remettre les réglages", "Put the settings back"),
    "back": ("Revenir en arrière", "Go back"),
    "folders": ("Préparer les dossiers", "Prepare the folders"),
    "options": ("Ajouter ou retirer les outils", "Add or remove the tools"),
    "forget": ("Supprimer ses réglages", "Delete its settings"),
    "settings": ("Lire les réglages de l'ordinateur", "Read the settings of the computer"),
    "doors": ("Essayer chaque application sans mot de passe", "Try each app without a password"),
    "docker": ("Regarder les conteneurs", "Look at the containers"),
    "flaws": ("Chercher les failles connues", "Look for known flaws"),
    "begin": ("Démarrer les services", "Start the services"),
    "account": ("Créer ton compte dans Grafana", "Create your account in Grafana"),
    "measure": ("Vérifier que les mesures arrivent", "Check that measurements come in"),
    "stop": ("Préparer le retrait", "Prepare the removal"),
    "clean": ("Retirer les services", "Remove the services"),
    "ports": ("Vérifier que la place est libre", "Check that the way is clear"),
    "names": ("Faire mener le nom ici", "Make the name lead here"),
    "traefik": ("Installer Traefik avec Terraform", "Install Traefik with Terraform"),
    "certificate": ("Obtenir le certificat (quelques minutes)", "Get the certificate (a few minutes)"),
    "reach": ("Essayer l'adresse", "Try the address"),
}
PLANS = {
    "apps": ("space", "before", "pull", "backup", "restart", "check"),
    "project": ("release", "space", "before", "backup", "files", "restart", "check"),
    "undo": ("restore", "files", "restart", "check"),
    "restore": ("backup", "restore", "restart", "check"),
    "repair": ("restart", "check"),
    "options": ("space", "folders", "pull", "options", "check"),
    "forget": ("backup", "forget"),
    "checkup": ("settings", "doors", "docker", "flaws"),
    "monitoring": ("space", "backup", "pull", "begin", "account", "measure"),
    "unmonitoring": ("backup", "stop", "clean"),
    "https": ("ports", "names", "traefik", "certificate", "reach"),
    "unhttps": ("clean",),
    "names": ("names", "certificate", "reach"),
}


def settings():
    with open(os.path.join(ROOT, ".env"), encoding="utf-8") as handle:
        return parse_env(handle.read())


def identity(env):
    """The account of the apps, plus the right to talk to Docker."""
    return {
        "user": f"{env.get('PUID', '1000')}:{env.get('PGID', '1000')}",
        "host": {
            "Binds": [f"{env.get('DOCKER_SOCK') or SOCKET}:{SOCKET}", f"{ROOT}:{ROOT}"],
            "GroupAdd": [env.get("DOCKER_GID") or "0"], "CapDrop": ["ALL"], "ReadonlyRootfs": True,
            "SecurityOpt": ["no-new-privileges"], "Tmpfs": {"/tmp": "size=64m"},
        },
    }


def media_mounts(env, delete=False):
    """Your files, read only. One task may delete, below downloads only."""

    def mount(source, target, closed=True):
        # Unlike a plain bind, a missing folder is an error: nothing is created
        # on the wrong disk when yours is not there.
        return {"Type": "bind", "Source": source, "Target": target, "ReadOnly": closed}

    mounts = [mount(env["DATA_DIR"], "/data")]
    if env.get("SETUP_FOLDERS") == "separate":
        mounts += [mount(env["MOVIES_DIR"], env["MOVIES_PATH"]), mount(env["SHOWS_DIR"], env["SHOWS_PATH"])]
    if delete or env.get("SETUP_FOLDERS") == "separate":
        mounts.append(mount(env["DOWNLOADS_DIR"], env["DOWNLOADS_PATH"], not delete))
    return mounts


def launch(engine, action, options=None, resume=False):
    """Starts the container of a job. Its name makes sure there is only one."""
    if action not in ACTIONS:
        raise ValueError(action)
    options = options or {}
    env = settings()
    me = identity(env)
    me["host"]["AutoRemove"] = True
    if action in upkeep.TASKS:
        deletes = upkeep.TASKS[action].deletes and bool(options.get("go"))
        if upkeep.TASKS[action].files:
            me["host"]["Mounts"] = media_mounts(env, deletes)
    found = engine.container(NAME)
    if found:
        if found["State"]["Running"] or found["State"]["Status"] == "created":
            raise EngineError(409, "busy")
        engine.remove(NAME)
    engine.need(IMAGE)
    command = ["python", os.path.join(ROOT, "setup", "jobs.py"), "run", action, json.dumps(options)]
    if resume:
        command.append("resume")
    try:
        engine.start(NAME, IMAGE, command, me["host"], user=me["user"], workdir="/tmp", network="arr-stack_default",
                     env=[f"PROJECT_DIR={ROOT}", f"TZ={env.get('TZ', 'Etc/UTC')}", "PYTHONDONTWRITEBYTECODE=1",
                          "PYTHONUNBUFFERED=1"])
    except EngineError as error:
        engine.remove(NAME)
        if "bind source path does not exist" in str(error):
            raise StepError(
                "Un de tes dossiers est introuvable. Ton disque est-il branché ? Rien n'a été touché.",
                "One of your folders is missing. Is your disk connected? Nothing was touched.", str(error),
            ) from None
        raise


class Job:
    def __init__(self, action, options, engine=None):
        self.action, self.options, self.engine = action, options, engine or Engine()
        self.env = settings()
        self.journal = None
        self.memo = {}  # what is needed to go on, or to go back

    # ---- Tools ----

    def compose(self, *command, timeout=900):
        me = identity(self.env)
        code, said = self.engine.run(
            CLI, ["docker", "compose", "--progress", "quiet", *command], me["host"], timeout=timeout,
            user=me["user"], workdir=ROOT, env=["DOCKER_CONFIG=/tmp"],
        )
        if code:
            raise StepError("Docker Compose a refusé une action.", "Docker Compose refused an action.", said)
        return said

    def services(self):
        """The apps that are turned on, and their images."""
        listed = json.loads(self.compose("config", "--format", "json"))["services"]
        return {name: service["image"] for name, service in listed.items()}

    def stack(self):
        """The same checks as the installer, without your password: the keys
        that the apps already share are enough."""
        env = self.env
        answers = {
            "username": env.get("SETUP_USERNAME", ""), "password": "", "audio": env.get("SETUP_AUDIO", "original"),
            "lang": env.get("SETUP_LANG", "en"), "quality": env.get("SETUP_QUALITY", "1080p"),
            "tools": tools.chosen(env.get("COMPOSE_PROFILES", tools.INCLUDED)), "layout": saved_layout(env, env.get("DATA_DIR", "")),
        }
        keys = {name: env.get(f"{name.upper()}_API_KEY", "") for name in ("radarr", "sonarr", "prowlarr", "bazarr")}
        stack = Stack(answers, keys, {"qbittorrent": int(env.get("QBITTORRENT_PORT", "8080"))})
        try:
            with open(os.path.join(ROOT, "config/seerr/settings.json"), encoding="utf-8") as handle:
                stack.keys["seerr"] = json.load(handle)["main"]["apiKey"]
        except (OSError, ValueError, KeyError):
            stack.keys["seerr"] = "missing"
        return stack

    def broken(self, services, patience=1):
        """Connections and apps that do not answer. Gives them time to start."""
        deadline = time.monotonic() + patience
        while True:
            down = [name for name in services if not self.engine.running(name)]
            problems = [*down, *([] if down else self.stack().check())]
            if not problems or time.monotonic() > deadline or any(map(self.falling, down)):
                return problems
            time.sleep(5)

    def falling(self, name):
        """Docker has restarted it again and again: waiting longer is useless."""
        found = self.engine.container(name)
        return bool(found) and found.get("RestartCount", 0) >= 8 and not self.engine.running(name)

    def note(self, stage, **more):
        """What is written before each risky moment, to survive a power cut."""
        self.memo.update(stage=stage, action=self.action, options=self.options, **more)
        store.save("private/job.json", self.memo)

    def step(self, name, status="running", note=None):
        self.journal.step(name, status, note)
        if status == "running":
            print(f"-> {STEPS[name][0 if self.env.get('SETUP_LANG') == 'fr' else 1]}", flush=True)

    def plan(self):
        """The steps to show. The search for known flaws is only there if asked."""
        return [(name, *STEPS[name]) for name in PLANS[self.action] if name != "flaws" or self.options.get("flaws") is True]

    # ---- Running ----

    def run(self, resume=False):
        try:
            if resume:
                self.go_on()
            elif self.action in PLANS:
                self.journal = store.Journal(self.action, self.plan())
                getattr(self, f"do_{self.action}")()
            elif self.action == "check":
                self.journal = store.Journal("check", [])
                self.do_check()
            else:
                self.journal = store.Journal(self.action, [])
                upkeep.run(self)
        except Exception as error:  # the dashboard must always say what happened
            fr = getattr(error, "fr", "Cette action a échoué.")
            en = getattr(error, "en", "This action failed.")
            detail = getattr(error, "detail", "") or ("" if hasattr(error, "fr") else f"{type(error).__name__}: {error}")
            if not isinstance(error, (StepError, EngineError)):
                traceback.print_exc()
            self.close("failed", both(fr, en), detail)
            if self.action not in PLANS:
                upkeep.failed(self.action, both(fr, en))
        return self.journal.data["state"] == "done"

    def close(self, state, message, detail="", **more):
        self.journal.close(state, message, detail, **more)
        store.drop("private/job.json")
        print(message["fr" if self.env.get("SETUP_LANG") == "fr" else "en"], detail, sep="\n", flush=True)

    # ---- Looking for updates ----

    def do_check(self):
        """What could be updated. Downloads no app and installs nothing."""
        services = {name: image for name, image in self.services().items()}
        problems, apps = [], {}

        def look(name, image):
            try:
                newer = self.engine.newer(image)
            except (EngineError, OSError) as error:
                problems.append(f"{name}: {error}")
                newer = None
            labels = ((self.engine.image(image) or {}).get("Config") or {}).get("Labels") or {}
            return {"image": image, "version": labels.get("org.opencontainers.image.version", ""), "newer": newer}

        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            jobs = {name: pool.submit(look, name, image) for name, image in services.items()}
            apps = {name: job.result() for name, job in jobs.items()}
        project = {"installed": release.installed(), "latest": None, "changed": []}
        try:
            project["latest"] = release.latest()
            if project["latest"] and project["latest"]["newer"]:
                project["changed"], _, _ = self.compare(project["latest"]["version"])
        except (StepError, OSError, ValueError) as error:
            problems.append(f"release: {getattr(error, 'en', error)}")
        store.save("shown/updates.json", {"when": int(time.time()), "apps": apps, "project": project, "problems": problems})
        waiting = sum(bool(app["newer"]) for app in apps.values())
        newer = bool(project["latest"] and project["latest"]["newer"])
        said = self.found(waiting + newer)
        if problems and all(app["newer"] is None for app in apps.values()):
            raise StepError("Impossible de joindre les serveurs de mise à jour.", "The update servers cannot be reached.", "\n".join(problems))
        https.look(self)
        upkeep.shown("check", state="done", message=said, level="ok", waiting=waiting + newer,
                     automatic=bool(self.options.get("automatic")))
        self.close("done", said, "\n".join(problems), waiting=waiting + newer)

    def compare(self, version):
        """The files of the new version, and those that you changed yourself."""
        after = self.unpack(release.download(version))
        try:
            before = self.unpack(release.download(release.installed()))
        except (StepError, OSError):
            before = {}  # not a published version: every difference counts
        return release.changed_by_you(before, after), before, after

    @staticmethod
    def unpack(body):
        path = store.place("private", "release.tar.gz")
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as handle:
            handle.write(body)
        try:
            return release.unpack(path)
        finally:
            os.remove(path)

    # ---- Shared pieces of the updates ----

    def enough_space(self, more=0):
        self.step("space")
        self.room(more)
        self.step("space", "done")

    @staticmethod
    def room(more=0):
        need = 2 * backup.size() + more + SPARE
        # The image store of Docker is seen through this container's own disk.
        free = min(backup.free(ROOT), backup.free("/"))
        if free < need:
            raise StepError(
                f"Il manque de la place : {free / 1e9:.1f} Go libres, il en faut {need / 1e9:.1f}. Rien n'a été changé.",
                f"Not enough space: {free / 1e9:.1f} GB free, {need / 1e9:.1f} needed. Nothing was changed.",
            )

    def look_before(self):
        """A connection that is already broken is not the fault of the update."""
        self.step("before")
        services = self.services()
        self.memo["services"] = services
        self.memo["known"] = self.broken(services)
        self.step("before", "done")

    def images_now(self, services):
        """The exact image that each app runs now."""
        now = {}
        for name in services:
            found = self.engine.container(name)
            if found:
                now[name] = found["Image"]
        return now

    def save_settings(self):
        self.step("backup")
        name = backup.make()
        self.step("backup", "done")
        return name

    def restart(self, *forced):
        """Starts what changed. The files of the dashboard and of the keeper
        are read at their start: after a project update they start again too."""
        self.step("restart")
        began = time.monotonic()
        self.compose("up", "-d", "--remove-orphans", "--quiet-pull")
        if forced:
            self.compose("up", "-d", "--no-deps", "--force-recreate", *forced)
        self.step("restart", "done")
        return began

    def all_good(self, services, known):
        """None, or the names of what the update broke."""
        self.step("check")
        problems = [name for name in self.broken(services, 300) if name not in known]
        self.step("check", "failed" if problems else "done")
        return ", ".join(problems)

    # ---- Update the apps ----

    def do_apps(self):
        self.remember_project()
        last = store.load("private/previous.json") or {}
        self.memo.setdefault("follows", bool(last.get("files")) and time.time() - last.get("when", 0) < SAME_RUN)
        self.enough_space()
        self.look_before()
        services = self.memo["services"]
        self.note("pull", images=self.images_now(services))
        self.pull(services)
        changed = [name for name, image in services.items()
                   if name in self.memo["images"] and self.engine.image(image)["Id"] != self.memo["images"][name]]
        if not changed:
            for name in ("backup", "restart", "check"):
                self.step(name, "skipped")
            self.refresh()
            return self.close("done", both("Tout était déjà à jour.", "Everything was already up to date."))
        self.note("backup", changed=changed)
        self.note("restart", backup=self.save_settings())
        return self.start_new()

    def pull(self, services):
        self.step("pull")
        images = sorted(set(services.values()))
        done = 0
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            for _ in pool.map(self.engine.pull, images):
                done += 1
                self.step("pull", "running" if done < len(images) else "done",
                          both(f"{done} sur {len(images)}", f"{done} of {len(images)}"))

    def start_new(self):
        services, changed = self.memo["services"], self.memo["changed"]
        try:
            began = self.restart()
            problems = self.all_good(services, self.memo["known"])
        except (StepError, EngineError, ApiError, OSError) as error:
            problems = getattr(error, "detail", "") or str(error)
        if problems:
            return self.go_back(problems)
        self.keep_previous(changed)
        self.refresh()
        names = ", ".join(tools.spelled(name) for name in changed)
        return self.close("done", both(f"À jour : {names}.", f"Updated: {names}."),
                          seconds=int(time.monotonic() - began), backup=self.memo["backup"], changed=changed)

    def keep_previous(self, changed):
        """The replaced images stay for one way back. Older ones are removed:
        only those that this keeper put aside, never anyone else's."""
        last = store.load("private/previous.json", {})
        record = {"changed": changed, "backup": self.memo["backup"], "services": self.memo["services"], "when": int(time.time()),
                  "images": {name: self.memo["images"][name] for name in changed}}
        if self.action == "project":
            record.update(files=self.memo["files"], **{"from": self.memo["from"], "to": self.memo["version"]})
        elif self.memo.get("follows"):
            # Right after a project update: one way back for the two, to the
            # state from before the first one.
            record = {**last, "changed": sorted({*last["changed"], *changed}), "images": {**record["images"], **last["images"]},
                      "services": {**record["services"], **last["services"]}}
        self.write_way_back(record, last)

    def write_way_back(self, record, last):
        for name, image in record["images"].items():
            mark = f"{PREVIOUS}/{name}:latest"
            old = (self.engine.image(mark) or {}).get("Id")
            self.engine.tag(image, mark)
            if old and old != image:
                self.engine.forget(old)
        for name in last.get("changed", []):
            if name not in record["changed"]:
                self.engine.forget(f"{PREVIOUS}/{name}:latest")
        store.save("private/previous.json", record)
        store.save("shown/undo.json", {key: record[key] for key in ("when", "changed", "from", "to") if key in record})

    def remember_project(self):
        """Versions before 1.1 updated the project without writing down how to
        go back. What they left is enough: the replaced files, the backup of
        the settings, and the older images."""
        done = next((one for one in store.load("shown/history.json", [])
                     if one["action"] in ("project", "undo") and one["state"] == "done" and (one["action"] == "undo" or one.get("backup"))), None)
        last = store.load("private/previous.json", {})
        if not done or done["action"] == "undo" or (store.load("shown/undo.json") or {}).get("when", 0) >= done["started"]:
            return
        folder = store.place("backups")
        files = [name for name in sorted(os.listdir(folder)) if FILES.fullmatch(name)
                 and done["started"] <= os.path.getmtime(os.path.join(folder, name)) <= done["finished"] + 1]
        if not files or not os.path.isfile(os.path.join(folder, done["backup"])):
            return
        older = self.archived(files[-1], "VERSION").decode().strip()
        if not older or older == release.installed():
            return
        now, services = self.services(), self.older_services(files[-1])
        images = {name: (self.engine.image(image) or {}).get("Id") for name, image in services.items() if now.get(name, image) != image}
        self.write_way_back({
            "changed": sorted(images), "backup": done["backup"], "services": services, "when": done["finished"],
            "images": {name: image for name, image in images.items() if image},
            "files": files[-1], "from": older, "to": release.installed(),
        }, last)

    @staticmethod
    def archived(files, name):
        """One replaced file, as it was, or nothing."""
        with tarfile.open(store.place("backups", files)) as box:
            try:
                return box.extractfile(name).read()
            except KeyError:
                return b""

    def older_services(self, files):
        """The apps and images that the replaced compose files asked for."""
        folder, command = store.place("private", "older"), ["--project-directory", ROOT]
        added = json.loads(self.archived(files, ".added"))
        os.makedirs(folder, mode=0o700, exist_ok=True)
        try:
            for name in (self.env.get("COMPOSE_FILE") or "docker-compose.yml").split(":"):
                if name == monitoring.FILE:
                    continue  # before 1.1 it was a stack of its own
                body = self.archived(files, name)
                if body:
                    with open(os.path.join(folder, os.path.basename(name)), "wb") as handle:
                        handle.write(body)
                    command += ["-f", os.path.join(folder, os.path.basename(name))]
                elif name not in added:
                    command += ["-f", os.path.join(ROOT, name)]
            listed = json.loads(self.compose(*command, "config", "--format", "json"))["services"]
        finally:
            shutil.rmtree(folder)
        return {name: service["image"] for name, service in listed.items()}

    def go_back(self, why):
        """Old images and old settings together: a database that a newer
        version has converted cannot always be read by the older one."""
        self.journal.add("back", *STEPS["back"])
        self.step("back")
        self.note("back", why=why)
        changed = self.memo["changed"]
        if changed:  # without a name, compose would stop everything
            self.compose("stop", *changed)
            backup.restore(self.memo["backup"], changed)
        if self.memo.get("files"):
            self.put_files_back()
        for name in changed:
            self.engine.tag(self.memo["images"][name], self.memo["services"][name])
        self.compose("up", "-d", "--remove-orphans")
        if self.memo.get("files"):
            self.compose("up", "-d", "--no-deps", "--force-recreate", *self.ours())
        left = [name for name in self.broken(self.memo["services"], 300) if name not in self.memo["known"]]
        if left:
            self.step("back", "failed")
            return self.close("broken", both(
                "Le retour en arrière n'a pas suffi. Tes réglages sont dans la sauvegarde "
                f"{self.memo['backup']} : suis le guide « Dépannage ».",
                f"Going back was not enough. Your settings are in the backup {self.memo['backup']}: "
                "follow the \"Troubleshooting\" guide."), f"{why}\n{', '.join(left)}")
        self.step("back", "done")
        self.refresh()
        return self.close("back", both(
            "La mise à jour a échoué. L'ancienne version est revenue, avec tes réglages.",
            "The update failed. The older version is back, with your settings."), why)

    def refresh(self):
        """Forgets the updates that are now installed."""
        shown = store.load("shown/updates.json")
        if not shown:
            return
        for name, app in shown["apps"].items():
            image = self.engine.image(app["image"])
            if image:
                app["version"] = ((image.get("Config") or {}).get("Labels") or {}).get("org.opencontainers.image.version", "")
            if self.action == "apps":
                app["newer"] = False
        now = release.installed()
        shown["project"]["installed"] = now
        if shown["project"]["latest"]:
            shown["project"]["latest"]["newer"] = release.number(shown["project"]["latest"]["version"]) > release.number(now)
        store.save("shown/updates.json", shown)
        # The card of the search would still announce what is now installed.
        waiting = sum(bool(app["newer"]) for app in shown["apps"].values()) + bool((shown["project"]["latest"] or {}).get("newer"))
        card = store.load("shown/tasks.json", {}).get("check")
        if card:
            upkeep.shown("check", **{**card, "waiting": waiting, "message": self.found(waiting)})

    @staticmethod
    def found(waiting):
        if not waiting:
            return both("Tout est à jour.", "Everything is up to date.")
        return both(f"Mises à jour disponibles : {waiting}.", f"Updates available: {waiting}.")

    # ---- Update this project ----

    def ours(self):
        """The services that run the files of this project."""
        return [name for name in ("dashboard", "keeper", *monitoring.SERVICES) if name in self.memo["services"]]

    def do_project(self):
        self.step("release")
        found = release.latest()
        if not found or not found["newer"]:
            for name in PLANS["project"]:
                self.step(name, "skipped")
            return self.close("done", both("Tu as déjà la dernière version.", "You already have the latest version."))
        changed, before, after = self.compare(found["version"])
        if release.number(after["VERSION"][0].decode().strip()) <= release.number(release.installed()):
            raise StepError("Cette version est plus ancienne que la tienne.", "This version is older than yours.")
        self.step("release", "done", both(found["version"], found["version"]))
        self.enough_space()
        self.look_before()
        self.memo["images"] = self.images_now(self.memo["services"])
        kept = self.save_settings()
        self.note("files", backup=kept, changed=[], yours=changed, version=found["version"], files=self.keep_files(before, after),
                  **{"from": release.installed()})
        self.step("files")
        self.put_files(before, after, changed)
        self.step("files", "done")
        self.note("restart")
        return self.finish_project()

    def finish_project(self):
        # The new compose file may add an app or move to another image.
        try:
            services = self.services()
            for image in set(services.values()):
                self.engine.need(image)
            moved = [name for name, image in services.items()
                     if name in self.memo["images"] and self.engine.image(image)["Id"] != self.memo["images"][name]]
            self.note("restart", changed=moved)
            began = self.restart(*self.ours())
            problems = self.all_good(services, self.memo["known"])
        except (StepError, EngineError, ApiError, OSError) as error:
            problems = getattr(error, "detail", "") or str(error)
        if problems:
            return self.go_back(problems)
        self.keep_previous(moved)
        self.refresh()
        https.refresh(self)
        fr, en = f"Version {self.memo['version']} installée.", f"Version {self.memo['version']} installed."
        if self.memo["yours"]:
            fr += f" Tes versions des fichiers modifiés sont gardées dans state/backups/{self.memo['files']}."
            en += f" Your versions of the files you edited are kept in state/backups/{self.memo['files']}."
        return self.close("done", both(fr, en), "\n".join(self.memo["yours"]), seconds=int(time.monotonic() - began), backup=self.memo["backup"])

    def keep_files(self, before, after):
        """Every file that is about to change, as it is now."""
        name = time.strftime("files-%Y%m%d-%H%M%S.tar.gz")
        added = []
        with open(os.open(store.place("backups", name), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as raw:
            with tarfile.open(fileobj=raw, mode="w:gz") as box:
                for item in sorted({*before, *after}):
                    if release.ours(item) is None:
                        added.append(item)
                    elif item not in after or release.ours(item) != after[item][0]:
                        box.add(os.path.join(ROOT, item), item, recursive=False)
                listed = json.dumps(added).encode()
                info = tarfile.TarInfo(".added")
                info.size = len(listed)
                box.addfile(info, io.BytesIO(listed))
        old = sorted(n for n in os.listdir(store.place("backups")) if FILES.fullmatch(n))
        needed = (store.load("private/previous.json") or {}).get("files")
        for name_ in old[:-backup.KEEP]:
            if name_ != needed:
                os.remove(store.place("backups", name_))
        return name

    @staticmethod
    def put(name, body, mode):
        """Whole file or nothing. install.sh may be running at this moment."""
        path = os.path.join(ROOT, name)
        if os.path.islink(path) or os.path.isdir(path):
            raise StepError("Un fichier du projet a été remplacé par autre chose.", "A file of the project was replaced by something else.", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".new", "wb") as handle:
            handle.write(body)
        os.chmod(path + ".new", mode)
        os.replace(path + ".new", path)

    @staticmethod
    def put_files(before, after, yours):
        """New files in place, one by one, VERSION last."""
        for name in sorted(after, key=lambda item: item == "VERSION"):
            Job.put(name, *after[name])
        for name in before:
            if name not in after and name not in yours and release.ours(name) == before[name][0]:
                os.remove(os.path.join(ROOT, name))

    def put_files_back(self):
        """This file is replaced last: cut in the middle, it can start again."""
        with tarfile.open(store.place("backups", self.memo["files"])) as box:
            for item in sorted(box, key=lambda item: item.name == "setup/jobs.py"):
                if item.name != ".added":
                    self.put(item.name, box.extractfile(item).read(), item.mode & 0o777)
            for name in json.load(box.extractfile(".added")):
                path = os.path.join(ROOT, name)
                if os.path.isfile(path):
                    os.remove(path)
                folder = os.path.dirname(path)
                while folder != ROOT and os.path.isdir(folder) and not os.listdir(folder):
                    os.rmdir(folder)
                    folder = os.path.dirname(folder)

    # ---- Way back and backups, asked by you ----

    def do_undo(self):
        """Puts back the state from before the last update: images and settings
        of the apps that it changed, and files of the project."""
        self.remember_project()
        last = store.load("private/previous.json")
        if not last:
            raise StepError("Il n'y a rien à annuler.", "There is nothing to undo.")
        changed, files = last["changed"], last.get("files")
        self.can_go_back(last)
        # Its settings belong to the computer, not to these files: they stay.
        kept = files and "scripts/protect.sh" in json.loads(self.archived(files, ".added")) and further.protection()
        if kept and kept["state"] == "waiting" and kept["until"] > time.time():
            raise StepError("La protection du serveur attend ta confirmation, et l'ancienne version ne la connaît pas. Confirme-la, ou attends 10 minutes. Rien n'a été changé.",
                            "The protection of the server waits for you to confirm, and the older version does not know it. Confirm it, or wait 10 minutes. Nothing was changed.")
        self.memo.update(last, known=[], guarded=bool(kept) and kept["state"] == "on")
        self.note("undo")
        self.step("restore", "running" if changed else "skipped")
        newer = self.images_now(changed)
        if changed:
            known = self.services()
            there = [name for name in changed if name in known]
            if there:  # without a name, compose would stop everything
                self.compose("stop", *there)
            backup.restore(last["backup"], changed)
            for name in changed:
                self.engine.tag(last["images"][name], last["services"][name])
            self.step("restore", "done")
        self.step("files", "running" if files else "skipped")
        if files:
            self.leave_newer_parts(files)
            self.put_files_back()
            self.step("files", "done")
            https.refresh(self)
        self.step("restart")
        self.memo["services"] = self.services()
        self.compose("up", "-d", *(["--remove-orphans"] if files else []))
        if files:
            self.compose("up", "-d", "--no-deps", "--force-recreate", *self.ours())
        for name in changed:
            self.engine.forget(newer.get(name) or "none")
            self.engine.forget(f"{PREVIOUS}/{name}:latest")
        self.step("restart", "done")
        problems = self.all_good(self.memo["services"], [])
        store.drop("private/previous.json")
        store.drop("shown/undo.json")
        self.refresh()
        stays = ("", "")
        if self.memo.get("guarded"):
            stays = (f" La protection du serveur reste en place. Pour la retirer, dans un terminal : {further.UNPROTECT}",
                     f" The protection of the server stays in place. To remove it, in a terminal: {further.UNPROTECT}")
        if problems:
            return self.close("broken", both("L'ancienne version est revenue, mais une liaison ne répond pas." + stays[0],
                                             "The older version is back, but a connection does not answer." + stays[1]), problems)
        if files:
            fr, en = f"La version {last['from']} est revenue.", f"Version {last['from']} is back."
            if self.memo.get("unnamed"):  # it does not know how to keep it
                fr += f" Elle ne connaît pas le HTTPS : {self.memo['unnamed']} a été retiré."
                en += f" It does not know HTTPS: {self.memo['unnamed']} was removed."
            return self.close("done", both(fr + stays[0], en + stays[1]))
        return self.close("done", both("L'ancienne version est revenue.", "The older version is back."))

    def can_go_back(self, last):
        """Everything needed is here. Looked at before anything is stopped."""
        for name in filter(None, (last["backup"], last.get("files"))):
            if not os.path.isfile(store.place("backups", name)):
                raise StepError(f"Il manque la sauvegarde {name}. Rien n'a été changé.", f"The backup {name} is missing. Nothing was changed.")
        for name in last["changed"]:
            image = last["services"][name]
            if self.engine.image(last["images"].get(name) or "none"):
                continue
            # A version written in full can be downloaded again. "latest" cannot.
            if last.get("files") and self.services().get(name) != image:
                self.engine.need(image)
                last["images"][name] = self.engine.image(image)["Id"]
                continue
            raise StepError(f"L'ancienne version de {tools.spelled(name)} n'est plus sur cet ordinateur. Rien n'a été changé.",
                            f"The older version of {tools.spelled(name)} is no longer on this computer. Nothing was changed.")

    def leave_newer_parts(self, files):
        """The older version does not know what was added since, such as
        monitoring or HTTPS: it is taken out first. Measurements are kept."""
        added = json.loads(self.archived(files, ".added"))
        listed = (self.env.get("COMPOSE_FILE") or "docker-compose.yml").split(":")
        # Before 1.1, the monitoring file was another one, on its own.
        gone = [name for name in listed if name in added or (name == monitoring.FILE and release.number(self.memo["from"]) < (1, 1, 0))]
        if monitoring.FILE in gone:
            monitoring.leave(self)
        record = store.load("private/https.json")
        if "setup/https.py" in added and record:
            self.note("undo", unnamed=record["domain"])
            https.take_away(self, record)
        if gone:
            self.write_env(COMPOSE_FILE=":".join(name for name in listed if name not in gone))

    def do_restore(self):
        """Puts a backup back. The current settings are saved first."""
        name = str(self.options.get("backup", ""))
        if name not in [item["name"] for item in backup.existing()]:
            raise StepError("Sauvegarde inconnue.", "Unknown backup.")
        services = self.services()
        before = self.save_settings()
        self.step("restore")
        self.note("restore", backup=name, services=services)
        self.compose("stop", *[one for one in services if one not in ("keeper", "dashboard")])
        backup.restore(name)
        self.step("restore", "done")
        self.restart()
        problems = self.all_good(services, [])
        if problems:
            return self.close("broken", both(
                f"Sauvegarde remise, mais une liaison ne répond pas. Les réglages d'avant sont dans {before}.",
                f"Backup restored, but a connection does not answer. The settings from before are in {before}."), problems)
        return self.close("done", both("Sauvegarde remise en place.", "Backup restored."))

    def do_repair(self):
        """Starts what is stopped, and restarts what no longer answers."""
        services = self.services()
        self.step("restart")
        self.compose("up", "-d")
        stuck = {name.split()[0].lower() for name in self.broken(services, 45)} & set(services)
        if stuck:
            self.compose("restart", *sorted(stuck))
        self.step("restart", "done")
        problems = self.all_good(services, [])
        if problems:
            return self.close("failed", both(f"Ne répond toujours pas : {problems}. Suis le guide « Dépannage ».",
                                             f"Still not answering: {problems}. Follow the \"Something is wrong\" guide."))
        return self.close("done", both("Tout répond à nouveau.", "Everything answers again."))

    # ---- Optional tools ----

    def sync_quality(self):
        """Recyclarr downloads the quality guides from GitHub when it starts,
        and does not answer before that. A fresh start mends a failed download."""
        for left in (2, 1, 0):
            for _ in range(50):
                state = (self.engine.container("recyclarr") or {}).get("State", {})
                if state.get("Health", {}).get("Status") != "starting":
                    break
                time.sleep(1)
            code, _ = self.engine.execute("recyclarr", ["recyclarr", "sync"], timeout=300)
            if code == 0:
                return
            if left:
                self.compose("restart", "--timeout", "5", "recyclarr")
        raise StepError("Les réglages de qualité n'ont pas pu être appliqués.", "The quality settings could not be applied.")

    def do_options(self):
        """Adds or removes optional tools. Your files and settings stay."""
        before = tools.chosen(self.env.get("COMPOSE_PROFILES", tools.INCLUDED))
        wanted = tools.chosen(self.options.get("tools", []))
        added = [name for name in wanted if name not in before]
        removed = [name for name in before if name not in wanted]
        self.enough_space(1_000_000 * sum(tools.TOOLS[name].space for name in added))
        self.note("options", before=before)
        self.step("folders")
        self.make_folders(added)
        self.step("folders", "done")
        try:
            self.write_env(COMPOSE_PROFILES=",".join(wanted))
            services = self.services()
            new = {name: services[name] for tool in added for name in tools.TOOLS[tool].services}
            if new:
                self.pull(new)
            else:
                self.step("pull", "skipped")
            self.step("options")
            store.save("shown/tools.json", wanted)
            self.compose("up", "-d")
            for tool in removed:
                self.remove_tool(tool)
            if "music" in removed:
                with contextlib.suppress(ApiError, OSError):
                    self.stack().unlink_lidarr()
            if "recyclarr" in added:
                self.sync_quality()
            self.step("options", "done")
            problems = self.all_good(services, [])
        except (StepError, EngineError, ApiError, OSError) as error:
            # An optional tool never takes the rest down with it.
            for tool in added:
                self.remove_tool(tool)
            self.write_env(COMPOSE_PROFILES=",".join(before))
            store.save("shown/tools.json", before)
            self.compose("up", "-d")
            raise StepError("Impossible d'ajouter cet outil. Rien d'autre n'a changé.", "This tool could not be added. Nothing else has changed.",
                            getattr(error, "detail", "") or str(error)) from None
        https.write_names(self.env)
        left = [name for name in {*store.load("shown/left.json", []), *removed} if name in tools.EXTRAS and name not in wanted]
        store.save("shown/left.json", sorted(left))
        names = lambda list_: ", ".join(tools.TOOLS[name].name for name in list_)
        fr = [f"Ajouté : {names(added)}."] if added else []
        en = [f"Added: {names(added)}."] if added else []
        if removed:
            fr.append(f"Retiré : {names(removed)}. Ses réglages et tes fichiers sont gardés.")
            en.append(f"Removed: {names(removed)}. Its settings and your files are kept.")
        if problems:
            fr.append(f"Ne répond pas encore : {problems}.")
            en.append(f"Not answering yet: {problems}.")
        return self.close("done", both(" ".join(fr) or "Rien à changer.", " ".join(en) or "Nothing to change."), added=added, removed=removed)

    def make_folders(self, names):
        """Folders of the new tools, created with your account."""
        for tool in names:
            for service in tools.TOOLS[tool].services:
                for inside in {"audiobookshelf": ("config", "metadata")}.get(service, ("",)):
                    os.makedirs(os.path.join(ROOT, "config", service, inside), exist_ok=True)
        wanted = [f"media/{one}" for tool in names for one in tools.TOOLS[tool].folders]
        if not wanted:
            return
        base = self.env["DATA_DIR"]
        if self.env.get("SETUP_FOLDERS") == "separate":
            os.makedirs(base, exist_ok=True)
        me = identity(self.env)
        code, said = self.engine.run(
            IMAGE, ["mkdir", "-p", *(f"/there/{one}" for one in wanted)],
            {"Mounts": [{"Type": "bind", "Source": base, "Target": "/there"}], "CapDrop": ["ALL"], "NetworkMode": "none"}, user=me["user"],
        )
        if code:
            raise StepError(f"Ton compte ne peut pas créer de dossier dans {base}.", f"Your account cannot create a folder in {base}.", said)

    def remove_tool(self, tool):
        """Its containers and images only. Settings and files stay."""
        for service in tools.TOOLS[tool].services:
            found = self.engine.container(service)
            if found and (found["Config"].get("Labels") or {}).get("com.docker.compose.project") == "arr-stack":
                self.engine.remove(service)
                if found["Config"]["Image"] != IMAGE:
                    self.engine.forget(found["Config"]["Image"])

    def write_env(self, **changes):
        """Changes a few lines of .env and leaves every other one as it is."""
        path = os.path.join(ROOT, ".env")
        with open(path, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
        for name, value in changes.items():
            line = f"{name}='{value}'"
            at = [index for index, text in enumerate(lines) if text.startswith(f"{name}=")]
            if at:
                lines[at[-1]] = line
            else:
                lines.append(line)
            self.env[name] = value
        with open(os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        os.replace(path + ".new", path)

    def do_forget(self):
        """Deletes the settings of a tool that was removed. Never your files."""
        tool = self.options.get("tool")
        if tool not in tools.EXTRAS or tool in tools.chosen(self.env.get("COMPOSE_PROFILES", tools.INCLUDED)):
            raise StepError("Retire d'abord cet outil.", "Remove this tool first.")
        kept = self.save_settings()
        self.step("forget")
        for service in tools.EXTRAS[tool].services:
            path = os.path.join(ROOT, "config", service)
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path)
        store.save("shown/left.json", [one for one in store.load("shown/left.json", []) if one != tool])
        self.step("forget", "done")
        name = tools.EXTRAS[tool].name
        return self.close("done", both(f"Réglages de {name} supprimés. Une copie reste dans {kept}. Tes fichiers sont intacts.",
                                       f"Settings of {name} deleted. A copy stays in {kept}. Your files are untouched."))

    # ---- Go further ----

    def do_checkup(self):
        checkup.run(self)

    def do_monitoring(self):
        monitoring.add(self)
        https.write_names(self.env)

    def do_unmonitoring(self):
        monitoring.remove(self)
        https.write_names(self.env)

    def do_https(self):
        https.add(self)

    def do_unhttps(self):
        https.remove(self)

    def do_names(self):
        https.check(self)

    # ---- After a power cut ----

    def go_on(self):
        """Picks up at the last safe point that was written down."""
        self.memo = store.load("private/job.json") or {}
        self.journal = store.Journal.again()
        stage = self.memo.get("stage")
        if stage in ("pull", "backup", "again"):
            # Nothing was changed yet: start over.
            self.journal = store.Journal(self.action, self.plan())
            return getattr(self, f"do_{self.action}")()
        if stage == "restart":
            return self.finish_project() if self.action == "project" else self.start_new()
        if stage in ("files", "back"):
            # Half of the files, or half of a way back: the older version is
            # the one that is complete.
            return self.go_back(self.memo.get("why") or "interrupted")
        if stage == "options":
            # Start again from what .env said before.
            self.write_env(COMPOSE_PROFILES=",".join(self.memo["before"]))
        if stage in ("undo", "restore", "options"):
            self.journal = store.Journal(self.action, self.plan())
            return getattr(self, f"do_{self.action}")()
        return self.close("failed", both("Le travail a été interrompu. Rien n'a été changé.",
                                         "The job was interrupted. Nothing was changed."))


def follow(engine):
    """Prints the journal of the running job until it ends."""
    shown, last = {}, {}
    while True:
        last = store.load("shown/job.json", {})
        lang = settings().get("SETUP_LANG", "en")
        for step in last.get("steps", []):
            state = step["status"]
            if shown.get(step["id"]) != state and state != "waiting":
                shown[step["id"]] = state
                sign = {"running": "...", "done": "[ok]", "skipped": "[--]", "failed": "[!!]"}[state]
                print(sign, step["fr" if lang == "fr" else "en"], flush=True)
        if last.get("state") != "running":
            break
        time.sleep(1)
        if not engine.container(NAME) and store.load("shown/job.json", {}).get("state") == "running":
            print("[!!]", "Le travail a été coupé. Relance la même commande : elle reprend là où il en était." if lang == "fr"
                  else "The job was cut. Run the same command again: it goes on from there.")
            return 1
    print(last["message"]["fr" if lang == "fr" else "en"])
    for item in last.get("items") or []:
        words = "fr" if lang == "fr" else "en"
        print(f"  {upkeep.human(item['size'], words):>9}  {item['name']}  ({item['note'][words]})")
    if last["detail"]:
        print(last["detail"])
    if last["action"] == "checkup" and last["state"] == "done":
        print(checkup.printed("fr" if lang == "fr" else "en"))
    return 0 if last["state"] == "done" else 1


def main():
    how, action = sys.argv[1], sys.argv[2]
    options = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
    if action not in ACTIONS or not isinstance(options, dict):
        sys.exit(2)
    if how == "start":
        engine = Engine()
        for name in store.FOLDERS:
            os.makedirs(store.place(name), mode=0o700, exist_ok=True)
        cut = store.load("private/job.json")
        if cut and not engine.running(NAME):
            launch(engine, cut["action"], cut.get("options"), resume=True)
            follow(engine)
        before = (store.load("shown/job.json") or {}).get("id")
        try:
            launch(engine, action, options)
        except (EngineError, StepError) as error:
            sys.exit(getattr(error, "fr" if settings().get("SETUP_LANG") == "fr" else "en", None) or str(error))
        for _ in range(60):
            if (store.load("shown/job.json") or {}).get("id") != before:
                break
            time.sleep(0.5)
        sys.exit(follow(engine))
    sys.exit(0 if Job(action, options).run("resume" in sys.argv[4:]) else 1)


if __name__ == "__main__":
    main()
