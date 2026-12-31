"""Monitoring: added, removed and read here.

The services are in docker-compose.monitoring.yml, their settings in
./monitoring. The keeper writes what each app takes (measure) and reads the
alerts (alerts): no service needs special rights for that.
"""

import json
import os
import secrets
import shutil
import time
import urllib.parse

import store
from engine import EngineError
from stack import Api, ApiError, StepError
from store import both

FILE = "docker-compose.monitoring.yml"
SERVICES = ("grafana", "prometheus", "loki", "alloy", "docker-reader", "node-exporter")
VOLUMES = ("prometheus_data", "loki_data", "alloy_data")
SPACE = 3_600_000_000  # bytes of images, measured
PORT = 3000
PROMETHEUS = "http://prometheus:9090"

PANELS = (
    both("La place prise sur chaque disque, et dans combien de temps il sera plein", "The space used on each disk, and when it will be full"),
    both("Le processeur et la mémoire", "The processor and the memory"),
    both("Ce que prend chaque application", "What each app takes"),
    both("Les températures, si l'ordinateur les donne", "The temperatures, if the computer gives them"),
    both("Les journaux de toutes les applications, au même endroit", "The logs of all the apps, in one place"),
)
# The same names and sentences as monitoring/prometheus/rules.yml.
ALERTS = {
    "DiskFull": both("Disque rempli à plus de 90 %", "Disk more than 90% full"),
    "MemoryFull": both("Mémoire presque pleine depuis 10 minutes", "Memory almost full for 10 minutes"),
    "AppDown": both("Une application est tombée depuis 5 minutes", "An app has been down for 5 minutes"),
    "TooHot": both("L'ordinateur chauffe trop", "The computer is too hot"),
}


def is_on(env):
    return FILE in env.get("COMPOSE_FILE", "").split(":")


# ---- Adding and removing ----


def files(env, on):
    names = [name for name in (env.get("COMPOSE_FILE") or "docker-compose.yml").split(":") if name != FILE]
    return ":".join([*names, FILE] if on else names)


def free_port(engine, image, wanted):
    """The usual port, or the same plus 10000 when another program has it."""
    for port in range(wanted, 65536, 10000):
        try:
            host = {"PortBindings": {"80/tcp": [{"HostPort": str(port)}]}, "CapDrop": ["ALL"]}
            engine.run(image, ["true"], host, ports=["80/tcp"], timeout=30)
            return port
        except EngineError as error:
            if not any(word in str(error) for word in ("already allocated", "already in use", "not available", "failed to bind")):
                raise
    raise StepError("Aucun port libre pour Grafana.", "No free port for Grafana.")


def ours(found):
    return bool(found) and (found["Config"].get("Labels") or {}).get("com.docker.compose.project") == "arr-stack"


def add(job):
    """Can be run again at any time: it also puts your password back in Grafana."""
    # After a power cut, what .env said before the first try is still known.
    before = job.memo.get("before") or job.env.get("COMPOSE_FILE") or "docker-compose.yml"
    first = not is_on({"COMPOSE_FILE": before})
    taken = [name for name in SERVICES if (found := job.engine.container(name)) and not ours(found)]
    if taken:
        raise StepError(
            f"Tu as déjà un conteneur qui s'appelle {', '.join(taken)}. Renomme-le ou retire-le, puis recommence. Rien n'a été changé.",
            f"You already have a container called {', '.join(taken)}. Rename or remove it, then try again. Nothing was changed.")
    job.enough_space(SPACE if first else 0)
    job.save_settings()
    job.note("again", before=before)
    kept = os.path.isdir(os.path.join(store.ROOT, "config", "grafana"))
    prepare()
    door = secrets.token_urlsafe(24)
    write_secret("grafana", door)
    try:
        if not job.engine.running("grafana"):
            job.write_env(GRAFANA_PORT=str(free_port(job.engine, "python:3-alpine", int(job.env.get("GRAFANA_PORT") or PORT))))
        job.write_env(COMPOSE_FILE=files(job.env, True))
        services = {name: image for name, image in job.services().items() if name in SERVICES}
        job.pull(services)
        job.step("begin")
        job.compose("up", "-d", *(name for name in SERVICES if name != "grafana"))
        # It reads its first password when it starts.
        job.compose("up", "-d", "--no-deps", "--force-recreate", "grafana")
        ready(job)
        job.step("begin", "done")
        job.step("account")
        mine = account(job, door)
        job.step("account", "done" if mine else "failed")
        store.save("shown/monitoring.json", {"state": "on", "port": int(job.env["GRAFANA_PORT"]), "since": int(time.time()), "account": mine})
        job.step("measure")
        problem = arriving(job)
        job.step("measure", "failed" if problem else "done")
    except (StepError, EngineError, ApiError, OSError) as error:
        if first:  # an option never leaves half of itself behind
            job.write_env(COMPOSE_FILE=before)
            take_away(job, keep=kept)
        raise StepError("La surveillance n'a pas pu démarrer. Tes applications n'ont pas bougé.", "Monitoring could not start. Your apps were not touched.",
                        getattr(error, "detail", "") or str(error)) from None
    fr, en = "La surveillance est en place.", "Monitoring is in place."
    if not mine:
        fr += " Mais ton compte n'a pas pu être créé dans Grafana : réessaie depuis la page Surveillance."
        en += " But your account could not be created in Grafana: try again from the Monitoring page."
    if problem:
        fr += f" Pas encore de mesure de : {problem}."
        en += f" No measurement yet from: {problem}."
    return job.close("done", both(fr, en))


