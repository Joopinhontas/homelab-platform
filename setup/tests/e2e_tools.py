"""End-to-end checks of the optional tools, run by `e2e.sh tools`."""

import os
import sys
import urllib.error
import urllib.request

from stack import Api, ApiError

env = os.environ
user, password = env["ARR_USERNAME"], env["ARR_PASSWORD"]
login = {"username": user, "password": password}
wrong = {"username": user, "password": "wrong-one"}
failures = 0


def check(label, condition, detail=""):
    global failures
    if not condition:
        failures += 1
    print("ok  " if condition else "FAIL", label, "" if condition else detail, flush=True)


def status(url):
    try:
        return urllib.request.urlopen(url, timeout=20).status
    except urllib.error.HTTPError as error:
        return error.code


def refuses(api, *args, **kwargs):
    try:
        api(*args, **kwargs)
    except ApiError as error:
        return error.status in (400, 401, 403, 422)
    return False


# Nobody gets in without the password.
for name, url in (
    ("Lire", "http://lire:8160/api/admin/settings"),
    ("Kavita", "http://kavita:5000/api/library/libraries"),
    ("Audiobookshelf", "http://audiobookshelf:8000/api/libraries"),
    ("Lidarr", "http://lidarr:8686/api/v1/artist"),
    ("Navidrome", "http://navidrome:4533/api/album"),
    ("Portainer", "http://portainer:9000/api/endpoints"),
):
    code = status(url)
    check(f"{name}: closed without login", code in (401, 403), code)

kavita = Api("http://kavita:5000/api")
check("Kavita: wrong password refused", refuses(kavita, "POST", "/account/login", wrong | {"apiKey": ""}))
me = kavita("POST", "/account/login", login | {"apiKey": ""})
kavita.headers["Authorization"] = f"Bearer {me['token']}"
shelves = sorted(folder for one in kavita("GET", "/library/libraries") for folder in one["folders"])
check("Kavita: three libraries", shelves == ["/library/books", "/library/comics", "/library/manga"], shelves)

lire = Api("http://lire:8160", {"X-Lire": "1"})
check("Lire: wrong password refused", refuses(lire, "POST", "/api/login", wrong))
lire("POST", "/api/login", login)
clients = lire("GET", "/api/admin/download-clients")["clients"]
check("Lire: one qBittorrent", [one["kind"] for one in clients] == ["qbittorrent"], len(clients))
tried = lire("POST", "/api/admin/download-clients/test", {
    "name": "qBittorrent", "kind": "qbittorrent", "url": f"http://qbittorrent:{env['QBITTORRENT_PORT']}",
    "username": user, "secret": password})
check("Lire: qBittorrent answers", tried["ok"], tried)

books = Api("http://audiobookshelf:8000")
check("Audiobookshelf: wrong password refused", refuses(books, "POST", "/login", wrong))
me = books("POST", "/login", login)["user"]
books.headers["Authorization"] = f"Bearer {me.get('accessToken') or me['token']}"
places = sorted(folder["fullPath"] for one in books("GET", "/api/libraries")["libraries"] for folder in one["folders"])
check("Audiobookshelf: two libraries", places == ["/audiobooks", "/podcasts"], places)

lidarr = Api("http://lidarr:8686/api/v1", {"X-Api-Key": env["LIDARR_API_KEY"]})
places = [one["path"].rstrip("/") for one in lidarr("GET", "/rootfolder")]
check("Lidarr: folder", places == ["/data/media/music"], places)
check("Lidarr: qBittorrent answers", len(lidarr("GET", "/downloadclient")) == 1
      and all(one["isValid"] for one in lidarr("POST", "/downloadclient/testall")))
prowlarr = Api("http://prowlarr:9696/api/v1", {"X-Api-Key": env["PROWLARR_API_KEY"]})
apps = sorted(one["name"] for one in prowlarr("GET", "/applications"))
check("Prowlarr: Lidarr too", apps == ["Lidarr", "Radarr", "Sonarr"], apps)
check("Prowlarr: all answer", all(one["isValid"] for one in prowlarr("POST", "/applications/testall")))

player = Api("http://navidrome:4533")
check("Navidrome: wrong password refused", refuses(player, "POST", "/auth/login", wrong))
check("Navidrome: login works", bool(player("POST", "/auth/login", login).get("token")))

portainer = Api("http://portainer:9000/api", cookies=False)
check("Portainer: wrong password refused",
      refuses(portainer, "POST", "/auth", {"Username": user, "Password": "wrong-one"}))
key = portainer("POST", "/auth", {"Username": user, "Password": password})["jwt"]
portainer.headers["Authorization"] = f"Bearer {key}"
check("Portainer: this computer", [one["Name"] for one in portainer("GET", "/endpoints")] == ["local"])

print("\nall good" if not failures else f"\n{failures} problem(s)")
sys.exit(1 if failures else 0)
