"""Where the movies, the shows and the downloads live.

Pure logic: the facts about the disks come from install.sh, the decision is
made here. Two ways:

- auto: one folder holds everything, neatly sorted;
- manual: three folders that already exist, or not. When they have a sensible
  common parent on one disk, that parent is shared with the apps as a whole,
  because hardlinks do not work across two Docker mounts.
"""

import os
import re

FIELDS = ("movies_dir", "shows_dir", "downloads_dir")
AUTO = {"movies": "media/movies", "shows": "media/tv-shows", "downloads": "torrents"}
# Installations made before the tidy layout keep their folders.
LEGACY_SHOWS = "media/tv"

# Neither these folders nor anything below them.
SYSTEM = (
    "/bin", "/boot", "/dev", "/etc", "/lib", "/lib32", "/lib64", "/proc", "/root", "/run",
    "/sbin", "/snap", "/sys", "/tmp", "/usr", "/var", "/System", "/Library", "/Applications",
    "/private",
)
# Fine to go through, too wide to hand over to the apps as a whole.
CROWDED = ("/", "/home", "/Users", "/mnt", "/media", "/opt", "/srv", "/Volumes")


class Invalid(Exception):
    """An answer to correct, explained in both languages."""

    def __init__(self, field, fr, en):
        super().__init__(en)
        self.field, self.fr, self.en = field, fr, en


def inside(path, parent):
    return path == parent or path.startswith(parent.rstrip("/") + "/")


def validate_path(path, field="data_dir", home="", root=""):
    path = path.strip()
    if len(path) > 1:
        path = path.rstrip("/")
    if not path.startswith("/") or path == "/":
        raise Invalid(
            field,
            "Donne le chemin complet du dossier, il commence par /.",
            "Enter the full path of the folder, it starts with /.",
        )
    if (
        len(path) > 400
        or re.search(r"[\x00-\x1f\x7f:'\"$`\\]", path)
        or {".", ".."} & set(path.split("/"))
        or "//" in path
    ):
        raise Invalid(
            field,
            "Ce chemin contient un caractère que Docker n'accepte pas.",
            "This path has a character that Docker does not accept.",
        )
    if any(inside(path, folder) for folder in SYSTEM):
        raise Invalid(
            field,
            "Ce dossier appartient au système. Choisis-en un autre.",
            "This folder belongs to the system. Pick another one.",
        )
    # Not a folder that holds everything, nor one that holds this installer:
    # the apps would see your private files.
    if path in CROWDED or path == home or (root and inside(root, path)):
        raise Invalid(
            field,
            "Ce dossier contient trop d'autres choses. Choisis un sous-dossier.",
            "This folder holds too many other things. Pick a folder inside it.",
        )
    return path


def refuse_nested(paths):
    for index, path in enumerate(paths):
        for other in paths[:index]:
            if inside(path, other) or inside(other, path):
                raise Invalid(
                    FIELDS[index],
                    "Il faut trois dossiers distincts, aucun à l'intérieur d'un autre.",
                    "Three separate folders are needed, none inside another.",
                )


def parse(raw, home="", root=""):
    """What was typed, once it makes sense on paper."""
    if raw.get("folders") != "manual":
        path = validate_path(str(raw.get("data_dir", "")), "data_dir", home, root)
        return {"mode": "auto", "paths": [path]}
    paths = [validate_path(str(raw.get(field, "")), field, home, root) for field in FIELDS]
    refuse_nested(paths)
    return {"mode": "manual", "paths": paths}


def shareable(parent, home="", root=""):
    try:
        validate_path(parent, "", home, root)
    except Invalid:
        return False
    return True


def layout(mode, paths, links, home="", root="", old=False):
    """Turns checked folders into the settings written in .env.

    *_DIR is the folder on this computer, *_PATH the same one seen by the apps.
    """
    places = dict(AUTO)
    if mode == "auto":
        kind, base = "auto", paths[0]
        if old:
            kind, places["shows"] = "legacy", LEGACY_SHOWS
    else:
        base = os.path.commonpath(paths)
        if links and shareable(base, home, root):
            kind = "manual"
            places = dict(zip(AUTO, (os.path.relpath(path, base) for path in paths)))
        else:
            # Three mounts, put where the automatic layout has its folders.
            kind, base = "separate", os.path.join(root or "/", "data")
    result = {"SETUP_FOLDERS": kind, "DATA_DIR": base}
    for index, (name, place) in enumerate(places.items()):
        result[f"{name.upper()}_DIR"] = paths[index] if mode == "manual" else f"{base}/{place}"
        result[f"{name.upper()}_PATH"] = f"/data/{place}"
    result["HARDLINKS"] = "yes" if links and kind != "separate" else "no"
    return result


def saved_layout(current, base):
    """The folders of a finished installation. They do not change by themselves."""
    if not current.get("MOVIES_PATH"):
        return layout("auto", [base], True, old=True)
    names = ["SETUP_FOLDERS", "DATA_DIR", "HARDLINKS"]
    names += [f"{name.upper()}_{end}" for name in AUTO for end in ("DIR", "PATH")]
    return {name: current.get(name, "") for name in names}


def torrent_folders(kind, downloads):
    """Where qBittorrent puts the files of Radarr, of Sonarr, and unfinished ones."""
    if kind == "legacy":
        return {"radarr": f"{downloads}/radarr", "sonarr": f"{downloads}/sonarr", "incomplete": ""}
    return {
        "radarr": f"{downloads}/movies",
        "sonarr": f"{downloads}/tv-shows",
        "incomplete": f"{downloads}/incomplete",
    }
