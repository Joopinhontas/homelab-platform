"""A name and a padlock: https://jellyfin.your-name, at home only.

One container, Traefik, made by Terraform from ./terraform. Nothing is opened
on the router: the certificate is proven by a line in your DNS. The keys of
your DNS provider live in state/secrets/dns, one file each, and nowhere else.

    python /app/https.py store    keeps the keys typed in the terminal
"""

import calendar
import ipaddress
import json
import os
import re
import shutil
import socket
import ssl
import sys
import time

import dns
import monitoring
import store
import tools
from engine import SOCKET, EngineError
from stack import ApiError, StepError
from store import both

TERRAFORM = "hashicorp/terraform:1.17.3"  # the same as in scripts/terraform.sh
SPACE = 600_000_000  # bytes of images and tools, measured
SOON = 20 * 86400  # a certificate is renewed 30 days before its end
FOLDER = os.path.join(store.ROOT, "terraform")
VALUES = "terraform.tfvars"
MARK = "# Written by the dashboard or by ./install.sh --https. No secret in here."
KEYS = store.place("secrets", "dns")
NEW, OLD = KEYS + ".new", KEYS + ".old"
# Where each app answers inside the stack. The same ports as dashboard.APPS.
PORTS = {
    "jellyfin": 8096, "seerr": 5055, "lire": 8160, "kavita": 5000, "audiobookshelf": 8000, "navidrome": 4533,
    "radarr": 7878, "sonarr": 8989, "lidarr": 8686, "prowlarr": 9696, "bazarr": 6767, "qbittorrent": 8080,
    "portainer": 9000, "grafana": 3000,
}


def now():
    """What the pages show, or None when it is off."""
    return store.load("shown/https.json")


def ours(found):
    return bool(found) and (found["Config"].get("Labels") or {}).get("arr-stack") == "https"


def first_name(env):
    return "accueil" if env.get("SETUP_LANG") == "fr" else "home"


def names(env, domain):
    """{app: its whole name}, for the apps that are part of the stack now."""
    chosen = tools.chosen(env.get("COMPOSE_PROFILES", tools.INCLUDED))
    absent = {service for tool, one in tools.TOOLS.items() if tool not in chosen for service in one.services}
    if not monitoring.is_on(env):
        absent.add("grafana")
    return {"dashboard": f"{first_name(env)}.{domain}", **{name: f"{name}.{domain}" for name in PORTS if name not in absent}}


# ---- Keys ----


