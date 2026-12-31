"""Connects an optional tool: your account, then its links with the others.

Runs with your password in memory, right after you typed it. Each function can
be run again: it keeps what is already right.
"""

import base64
import hashlib
import secrets
import time

import store
from stack import Api, ApiError, Stack, StepError, set_fields
from folders import saved_layout

MUSIC = "/data/media/music"


def connect(name, username, password, env, lend=None):
    """env(name, default) reads a setting. lend(app, username, hash) gives an
    app your login when its own page cannot."""
    LINKS[name](username, password, env, lend)


def same_login(app):
    return StepError(f"{app} a déjà un compte avec un autre mot de passe. Connecte-toi avec celui-là.",
                     f"{app} already has an account with another password. Sign in with that one.")


def basic_stack(username, password, env):
    """The functions of the installer, for the tools that it already knows."""
    answers = {
        "username": username, "password": password, "audio": env("SETUP_AUDIO", "original"),
        "lang": env("SETUP_LANG", "en"), "quality": env("SETUP_QUALITY", "1080p"),
        "layout": saved_layout({name: env(name, "") for name in (
            "SETUP_FOLDERS", "DATA_DIR", "MOVIES_DIR", "MOVIES_PATH", "SHOWS_DIR", "SHOWS_PATH", "DOWNLOADS_DIR", "DOWNLOADS_PATH")},
            env("DATA_DIR", "")),
    }
    keys = {name: env(f"{name.upper()}_API_KEY", "") for name in ("radarr", "sonarr", "prowlarr", "bazarr")}
    return Stack(answers, keys, {"qbittorrent": int(env("QBITTORRENT_PORT", "8080"))})


def bazarr(username, password, env, lend):
    basic_stack(username, password, env).setup_bazarr()


def flaresolverr(username, password, env, lend):
    basic_stack(username, password, env).setup_prowlarr()


# ---- Lire and Kavita ----

# Name, kind (0 manga, 1 comics, 2 books), files (1 archives, 2 EPUB, 3 PDF, 4 images), folder.
SHELVES = (("Mangas", 0, [1, 2, 3, 4], "/library/manga"), ("Comics & BD", 1, [1, 2, 3, 4], "/library/comics"),
           ("Books", 2, [2, 3], "/library/books"))


def kavita(username, password):
    """Your account and three libraries. Returns the key that Lire needs."""
    api = Api("http://kavita:5000/api")
    api.wait("/health", "Kavita")
    login = {"username": username, "password": password}
    if api("GET", "/admin/exists") is not True:
        try:
            api("POST", "/account/register", login | {"email": f"{username.lower()}@home.invalid"})
        except ApiError as error:
            raise StepError("Kavita refuse ce mot de passe. Il en veut un de 6 à 32 caractères.",
                            "Kavita refuses this password. It wants one of 6 to 32 characters.", str(error)) from None
    try:
        me = api("POST", "/account/login", login | {"apiKey": ""})
    except ApiError:
        raise same_login("Kavita") from None
    api.headers["Authorization"] = f"Bearer {me['token']}"
    there = {one["name"] for one in api("GET", "/library/libraries") or []}
    for name, kind, files, folder in SHELVES:
        if name in there:
            continue
        api("POST", "/library/create", {
            "id": 0, "name": name, "type": kind, "folders": [folder], "fileGroupTypes": files, "excludePatterns": [],
            "folderWatching": True, "folderWatchMode": 1, "includeInDashboard": True, "includeInRecommended": True, "includeInSearch": True,
            "manageCollections": True, "manageReadingLists": True, "allowScrobbling": False, "allowMetadataMatching": False,
            "enableMetadata": True, "removePrefixForSortName": False, "inheritWebLinksFromFirstChapter": False,
            "metadataProvider": {0: 3, 1: 4, 2: 2}[kind],
        })
    return me["apiKey"]


def lire_hash(password):
    salt = secrets.token_bytes(16)
    return f"scrypt${salt.hex()}${hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32).hex()}"


def reading(username, password, env, lend):
    key = kavita(username, password)
    api = Api("http://lire:8160", {"X-Lire": "1"})  # what its own page sends
    api.wait("/healthz", "Lire")
    login = {"username": username, "password": password}
    try:
        api("POST", "/api/login", login)
    except ApiError:
        lend("lire", username, lire_hash(password))
        for left in (3, 2, 1, 0):  # it blocks an address after eight wrong tries
            time.sleep(4)
            try:
                api("POST", "/api/login", login)
                break
            except ApiError:
                if not left:
                    raise same_login("Lire") from None
    api("PUT", "/api/admin/settings", {"values": {"media.kavita_key": key}})
    client = {"name": "qBittorrent", "kind": "qbittorrent", "url": f"http://qbittorrent:{env('QBITTORRENT_PORT', '8080')}",
              "username": username, "secret": password}
    there = [one for one in api("GET", "/api/admin/download-clients")["clients"] if one["kind"] == "qbittorrent"]
    if there:
        api("PUT", f"/api/admin/download-clients/{there[0]['id']}", client)
    else:
        api("POST", "/api/admin/download-clients", client)
    tried = api("POST", "/api/admin/download-clients/test", client)
    if not tried["ok"]:
        raise StepError("Lire n'arrive pas à joindre qBittorrent.", "Lire cannot reach qBittorrent.", str(tried))
    api("POST", "/api/me/kavita-key", {"key": key})


# ---- Audiobookshelf ----

