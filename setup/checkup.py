"""Security checkup: looks, compares, explains. It changes nothing.

Three sources: a few settings of the computer (probe.py, in a container of its
own), what Docker knows of its containers, and what the apps answer to somebody
without a password. What cannot be seen from here is said, never guessed.
"""

import json
import os
import re
import shutil
import time
import urllib.error
import urllib.request

import backup
import store
import tools
from engine import EngineError
from stack import StepError
from store import both

# Mounted read only, one by one, when they exist. No key is on this list.
FILES = (
    "/etc/ssh/sshd_config", "/etc/ssh/sshd_config.d", "/etc/ufw/ufw.conf", "/etc/apt/apt.conf.d", "/etc/docker/daemon.json",
    "/etc/systemd/system/multi-user.target.wants", "/etc/systemd/system/sockets.target.wants", "/run/reboot-required", "/etc/passwd",
)
# A page of each app that only somebody signed in may read.
PRIVATE_PAGES = {
    "radarr": (7878, "/initialize.json"), "sonarr": (8989, "/initialize.json"), "prowlarr": (9696, "/initialize.json"),
    "lidarr": (8686, "/initialize.json"), "bazarr": (6767, "/api/system/status"), "qbittorrent": (8080, "/api/v2/app/preferences"),
    "seerr": (5055, "/api/v1/settings/main"), "jellyfin": (8096, "/System/Info"), "lire": (8160, "/api/admin/settings"),
    "kavita": (5000, "/api/library/libraries"), "audiobookshelf": (8000, "/api/libraries"), "navidrome": (4533, "/api/song"),
    "portainer": (9000, "/api/endpoints"), "grafana": (3000, "/api/user"), "dashboard": (8000, "/api/sheet"),
}
# Those that need the Docker socket to work.
HOLDERS = {"keeper": "keeper", "portainer": "Portainer", "docker-reader": "docker-reader", "arr-job": "arr-job"}

# Compares the apps with a public list of flaws. Pinned by its fingerprint: a
# version of this tool was once replaced by a trapped one (March 2026).
SCANNER = "aquasec/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36"
LIST_SIZE = 1_900_000_000  # the list of flaws, on disk
FLAWS = ("flaws",)  # folder below ./state, removed at the end


# ---- Looking ----


def settings(job):
    """The facts of probe.py, or None when they are out of reach."""
    if not supported(job.engine.info()["OperatingSystem"]):
        return None
    left = list(FILES)
    while left:
        mounts = [{"Type": "bind", "Source": path, "Target": f"/look{path}", "ReadOnly": True} for path in left]
        mounts.append({"Type": "bind", "Source": os.path.join(store.ROOT, "setup", "probe.py"), "Target": "/probe.py", "ReadOnly": True})
        host = {"Mounts": mounts, "NetworkMode": "none", "CapDrop": ["ALL"], "ReadonlyRootfs": True, "SecurityOpt": ["no-new-privileges"]}
        me = f"{job.env.get('PUID', '1000')}:{job.env.get('PGID', '1000')}"
        try:
            code, said = job.engine.run("python:3-alpine", ["python", "/probe.py"], host, timeout=60, user=me, env=[f"ACCOUNT={job.env.get('PUID', '1000')}"])
        except EngineError as error:
            # Docker names the first file that does not exist: go on without it.
            missing = [path for path in left if re.search(rf"path does not exist: {re.escape(path)}$", str(error).strip())]
            if not missing:
                raise
            left.remove(missing[0])
            continue
        if code:
            raise StepError("Les réglages n'ont pas pu être lus.", "The settings could not be read.", said)
        return json.loads(said)
    return None


def supported(system):
    return bool(re.match(r"(Ubuntu|Debian)\b", system))


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


