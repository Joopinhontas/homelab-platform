"""Upkeep tasks: one tested function each, used by the button, the schedule and
the terminal alike.

A task that deletes always shows its exact list first. By hand it then removes
only what was on that list. On schedule it stops when it finds more than its
limits. No task can write to the movies or shows: they are mounted read only.
"""

import os
import re
import time
import urllib.parse
from collections import Counter
from dataclasses import dataclass, field

import backup
import store
from stack import ApiError, StepError
from store import both

GB = 1_000_000_000
DAY = 86400
DONE = {"uploading", "stalledUP", "queuedUP", "forcedUP", "stoppedUP", "pausedUP"}


@dataclass
class Task:
    fr: str
    en: str
    run: object = None
    files: bool = False  # needs to see the media folders
    deletes: bool = False
    heavy: bool = False  # waits until nobody is watching
    every: str = "night"
    at: str = "04:00"
    seconds: int = 3600
    limits: dict = field(default_factory=dict)  # name: (default, lowest, highest)


CAPS = {"max_items": (20, 1, 500), "max_gb": (200, 1, 5000)}
TASKS = {
    "disk": Task("Place sur le disque", "Disk space", files=True, heavy=True, at="05:00",
                 limits={"warn": (85, 50, 99), "alarm": (95, 51, 100)}),
    "stuck": Task("Téléchargements bloqués", "Stuck downloads", at="05:30", limits={"hours": (24, 1, 720)}),
    "backup": Task("Sauvegarde des réglages", "Settings backup", heavy=True, at="04:30"),
    "seeded": Task("Partages terminés", "Finished sharing", files=True, deletes=True, heavy=True, every="week",
                   at="03:00", limits={"days": (14, 1, 365), **CAPS}),
    "orphans": Task("Fichiers oubliés", "Forgotten files", files=True, deletes=True, heavy=True, every="month",
                    at="03:30", limits={"age": (3, 1, 90), **CAPS}),
    "heavy": Task("Films très lourds", "Very large movies", every="month", at="06:00", seconds=1800,
                  limits={"gb_hour": (8, 1, 60)}),
}


def limits(task, asked):
    """The numbers of a task, within their bounds."""
    result = {}
    for name, (default, low, high) in TASKS[task].limits.items():
        value = (asked or {}).get(name, default)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not low <= value <= high:
            raise StepError("Réglage hors limites.", "Setting out of bounds.", name)
        result[name] = value
    return result


def human(size, lang):
    unit = {"fr": ("Mo", "Go"), "en": ("MB", "GB")}[lang]
    text = f"{size / GB:.1f} {unit[1]}" if size >= GB / 10 else f"{size / 1e6:.0f} {unit[0]}"
    return text.replace(".", ",") if lang == "fr" else text


def sizes(fr, en, *amounts):
    """The same sentence in both languages, with sizes written the local way."""
    return both(fr.format(*(human(a, "fr") for a in amounts)), en.format(*(human(a, "en") for a in amounts)))


def log(text):
    """What was removed, in a file that you can read."""
    path = store.place("shown", "log.txt")
    try:
        with open(path, encoding="utf-8") as handle:
            lines = handle.readlines()[-1999:]
    except FileNotFoundError:
        lines = []
    lines.append(time.strftime("%Y-%m-%d %H:%M ") + re.sub(r"\s+", " ", text) + "\n")
    with open(path + ".tmp", "w", encoding="utf-8") as handle:
        handle.writelines(lines)
    os.replace(path + ".tmp", path)


# ---- Running a task ----


