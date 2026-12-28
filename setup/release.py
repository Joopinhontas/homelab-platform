"""New versions of this project: found, checked and unpacked safely."""

import hashlib
import json
import os
import re
import tarfile
import urllib.error
import urllib.parse
import urllib.request

from stack import StepError
from store import ROOT

# Written here and nowhere else: no setting can point the updates elsewhere.
API = "https://api.github.com/repos/Joopinhontas/homelab-platform/releases"
FILES = "https://github.com/Joopinhontas/homelab-platform/releases/download"
HOSTS = {"api.github.com", "github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"}
LARGEST = 60_000_000
VERSION = re.compile(r"\d{1,4}\.\d{1,4}\.\d{1,4}")
# Yours: never part of a release, whatever the archive says.
YOURS = {".env", ".env.previous", ".guide", ".setup", ".git", "state", "data", "backups"}


class _Careful(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, handle, code, message, headers, address):
        allowed(address)
        return super().redirect_request(request, handle, code, message, headers, address)


def allowed(address):
    parts = urllib.parse.urlsplit(address)
    if parts.scheme != "https" or parts.hostname not in HOSTS:
        raise StepError("La mise à jour vient d'une adresse inattendue.", "The update comes from an unexpected address.", address[:200])


def fetch(address, limit=2_000_000):
    allowed(address)
    opener = urllib.request.build_opener(_Careful())
    request = urllib.request.Request(address, headers={"User-Agent": "homelab-platform", "Accept": "*/*"})
    with opener.open(request, timeout=60) as response:
        body = response.read(limit + 1)
    if len(body) > limit:
        raise StepError("Le fichier de mise à jour est trop gros.", "The update file is too big.")
    return body


def number(version):
    return tuple(int(part) for part in version.split("."))


def installed():
    try:
        with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as handle:
            version = handle.read().strip()
    except FileNotFoundError:
        return "0.0.0"
    return version if VERSION.fullmatch(version) else "0.0.0"


def latest():
    """The last release, or None when there is none yet."""
    try:
        data = json.loads(fetch(f"{API}/latest"))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
    version = str(data.get("tag_name", "")).removeprefix("v")
    if not VERSION.fullmatch(version):
        return None
    return {"version": version, "notes": str(data.get("body") or "")[:20000], "newer": number(version) > number(installed())}


def download(version):
    """The archive of a version, once its fingerprint is right."""
    if not VERSION.fullmatch(version):
        raise StepError("Version inconnue.", "Unknown version.")
    name = f"homelab-platform-{version}.tar.gz"
    said = fetch(f"{FILES}/v{version}/{name}.sha256", 4000).decode("ascii", "replace").split()
    body = fetch(f"{FILES}/v{version}/{name}", LARGEST)
    if not said or hashlib.sha256(body).hexdigest() != said[0].lower():
        raise StepError(
            "L'archive ne correspond pas à sa somme de contrôle. Rien n'a été changé.",
            "The archive does not match its checksum. Nothing was changed.",
        )
    return body


def unpack(path):
    """Content of the archive: {place below the project: (bytes, mode)}.

    Read in memory, never extracted as is: a link, or a path that leaves the
    folder, refuses the whole archive.
    """

    def refuse(what):
        raise StepError("L'archive est piégée ou abîmée. Rien n'a été changé.",
                        "The archive is unsafe or damaged. Nothing was changed.", str(what)[:200])

    found, total, top = {}, 0, None
    try:
        with tarfile.open(path, "r:gz") as box:
            for item in box:
                parts = item.name.split("/")
                top = top or parts[0]
                if item.name.startswith("/") or "\\" in item.name or parts[0] != top or any(p in ("", ".", "..") for p in parts):
                    refuse(item.name)
                if item.isdir():
                    continue
                if not item.isreg() or len(parts) < 2:
                    refuse(item.name)
                place = "/".join(parts[1:])
                if parts[1] in YOURS or (parts[1] == "config" and place != "config/recyclarr/recyclarr.yml"):
                    refuse(item.name)
                total += item.size
                if total > LARGEST or len(found) > 3000:
                    refuse("size")
                found[place] = (box.extractfile(item).read(), 0o755 if item.mode & 0o100 else 0o644)
    except (tarfile.TarError, EOFError, OSError) as error:
        refuse(error)
    if "VERSION" not in found or "docker-compose.yml" not in found or "setup/jobs.py" not in found:
        refuse("missing files")
    return found


def ours(name):
    """The content of a file as it is here, or None."""
    path = os.path.join(ROOT, name)
    if os.path.islink(path) or not os.path.isfile(path):
        return None
    with open(path, "rb") as handle:
        return handle.read()


def changed_by_you(before, after):
    """Files that you edited and that the new version would replace."""
    return sorted(
        name for name, (body, _) in after.items()
        if (mine := ours(name)) is not None and mine != body
        and (name not in before or mine != before[name][0])
    )
