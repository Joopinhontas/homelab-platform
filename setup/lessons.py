"""Checks one step of the guided cards ("Go further"), for real.

Each function answers with a problem to fix, or with what it saw from here, so
that you can compare with your own screen.
"""

import glob
import os
from types import SimpleNamespace

import checkup
import dns
import further
import https
import monitoring
import store
from engine import EngineError
from stack import ApiError, StepError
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


def _record():
    record = store.load("private/https.json")
    if not record or not os.path.isdir(https.KEYS):
        raise NotYet("La clé n'est pas encore rangée. Lance la commande.", "The key is not stored yet. Run the command.")
    return record


def _token(engine, env):
    record = _record()
    for folder, _, files in os.walk(https.KEYS):
        if any(os.stat(path).st_mode & 0o077 for path in (folder, *(os.path.join(folder, name) for name in files))):
            raise NotYet("D'autres comptes peuvent lire ta clé.", "Other accounts can read your key.")
    return both(f"Vu d'ici : la clé de {record['domain']} est rangée, fermée aux autres comptes.",
                f"Seen from here: the key of {record['domain']} is stored, closed to the other accounts.")


def _name(engine, env):
    record, address = _record(), env.get("LAN_IP", "")
    whole = f"{https.first_name(env)}.{record['domain']}"
    found = dns.seen(whole)
    if address not in found:
        now = ", ".join(found) or "rien"
        raise NotYet(f"{whole} mène à : {now}. Il doit mener à {address}. Un changement met parfois quelques minutes.",
                     f"{whole} leads to: {', '.join(found) or 'nothing'}. It must lead to {address}. A change can take a few minutes.")
    return both(f"Vu d'Internet : {whole} mène à {address}.", f"Seen from the internet: {whole} leads to {address}.")


def _plan(engine, env):
    _record()
    if not os.path.isdir(os.path.join(https.FOLDER, ".terraform")):
        raise NotYet("Terraform n'est pas encore prêt. Lance la deuxième commande.", "Terraform is not ready yet. Run the second command.")
    return both("Vu d'ici : Terraform est prêt.", "Seen from here: Terraform is ready.")


def _apply(engine, env):
    record = _record()
    if not https.ours(engine.container("traefik")) or not engine.running("traefik"):
        raise NotYet("Traefik ne tourne pas encore.", "Traefik is not running yet.")
    if not https.arrived(record["domain"]):
        why = https.refusal(engine)
        if why:
            raise NotYet(f"{why.fr} Pour réessayer : docker restart traefik", f"{why.en} To try again: docker restart traefik")
        raise NotYet("Le certificat n'est pas encore arrivé. Attends quelques minutes.", "The certificate is not there yet. Wait a few minutes.")
    whole = f"{https.first_name(env)}.{record['domain']}"
    until, why = https.end_of(whole), https.there(whole, env.get("LAN_IP", ""))
    https.settle(env, record, until, why)
    if why:
        return both("Le certificat est là, mais le nom ne mène pas encore ici. Termine : la page te dit quoi faire.",
                    "The certificate is there, but the name does not lead here yet. Finish: the page tells you what to do.")
    return both(f"Vu d'ici : https://{whole} répond, avec un vrai certificat.", f"Seen from here: https://{whole} answers, with a real certificate.")


# The protection runs as administrator, out of our reach. It only leaves a few
# words in shown/protect.json, and that is all we read here.


def _nobody_listens(engine, env):
    host = checkup.settings(SimpleNamespace(engine=engine, env=env))
    ssh = host and host["ssh"]
    return bool(ssh) and (not ssh["there"] or not ssh["starts"])


def _key(engine, env):
    if _nobody_listens(engine, env):
        return both("Vu d'ici : aucun serveur SSH. Pas besoin de clé, passe à l'étape 3.", "Seen from here: no SSH server. No key is needed, go to step 3.")
    return both("Une clé ne se voit pas d'ici. L'étape suivante prouve qu'elle marche.", "A key cannot be seen from here. The next step proves that it works.")


def _proof(engine, env):
    seen = further.protection().get("key")
    if seen:
        return both("Vu d'ici : une connexion avec ta clé a réussi.", "Seen from here: a connection with your key worked.")
    if _nobody_listens(engine, env):
        return both("Vu d'ici : aucun serveur SSH. Rien à prouver.", "Seen from here: no SSH server. Nothing to prove.")
    raise NotYet("Aucune connexion avec ta clé pour l'instant. Lance l'attente sur le serveur, puis connecte-toi depuis ton ordinateur.",
                 "No connection with your key yet. Start waiting on the server, then connect from your computer.")


def _read(engine, env):
    if not glob.glob(store.place("ansible", "[0-9a-f]" * 12)):
        raise NotYet("Ansible n'a pas encore tourné. Lance la deuxième commande.", "Ansible has not run yet. Run the second command.")
    return both("Vu d'ici : Ansible est prêt. Il n'a rien changé.", "Seen from here: Ansible is ready. It changed nothing.")


def _protected(engine, env):
    now = further.protection()
    if now["state"] == "back":
        raise NotYet("Tout est revenu comme avant. Relance la commande, puis confirme dans les 10 minutes.",
                     "Everything is back to before. Run the command again, then confirm within 10 minutes.")
    if now["state"] not in ("waiting", "on"):
        raise NotYet("La protection n'est pas encore en place. Le terminal dit où elle en est.", "The protection is not in place yet. The terminal says where it stands.")
    return both(f"Vu d'ici : {len(now['done'])} protections en place.", f"Seen from here: {len(now['done'])} protections in place.")


def _confirmed(engine, env):
    _protected(engine, env)
    if further.protection()["state"] != "on":
        raise NotYet("Pas encore confirmé. Fais-le depuis une NOUVELLE connexion.", "Not confirmed yet. Do it from a NEW connection.")
    return both("Vu d'ici : confirmé. Le retour automatique est désarmé.", "Seen from here: confirmed. The automatic way back is off.")


STEPS = {
    "checkup": {"ssh": _ssh, "ports": _ports, "files": _files},
    "protect": {"key": _key, "proof": _proof, "read": _read, "apply": _protected, "confirm": _confirmed},
    "monitoring": {"read": lambda engine, env: None, "start": _start, "ask": _ask},
    "https": {"token": _token, "name": _name, "plan": _plan, "apply": _apply},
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
    except (NotYet, StepError) as error:
        mine["problems"] = [both(error.fr, error.en)]
    except (EngineError, OSError) as error:
        mine["problems"] = [both(f"Impossible de vérifier : {error}", f"Could not check: {error}")]
    finally:
        mine["busy"] = ""
        store.save("shown/guide.json", every)