def run(job):
    name, options = job.action, job.options
    task = TASKS[name]
    asked = limits(name, options.get("limits"))
    go, automatic = bool(options.get("go")), bool(options.get("automatic"))
    if task.files:
        check_folders(job)
    known = store.load("private/simulated.json", {}).get(name)
    if go and not known:
        raise StepError("Lance d'abord la simulation : elle montre la liste exacte.",
                        "Run the simulation first: it shows the exact list.")
    found = globals()[f"find_{name}"](job, asked)
    items, message, level = found["items"], found["message"], found.get("level", "ok")
    freed = sum(item.get("freed", 0) for item in items)
    if task.deletes and not go:
        # The list is kept: only these can be removed by hand.
        seen = store.load("private/simulated.json", {})
        seen[name] = {"when": int(time.time()), "ids": [item["id"] for item in items]}
        store.save("private/simulated.json", seen)
        message = sizes(f"Simulation : {len(items)} à retirer, {{}} rendus.",
                        f"Simulation: {len(items)} to remove, {{}} given back.", freed) if items else \
            both("Rien à retirer.", "Nothing to remove.")
    elif task.deletes:
        if automatic:
            if len(items) > asked["max_items"] or sum(item["size"] for item in items) > asked["max_gb"] * GB:
                log(f"{name}: stopped, {len(items)} items is over the limit")
                keep(job, "stopped", items, asked, message=both(
                    f"Arrêtée : {len(items)} éléments, c'est plus que ton plafond. Rien n'a été supprimé.",
                    f"Stopped: {len(items)} items, more than your limit. Nothing was deleted."), level="warn")
                return
        else:
            if time.time() - known["when"] > 3600:
                raise StepError("Refais la simulation juste avant de supprimer.",
                                "Run the simulation again just before you delete.")
            items = [item for item in items if item["id"] in known["ids"]]
        items = globals()[f"remove_{name}"](job, items)
        freed = sum(item.get("freed", 0) for item in items)
        for item in items:
            log(f"{name}: removed {item['name']} ({human(item['size'], 'en')}, {human(item['freed'], 'en')} given back)")
        message = sizes(f"{len(items)} retirés, {{}} rendus.", f"{len(items)} removed, {{}} given back.", freed) \
            if items else both("Rien à retirer.", "Nothing to remove.")
        seen = store.load("private/simulated.json", {})
        if not automatic:
            seen[name]["when"] = 0  # a new removal by hand needs a new list
            store.save("private/simulated.json", seen)
    keep(job, "done", items, asked, message, level, simulated=task.deletes and not go, freed=freed, extra=found.get("extra"))


def shown(name, **result):
    """The last result of a task, on its card."""
    results = store.load("shown/tasks.json", {})
    results[name] = {"when": int(time.time()), **result}
    store.save("shown/tasks.json", results)


def keep(job, state, items, asked, message, level="ok", **more):
    kept = [{k: v for k, v in item.items() if k != "files"} for item in items[:200]]
    shown(job.action, state=state, message=message, level=level, items=kept, count=len(items), limits=asked,
          automatic=bool(job.options.get("automatic")), **more)
    job.close("done" if state == "done" else "failed", message, items=kept)


def failed(name, message):
    """A task that could not run is shown on its card too."""
    last = store.load("shown/tasks.json", {}).get(name, {})
    shown(name, **{**last, "when": int(time.time()), "state": "failed", "message": message, "level": "warn"})


def check_folders(job):
    """Refuses to work when a disk is not there: everything would look gone."""
    env = job.env
    for name in ("MOVIES_PATH", "SHOWS_PATH", "DOWNLOADS_PATH"):
        path = env.get(name, "")
        if not path or not os.path.isdir(path):
            raise StepError(f"Le dossier {env.get(name.replace('PATH', 'DIR'), name)} est introuvable. Ton disque est-il branché ? Rien n'a été touché.",
                            f"The folder {env.get(name.replace('PATH', 'DIR'), name)} is missing. Is your disk connected? Nothing was touched.")
    stack = job.stack()
    for label, api, path, root in (("Radarr", stack.radarr, "/movie", env["MOVIES_PATH"]), ("Sonarr", stack.sonarr, "/series", env["SHOWS_PATH"])):
        try:
            known = [item for item in api("GET", path) if item.get("hasFile") or (item.get("statistics") or {}).get("episodeFileCount")]
        except (ApiError, OSError):
            raise StepError(f"{label} ne répond pas. Rien n'a été touché.", f"{label} does not answer. Nothing was touched.") from None
        if known and not any(not name.startswith(".") for name in os.listdir(root)):
            raise StepError(f"{label} connaît des fichiers, mais ton dossier est vide. Ton disque est-il branché ? Rien n'a été touché.",
                            f"{label} knows files, but your folder is empty. Is your disk connected? Nothing was touched.")