def ready(job, patience=180):
    """Waits until Grafana answers. Says why when it never does."""
    deadline = time.monotonic() + patience
    while True:
        try:
            return Api("http://grafana:3000")("GET", "/api/health", timeout=5)
        except (ApiError, OSError):
            pass
        if job.falling("grafana") or time.monotonic() > deadline:
            raise StepError("Grafana ne démarre pas.", "Grafana does not start.", job.engine.logs("grafana", tail="8"))
        time.sleep(2)


def prepare():
    os.makedirs(os.path.join(store.ROOT, "config", "grafana"), exist_ok=True)
    os.makedirs(store.place("secrets"), mode=0o700, exist_ok=True)
    os.chmod(store.place("secrets"), 0o700)
    os.makedirs(store.place("metrics"), mode=0o755, exist_ok=True)
    # node-exporter reads it with an account that has no right at all.
    os.chmod(store.place("metrics"), 0o755)


def write_secret(name, value):
    path = store.place("secrets", name)
    with open(os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as handle:
        handle.write(value)
    os.replace(path + ".tmp", path)


def account(job, door):
    """The first password is random, and nobody has seen it. Whoever knows
    yours right now (the dashboard, or the terminal) uses it once to put your
    login in its place: see links.grafana."""
    code, said = job.engine.execute(
        "grafana", ["sh", "-c", "grafana cli admin reset-admin-password --password-from-stdin < /run/arr/first-password"], timeout=120)
    if code:
        raise StepError("Grafana refuse son premier mot de passe.", "Grafana refuses its first password.", said.decode("utf-8", "replace"))
    asked = int(time.time())
    store.save("shown/door.json", {"password": door, "when": asked})
    try:
        for _ in range(90):
            done = store.load("shown/linked.json", {}).get("grafana") or {}
            if done.get("when", 0) >= asked:
                return done["ok"]
            time.sleep(1)
        return False
    finally:
        store.drop("shown/door.json")


def opening():
    """Waits until Grafana takes its first password. False when the job ends
    without it. Its download may take a while before that."""
    asked, began = time.time(), False
    while time.time() - asked < 3600:
        door = store.load("shown/door.json")
        if door and door["when"] >= int(asked):
            return True
        job = store.load("shown/job.json") or {}
        began = began or (job.get("action") == "monitoring" and job.get("started", 0) >= int(asked) - 1)
        if (began and job.get("state") != "running") or (not began and time.time() - asked > 60):
            return False
        time.sleep(0.5)
    return False


def ask(query, timeout=10):
    """One question to Prometheus: [({labels}, value)]."""
    answer = Api(PROMETHEUS)("GET", f"/api/v1/query?{urllib.parse.urlencode({'query': query})}", timeout=timeout)
    return [(one["metric"], float(one["value"][1])) for one in answer["data"]["result"]]


def arriving(job, patience=150):
    """Waits for real measurements. Returns the names of what is missing."""
    wanted = {"node-exporter": 'up{instance="node-exporter:9100"} == 1', "Loki": "loki_distributor_lines_received_total > 0", "Grafana": 'up{instance="grafana:3000"} == 1'}
    if "keeper" in job.env.get("COMPOSE_PROFILES", ""):
        wanted["keeper"] = "arr_app_up"
    deadline = time.monotonic() + patience
    while True:
        try:
            wanted = {name: query for name, query in wanted.items() if not ask(query)}
        except (ApiError, OSError, KeyError):
            pass
        if not wanted or time.monotonic() > deadline:
            return ", ".join(wanted)
        time.sleep(3)


def remove(job):
    keep = job.options.get("keep") is not False
    there = is_on(job.env) or any(ours(job.engine.container(name)) for name in SERVICES)
    # Measurements kept the last time can still be deleted.
    if not there and (keep or not os.path.isdir(store.place("metrics"))):
        raise StepError("La surveillance n'est pas en place.", "Monitoring is not in place.")
    kept = job.save_settings()
    job.step("stop")
    job.write_env(COMPOSE_FILE=files(job.env, False))
    unseen()
    job.step("stop", "done")
    job.step("clean")
    take_away(job, keep)
    job.step("clean", "done")
    store.save("shown/measurements.json", {"kept": keep})
    if keep:
        return job.close("done", both("Surveillance retirée. Les mesures sont gardées.", "Monitoring removed. The measurements are kept."))
    if not there:
        return job.close("done", both(f"Mesures effacées. Tes réglages de Grafana restent dans la sauvegarde {kept}.",
                                      f"Measurements deleted. Your Grafana settings stay in the backup {kept}."))
    return job.close("done", both(f"Surveillance et mesures effacées. Tes réglages de Grafana restent dans la sauvegarde {kept}.",
                                  f"Monitoring and measurements deleted. Your Grafana settings stay in the backup {kept}."))


def unseen():
    store.drop("shown/monitoring.json")
    store.drop("shown/alerts.json")


def leave(job):
    """Going back to a version of the project that has no monitoring."""
    unseen()
    take_away(job, True)
    store.save("shown/measurements.json", {"kept": True})


def take_away(job, keep):
    """Our containers, their network and their images. Never anyone else's."""
    engine = job.engine
    images = []
    for name in SERVICES:
        found = engine.container(name)
        if ours(found):
            images.append(found["Config"]["Image"])
            engine.remove(name)
    engine.drop("networks", "arr-stack_monitoring")
    for image in images:
        engine.forget(image)
    if not keep:
        for name in VOLUMES:
            engine.drop("volumes", f"arr-stack_{name}")
        for path in (os.path.join(store.ROOT, "config", "grafana"), store.place("metrics")):
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path)
    store.drop("secrets/grafana")
    store.unlearn("monitoring")