def keep(values, folder=""):
    """One file per key, for your account only."""
    folder = folder or NEW
    os.makedirs(os.path.dirname(folder), mode=0o700, exist_ok=True)
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder, mode=0o700)
    for name, value in values.items():
        with open(os.open(os.path.join(folder, name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as handle:
            handle.write(value)


def accept(data):
    """What came from the page or the terminal: the keys go to their files, the
    rest is returned for the job."""
    provider = str(data.get("provider", ""))
    name = dns.domain(provider, data.get("domain", ""))
    keep(dns.secrets(provider, data.get("secrets")))
    return {"provider": provider, "domain": name}


def forget_new():
    """Keys that no job will use."""
    shutil.rmtree(NEW, ignore_errors=True)


def read_keys(provider):
    found = {}
    for name in dns.KEYS[provider].values():
        try:
            with open(os.path.join(KEYS, name), encoding="utf-8") as handle:
                found[name] = handle.read()
        except OSError:
            raise StepError("La clé de ton nom n'est plus sur cet ordinateur. Recommence depuis le début.",
                            "The key of your name is no longer on this computer. Start again from the beginning.") from None
    return found


def clean(text):
    """Nothing that is printed or shown may hold a key."""
    for folder in (KEYS, NEW, OLD):
        if os.path.isdir(folder):
            for name in os.listdir(folder):
                with open(os.path.join(folder, name), encoding="utf-8") as handle:
                    value = handle.read()
                if value:
                    text = text.replace(value, "***")
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


# ---- Files that Traefik and Terraform read ----


def write(path, text, mode=0o600):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(path + ".new", mode)
    os.replace(path + ".new", path)


def apps_file(env, domain):
    """Which name goes to which app, in the words of Traefik."""
    ports = {**PORTS, "dashboard": 8000, "qbittorrent": int(env.get("QBITTORRENT_PORT") or PORTS["qbittorrent"])}
    routers, services = [], []
    for name, whole in names(env, domain).items():
        routers += [f"    {name}:", f"      rule: Host(`{whole}`)", "      entryPoints: [websecure]", "      middlewares: [padlock]", f"      service: {name}"]
        services += [f"    {name}:", "      loadBalancer:", "        servers:", f"          - url: http://{name}:{ports[name]}"]
    return "\n".join(["# Which name goes to which app. Written by the dashboard: a change made here",
                      "# is lost the next time you add or remove a tool.", "http:", "  routers:", *routers, "  services:", *services,
                      "  middlewares:", "    # For a day, the browser goes straight to https:// for these names.",
                      "    padlock:", "      headers:", "        stsSeconds: 86400", ""])


def values_file(env, settings, port80):
    lines = {
        "project_dir": store.ROOT, "domain": settings["domain"], "dns_provider": dns.TRAEFIK[settings["provider"]],
        "secret_names": list(dns.KEYS[settings["provider"]].values()), "user": f"{env.get('PUID', '1000')}:{env.get('PGID', '1000')}",
        "redirect_http": port80, "timezone": env.get("TZ", "Etc/UTC"),
    }
    wide = max(map(len, lines))
    # "${" would be a piece of code for Terraform.
    return "\n".join([MARK,
                      *(f"{name:<{wide}} = {json.dumps(value, ensure_ascii=False).replace('${', '$${').replace('%{', '%%{')}" for name, value in lines.items()), ""])


def written_by_us():
    try:
        with open(os.path.join(FOLDER, VALUES), encoding="utf-8", errors="replace") as handle:
            return handle.readline().rstrip("\n") == MARK
    except OSError:
        return False


def set_aside(record):
    """Your own values file is never written over: it waits under another name."""
    path = os.path.join(FOLDER, VALUES)
    if not os.path.lexists(path) or written_by_us():
        return
    name, turn = "before-https.tfvars", 1
    while os.path.lexists(os.path.join(FOLDER, name)):
        turn += 1
        name = f"before-https-{turn}.tfvars"
    record["aside"] = name
    store.save("private/https.json", record)
    os.rename(path, os.path.join(FOLDER, name))


def bring_back(record):
    """Removes our values file, never yours, and puts yours back in its place."""
    path, name = os.path.join(FOLDER, VALUES), (record or {}).get("aside")
    if written_by_us():
        os.remove(path)
    if name and not os.path.lexists(path) and os.path.lexists(os.path.join(FOLDER, name)):
        os.rename(os.path.join(FOLDER, name), path)


def aside_note(record):
    name = record.get("aside")
    return both(f" Ton fichier terraform/{VALUES} est gardé sous le nom {name}.", f" Your file terraform/{VALUES} is kept under the name {name}.") if name else both("", "")


def write_names(env):
    """After a tool was added or removed. Does nothing when HTTPS is off."""
    shown = now()
    if not shown:
        return
    write(store.place("traefik", "apps.yml"), apps_file(env, shown["domain"]), 0o644)
    store.save("shown/https.json", {**shown, "names": names(env, shown["domain"])})


# ---- Terraform ----


def terraform(job, *command, timeout=900):
    """The same container as scripts/terraform.sh."""
    env = job.env
    host = {
        "Binds": [f"{env.get('DOCKER_SOCK') or SOCKET}:{SOCKET}", f"{FOLDER}:{FOLDER}", f"{store.place('terraform')}:{store.place('terraform')}"],
        "GroupAdd": [env.get("DOCKER_GID") or "0"], "CapDrop": ["ALL"], "ReadonlyRootfs": True,
        "SecurityOpt": ["no-new-privileges"], "Tmpfs": {"/tmp": "size=64m"},
    }
    code, said = job.engine.run(TERRAFORM, [*command, "-no-color"], host, timeout=timeout, user=f"{env.get('PUID', '1000')}:{env.get('PGID', '1000')}",
                                workdir=FOLDER, env=["HOME=/tmp", "CHECKPOINT_DISABLE=1", "TF_IN_AUTOMATION=1"])
    if code:
        raise StepError("Terraform a refusé une action.", "Terraform refused an action.", clean(said))
    return said


def apply(job):
    job.engine.need(TERRAFORM)
    terraform(job, "init", "-input=false", "-lockfile=readonly")
    terraform(job, "apply", "-input=false", "-auto-approve")


# ---- Adding ----


def private(address):
    try:
        found = ipaddress.ip_address(address)
        return found.version == 4 and found.is_private and not found.is_loopback
    except ValueError:
        return False


def port(job, number):
    """Is this port free? The name of who has it, or None."""
    for one in job.engine.json("GET", "/containers/json"):
        if any(open_.get("PublicPort") == number for open_ in one.get("Ports") or []):
            return one["Names"][0].lstrip("/")
    try:
        host = {"PortBindings": {"80/tcp": [{"HostPort": str(number)}]}, "CapDrop": ["ALL"]}
        job.engine.run("python:3-alpine", ["true"], host, ports=["80/tcp"], timeout=30)
        return None
    except EngineError as error:
        if any(word in str(error) for word in ("already allocated", "already in use", "not available", "failed to bind", "privileged port")):
            return "?"
        raise


def look_around(job, mine):
    """Everything that could stop us, before anything is changed."""
    address = job.env.get("LAN_IP", "")
    if not private(address):
        raise StepError(
            "Je ne connais pas l'adresse de cet ordinateur à la maison. Relance ./install.sh, puis recommence. Rien n'a été changé.",
            "I do not know the address of this computer at home. Run ./install.sh again, then try again. Nothing was changed.", address)
    found = job.engine.container("traefik")
    if found and not ours(found):
        raise StepError(
            "Tu as déjà un conteneur qui s'appelle traefik. Retire-le, puis recommence. Rien n'a été changé. S'il vient de l'ancien Terraform de ce projet, lis docs/platform.fr.md.",
            "You already have a container called traefik. Remove it, then try again. Nothing was changed. If it comes from the older Terraform of this project, read docs/platform.md.")
    if os.path.exists(os.path.join(FOLDER, "terraform.tfstate")):
        raise StepError(
            "L'ancien Terraform de ce projet a laissé un fichier terraform/terraform.tfstate. Lis docs/platform.fr.md pour le retirer. Rien n'a été changé.",
            "The older Terraform of this project left a file, terraform/terraform.tfstate. Read docs/platform.md to remove it. Nothing was changed.")
    if ours(found) and found["State"]["Running"]:
        return any("80" == one["HostPort"] for all_ in (found["HostConfig"].get("PortBindings") or {}).values() for one in all_ or [])
    who = port(job, 443)
    if who:
        named = who != "?"
        raise StepError(
            f"Le port 443 est déjà pris par {'le conteneur ' + who if named else 'un autre programme'}. Le cadenas en a besoin. Arrête-le, puis recommence. Rien n'a été changé.",
            f"Port 443 is already used by {'the container ' + who if named else 'another program'}. The padlock needs it. Stop it, then try again. Nothing was changed.")
    job.room(SPACE if not mine else 0)
    return port(job, 80) is None  # nice to have: sends http:// to https://


def promote():
    """The new keys take the place of the old ones, which wait aside."""
    if not os.path.isdir(NEW):
        if os.path.isdir(KEYS):
            return  # already done, before a power cut
        raise StepError("Il manque la clé de ton nom. Recommence depuis le début.", "The key of your name is missing. Start again from the beginning.")
    shutil.rmtree(OLD, ignore_errors=True)
    if os.path.isdir(KEYS):
        os.rename(KEYS, OLD)
    os.rename(NEW, KEYS)


def add(job):
    """Can be run again with the same name, to change its key."""
    options = job.options
    settings = {"provider": options["provider"], "domain": dns.domain(options["provider"], options["domain"])}
    mine = job.memo["mine"] if "mine" in job.memo else store.load("private/https.json")
    if mine and mine["domain"] != settings["domain"]:
        forget_new()
        raise StepError(f"{mine['domain']} est déjà en place. Retire-le d'abord.", f"{mine['domain']} is already in place. Remove it first.")
    working = bool(mine) and mine.get("ready", False)
    begun = job.memo.get("begun", False)  # by this same job, before a power cut
    job.note("again", mine=mine)
    try:
        job.step("ports")
        port80 = look_around(job, mine)
        note = None if port80 else both("Le port 80 est pris : tape bien https:// devant le nom.", "Port 80 is in use: type https:// in front of the name.")
        job.step("ports", "done", note)
        begun = True
        job.note("again", begun=True)
        promote()
        # After a power cut, the line written in your DNS is already known here.
        record = {**(store.load("private/https.json") or {}), **settings}
        if options.get("prepare") is True:
            return prepared(job, record, port80)
        job.step("names")
        by_hand = point(job, record)
        job.step("names", "skipped" if by_hand else "done")
        job.step("traefik")
        lay(job, record, port80)
        apply(job)
        if working:  # it reads its keys when it starts
            job.engine.ask("POST", "/containers/traefik/restart")
        job.step("traefik", "done")
        job.step("certificate")
        until = certificate(job, record)
        job.step("certificate", "done")
    except (StepError, EngineError, ApiError, OSError) as error:
        fr, en = getattr(error, "fr", "Le nom n'a pas pu être mis en place."), getattr(error, "en", "The name could not be set up.")
        detail = clean(getattr(error, "detail", "") or ("" if hasattr(error, "fr") else str(error)))
        if begun:
            put_back(job, mine, working)
        else:
            forget_new()  # nothing else was touched
        raise StepError(fr, en, detail) from None
    shutil.rmtree(OLD, ignore_errors=True)
    return reach(job, record, until, by_hand)


def lay(job, record, port80):
    """Everything that Traefik and Terraform read."""
    for name in ("traefik", "certificates", "terraform"):
        os.makedirs(store.place(name), mode=0o700, exist_ok=True)
    write(store.place("traefik", "apps.yml"), apps_file(job.env, record["domain"]), 0o644)
    set_aside(record)
    write(os.path.join(FOLDER, VALUES), values_file(job.env, record, port80), 0o644)
    store.save("private/https.json", record)


def prepared(job, record, port80):
    """The guided way: you run Terraform yourself, step by step."""
    lay(job, record, port80)
    shutil.rmtree(OLD, ignore_errors=True)
    for name in ("names", "traefik", "certificate", "reach"):
        job.step(name, "skipped")
    more = aside_note(record)
    return job.close("done", both(f"Tout est prêt pour {record['domain']}. Rien n'est encore démarré.{more['fr']}", f"Everything is ready for {record['domain']}. Nothing is started yet.{more['en']}"))


def point(job, record):
    """Writes the line in your DNS. True when you have to do it yourself."""
    service = dns.PROVIDERS[record["provider"]](read_keys(record["provider"]))
    try:
        line = service.point(record["domain"], job.env["LAN_IP"], record.get("line"))
    except dns.ByHand:
        return True
    if line:
        record["line"] = line
        store.save("private/https.json", record)
    return False


def put_back(job, mine, working):
    """A first try that fails leaves nothing. Otherwise the older keys return."""
    if not working:
        take_away(job, store.load("private/https.json") or mine)
        return
    if os.path.isdir(OLD):
        shutil.rmtree(KEYS, ignore_errors=True)
        os.rename(OLD, KEYS)
    forget_new()
    store.save("private/https.json", mine)
    write(os.path.join(FOLDER, VALUES), values_file(job.env, mine, redirected(job)), 0o644)
    try:
        apply(job)
        job.engine.ask("POST", "/containers/traefik/restart")
    except (StepError, EngineError, OSError) as error:
        print(f"https: {type(error).__name__}", file=sys.stderr)


def redirected(job):
    found = job.engine.container("traefik")
    return not found or any(one["HostPort"] == "80" for all_ in (found["HostConfig"].get("PortBindings") or {}).values() for one in all_ or [])


# ---- The certificate ----

REFUSALS = (
    (("ratelimited", "too many"), "Let's Encrypt a déjà reçu trop de demandes pour ce nom. Attends quelques heures, puis recommence.",
     "Let's Encrypt received too many requests for this name. Wait a few hours, then try again."),
    (("401", "403", "unauthorized", "forbidden", "invalid token", "not been granted", "invalid_credential", "responsetext: ko", ": ko", "(ko)", "authentication error"),
     "Ton fournisseur a refusé la clé pendant la demande du certificat. Vérifie ses droits, puis recommence.",
     "Your provider refused the key while asking for the certificate. Check its rights, then try again."),
    (("propagation", "time limit exceeded", "nxdomain", "no txt record", "incorrect txt record"),
     "Let's Encrypt n'a pas encore vu la preuve dans ton DNS. C'est souvent une question de minutes : recommence.",
     "Let's Encrypt did not see the proof in your DNS yet. It is often a matter of minutes: try again."),
    (("i/o timeout", "no such host", "connection refused", "network is unreachable", "server misbehaving"),
     "Internet ou le DNS ne répond pas depuis Traefik. Vérifie ta connexion, puis recommence.",
     "The internet or the DNS does not answer from Traefik. Check your connection, then try again."),
)


def refusal(engine):
    """The last reason why no certificate came, or None while it is trying."""
    began = ((engine.container("traefik") or {}).get("State") or {}).get("StartedAt", "")[:19]
    logs = engine.logs("traefik", tail="200", since=calendar.timegm(time.strptime(began, "%Y-%m-%dT%H:%M:%S")) if began else 0)
    lines = [line for line in clean(logs).splitlines() if "ERR" in line and ("acme" in line.lower() or "certificate" in line.lower())]
    if not lines:
        return None
    last = lines[-1]
    for words, fr, en in REFUSALS:
        if any(word in last.lower() for word in words):
            return StepError(fr, en, last[-900:])
    return StepError("Let's Encrypt n'a pas donné le certificat.", "Let's Encrypt did not give the certificate.", last[-900:])


def arrived(domain):
    """Is the certificate of this name on the disk?"""
    try:
        with open(store.place("certificates", "acme.json"), encoding="utf-8") as handle:
            every = json.load(handle)
    except (OSError, ValueError):
        return False
    return any(one["domain"]["main"] == f"*.{domain}" for one in ((every.get("home") or {}).get("Certificates") or []))


def end_of(name, host="traefik", door=8443):
    """Opens the padlock like a browser would. Returns the day it ends."""
    context = ssl.create_default_context()
    with socket.create_connection((host, door), timeout=8) as line, context.wrap_socket(line, server_hostname=name) as safe:
        return int(ssl.cert_time_to_seconds(safe.getpeercert()["notAfter"]))


def certificate(job, record):
    """Waits for it. Gandi and OVHcloud need the longest."""
    name = f"{first_name(job.env)}.{record['domain']}"
    deadline = time.monotonic() + (25 if record["provider"] in ("gandi", "ovh") else 12) * 60
    problem = ""
    while time.monotonic() < deadline:
        if arrived(record["domain"]):
            try:
                return end_of(name)
            except OSError as error:  # Traefik takes a second to use it
                problem = str(error)
        else:
            why = refusal(job.engine)
            if why:
                raise why
            if job.falling("traefik"):
                raise StepError("Traefik ne démarre pas.", "Traefik does not start.", clean(job.engine.logs("traefik", tail="8")))
        time.sleep(3)
    raise StepError("Le certificat n'est pas arrivé à temps. Recommence dans une heure.", "The certificate did not come in time. Try again in an hour.",
                    problem or clean(job.engine.logs("traefik", tail="8")))


# ---- Does the name work from here? ----


def there(name, address):
    """None when the name opens the right door, or the reason why not."""
    try:
        found = {one[4][0] for one in socket.getaddrinfo(name, 443, socket.AF_INET, socket.SOCK_STREAM)}
    except OSError:
        found = set()
    if address in found:
        try:
            end_of(name, address, 443)
            return None
        except OSError:
            return "closed"
    try:
        known = dns.seen(name)
    except StepError:
        known = []
    # Everybody knows the name, but not the DNS of this house.
    return "router" if address in known else "record"


def settle(env, record, until, why):
    """Written once the certificate is there: what the page shows."""
    whole = names(env, record["domain"])
    store.save("private/https.json", {**record, "ready": True})
    store.save("shown/https.json", {
        "state": "blocked" if why else "on", "why": why or "", "domain": record["domain"], "home": whole["dashboard"], "names": whole,
        "provider": record["provider"], "record": {"name": f"*.{record['domain']}", "value": env["LAN_IP"]},
        "since": (now() or {}).get("since") or int(time.time()), "until": until,
    })


def reach(job, record, until, by_hand=False, patience=90):
    """The last step: tries the address."""
    job.step("reach")
    whole = names(job.env, record["domain"])
    deadline = time.monotonic() + (0 if by_hand else patience)
    while (why := there(whole["dashboard"], job.env["LAN_IP"])) and time.monotonic() < deadline:
        time.sleep(5)
    settle(job.env, record, until, why)
    job.step("reach", "failed" if why else "done")
    more = aside_note(record)
    if why:
        return job.close("done", both("Le certificat est prêt, mais le nom ne mène pas encore ici. Suis les étapes affichées dans Aller plus loin." + more["fr"],
                                      "The certificate is ready, but the name does not lead here yet. Follow the steps shown in Go further." + more["en"]))
    return job.close("done", both(f"C'est prêt : https://{whole['dashboard']}" + (f" .{more['fr']}" if more["fr"] else ""),
                                  f"Ready: https://{whole['dashboard']}" + (f" .{more['en']}" if more["en"] else "")))


def check(job):
    """Tries again, after you changed something on the router or in your DNS."""
    record = store.load("private/https.json")
    if not record or not ours(job.engine.container("traefik")):
        raise StepError("Aucun nom n'est en place.", "No name is in place.")
    job.step("names")
    try:
        by_hand = point(job, record) if record.get("line") else True
    except StepError:
        by_hand = True  # the key may be too old: the page will say so
    job.step("names", "skipped" if by_hand else "done")
    job.step("certificate")
    until = certificate(job, record)
    job.step("certificate", "done")
    return reach(job, record, until, patience=15)


def look(job):
    """Every night: is the certificate still renewed?"""
    shown = now()
    if not shown:
        return
    try:
        store.save("shown/https.json", {**shown, "until": end_of(shown["home"]), "read": int(time.time())})
    except OSError as error:
        print(f"https: {type(error).__name__}", file=sys.stderr)


def warning():
    """One sentence for the home page, or nothing."""
    shown = now()
    if not shown or shown["until"] - time.time() > SOON:
        return {}
    days = max(0, int((shown["until"] - time.time()) / 86400))
    return {"https": both(f"Le certificat de {shown['domain']} n'a pas été renouvelé. Il s'arrête dans {days} jours.",
                          f"The certificate of {shown['domain']} was not renewed. It stops in {days} days.")}


# ---- Updates and removal ----


def refresh(job):
    """The files of the project have changed: Traefik may have a new version."""
    record = store.load("private/https.json")
    if not record or not now():
        return
    try:
        before = (job.engine.container("traefik") or {}).get("Config", {}).get("Image")
        lay(job, record, redirected(job))
        apply(job)
        after = (job.engine.container("traefik") or {}).get("Config", {}).get("Image")
        if before and before != after:
            job.engine.forget(before)
    except (StepError, EngineError, OSError) as error:
        print(f"https: {clean(str(getattr(error, 'detail', '') or error))}", file=sys.stderr, flush=True)


def take_away(job, record):
    """Our container, our files, our line in your DNS. Returns False when that
    line is still there."""
    line, gone = (record or {}).get("line"), True
    if line:
        try:
            dns.PROVIDERS[record["provider"]](read_keys(record["provider"])).forget(record["domain"], line)
        except (StepError, dns.ByHand, KeyError, TypeError):
            gone = False
    found = job.engine.container("traefik")
    image = found["Config"]["Image"] if ours(found) else None
    if os.path.isfile(store.place("terraform", "terraform.tfstate")) and written_by_us():
        try:
            job.engine.need(TERRAFORM)
            terraform(job, "init", "-input=false", "-lockfile=readonly")
            terraform(job, "destroy", "-input=false", "-auto-approve")
        except (StepError, EngineError, OSError) as error:
            print(f"https: {clean(str(getattr(error, 'detail', '') or error))}", file=sys.stderr, flush=True)
    if ours(job.engine.container("traefik")):
        job.engine.remove("traefik")
    for one in filter(None, (image, TERRAFORM)):
        job.engine.forget(one)
    for folder in (store.place("traefik"), store.place("certificates"), store.place("terraform"), KEYS, NEW, OLD, os.path.join(FOLDER, ".terraform")):
        if os.path.isdir(folder) and not os.path.islink(folder):
            shutil.rmtree(folder)
    bring_back(record)
    store.drop("private/https.json")
    store.drop("shown/https.json")
    store.unlearn("https")
    return gone


def remove(job):
    record = store.load("private/https.json")
    if not record and not ours(job.engine.container("traefik")) and not os.path.isdir(KEYS):
        raise StepError("Aucun nom n'est en place.", "No name is in place.")
    job.note("again")
    job.step("clean")
    gone = take_away(job, record)
    job.step("clean", "done")
    fr, en = "Le nom et le HTTPS sont retirés. Les adresses habituelles marchent toujours.", "The name and HTTPS are removed. The usual addresses still work."
    if record and not (gone and record.get("line")):
        where = dns.NAMES[record["provider"]]
        fr += f" Chez {where}, *.{record['domain']} mène encore à cet ordinateur : efface cette adresse sur leur site."
        en += f" At {where}, *.{record['domain']} still leads to this computer: delete that address on their site."
    return job.close("done", both(fr, en))


# ---- From the terminal ----


def main():
    """Reads NAME=value lines, so that a key never shows up in the list of
    running programs. Prints what the job needs."""
    given = dict(line.rstrip("\n").split("=", 1) for line in sys.stdin if "=" in line)
    french = given.get("lang") == "fr"
    try:
        print(json.dumps(accept({"provider": given.get("provider"), "domain": given.get("domain"), "secrets": given})))
        return 0
    except StepError as error:
        print(error.fr if french else error.en, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
