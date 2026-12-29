"""Backup of the settings of the apps. Never the movies, shows or downloads."""

import os
import re
import shutil
import sqlite3
import tarfile
import time

from stack import StepError
from store import ROOT, load, place

KEEP = 7
NAME = re.compile(r"config-\d{8}-\d{6}\.tar\.gz")
CONFIG = os.path.join(ROOT, "config")
# Made again by the apps themselves: images, caches, logs.
SKIPPED = {"cache", ".cache", "logs", "log", "transcodes", "transcoding-temp", "mediacover", "metadata", "resources", "backups"}


def apps():
    try:
        return sorted(entry.name for entry in os.scandir(CONFIG) if entry.is_dir(follow_symlinks=False))
    except FileNotFoundError:
        return []


def files_of(app):
    """Every file worth keeping, as a path below config/."""

    def refuse(error):
        raise StepError(
            "Un réglage ne peut pas être lu, la sauvegarde serait incomplète.",
            "A setting cannot be read, the backup would be incomplete.", str(error),
        )

    for folder, inside, names in os.walk(os.path.join(CONFIG, app), onerror=refuse):
        inside[:] = sorted(name for name in inside if name.lower() not in SKIPPED)
        for name in sorted(names):
            path = os.path.join(folder, name)
            if os.path.isfile(path) and not os.path.islink(path) and not name.endswith(("-wal", "-shm", ".pid")):
                yield os.path.relpath(path, CONFIG)


def is_database(path):
    with open(path, "rb") as handle:
        return handle.read(16) == b"SQLite format 3\0"


def size():
    return sum(os.path.getsize(os.path.join(CONFIG, name)) for app in apps() for name in files_of(app))


def make(now=None):
    """Saves config/ and .env while the apps run. Returns the name of the file."""
    now = int(now or time.time())
    while os.path.exists(place("backups", name := time.strftime("config-%Y%m%d-%H%M%S.tar.gz", time.localtime(now)))):
        now += 1  # never over another one
    final, part = place("backups", name), place("backups", ".part")
    copy = place("backups", ".copy")
    try:
        with open(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as raw:
            with tarfile.open(fileobj=raw, mode="w:gz", compresslevel=5) as box:
                for app in apps():
                    for item in files_of(app):
                        path = os.path.join(CONFIG, item)
                        try:
                            if is_database(path):
                                # A database in use is copied by SQLite itself:
                                # a plain copy could catch it half written.
                                photograph(path, copy)
                                info = box.gettarinfo(copy, f"config/{item}")
                                info.mode = os.stat(path).st_mode & 0o777
                                with open(copy, "rb") as handle:
                                    box.addfile(info, handle)
                            else:
                                box.add(path, f"config/{item}", recursive=False)
                        except FileNotFoundError:
                            continue  # a temporary file that is gone by now
                box.add(os.path.join(ROOT, ".env"), ".env", recursive=False)
            raw.flush()
            os.fsync(raw.fileno())
        os.replace(part, final)
    finally:
        for left in (part, copy):
            if os.path.exists(left):
                os.remove(left)
    tidy()
    return name


def photograph(path, copy):
    if os.path.exists(copy):
        os.remove(copy)
    source = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
    target = sqlite3.connect(copy)
    try:
        source.backup(target)
    finally:
        source.close()
        target.close()


def existing():
    """The backups, newest first."""
    try:
        names = sorted((n for n in os.listdir(place("backups")) if NAME.fullmatch(n)), reverse=True)
    except FileNotFoundError:
        return []
    return [{"name": n, "size": os.path.getsize(place("backups", n)), "when": int(os.path.getmtime(place("backups", n)))}
            for n in names]


def tidy():
    """The last ones only, plus the one that undoing the last update needs."""
    needed = (load("private/previous.json") or {}).get("backup")
    for old in existing()[KEEP:]:
        if old["name"] != needed:
            os.remove(place("backups", old["name"]))


def restore(name, only=None):
    """Puts the settings of these apps back. The apps must be stopped.

    What a newer version added is removed first, except images and logs.
    """
    if not NAME.fullmatch(name):
        raise StepError("Sauvegarde inconnue.", "Unknown backup.")
    path = place("backups", name)
    with tarfile.open(path) as box:
        members = [item for item in box if item.isfile() and item.name.startswith("config/")]
        there = {item.name.split("/")[1] for item in members}
        wanted = there if only is None else there & set(only)
        for app in wanted:
            for item in list(files_of(app)):
                os.remove(os.path.join(CONFIG, item))
            for folder, _, names in os.walk(os.path.join(CONFIG, app)):
                for left in names:
                    if left.endswith(("-wal", "-shm")):
                        os.remove(os.path.join(folder, left))
        for item in members:
            if item.name.split("/")[1] in wanted:
                box.extract(item, ROOT, filter="data")
    return sorted(wanted)


def free(path):
    return shutil.disk_usage(path).free