def closed(name, port, path):
    """True when the app refuses a stranger, None when it does not answer."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _Stay)
    try:
        with opener.open(f"http://{name}:{port}{path}", timeout=8):
            return False
    except urllib.error.HTTPError as error:
        return True if error.code in (301, 302, 303, 307, 401, 403) else None
    except (OSError, ValueError):
        return None


def doors(job, names):
    pages = {name: PRIVATE_PAGES[name] for name in names if name in PRIVATE_PAGES}
    if "qbittorrent" in pages:
        pages["qbittorrent"] = (int(job.env.get("QBITTORRENT_PORT", "8080")), pages["qbittorrent"][1])
    return {name: closed(name, *page) for name, page in pages.items()}


def containers(engine):
    """Name, project, open ports and powers of every container that runs."""
    found = []
    for one in engine.json("GET", "/containers/json"):
        full = engine.container(one["Id"])
        if not full or one["Labels"].get("arr-stack") == "terminal":
            continue  # gone since, or the one that runs this checkup
        ports = [bound for binds in (full["NetworkSettings"].get("Ports") or {}).values() for bound in binds or []]
        found.append({
            "name": full["Name"].lstrip("/"), "ours": one["Labels"].get("com.docker.compose.project") == "arr-stack",
            "open": any(bound["HostIp"] in ("", "0.0.0.0", "::") for bound in ports),
            "privileged": bool(full["HostConfig"].get("Privileged")),
            "socket": any(mount.get("Source", "").endswith("/docker.sock") for mount in full.get("Mounts") or []),
            "healthy": (full["State"].get("Health") or {}).get("Status", "healthy") == "healthy",
        })
    return found


# ---- Known flaws ----


def flaws(job, services):
    """Serious flaws that a newer version would fix, for each app. The scanner
    never gets the Docker socket: it receives a copy of each image."""
    folder = store.place(*FLAWS)
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder, 0o700)
    me = f"{job.env.get('PUID', '1000')}:{job.env.get('PGID', '1000')}"

    def scan(*command, network="none"):
        host = {"Mounts": [{"Type": "bind", "Source": folder, "Target": "/work"}], "CapDrop": ["ALL"], "ReadonlyRootfs": True,
                "SecurityOpt": ["no-new-privileges"], "Tmpfs": {"/tmp": "size=2g,mode=1777"}, "NetworkMode": network}
        return job.engine.run(SCANNER, ["--cache-dir", "/work/list", "--quiet", *command], host, timeout=1200, user=me, env=["HOME=/tmp"])

    result, names = {}, {}
    for name, image in services.items():
        names.setdefault(image, []).append(name)
    try:
        code, said = scan("image", "--download-db-only", network="bridge")
        if code:
            raise StepError("La liste des failles n'a pas pu être téléchargée.", "The list of flaws could not be downloaded.", said)
        for turn, (image, mine) in enumerate(sorted(names.items())):
            job.step("flaws", "running", both(f"{turn + 1} sur {len(names)}", f"{turn + 1} of {len(names)}"))
            try:
                job.engine.save(image, os.path.join(folder, "image.tar"))
                code, said = scan("image", "--input", "/work/image.tar", "--skip-db-update", "--skip-java-db-update", "--offline-scan",
                                  "--scanners", "vuln", "--severity", "CRITICAL", "--ignore-unfixed", "--format", "json", "--output", "/work/result.json")
                with open(os.path.join(folder, "result.json"), encoding="utf-8") as handle:
                    listed = json.load(handle)
                found = None if code else sorted({one["VulnerabilityID"] for part in listed.get("Results") or [] for one in part.get("Vulnerabilities") or []})
            except (EngineError, OSError, ValueError):
                found = None
            for left in ("image.tar", "result.json"):
                if os.path.exists(os.path.join(folder, left)):
                    os.remove(os.path.join(folder, left))
            result.update(dict.fromkeys(mine, found))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
        job.engine.forget(SCANNER)
    return result


# ---- Judging: facts in, sentences out ----


def item(fr, en, why_fr, why_en, **more):
    return {"fr": fr, "en": en, "why": both(why_fr, why_en), **more}


def listed(names, lang):
    names = [tools.spelled(name) for name in names]
    last = " et " if lang == "fr" else " and "
    return last.join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def judge(facts):
    """facts: what was seen. Returns {improve, good, unknown}, first things first."""
    improve, good, unknown = [], [], []
    better = lambda level, *text, **more: improve.append(item(*text, level=level, **more))
    fine = lambda *text: good.append(item(*text))
    unsure = lambda *text, **more: unknown.append(item(*text, **more))
    host, admin, project = facts.get("settings"), facts.get("admin") or {}, facts["project"]

    # The keys
    mode = facts["env_mode"]
    if mode & 0o077:
        better("first", "D'autres comptes peuvent lire tes clés", "Other accounts can read your keys",
               "Le fichier qui contient les clés de tes applications est ouvert à tout l'ordinateur. Cette commande le ferme :",
               "The file that holds the keys of your apps is open to the whole computer. This command closes it:", run=f'chmod 600 "{project}/.env"')
    else:
        fine("Tes clés sont bien rangées", "Your keys are well kept", "Le fichier qui les contient n'est lisible que par toi.", "The file that holds them can only be read by you.")

    # The VPN
    if not facts["vpn"]:
        better("first", "Pas de VPN pour les téléchargements", "No VPN for the downloads",
               "Ton adresse Internet est visible par tous ceux qui partagent le même fichier.", "Your internet address is visible to everyone who shares the same file.", go="vpn")
    elif facts["vpn"] == "down":
        better("first", "Le VPN ne répond pas", "The VPN does not answer",
               "Rien ne fuit : sans lui, les téléchargements s'arrêtent. Mais ils ne reprendront pas seuls.", "Nothing leaks: without it, downloads stop. But they will not start again by themselves.", go="vpn")
    else:
        fine("Le VPN est actif", "The VPN is on", "Les téléchargements passent par lui, pas par ton adresse.", "Downloads go through it, not through your address.")

    # What the apps answer to a stranger
    opened = sorted(name for name, answer in facts["doors"].items() if answer is False)
    shut = [name for name, answer in facts["doors"].items() if answer]
    silent = sorted(name for name, answer in facts["doors"].items() if answer is None)
    for name in opened:
        better("first", f"{tools.spelled(name)} s'ouvre sans mot de passe", f"{tools.spelled(name)} opens without a password",
               "Toute personne sur ton réseau peut changer ses réglages. Remets un mot de passe dans ses paramètres de sécurité.",
               "Anyone on your network can change its settings. Set a password again in its security settings.")
    if shut:
        fine(f"{len(shut)} applications demandent un mot de passe", f"{len(shut)} apps ask for a password",
             "Essayé pour de vrai, sans mot de passe : toutes ont refusé.", "Tried for real, without a password: they all refused.")
    if silent:
        unsure(f"Sans réponse : {listed(silent, 'fr')}", f"No answer: {listed(silent, 'en')}",
               "Impossible de voir si un mot de passe est demandé. Refais le bilan dans quelques minutes.", "No way to see if a password is asked for. Run the checkup again in a few minutes.")

    judge_computer(host, admin, project, better, fine, unsure)

    # Containers with too much power
    power = [one["name"] for one in facts["containers"] if one["socket"] and one["name"] not in HOLDERS]
    if power:
        better("next", f"Un conteneur peut commander Docker : {', '.join(power)}", f"A container can control Docker: {', '.join(power)}",
               "Il a autant de pouvoir que l'administrateur. Vérifie que tu lui fais confiance.", "It is as powerful as the administrator. Make sure that you trust it.")
    else:
        mine = [HOLDERS[name] for name in ("keeper", "portainer", "docker-reader") if any(one["name"] == name and one["socket"] for one in facts["containers"])]
        fine("Aucun inconnu ne commande Docker", "No stranger controls Docker",
             f"Seulement {listed(mine, 'fr')}, {'prévus' if len(mine) > 1 else 'prévu'} pour ça." if mine else "Aucun conteneur n'a ce pouvoir.",
             f"Only {listed(mine, 'en')}, made for that." if mine else "No container has that power.")
    strong = [one["name"] for one in facts["containers"] if one["privileged"]]
    if strong:
        better("next", f"Un conteneur a tous les pouvoirs : {', '.join(strong)}", f"A container has every power: {', '.join(strong)}",
               "Il tourne en mode « privileged ». Peu d'applications en ont besoin.", "It runs in \"privileged\" mode. Few apps need it.")

    judge_versions(facts, better, fine, unsure)

    # Backups
    if facts["backup"] is None:
        better("next", "Aucune sauvegarde de tes réglages", "No backup of your settings", "Un bouton suffit, et une copie se fait ensuite chaque nuit.", "One button is enough, and a copy is then made every night.", go="upkeep")
    elif facts["backup"] > 8:
        better("maybe", f"Ta dernière sauvegarde a {facts['backup']} jours", f"Your last backup is {facts['backup']} days old", "Active la sauvegarde automatique.", "Turn on the automatic backup.", go="upkeep")
    else:
        fine("Tes réglages sont sauvegardés", "Your settings are backed up", "Les sept dernières copies sont gardées.", "The last seven copies are kept.")

    if not facts["https"]:
        better("maybe", "Les pages s'ouvrent sans cadenas", "The pages open without a padlock",
               "Sur ton réseau, ton mot de passe circule en clair. Gênant seulement si tu prêtes ta connexion.", "On your network, your password travels in clear. Only a concern if you share your connection.", go="https")
    else:
        fine("Tes adresses ont le cadenas", "Your addresses have the padlock", "Ton mot de passe circule chiffré.", "Your password travels encrypted.")

    unsure("Les ports ouverts sur ta box", "The ports opened on your router",
           "Ils ne se voient pas d'ici. Ouvre la page de ta box et cherche « redirection de port » : seul celui des téléchargements a une raison d'y être, et aucun si tu as un VPN.",
           "They cannot be seen from here. Open the page of your router and look for \"port forwarding\": only the download one has a reason to be there, and none if you have a VPN.")
    order = {"first": 0, "next": 1, "maybe": 2}
    return {"improve": sorted(improve, key=lambda one: order[one["level"]]), "good": good, "unknown": unknown}


def judge_computer(host, admin, project, better, fine, unsure):
    """SSH, firewall, updates of the system. Only on Debian and Ubuntu."""
    if host is None:
        unsure("Les réglages de ton système", "The settings of your system",
               "Le bilan sait lire Debian et Ubuntu seulement. Ailleurs, garde le pare-feu et les mises à jour automatiques allumés.",
               "The checkup only knows Debian and Ubuntu. Elsewhere, keep the firewall and the automatic updates on.")
        return
    asks = f'cd "{project}" && ./install.sh --checkup'
    ssh = {**(host["ssh"] or {"there": None}), **(admin.get("ssh") or {})}
    if ssh["there"] is False or (ssh["there"] and not ssh.get("starts") and not admin.get("ssh")):
        fine("Personne ne peut entrer par SSH", "Nobody can get in through SSH", "Aucun serveur {?ssh|SSH} n'est allumé.", "No {?ssh|SSH} server is on.")
    elif ssh["there"] is None or (ssh.get("closed") and not admin.get("ssh")):
        unsure("Les réglages de SSH", "The settings of SSH", "Un fichier est réservé à l'administrateur. Lance ceci dans le terminal :", "One file is kept for the administrator. Run this in the terminal:", run=asks)
    else:
        if ssh["passwordauthentication"] != "no" or ssh["kbdinteractiveauthentication"] != "no":
            better("first", "SSH accepte les mots de passe", "SSH accepts passwords",
                   "Des robots en essaient des milliers par jour dès qu'un ordinateur est visible d'Internet. Une {?key|clé} ne se devine pas.",
                   "Bots try thousands of them a day as soon as a computer is visible from the internet. A {?key|key} cannot be guessed.", go="protect")
        elif ssh.get("exceptions"):
            better("next", "SSH accepte encore un mot de passe dans certains cas", "SSH still accepts a password in some cases",
                   "Une exception « Match » de /etc/ssh/sshd_config le demande. Si elle ne sert plus, efface-la.",
                   "A \"Match\" exception in /etc/ssh/sshd_config asks for it. If you no longer need it, delete it.")
        else:
            fine("SSH refuse les mots de passe", "SSH refuses passwords", "Il faut ta {?key|clé} pour entrer.", "Your {?key|key} is needed to get in.")
        if ssh["permitrootlogin"] == "yes":
            better("next", "SSH accepte le compte root", "SSH accepts the root account", "Ce compte existe partout et peut tout : c'est le premier visé.", "This account exists everywhere and can do anything: it is the first target.", go="protect")
        else:
            fine("SSH ne donne pas root contre un mot de passe", "SSH does not give root for a password", "Personne ne peut viser directement l'administrateur.", "Nobody can aim directly at the administrator.")

    firewall = host["firewall"] or {"ufw": None, "other": []}
    on = admin["ufw"] if admin.get("ufw") is not None else firewall["ufw"]
    if on:
        fine("Le pare-feu est allumé", "The firewall is on", "Il arrête ce qui n'est pas prévu.", "It stops what is not expected.")
        if admin.get("docker_rules") is False:
            better("next", "Tes applications passent devant le pare-feu", "Your apps go ahead of the firewall",
                   "Docker ouvre ses {?port|ports} avant ufw. Aucune règle ne le retient ici.", "Docker opens its {?port|ports} before ufw. No rule holds it back here.", go="protect")
        elif admin.get("docker_rules") == "some":
            unsure("Si le pare-feu retient tes applications", "Whether the firewall holds back your apps",
                   "Docker a ses propres règles, mais aucune ne bloque tout à coup sûr. Pour savoir, ouvre une application depuis un autre réseau.",
                   "Docker has its own rules, but none surely blocks everything. To find out, open an app from another network.")
        elif admin.get("docker_rules"):
            fine("Le pare-feu retient aussi tes applications", "The firewall holds back your apps too", "Une règle passe avant Docker et arrête ce qui n'est pas autorisé.", "One rule goes ahead of Docker and stops what is not allowed.")
        else:
            unsure("Ce que le pare-feu fait de tes applications", "What the firewall does with your apps", "Docker passe devant lui. Seul l'administrateur voit s'il est retenu :", "Docker goes ahead of it. Only the administrator can see if it is held back:", run=asks)
    elif firewall["other"]:
        fine("Un pare-feu est installé", "A firewall is installed", f"{firewall['other'][0]} démarre avec l'ordinateur. Ses règles n'ont pas été lues.", f"{firewall['other'][0]} starts with the computer. Its rules were not read.")
    else:
        better("next", "Aucun pare-feu", "No firewall", "Chez toi, ta box protège déjà d'Internet. Un {?firewall|pare-feu} ajoute une deuxième porte.",
               "At home, your router already protects you from the internet. A {?firewall|firewall} adds a second door.", go="protect")

    waiting = admin.get("fixes")
    if waiting:
        better("first", f"{waiting} correctifs de sécurité attendent" if waiting > 1 else "Un correctif de sécurité attend", f"{waiting} security fixes are waiting" if waiting > 1 else "One security fix is waiting",
               "Installe-les avec :", "Install them with:", run="sudo apt update && sudo apt upgrade")
    if host["upgrades"]:
        fine("Les correctifs du système s'installent seuls", "System fixes install by themselves", "L'ordinateur s'en occupe chaque jour.", "The computer takes care of it every day.")
    elif host["upgrades"] is False:
        better("first" if waiting else "next", "Rien n'installe les correctifs du système", "Nothing installs the fixes of the system", "Les failles connues restent ouvertes jusqu'à ce que tu y penses.", "Known flaws stay open until you think of it.", go="protect")
    if host["reboot"]:
        better("next", "L'ordinateur attend un redémarrage", "The computer is waiting for a restart", "Un correctif est installé, mais ne sert qu'après un redémarrage. Les applications reviennent toutes seules.", "A fix is installed, but only works after a restart. The apps come back by themselves.")
    if host["docker_open"]:
        better("first", "Docker obéit au réseau", "Docker obeys the network", "Son réglage « hosts » ouvre un port. Qui l'atteint contrôle tout l'ordinateur. Retire « tcp:// » de /etc/docker/daemon.json.",
               "Its \"hosts\" setting opens a port. Whoever reaches it controls the whole computer. Remove \"tcp://\" from /etc/docker/daemon.json.")
    others = admin.get("ports")
    if others:
        text = ", ".join(f"{one['name']} ({one['port']})" for one in others[:8])
        better("maybe", f"D'autres programmes sont ouverts au réseau : {text}", f"Other programs are open to the network: {text}", "Normal si tu les utilises. Sinon, arrête-les.", "Normal if you use them. If not, stop them.")
    elif others == []:
        fine("Aucun autre programme n'est ouvert au réseau", "No other program is open to the network", "Seulement SSH et les applications de Docker.", "Only SSH and the apps of Docker.")
    if not admin:
        unsure("Les réglages réservés à l'administrateur", "The settings kept for the administrator",
               "Cette page n'a pas ses droits. Pour un bilan complet, lance ceci dans le terminal :", "This page does not have those rights. For a full checkup, run this in the terminal:", run=asks)


def judge_versions(facts, better, fine, unsure):
    waiting = facts["updates"]
    if waiting is None:
        unsure("Les mises à jour des applications", "The updates of the apps", "La recherche n'a pas encore été faite. Elle se lance depuis Entretien.", "They were not looked for yet. Start it from Upkeep.")
    elif waiting:
        better("next", f"{waiting} mises à jour attendent" if waiting > 1 else "Une mise à jour attend", f"{waiting} updates are waiting" if waiting > 1 else "One update is waiting",
               "Une version récente corrige les failles découvertes entre-temps.", "A recent version fixes the flaws found in the meantime.", go="upkeep")
    else:
        fine("Tes applications sont à jour", "Your apps are up to date", "Aucune nouvelle version n'attend.", "No new version is waiting.")
    found = facts["flaws"]
    if found is None:
        unsure("Les failles connues de tes applications", "The known flaws of your apps",
               "Coche l'option en bas de cette page, puis refais le bilan. Elle prend 1,9 Go le temps du bilan.", "Tick the option at the bottom of this page, then run the checkup again. It takes 1.9 GB during the checkup.",
               typed=both("Ajoute --flaws pour les chercher. Il faut 1,9 Go le temps du bilan.", "Add --flaws to look for them. It takes 1.9 GB during the checkup."))
        return
    bad = {name: ids for name, ids in found.items() if ids}
    for newer in (True, None, False):
        names = [name for name in bad if facts["newer"].get(name) is newer]
        if names and newer:
            better("next", f"Faille grave connue : {listed(names, 'fr')}", f"Serious known flaw: {listed(names, 'en')}", "Une version plus récente attend. Installe-la, puis refais le bilan.", "A newer version is waiting. Install it, then run the checkup again.", go="upkeep")
        elif names and newer is None:
            better("next", f"Faille grave connue : {listed(names, 'fr')}", f"Serious known flaw: {listed(names, 'en')}", "Cherche une mise à jour, installe-la, puis refais le bilan.", "Look for an update, install it, then run the checkup again.", go="upkeep")
        elif names:
            better("maybe", f"Faille grave connue, sans mise à jour : {listed(names, 'fr')}", f"Serious known flaw, no update yet: {listed(names, 'en')}",
                   "Tu as déjà la dernière version : son auteur doit encore la corriger. N'ouvre pas ces applications à Internet.", "You already have the latest version: its author still has to fix it. Do not open these apps to the internet.")
    clean = [name for name, ids in found.items() if ids == []]
    if clean:
        fine(f"Aucune faille grave connue dans {len(clean)} applications", f"No serious known flaw in {len(clean)} apps", "Comparées aujourd'hui à une liste publique.", "Compared today with a public list.")
    missed = sorted(name for name, ids in found.items() if ids is None)
    if missed:
        unsure(f"Pas pu comparer : {listed(missed, 'fr')}", f"Could not compare: {listed(missed, 'en')}", "L'image n'a pas pu être lue.", "The image could not be read.")


# ---- The job ----


def run(job):
    began = time.monotonic()
    job.step("settings")
    host = settings(job)
    job.step("settings", "done" if host else "skipped")
    services = job.services()
    job.step("doors")
    answers = doors(job, services)
    job.step("doors", "done")
    job.step("docker")
    running = containers(job.engine)
    updates = store.load("shown/updates.json")
    latest = (updates or {}).get("apps") or {}
    copies = backup.existing()
    tunnel = next((one for one in running if one["name"] == "gluetun"), None)
    facts = {
        "project": store.ROOT, "settings": host, "admin": job.options.get("admin"), "doors": answers, "containers": running,
        "env_mode": os.stat(os.path.join(store.ROOT, ".env")).st_mode & 0o777,
        "vpn": ("on" if tunnel and tunnel["healthy"] else "down") if "vpn" in job.env.get("COMPOSE_FILE", "") else None,
        "updates": None if updates is None else sum(bool(one["newer"]) for one in latest.values()),
        "newer": {name: one["newer"] for name, one in latest.items()},
        "backup": int((time.time() - copies[0]["when"]) / 86400) if copies else None,
        "https": (store.load("shown/https.json") or {}).get("state") == "on", "flaws": None,
    }
    job.step("docker", "done")
    if job.options.get("flaws") is True:
        job.step("flaws")
        biggest = max((job.engine.image(image) or {}).get("Size", 0) for image in services.values())
        job.room(LIST_SIZE + 2 * biggest)
        facts["flaws"] = flaws(job, services)
        job.step("flaws", "done")
    result = judge(facts)
    store.save("shown/checkup.json", {"when": int(time.time()), "full": bool(facts["admin"]), "flaws": facts["flaws"] is not None, **result})
    if host and host.get("account"):
        store.save("shown/account.json", host["account"])
    count = len(result["improve"])
    fr = "Rien à améliorer." if not count else "Un point à améliorer." if count == 1 else f"{count} points à améliorer."
    en = "Nothing to improve." if not count else "One thing to improve." if count == 1 else f"{count} things to improve."
    return job.close("done", both(fr, en), seconds=int(time.monotonic() - began))


def printed(lang):
    """The report, for the terminal."""
    last = store.load("shown/checkup.json")
    plain = lambda text: re.sub(r"\{\?[a-z]+\|([^}]*)\}", r"\1", text)
    titles = (("improve", both("À améliorer", "To improve")), ("unknown", both("Pas pu vérifier", "Could not check")), ("good", both("Ce qui va bien", "What is fine")))
    lines = []
    for part, title in titles:
        if last[part]:
            lines += ["", title[lang]]
        for one in last[part]:
            sign = {"improve": "[!!]", "unknown": "[??]", "good": "[ok]"}[part]
            lines.append(f"{sign} {one[lang]}")
            if "--checkup" in one.get("run", ""):  # what you have just typed
                lines.append(f"     {both('Il manque le mot de passe de cet ordinateur : relance la commande et donne-le.', 'The password of this computer is missing: run the command again and give it.')[lang]}")
            elif part != "good":
                lines.append(f"     {plain(one.get('typed', one['why'])[lang])}")
                lines += [f"       {one['run']}"] if one.get("run") else []
    return "\n".join(lines)