def audiobookshelf(username, password, env, lend):
    api = Api("http://audiobookshelf:8000")
    api.wait("/healthcheck", "Audiobookshelf")
    login = {"username": username, "password": password}
    if not api("GET", "/status")["isInit"]:
        api("POST", "/init", {"newRoot": login})
    try:
        me = api("POST", "/login", login)["user"]
    except ApiError:
        raise same_login("Audiobookshelf") from None
    api.headers["Authorization"] = f"Bearer {me.get('accessToken') or me['token']}"
    there = {folder["fullPath"] for one in api("GET", "/api/libraries")["libraries"] for folder in one["folders"]}
    french = env("SETUP_LANG", "en") == "fr"
    for name, folder, icon, kind in (("Livres audio" if french else "Audiobooks", "/audiobooks", "audiobookshelf", "book"),
                                     ("Podcasts", "/podcasts", "podcast", "podcast")):
        if folder not in there:
            api("POST", "/api/libraries", {"name": name, "folders": [{"fullPath": folder}], "icon": icon, "mediaType": kind})


# ---- Lidarr and Navidrome ----

def music(username, password, env, lend):
    base = basic_stack(username, password, env)
    base.keys["lidarr"] = env("LIDARR_API_KEY", "")
    lidarr = base._arr("lidarr", 8686, "v1")
    base._login(lidarr, "Lidarr")
    if MUSIC not in [one["path"].rstrip("/") for one in lidarr("GET", "/rootfolder")]:
        first = lambda path: min(one["id"] for one in lidarr("GET", path))
        lidarr("POST", "/rootfolder", {
            "name": "Musique" if base.lang == "fr" else "Music", "path": MUSIC, "defaultTags": [],
            "defaultMetadataProfileId": first("/metadataprofile"), "defaultQualityProfileId": first("/qualityprofile"),
            "defaultMonitorOption": "all", "defaultNewItemMonitorOption": "all",
        })
    torrents = base.qbittorrent()
    if "lidarr" not in (torrents("GET", "/api/v2/torrents/categories") or {}):
        torrents("POST", "/api/v2/torrents/createCategory", form={"category": "lidarr", "savePath": f"{base.downloads}/music"})
    client = base._schema(lidarr, "/downloadclient", "QBittorrent")
    client.update(name="qBittorrent", enable=True)
    set_fields(client, {"host": "qbittorrent", "port": base.ports["qbittorrent"], "username": username,
                        "password": password, "musicCategory": "lidarr"})
    base._save(lidarr, "/downloadclient", client, "qBittorrent")
    app = base._schema(base.prowlarr, "/applications", "Lidarr")
    app.update(name="Lidarr", syncLevel="fullSync")
    set_fields(app, {"prowlarrUrl": "http://prowlarr:9696", "baseUrl": "http://lidarr:8686", "apiKey": base.keys["lidarr"]})
    base._save(base.prowlarr, "/applications", app, "Lidarr")

    player = Api("http://navidrome:4533")
    player.wait("/ping", "Navidrome")
    login = {"username": username, "password": password}
    try:
        player("POST", "/auth/createAdmin", login)
    except ApiError as error:
        if error.status != 403:  # an account is already there
            raise
    try:
        player("POST", "/auth/login", login)
    except ApiError:
        raise same_login("Navidrome") from None


# ---- Portainer ----

def portainer(username, password, env, lend):
    # A token is enough. It refuses a session cookie that comes without a page.
    api = Api("http://portainer:9000/api", cookies=False)
    api.wait("/system/status", "Portainer")

    def sign_in(word):
        api.headers.pop("Authorization", None)
        api.headers["Authorization"] = f"Bearer {api('POST', '/auth', {'Username': username, 'Password': word})['jwt']}"

    # It wants twelve characters at first: a long one opens the door, then
    # your own password takes its place. Made from yours, so a second try finds it.
    long = hashlib.sha256(f"portainer {password}".encode()).hexdigest()
    try:
        sign_in(password)
    except ApiError:
        try:
            api.headers.pop("Authorization", None)
            api.headers["X-Setup-Token"] = env("PORTAINER_TOKEN", "")
            api("POST", "/users/admin/init", {"Username": username, "Password": long})
        except ApiError as error:
            if error.status != 409:
                raise
        try:
            sign_in(long)
        except ApiError:
            raise same_login("Portainer") from None
        me = next(one["Id"] for one in api("GET", "/users") if one["Username"] == username)
        api("PUT", "/settings", {"InternalAuthSettings": {"RequiredPasswordLength": 8}})
        api("PUT", f"/users/{me}/passwd", {"password": long, "newPassword": password})
        sign_in(password)
    if not api("GET", "/endpoints"):
        api("POST", "/endpoints", form={"Name": "local", "EndpointCreationType": "1"})


# ---- Grafana ----

def grafana(username, password, env, lend):
    """Its first password, random, was left for us by monitoring.account."""
    first = store.load("shown/door.json")["password"]
    basic = lambda name, word: {"Authorization": "Basic " + base64.b64encode(f"{name}:{word}".encode()).decode()}
    api = Api("http://grafana:3000/api", cookies=False)
    for name in dict.fromkeys(("admin", username)):  # it already has your name when it comes back
        api.headers = basic(name, first)
        try:
            me = api("GET", "/user")
            break
        except ApiError as error:
            if error.status != 401:
                raise
    else:
        # Somebody else's name, from an earlier time.
        raise StepError("Grafana a déjà un compte avec un autre nom.", "Grafana already has an account with another name.")
    if me["login"] != username:
        api("PUT", "/user", {"login": username, "name": username, "email": me.get("email") or f"{username}@localhost"})
        api.headers = basic(username, first)
    api("PUT", "/user/password", {"oldPassword": first, "newPassword": password, "confirmNew": password})


LINKS = {"bazarr": bazarr, "flaresolverr": flaresolverr, "reading": reading,
         "audiobookshelf": audiobookshelf, "music": music, "portainer": portainer, "grafana": grafana}