# ---- qBittorrent, asked from inside its own container ----


def qbittorrent(job, path, form=None):
    """qBittorrent trusts its own container: no password is needed or kept."""
    url = f"http://127.0.0.1:{job.env.get('QBITTORRENT_PORT', '8080')}/api/v2/{path}"
    command = ["curl", "-sf", "-m", "50", url]
    for name, value in (form or {}).items():
        command += ["--data-urlencode", f"{name}={value}"]
    code, said = job.engine.execute("qbittorrent", command)
    if code:
        raise StepError("qBittorrent ne répond pas. Rien n'a été touché.", "qBittorrent does not answer. Nothing was touched.", f"curl {code}")
    text = said.decode("utf-8", "replace")
    return store.json.loads(text) if text.startswith(("[", "{")) else text


def torrent_files(job, torrent):
    """Every file of a torrent, wherever it is now."""
    listed = qbittorrent(job, f"torrents/files?hash={urllib.parse.quote(torrent['hash'])}")
    roots = {torrent.get("save_path"), torrent.get("download_path")} - {None, ""}
    return [os.path.normpath(os.path.join(root, item["name"])) for item in listed for root in roots]


def given_back(paths):
    """Bytes really freed by removing these files. A file that keeps another
    name in the library (hardlink) gives nothing back."""
    links, total = {}, 0
    seen = Counter()
    for path in set(paths):
        try:
            facts = os.stat(path)
        except OSError:
            continue
        key = (facts.st_dev, facts.st_ino)
        seen[key] += 1
        links[key] = (facts.st_nlink, facts.st_blocks * 512)
    for key, (count, size) in links.items():
        if seen[key] >= count:
            total += size
    return total


# ---- Safe tasks ----


def folder_size(path, counted):
    """Size on disk, each file counted once even with several names."""
    total = 0
    for folder, _, names in os.walk(path):
        for name in names:
            try:
                facts = os.lstat(os.path.join(folder, name))
            except OSError:
                continue
            key = (facts.st_dev, facts.st_ino)
            if key not in counted:
                counted.add(key)
                total += facts.st_blocks * 512
    return total


def find_disk(job, asked):
    env, counted, biggest = job.env, set(), []
    places = []
    for name, label in (("MOVIES", both("Films", "Movies")), ("SHOWS", both("Séries", "Shows"))):
        root, total = env[f"{name}_PATH"], 0
        for entry in os.scandir(root):
            if entry.name.startswith("."):
                continue
            size = folder_size(entry.path, counted) if entry.is_dir(follow_symlinks=False) else entry.stat(follow_symlinks=False).st_blocks * 512
            total += size
            biggest.append({"id": entry.path, "name": entry.name, "size": size, "note": label})
        places.append({"name": label, "path": env[f"{name}_DIR"], "size": total, "free": backup.free(root)})
    places.append({"name": both("Téléchargements (hors bibliothèque)", "Downloads (not in the library)"),
                   "path": env["DOWNLOADS_DIR"], "size": folder_size(env["DOWNLOADS_PATH"], counted), "free": backup.free(env["DOWNLOADS_PATH"])})
    used = 0
    for name in ("MOVIES_PATH", "SHOWS_PATH", "DOWNLOADS_PATH"):
        disk = os.statvfs(env[name])
        used = max(used, 100 - 100 * disk.f_bavail / max(1, disk.f_blocks - disk.f_bfree + disk.f_bavail))
    level = "alarm" if used >= asked["alarm"] else "warn" if used >= asked["warn"] else "ok"
    free = min(item["free"] for item in places)
    end = {"ok": ("", ""), "warn": (" Pense à faire de la place.", " Time to make some room."),
           "alarm": (" Presque plein : fais de la place maintenant.", " Almost full: make some room now.")}[level]
    message = sizes(f"Disque rempli à {used:.0f} %, {{}} libres." + end[0], f"Disk {used:.0f}% full, {{}} free." + end[1], free)
    biggest.sort(key=lambda item: -item["size"])
    return {"items": biggest[:20], "message": message, "level": level, "extra": {"places": places, "used": round(used)}}