# ---- What the keeper does every 30 seconds ----


def measure(engine):
    """What each app takes, in the words of Prometheus."""
    lines = {"up": [], "memory": [], "cpu": []}
    for one in engine.json("GET", "/containers/json", all=1, filters=json.dumps({"label": ["com.docker.compose.project=arr-stack"]})):
        name = one["Names"][0].lstrip("/")
        runs = one["State"] == "running"
        lines["up"].append(f'arr_app_up{{app="{name}"}} {int(runs)}')
        if not runs:
            continue
        try:
            now = engine.json("GET", f"/containers/{one['Id']}/stats", timeout=10, stream="false", **{"one-shot": "true"})
        except (EngineError, OSError, ValueError):
            continue  # it has just stopped
        memory = now.get("memory_stats") or {}
        if "usage" in memory:
            # Files kept in memory only because there is room are not counted.
            kept = memory.get("stats") or {}
            held = memory["usage"] - kept.get("inactive_file", 0) - kept.get("active_file", 0)
            lines["memory"].append(f'arr_app_memory_bytes{{app="{name}"}} {max(0, held)}')
        used = ((now.get("cpu_stats") or {}).get("cpu_usage") or {}).get("total_usage")
        if used is not None:
            lines["cpu"].append(f'arr_app_cpu_seconds_total{{app="{name}"}} {used / 1e9:.3f}')
    text = []
    for key, name, kind, about in (("up", "arr_app_up", "gauge", "1 when the app runs"), ("memory", "arr_app_memory_bytes", "gauge", "Memory held by the app"),
                                   ("cpu", "arr_app_cpu_seconds_total", "counter", "Processor time used by the app")):
        text += [f"# HELP {name} {about}", f"# TYPE {name} {kind}", *lines[key]]
    path = store.place("metrics", "apps.prom")
    with open(os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644), "w", encoding="utf-8") as handle:
        handle.write("\n".join(text) + "\n")
    os.chmod(path + ".tmp", 0o644)
    os.replace(path + ".tmp", path)


def alerts():
    """{name: None without a sensor, [] when quiet, or what it is about}."""
    found = {name: [] for name in ALERTS}
    for group in Api(PROMETHEUS)("GET", "/api/v1/rules?type=alert", timeout=8)["data"]["groups"]:
        for rule in group["rules"]:
            if rule["name"] in found:
                found[rule["name"]] = sorted({(one["labels"].get("app") or one["labels"].get("disk") or one["labels"].get("sensor") or "")
                                              for one in rule.get("alerts") or [] if one["state"] == "firing"})
    if not found["TooHot"] and not ask("arr_temperature_celsius"):
        found["TooHot"] = None
    return found


DISKS = {"system": both("Système", "System"), "media": both("Médias", "Media"), "movies": both("Films", "Movies"),
         "shows": both("Séries", "Shows"), "downloads": both("Téléchargements", "Downloads")}


def spoken(found, spelled):
    """One sentence for each alert that is on, for the home page."""
    said = {}
    for name, about in (found or {}).items():
        if about and name in ALERTS:
            words = {lang: ", ".join(DISKS[one][lang] if one in DISKS else spelled(one) for one in about if one) for lang in ("fr", "en")}
            fr, en = ALERTS[name]["fr"], ALERTS[name]["en"]
            said[name] = both(f"{fr} : {words['fr']}" if words["fr"] else fr, f"{en}: {words['en']}" if words["en"] else en)
    return said
