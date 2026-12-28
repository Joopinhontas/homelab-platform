"""End-to-end checks, run by e2e.sh next to the installed apps."""

import os
import sys
import urllib.error
import urllib.request

from stack import Api, ApiError

env = os.environ
user, password = env["ARR_USERNAME"], env["ARR_PASSWORD"]
french = env["SETUP_AUDIO"] == "french"
fr = env["SETUP_LANG"] == "fr"
wanted = {"1080p": "HD 1080p", "4k": "Ultra HD 4K"}[env["SETUP_QUALITY"]]
failures = 0


def check(label, condition, detail=""):
    global failures
    if not condition:
        failures += 1
    print("ok  " if condition else "FAIL", label, "" if condition else detail, flush=True)


def status(url):
    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    try:
        return urllib.request.build_opener(Stay).open(url, timeout=20).status
    except urllib.error.HTTPError as error:
        return error.code


def refuses(api, *args, **kwargs):
    try:
        answer = api(*args, **kwargs)
    except ApiError as error:
        return error.status in (400, 401, 403)
    return answer == "Fails."


radarr = Api("http://radarr:7878/api/v3", {"X-Api-Key": env["RADARR_API_KEY"]})
sonarr = Api("http://sonarr:8989/api/v3", {"X-Api-Key": env["SONARR_API_KEY"]})
prowlarr = Api("http://prowlarr:9696/api/v1", {"X-Api-Key": env["PROWLARR_API_KEY"]})

# Nobody gets in without the password.
for name, url in (
    ("Radarr", "http://radarr:7878/api/v3/movie"),
    ("Sonarr", "http://sonarr:8989/api/v3/series"),
    ("Prowlarr", "http://prowlarr:9696/api/v1/indexer"),
    ("Bazarr", "http://bazarr:6767/api/system/status"),
    ("Seerr", "http://seerr:5055/api/v1/settings/main"),
    ("Jellyfin", "http://jellyfin:8096/Users"),
    ("qBittorrent", f"http://qbittorrent:{env['QBITTORRENT_PORT']}/api/v2/app/version"),
):
    code = status(url)
    check(f"{name}: closed without login", code in (301, 302, 303, 307, 401, 403), code)

# The same login opens the apps.
for name, url in (
    ("Radarr", "http://radarr:7878"),
    ("Sonarr", "http://sonarr:8989"),
    ("Prowlarr", "http://prowlarr:9696"),
):
    page = Api(url)
    page("POST", "/login?returnUrl=/", form={"username": user, "password": password})
    check(f"{name}: login works", status(url) != 200 and isinstance(page("GET", "/initialize.json"), dict))

for api, name, root in (
    (radarr, "Radarr", "/data/media/movies"),
    (sonarr, "Sonarr", "/data/media/tv"),
):
    folders = api("GET", "/rootfolder")
    check(f"{name}: folder", [f["path"].rstrip("/") for f in folders] == [root], folders)
    check(f"{name}: qBittorrent answers", all(x["isValid"] for x in api("POST", "/downloadclient/testall")))
    check(f"{name}: Jellyfin answers", all(x["isValid"] for x in api("POST", "/notification/testall")))
    check(f"{name}: hardlinks on", api("GET", "/config/mediamanagement")["copyUsingHardlinks"])
    check(f"{name}: one client, one notification",
          len(api("GET", "/downloadclient")) == 1 and len(api("GET", "/notification")) == 1)
    profiles = {p["name"]: p for p in api("GET", "/qualityprofile")}
    check(f"{name}: both profiles", {"HD 1080p", "Ultra HD 4K"} <= set(profiles), list(profiles))
    for profile in ("HD 1080p", "Ultra HD 4K"):
        scores = {i["name"]: i["score"] for i in profiles[profile]["formatItems"]}
        check(f"{name}: language of {profile}",
              (scores.get("French audio"), scores.get("French subtitles only")) == (9000, -100)
              if french else scores.get("Not original language") == -10000, scores)
        check(f"{name}: {profile} refuses bad releases", scores.get("BR-DISK") == -10000)
        allowed = [i["quality"]["name"] for i in profiles[profile]["items"] if i["allowed"] and "quality" in i]
        check(f"{name}: no 4K remux in {profile}", "Remux-2160p" not in allowed, allowed)
    sizes = {s["title"]: s for s in api("GET", "/qualitydefinition")}
    check(f"{name}: size limits",
          sizes["WEBDL-1080p"]["maxSize"] == 130 and sizes["WEBDL-2160p"]["maxSize"] == 200,
          (sizes["WEBDL-1080p"], sizes["WEBDL-2160p"]))

release = "/parse?title=Some.Movie.2019.{}.1080p.WEB-DL.H264-GRP"
for tag, name in (("MULTi", "French audio"), ("VOSTFR", "French subtitles only")):
    names = [f["name"] for f in radarr("GET", release.format(tag))["customFormats"]]
    check(f"Radarr: recognizes {tag}", (name in names) == french, names)

apps = prowlarr("GET", "/applications")
check("Prowlarr: Radarr and Sonarr", sorted(a["name"] for a in apps) == ["Radarr", "Sonarr"])
check("Prowlarr: both answer", all(x["isValid"] for x in prowlarr("POST", "/applications/testall")))
check("Prowlarr: FlareSolverr answers", all(x["isValid"] for x in prowlarr("POST", "/indexerproxy/testall")))
check("Prowlarr: no indexer added", prowlarr("GET", "/indexer") == [])

torrents = Api(f"http://qbittorrent:{env['QBITTORRENT_PORT']}")
check("qBittorrent: wrong password refused", refuses(
    torrents, "POST", "/api/v2/auth/login", form={"username": user, "password": "wrong-one"}))
torrents("POST", "/api/v2/auth/login", form={"username": user, "password": password})
settings = torrents("GET", "/api/v2/app/preferences")
check("qBittorrent: folder", settings["save_path"].rstrip("/") == "/data/torrents", settings["save_path"])
check("qBittorrent: categories", {"radarr", "sonarr"} <= set(torrents("GET", "/api/v2/torrents/categories")))

jellyfin = Api("http://jellyfin:8096", {"Authorization": 'MediaBrowser Client="e2e", Device="e2e", DeviceId="e2e", Version="1"'})
session = jellyfin("POST", "/Users/AuthenticateByName", {"Username": user, "Pw": password})
jellyfin.headers["Authorization"] += f', Token="{session["AccessToken"]}"'
folders = {f["CollectionType"]: f["Locations"] for f in jellyfin("GET", "/Library/VirtualFolders")}
check("Jellyfin: libraries", folders == {"movies": ["/data/media/movies"], "tvshows": ["/data/media/tv"]}, folders)

seerr = Api("http://seerr:5055/api/v1")
check("Seerr: ready", seerr("GET", "/settings/public")["initialized"])
seerr("POST", "/auth/jellyfin", {"username": user, "password": password})
for kind in ("radarr", "sonarr"):
    servers = seerr("GET", f"/settings/{kind}")
    check(f"Seerr: {kind}", [s["activeProfileName"] for s in servers] == [wanted] and servers[0]["isDefault"], servers and servers[0]["activeProfileName"])
check("Seerr: both libraries", [l["enabled"] for l in seerr("GET", "/settings/jellyfin/library")] == [True, True])
found = seerr("GET", "/search?query=night%20of%20the%20living%20dead")
check("Seerr: search finds movies", found["totalResults"] > 0)

print("\nall good" if not failures else f"\n{failures} problem(s)")
sys.exit(1 if failures else 0)