def find_stuck(job, asked):
    now, items = time.time(), []
    for one in qbittorrent(job, "torrents/info"):
        waited = now - max(one.get("last_activity") or 0, one.get("added_on") or 0)
        if one["state"] in ("error", "missingFiles"):
            why = both("Erreur ou fichiers manquants", "Error or missing files")
        elif one["progress"] < 1 and one["state"] in ("stalledDL", "metaDL", "forcedMetaDL") and waited > asked["hours"] * 3600:
            hours = int(waited / 3600)
            why = both(f"N'avance plus depuis {hours} h", f"No progress for {hours} h")
        else:
            continue
        items.append({"id": one["hash"], "name": one["name"], "size": one.get("size", 0), "note": why})
    stack = job.stack()
    for label, api in (("Radarr", stack.radarr), ("Sonarr", stack.sonarr)):
        for one in api("GET", "/queue?pageSize=200")["records"]:
            if one.get("trackedDownloadStatus") in ("warning", "error"):
                said = "; ".join(text for part in one.get("statusMessages", []) for text in part.get("messages", [])) or one.get("errorMessage", "")
                items.append({"id": f"{label}{one['id']}", "name": one.get("title", ""), "size": one.get("size", 0),
                              "note": both(f"{label} : {said[:200]}", f"{label}: {said[:200]}")})
    if not items:
        return {"items": [], "message": both("Aucun téléchargement bloqué.", "No stuck download.")}
    return {"items": items, "level": "warn", "message": both(f"{len(items)} à regarder.", f"{len(items)} to look at.")}


def find_backup(job, asked):
    name = backup.make()
    size = os.path.getsize(store.place("backups", name))
    store.save("shown/backups.json", backup.existing())
    return {"items": [], "message": sizes("Réglages sauvegardés ({}).", "Settings saved ({}).", size)}


def find_heavy(job, asked):
    """Reads Radarr only. Nothing is replaced: you choose in Radarr."""
    api, items = job.stack().radarr, []
    for movie in api("GET", "/movie"):
        size, hours = movie.get("sizeOnDisk") or 0, (movie.get("runtime") or 0) / 60
        if movie.get("hasFile") and hours and size / GB / hours > asked["gb_hour"]:
            items.append({"id": movie["id"], "name": f"{movie['title']} ({movie.get('year', '')})", "size": size,
                          "link": f"/movie/{movie.get('titleSlug') or movie['tmdbId']}",
                          "note": sizes("{} par heure", "{} per hour", int(size / hours))})
    items.sort(key=lambda item: -item["size"])
    if job.options.get("search"):
        for item in items[:5]:
            item["note"] = lighter(api, item)
    if not items:
        return {"items": [], "message": both("Aucun film trop lourd.", "No movie is too large.")}
    total = sum(item["size"] for item in items)
    return {"items": items, "message": sizes(f"{len(items)} films très lourds, {{}} en tout.", f"{len(items)} very large movies, {{}} in total.", total)}


def lighter(api, item):
    """Are there lighter versions, still in 1080p or better, in your sources?"""
    try:
        found = api("GET", f"/release?movieId={item['id']}", timeout=150)
    except (ApiError, OSError):
        return both("Recherche impossible pour l'instant", "Cannot search right now")
    good = [one["size"] for one in found if one["size"] < item["size"] * 0.7
            and one.get("quality", {}).get("quality", {}).get("resolution", 0) >= 1080]
    if not good:
        return both("Pas de version plus légère dans tes sources", "No lighter version in your sources")
    return sizes(f"{len(good)} versions plus légères, à partir de {{}}", f"{len(good)} lighter versions, from {{}}", min(good))


