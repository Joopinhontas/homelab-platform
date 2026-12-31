"""What the "Go further" pages show. Read by the dashboard, which has no access
to Docker: everything here was written by the keeper or by a job."""

import re
import time

import https
import monitoring
import store


def account(project):
    """The name you use on this computer, for the commands to copy."""
    known = store.load("shown/account.json")
    if known:
        return known
    home = re.match(r"/(?:home|Users)/([^/]+)/", project)
    return home.group(1) if home else "root" if project.startswith("/root/") else "<user>"


# What ./install.sh --protect put in place, in its words. It only gives these names.
PROTECTED = {
    "ssh": {"fr": "SSH par clé seulement", "en": "SSH with a key only",
            "why": {"fr": "Un mot de passe ne suffit plus pour entrer.", "en": "A password is no longer enough to get in."}},
    "firewall": {"fr": "Pare-feu de l'ordinateur", "en": "Firewall of the computer",
                 "why": {"fr": "Ta maison entre. Le reste s'arrête là, sauf {?ssh|SSH} et le {?port|port} des téléchargements.",
                         "en": "Your home gets in. The rest stops there, except {?ssh|SSH} and the {?port|port} of the downloads."}},
    "docker": {"fr": "Applications gardées aussi", "en": "Apps guarded too",
               "why": {"fr": "Docker passe devant le pare-feu. Une règle le retient, et revient à chaque démarrage.",
                       "en": "Docker goes ahead of the firewall. One rule holds it back, and returns at each start."}},
    "bans": {"fr": "Ceux qui insistent attendent dehors", "en": "Those who keep trying wait outside",
             "why": {"fr": "Cinq mauvais essais en SSH, dix minutes de blocage. Jamais pour ta maison.",
                     "en": "Five wrong tries with SSH, blocked for ten minutes. Never for your home."}},
    "fixes": {"fr": "Correctifs de sécurité chaque jour", "en": "Security fixes every day",
              "why": {"fr": "L'ordinateur les installe tout seul.", "en": "The computer installs them by itself."}},
}

SAMPLE = {
    "fr": """[ok] Tu es déjà connecté avec ta clé.

Voici ce qui va changer :
  - SSH (port 22) n'accepte plus que les clés. Cinq mauvais essais : dix minutes dehors.
  - Un pare-feu garde l'ordinateur et les applications. Ta maison entre partout, comme avant.
    Depuis Internet, rien n'entre, sauf SSH et le port des téléchargements (6881).
    Si tu ouvres une application depuis Internet, elle ne répondra plus : passe par un tunnel.
  - Les correctifs de sécurité s'installent chaque jour.
  - Ces programmes sont ajoutés : fail2ban.

D'accord ? [o/N]""",
    "en": """[ok] You are already connected with your key.

Here is what will change:
  - SSH (port 22) only accepts keys. Five wrong tries: ten minutes outside.
  - A firewall guards the computer and the apps. Your home gets in everywhere, as before.
    From the internet, nothing gets in, except SSH and the port of the downloads (6881).
    If you open an app from the internet, it will no longer answer: use a tunnel.
  - Security fixes are installed every day.
  - These programs are added: fail2ban.

Do you agree? [y/N]""",
}


# Works without this project: its copy belongs to the system.
UNPROTECT = "sudo /usr/local/lib/arr-stack/protect.sh undo"


def protection():
    """Written by scripts/protect.sh, as administrator. The page can only read it."""
    now = store.load("shown/protect.json") or {"state": "off"}
    return {**now, "sample": SAMPLE, "remote": "ssh" in now.get("done", []), "done": [PROTECTED[name] for name in now.get("done", []) if name in PROTECTED]}


def guides(protect):
    """The steps already done. Those of the protection stop being true when it goes away."""
    every = store.load("shown/guide.json", {})
    if "protect" in every:
        gone = {"off": ("apply", "confirm"), "back": ("apply", "confirm"), "waiting": ("confirm",)}.get(protect["state"], ())
        every["protect"]["done"] = [step for step in every["protect"]["done"] if step not in gone]
    return every


def shown(project):
    system = store.load("shown/system.json") or {"name": "", "supported": None}  # not looked at yet
    now = store.load("shown/monitoring.json") or {"state": "off"}
    last = store.load("shown/alerts.json") or {}
    alerts = last.get("found") or {}
    protect = protection()
    return {
        "system": system, "user": account(project), "project": project, "times": {},
        "checkup": store.load("shown/checkup.json"), "guide": guides(protect),
        "protect": protect,
        "monitoring": {**now, "kept": (store.load("shown/measurements.json") or {}).get("kept") is True, "read": time.time() - last.get("when", 0) < 300, "panels": monitoring.PANELS, "alerts": [
            {**text, "calm": None if name not in alerts or alerts[name] is None else not alerts[name]} for name, text in monitoring.ALERTS.items()]},
        "https": https.now() or {"state": "off", "domain": ""},
    }
