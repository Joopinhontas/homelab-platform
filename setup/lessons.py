"""Checks one step of the guided cards ("Go further"), for real.

Each function answers with a problem to fix, or with what it saw from here, so
that you can compare with your own screen.
"""

import os
from types import SimpleNamespace

import checkup
import monitoring
import store
from engine import EngineError
from stack import ApiError
from store import both


class NotYet(Exception):
    def __init__(self, fr, en):
        super().__init__(en)
        self.fr, self.en = fr, en


def _ssh(engine, env):
    host = checkup.settings(SimpleNamespace(engine=engine, env=env))
    if host is None:
        return both("Ce système ne se lit pas d'ici. Ta réponse est la bonne.", "This system cannot be read from here. Your answer is the right one.")
    ssh = host["ssh"]
    if not ssh or not ssh["there"]:
        return both("Vu d'ici : aucun serveur SSH.", "Seen from here: no SSH server.")
    if ssh["closed"]:
        return both("Vu d'ici : un fichier est réservé à l'administrateur. Ta réponse est la bonne.", "Seen from here: one file is kept for the administrator. Your answer is the right one.")
    return both(f"Vu d'ici : passwordauthentication {ssh['passwordauthentication']}, permitrootlogin {ssh['permitrootlogin']}. Tu dois lire la même chose.",
                f"Seen from here: passwordauthentication {ssh['passwordauthentication']}, permitrootlogin {ssh['permitrootlogin']}. You should read the same.")


def _ports(engine, env):
    names = sorted(one["name"] for one in checkup.containers(engine) if one["open"])
    return both(f"Vu d'ici : {len(names)} conteneurs ouverts au réseau ({', '.join(names)}).", f"Seen from here: {len(names)} containers open to the network ({', '.join(names)}).")


def _files(engine, env):
    mode = os.stat(os.path.join(store.ROOT, ".env")).st_mode & 0o777
    if mode & 0o077:
        raise NotYet("D'autres comptes peuvent encore lire ce fichier. Lance la dernière commande.", "Other accounts can still read this file. Run the last command.")
    return both("Vu d'ici : fermé aux autres comptes.", "Seen from here: closed to the other accounts.")


def _start(engine, env):
    down = [name for name in monitoring.SERVICES if not engine.running(name)]
    if down:
        raise NotYet(f"Ne tourne pas : {', '.join(down)}.", f"Not running: {', '.join(down)}.")
    if not (store.load("shown/monitoring.json") or {}).get("account"):
        raise NotYet("Ton compte n'est pas encore créé dans Grafana. Relance la première commande.", "Your account is not created in Grafana yet. Run the first command again.")
    return both("Vu d'ici : tout tourne.", "Seen from here: everything runs.")


def _ask(engine, env):
    try:
        value = monitoring.ask("arr_memory_used_percent")[0][1]
    except (ApiError, OSError, KeyError, IndexError):
        raise NotYet("Prometheus ne répond pas encore. Attends une minute.", "Prometheus does not answer yet. Wait a minute.") from None
    return both(f"Vu d'ici : {value:.0f} %. Tu dois lire à peu près la même chose.", f"Seen from here: {value:.0f}%. You should read about the same.")


STEPS = {
    "checkup": {"ssh": _ssh, "ports": _ports, "files": _files},
    "monitoring": {"read": lambda engine, env: None, "start": _start, "ask": _ask},
}


def verify(engine, env, card, step):
    """Checks a step and writes the result for the page."""
    look = STEPS[card][step]  # an unknown name stops here
    every = store.load("shown/guide.json", {})
    mine = every.setdefault(card, {"done": [], "seen": {}})
    mine.update(busy=step, problems=[])
    store.save("shown/guide.json", every)
    try:
        mine["seen"][step] = look(engine, env)
        if step not in mine["done"]:
            mine["done"].append(step)
    except NotYet as error:
        mine["problems"] = [both(error.fr, error.en)]
    except (EngineError, OSError) as error:
        mine["problems"] = [both(f"Impossible de vérifier : {error}", f"Could not check: {error}")]
    finally:
        mine["busy"] = ""
        store.save("shown/guide.json", every)