# ---- Tasks that delete ----


def find_seeded(job, asked):
    """Finished, already in the library, shared for long enough.

    Shared time is the one qBittorrent counts, so hours with the computer off
    do not count.
    """
    stack, items = job.stack(), []
    apps = {"radarr": stack.radarr, "sonarr": stack.sonarr}
    everything = qbittorrent(job, "torrents/info")
    same = Counter(one.get("content_path") for one in everything)
    for one in everything:
        if one.get("category") not in apps or one["progress"] < 1 or one["state"] not in DONE:
            continue
        if one.get("seeding_time", 0) < asked["days"] * DAY or same[one.get("content_path")] > 1:
            continue
        history = apps[one["category"]]("GET", f"/history?pageSize=50&downloadId={one['hash'].upper()}")["records"]
        if not any(event["eventType"] == "downloadFolderImported" for event in history):
            continue
        files = torrent_files(job, one)
        items.append({"id": one["hash"], "name": one["name"], "size": one["size"], "freed": given_back(files), "files": files,
                      "note": both(f"Partagé depuis {one['seeding_time'] // DAY} jours", f"Shared for {one['seeding_time'] // DAY} days")})
    return {"items": items, "message": None}


def remove_seeded(job, items):
    if items:
        qbittorrent(job, "torrents/delete", {"hashes": "|".join(item["id"] for item in items), "deleteFiles": "true"})
    return items


def find_orphans(job, asked):
    """Files below downloads that belong to no torrent any more."""
    root = job.env["DOWNLOADS_PATH"]
    torrents = qbittorrent(job, "torrents/info")
    known = set()
    for one in torrents:
        for path in torrent_files(job, one):
            known.update((path, path + ".!qB"))
    old, groups = time.time() - asked["age"] * DAY, {}
    for folder, _, names in os.walk(root):
        for name in names:
            path = os.path.join(folder, name)
            if path in known or name.startswith(".keep") or os.path.islink(path):
                continue
            facts = os.stat(path)
            if max(facts.st_mtime, facts.st_ctime) > old:
                continue
            groups.setdefault(group_of(path, root), []).append((path, facts.st_blocks * 512))
    if groups and not torrents and job.options.get("automatic"):
        raise StepError("qBittorrent n'a plus aucun téléchargement : vérifie avant de faire le ménage.",
                        "qBittorrent has no download left: check it before any cleaning.")
    items = [{"id": name, "name": os.path.relpath(name, root), "size": sum(size for _, size in files),
              "freed": given_back([path for path, _ in files]), "files": [path for path, _ in files],
              "note": both(f"{len(files)} fichiers", f"{len(files)} files") if len(files) > 1 else both("1 fichier", "1 file")}
             for name, files in sorted(groups.items())]
    return {"items": items, "message": None}


def group_of(path, root):
    """The folder of one download: root/movies/Name, or root/Name."""
    parts = os.path.relpath(path, root).split(os.sep)
    depth = 2 if parts[0] in ("movies", "tv-shows", "music", "radarr", "sonarr", "incomplete") and len(parts) > 1 else 1
    return os.path.join(root, *parts[:depth])


def remove_orphans(job, items):
    root = os.path.realpath(job.env["DOWNLOADS_PATH"])
    for item in items:
        for path in item["files"]:
            if not os.path.realpath(path).startswith(root + os.sep):
                raise StepError("Chemin inattendu, je m'arrête.", "Unexpected path, stopping.", path)
            os.remove(path)
        for folder, _, _ in os.walk(item["id"], topdown=False):
            if not os.listdir(folder):
                os.rmdir(folder)
    return items


for _name, _task in TASKS.items():
    _task.run = globals()[f"find_{_name}"]
