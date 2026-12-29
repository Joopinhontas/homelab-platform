"""Connects the apps of the stack together through their own APIs.

Every step can be run again: it looks at what exists, creates what is missing
and updates what this installer manages. Python standard library only.
"""

import base64
import hashlib
import http.cookiejar
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from folders import torrent_folders
from tools import INCLUDED

PROFILES = {"1080p": "HD 1080p", "4k": "Ultra HD 4K"}
# Those that Radarr and Sonarr bring themselves, when Recyclarr is left out.
BUILT_IN = {"HD 1080p": "HD-1080p", "Ultra HD 4K": "Ultra-HD"}

# Release names that carry French audio, and French subtitles only.
FRENCH_AUDIO = (
    "French audio",
    "ReleaseTitleSpecification",
    r"(?i)\b(MULTI|VFF|VFQ|VFI|VF2|VF|VOF|TRUEFRENCH|FRENCH)\b",
    False,
)
FRENCH_SUBS = (
    "French subtitles only",
    "ReleaseTitleSpecification",
    r"(?i)\b(VOSTFR|SUBFRENCH|VOST)\b",
    False,
)
# -2 is "original language" in Radarr and Sonarr.
NOT_ORIGINAL = ("Not original language", "LanguageSpecification", -2, True)

# French audio weighs more than all the other bonuses together (about 8650),
# but less than the malus of an unwanted release (-10000).
SCORES = {
    "french": {FRENCH_AUDIO[0]: 9000, FRENCH_SUBS[0]: -100, NOT_ORIGINAL[0]: 0},
    "original": {FRENCH_AUDIO[0]: 0, FRENCH_SUBS[0]: 0, NOT_ORIGINAL[0]: -10000},
}
FORMATS = {
    "french": [FRENCH_AUDIO, FRENCH_SUBS],
    "original": [NOT_ORIGINAL],
}


class StepError(Exception):
    """A problem explained to the user, in both languages."""

    def __init__(self, fr, en, detail=""):
        super().__init__(en)
        self.fr, self.en, self.detail = fr, en, detail


class ApiError(Exception):
    def __init__(self, method, url, status, body):
        self.status, self.body = status, body
        path = urllib.parse.urlsplit(url).path
        super().__init__(f"{method} {path}: HTTP {status} {body[:300]}")


def parse_env(text):
    values = {}
    for line in text.splitlines():
        match = re.match(r"([A-Z][A-Z0-9_]*)=(.*)$", line)
        if match:
            value = match.group(2).strip()
            if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            values[match.group(1)] = value
    return values


class Api:
    """Tiny JSON client. Keeps cookies, never logs what it sends."""

    def __init__(self, base, headers=None, cookies=True):
        self.base, self.headers = base.rstrip("/"), dict(headers or {})
        jar = [urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())] if cookies else []
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), *jar)

    def __call__(self, method, path, data=None, form=None, timeout=60):
        headers, body = dict(self.headers), None
        if form is not None:
            body = urllib.parse.urlencode(form, doseq=True).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif data is not None:
            body = json.dumps(data).encode()
            headers["Content-Type"] = "application/json"
        elif method in ("POST", "PUT"):
            body = b""
        request = urllib.request.Request(
            self.base + path, data=body, headers=headers, method=method
        )
        try:
            with self.opener.open(request, timeout=timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as error:
            text = error.read().decode("utf-8", "replace")
            raise ApiError(method, self.base + path, error.code, text) from None
        if not raw:
            return None
        try:
            return json.loads(raw)
        except ValueError:
            return raw.decode("utf-8", "replace")

    def wait(self, path, name, seconds=240):
        """Waits until the app answers. The first start can take a while."""
        deadline = time.monotonic() + seconds
        last = ""
        while time.monotonic() < deadline:
            try:
                return self("GET", path, timeout=5)
            except (ApiError, OSError) as error:
                last = str(error)
            time.sleep(1.5)
        raise StepError(
            f"{name} ne répond pas après {seconds} secondes.",
            f"{name} did not answer within {seconds} seconds.",
            f"docker logs {name.lower()} | {last}",
        )


def qbittorrent_hash(password, salt=None):
    """Password hash in the format qBittorrent stores in its settings."""
    salt = salt or os.urandom(16)
    key = hashlib.pbkdf2_hmac("sha512", password.encode(), salt, 100000)
    return "@ByteArray({}:{})".format(
        base64.b64encode(salt).decode(), base64.b64encode(key).decode()
    )


def qbittorrent_conf(username, password, port, torrent_port, layout):
    """First settings file of qBittorrent, written before it ever starts.

    Without it, qBittorrent invents a temporary password that you would have
    to look up in its logs.
    """
    downloads = layout["DOWNLOADS_PATH"]
    incomplete = torrent_folders(layout["SETUP_FOLDERS"], downloads)["incomplete"]
    return f"""[AutoRun]
enabled=false

[BitTorrent]
Session\\DefaultSavePath={downloads}
Session\\TempPath={incomplete or downloads + "/incomplete"}
Session\\TempPathEnabled={"true" if incomplete else "false"}
Session\\DisableAutoTMMByDefault=false
Session\\Port={torrent_port}
Session\\QueueingSystemEnabled=true
Session\\MaxActiveDownloads=4
Session\\MaxActiveTorrents=100
Session\\MaxActiveUploads=100
Session\\IgnoreSlowTorrentsForQueueing=true

[LegalNotice]
Accepted=true

[Preferences]
Connection\\UPnP=false
WebUI\\Address=*
WebUI\\ServerDomains=*
WebUI\\LocalHostAuth=false
WebUI\\Port={port}
WebUI\\Username={username}
WebUI\\Password_PBKDF2="{qbittorrent_hash(password)}"
"""


def bazarr_conf(key):
    """First settings file of Bazarr: only its API key, the rest is default."""
    return f"auth:\n  apikey: {key}\n"


def set_fields(resource, values):
    """Fills the 'fields' list used by Radarr, Sonarr and Prowlarr."""
    known = {field["name"] for field in resource["fields"]}
    for field in resource["fields"]:
        if field["name"] in values:
            field["value"] = values[field["name"]]
    missing = set(values) - known
    if missing:
        raise KeyError(f"unknown fields: {sorted(missing)}")
    return resource


class Stack:
    """Settings chosen by the user, plus one method per app."""

    def __init__(self, answers, keys, ports, lan_ip="", host=lambda path: path):
        self.username = answers["username"]
        self.password = answers["password"]
        self.audio = answers["audio"]
        self.lang = answers["lang"]
        self.profile = PROFILES[answers["quality"]]
        layout = answers["layout"]
        self.movies, self.shows = layout["MOVIES_PATH"], layout["SHOWS_PATH"]
        self.downloads = layout["DOWNLOADS_PATH"]
        self.torrents = torrent_folders(layout["SETUP_FOLDERS"], self.downloads)
        self.tools = set(answers.get("tools", INCLUDED))
        self.movable = False
        self.keys, self.ports, self.lan_ip = keys, ports, lan_ip
        self.host = host
        self.radarr = self._arr("radarr", 7878, "v3")
        self.sonarr = self._arr("sonarr", 8989, "v3")
        self.prowlarr = self._arr("prowlarr", 9696, "v1")
        self.jellyfin = Api(host("http://jellyfin:8096"))
        self.jellyfin_key = ""

    def _arr(self, name, port, version):
        api = Api(
            self.host(f"http://{name}:{port}") + f"/api/{version}",
            {"X-Api-Key": self.keys[name]},
        )
        api.app = name
        return api

    def profile_in(self, api):
        """The quality profile to use: Recyclarr's, or the app's own."""
        there = {item["name"]: item for item in api("GET", "/qualityprofile")}
        found = there.get(self.profile) or there.get(BUILT_IN[self.profile])
        if not found:
            raise StepError(
                f"Le profil de qualité « {self.profile} » a disparu.",
                f"The \"{self.profile}\" quality profile is gone.",
            )
        return found

    # ---- qBittorrent ----

    def qbittorrent(self, seconds=240):
        """A client that is signed in."""
        port = self.ports["qbittorrent"]
        api = Api(self.host(f"http://qbittorrent:{port}"))
        api.wait("/", "qBittorrent", seconds)
        try:
            answer = api(
                "POST",
                "/api/v2/auth/login",
                form={"username": self.username, "password": self.password},
            )
            refused = isinstance(answer, str) and answer.strip() == "Fails."
        except ApiError as error:
            if error.status not in (401, 403):
                raise
            refused = True
        if refused:
            raise StepError(
                "qBittorrent existait déjà avec un autre mot de passe. Reviens en arrière"
                " et donne l'identifiant et le mot de passe de la première installation.",
                "qBittorrent already existed with another password. Go back and enter the"
                " username and password of the first installation.",
            )
        return api

    def setup_qbittorrent(self):
        self.speak()
        api = self.qbittorrent()
        existing = api("GET", "/api/v2/torrents/categories") or {}
        for category in ("radarr", "sonarr"):
            path = self.torrents[category]
            if category not in existing:
                action = "createCategory"
            elif self.movable and existing[category].get("savePath") != path:
                action = "editCategory"
            else:
                continue
            api(
                "POST",
                f"/api/v2/torrents/{action}",
                form={"category": category, "savePath": path},
            )
        if self.torrents["incomplete"]:
            wanted = {
                "save_path": self.downloads,
                "temp_path": self.torrents["incomplete"],
                "temp_path_enabled": True,
            }
            api("POST", "/api/v2/app/setPreferences", form={"json": json.dumps(wanted)})

    # ---- Language of the pages ----

    def speak(self):
        """The apps start in English. Bazarr, Jellyfin and Seerr do not need it:
        the first has only English, the others follow your browser."""
        if self.lang != "fr" or not self.movable:
            return
        self.qbittorrent()("POST", "/api/v2/app/setPreferences", form={"json": '{"locale": "fr"}'})
        for api, name in ((self.radarr, "Radarr"), (self.sonarr, "Sonarr"), (self.prowlarr, "Prowlarr")):
            api.wait("/system/status", name)
            page = api("GET", "/config/ui")
            # 2 is French for Radarr and Sonarr.
            page["uiLanguage"] = "fr" if api is self.prowlarr else 2
            api("PUT", f"/config/ui/{page['id']}", page)

    # ---- Radarr and Sonarr ----

    def _login(self, api, name):
        """Same username and password everywhere, asked on every visit."""
        api.wait("/system/status", name)
        config = api("GET", "/config/host")
        config.update(
            authenticationMethod="forms",
            authenticationRequired="enabled",
            username=self.username,
            password=self.password,
            passwordConfirmation=self.password,
            analyticsEnabled=False,
        )
        api("PUT", f"/config/host/{config['id']}", config)

    @staticmethod
    def _save(api, path, resource, name):
        """Creates the resource, or updates the one that is already there.

        One added by hand may have another name: the same kind of app at the
        same address is the same connection.
        """
        def place(item):
            fields = {field["name"]: field.get("value") for field in item["fields"]}
            return item["implementation"], str(fields.get("host") or fields.get("baseUrl")).rstrip("/")

        there = api("GET", path)
        same = [item for item in there if item["name"] == name]
        for existing in same or [item for item in there if place(item) == place(resource)]:
            resource["id"] = existing["id"]
            return api("PUT", f"{path}/{existing['id']}", resource)
        return api("POST", path, resource)

    @staticmethod
    def _schema(api, path, implementation):
        for schema in api("GET", f"{path}/schema"):
            if schema["implementation"] == implementation:
                schema.pop("presets", None)
                return schema
        raise KeyError(f"{implementation} not offered by {path}")

    def _custom_formats(self, api):
        existing = {item["name"]: item for item in api("GET", "/customformat")}
        for name, implementation, value, negate in FORMATS[self.audio]:
            for spec in api("GET", "/customformat/schema"):
                if spec["implementation"] == implementation:
                    break
            else:
                raise KeyError(implementation)
            spec = {k: v for k, v in spec.items() if k != "presets"}
            spec.update(name=name, negate=negate, required=True)
            set_fields(spec, {"value": value})
            body = {
                "name": name,
                "includeCustomFormatWhenRenaming": False,
                "specifications": [spec],
            }
            if name in existing:
                body["id"] = existing[name]["id"]
                api("PUT", f"/customformat/{body['id']}", body)
            else:
                api("POST", "/customformat", body)

    def _setup_arr(self, api, name, root, category_field, rename):
        self._login(api, name)
        naming = api("GET", "/config/naming")
        naming[rename] = True
        api("PUT", f"/config/naming/{naming['id']}", naming)
        media = api("GET", "/config/mediamanagement")
        media.update(
            copyUsingHardlinks=True, importExtraFiles=True, extraFileExtensions="srt"
        )
        api("PUT", f"/config/mediamanagement/{media['id']}", media)
        if root not in [folder["path"].rstrip("/") for folder in api("GET", "/rootfolder")]:
            try:
                api("POST", "/rootfolder", {"path": root})
            except ApiError as error:
                raise StepError(
                    f"{name} n'arrive pas à écrire dans le dossier des médias.",
                    f"{name} cannot write to the media folder.",
                    str(error),
                ) from None
        if self.movable:
            # Folders picked before a first try that failed.
            for folder in api("GET", "/rootfolder"):
                if folder["path"].rstrip("/") != root:
                    api("DELETE", f"/rootfolder/{folder['id']}")
        client = self._schema(api, "/downloadclient", "QBittorrent")
        client.update(name="qBittorrent", enable=True)
        set_fields(
            client,
            {
                "host": "qbittorrent",
                "port": self.ports["qbittorrent"],
                "username": self.username,
                "password": self.password,
                category_field: api.app,
            },
        )
        self._save(api, "/downloadclient", client, "qBittorrent")
        self._custom_formats(api)
        if "recyclarr" not in self.tools:
            self._prefer_language(api, [*PROFILES.values(), *BUILT_IN.values()])

    def setup_radarr(self):
        self._setup_arr(
            self.radarr, "Radarr", self.movies, "movieCategory", "renameMovies"
        )

    def setup_sonarr(self):
        self._setup_arr(self.sonarr, "Sonarr", self.shows, "tvCategory", "renameEpisodes")

    def setup_language(self):
        """Language preference, once Recyclarr has created the profiles."""
        for api in (self.radarr, self.sonarr):
            if self._prefer_language(api, PROFILES.values()) != len(PROFILES):
                raise StepError(
                    "Recyclarr n'a pas créé les profils de qualité.",
                    "Recyclarr did not create the quality profiles.",
                    "docker compose exec recyclarr recyclarr sync",
                )

    def _prefer_language(self, api, names):
        """Returns how many of these profiles exist."""
        found = 0
        for profile in api("GET", "/qualityprofile"):
            if profile["name"] not in names:
                continue
            found += 1
            for item in profile["formatItems"]:
                if item["name"] in SCORES[self.audio]:
                    item["score"] = SCORES[self.audio][item["name"]]
            if "language" in profile:
                # Any language: the scores above decide.
                profile["language"] = {"id": -1, "name": "Any"}
            api("PUT", f"/qualityprofile/{profile['id']}", profile)
        return found

    # ---- Prowlarr ----

    def setup_prowlarr(self):
        api = self.prowlarr
        self._login(api, "Prowlarr")
        for name, port in (("Radarr", 7878), ("Sonarr", 8989)):
            app = self._schema(api, "/applications", name)
            app.update(name=name, syncLevel="fullSync")
            set_fields(
                app,
                {
                    "prowlarrUrl": "http://prowlarr:9696",
                    "baseUrl": f"http://{name.lower()}:{port}",
                    "apiKey": self.keys[name.lower()],
                },
            )
            self._save(api, "/applications", app, name)
        if "flaresolverr" not in self.tools:
            for proxy in api("GET", "/indexerproxy"):
                if proxy["implementation"] == "FlareSolverr":
                    api("DELETE", f"/indexerproxy/{proxy['id']}")
            return
        # Prowlarr uses FlareSolverr only for indexers that carry this tag.
        tags = {tag["label"]: tag["id"] for tag in api("GET", "/tag")}
        if "flaresolverr" not in tags:
            tags["flaresolverr"] = api("POST", "/tag", {"label": "flaresolverr"})["id"]
        proxy = self._schema(api, "/indexerproxy", "FlareSolverr")
        proxy.update(name="FlareSolverr", tags=[tags["flaresolverr"]])
        set_fields(proxy, {"host": "http://flaresolverr:8191/"})
        Api(self.host("http://flaresolverr:8191")).wait("/", "FlareSolverr")
        self._save(api, "/indexerproxy", proxy, "FlareSolverr")

    # ---- Bazarr ----

    def setup_bazarr(self):
        key = self.keys["bazarr"]
        api = Api(self.host("http://bazarr:6767"), {"X-API-KEY": key})
        api.wait("/api/system/status", "Bazarr")
        code = "fr" if self.lang == "fr" else "en"
        # In French, no need for French subtitles when the audio is French.
        exclude = "True" if code == "fr" else "False"
        profile = {
            "profileId": 1,
            "name": "Français" if code == "fr" else "English",
            "cutoff": None,
            "items": [
                {
                    "id": 1,
                    "language": code,
                    "audio_exclude": exclude,
                    "audio_only_include": "False",
                    "hi": "False",
                    "forced": "False",
                }
            ],
            "mustContain": [],
            "mustNotContain": [],
            "originalFormat": None,
            "tag": None,
        }
        # These sources need no account.
        providers = ["embeddedsubtitles", "yifysubtitles", "tvsubtitles"]
        if code == "fr":
            providers += ["soustitreseu", "subsynchro"]
        form = {
            "languages-enabled": [code],
            "languages-profiles": json.dumps([profile]),
            "settings-general-serie_default_enabled": "true",
            "settings-general-serie_default_profile": "1",
            "settings-general-movie_default_enabled": "true",
            "settings-general-movie_default_profile": "1",
            "settings-analytics-enabled": "false",
            "settings-auth-type": "form",
            "settings-auth-username": self.username,
            "settings-auth-password": self.password,
        }
        current = api("GET", "/api/system/settings")["general"]
        # Keep the sources added by hand since the last run.
        enabled = [*current.get("enabled_providers", [])]
        enabled += [name for name in providers if name not in enabled]
        form["settings-general-enabled_providers"] = enabled
        for app, port in (("radarr", 7878), ("sonarr", 8989)):
            form.update(
                {
                    f"settings-general-use_{app}": "true",
                    f"settings-{app}-ip": app,
                    f"settings-{app}-port": str(port),
                    f"settings-{app}-base_url": "/",
                    f"settings-{app}-ssl": "false",
                    f"settings-{app}-apikey": self.keys[app],
                }
            )
        api("POST", "/api/system/settings", form=form)

    # ---- Jellyfin ----

    def _jellyfin_login(self):
        device = 'MediaBrowser Client="arr-stack", Device="installer", DeviceId="arr-stack-installer", Version="1"'
        self.jellyfin.headers["Authorization"] = device
        try:
            session = self.jellyfin(
                "POST",
                "/Users/AuthenticateByName",
                {"Username": self.username, "Pw": self.password},
            )
        except ApiError as error:
            if error.status not in (400, 401, 403):
                raise
            raise StepError(
                "Jellyfin existait déjà avec un autre compte. Reviens en arrière et donne"
                " l'identifiant et le mot de passe de la première installation.",
                "Jellyfin already existed with another account. Go back and enter the"
                " username and password of the first installation.",
            ) from None
        self.jellyfin.headers["Authorization"] = (
            f'{device}, Token="{session["AccessToken"]}"'
        )
        return session["User"]

    def name_jellyfin(self):
        """Without a name, Jellyfin shows the id of its container, on the TV too,
        and that changes at each update. A name that you chose is never touched."""
        settings = self.jellyfin("GET", "/System/Configuration")
        if re.fullmatch(r"\s*|[0-9a-f]{12}", settings.get("ServerName") or ""):
            settings["ServerName"] = "Médiathèque" if self.lang == "fr" else "Media library"
            self.jellyfin("POST", "/System/Configuration", settings)

    def setup_jellyfin(self):
        api = self.jellyfin
        deadline = time.monotonic() + 240
        while True:
            info = api.wait("/System/Info/Public", "Jellyfin")
            # The server answers a few seconds before it is really ready.
            if isinstance(info, dict) and "StartupWizardCompleted" in info:
                try:
                    if not info["StartupWizardCompleted"]:
                        api("GET", "/Startup/User")
                    break
                except (ApiError, OSError):
                    pass
            if time.monotonic() > deadline:
                raise StepError("Jellyfin ne démarre pas.", "Jellyfin does not start.")
            time.sleep(1.5)
        culture, country = ("fr", "FR") if self.lang == "fr" else ("en", "US")
        if not info["StartupWizardCompleted"]:
            api(
                "POST",
                "/Startup/Configuration",
                {
                    "UICulture": culture if culture == "fr" else "en-US",
                    "MetadataCountryCode": country,
                    "PreferredMetadataLanguage": culture,
                },
            )
            api(
                "POST",
                "/Startup/User",
                {"Name": self.username, "Password": self.password},
            )
            api(
                "POST",
                "/Startup/RemoteAccess",
                {"EnableRemoteAccess": True, "EnableAutomaticPortMapping": False},
            )
            api("POST", "/Startup/Complete")
        user = self._jellyfin_login()
        self.name_jellyfin()
        names = ("Films", "Séries") if self.lang == "fr" else ("Movies", "Shows")
        used = set()
        for folder in api("GET", "/Library/VirtualFolders"):
            places = folder.get("Locations", [])
            if self.movable and not {self.movies, self.shows} & set(places):
                query = urllib.parse.urlencode({"name": folder["Name"]})
                api("DELETE", f"/Library/VirtualFolders?{query}")
                continue
            used.update(places)
        for name, kind, path in (
            (names[0], "movies", self.movies),
            (names[1], "tvshows", self.shows),
        ):
            if path in used:
                continue
            query = urllib.parse.urlencode(
                {"name": name, "collectionType": kind, "refreshLibrary": "true"}
            )
            api(
                "POST",
                f"/Library/VirtualFolders?{query}",
                {
                    "LibraryOptions": {
                        "PathInfos": [{"Path": path}],
                        "EnableRealtimeMonitor": True,
                        "PreferredMetadataLanguage": culture,
                        "MetadataCountryCode": country,
                    }
                },
            )
        if self.audio == "french":
            config = user["Configuration"]
            config.update(
                AudioLanguagePreference="fre",
                PlayDefaultAudioTrack=False,
                SubtitleLanguagePreference="fre",
                SubtitleMode="Smart",
            )
            api("POST", f"/Users/Configuration?userId={user['Id']}", config)
        api("POST", "/Library/Refresh")
        self._jellyfin_token()
        self._jellyfin_notifications()

    def _jellyfin_token(self):
        """Key used by Radarr and Sonarr to announce new files."""

        def find():
            for item in self.jellyfin("GET", "/Auth/Keys")["Items"]:
                if item["AppName"] == "arr-stack":
                    return item["AccessToken"]
            return ""

        self.jellyfin_key = find()
        if not self.jellyfin_key:
            self.jellyfin("POST", "/Auth/Keys?app=arr-stack")
            self.jellyfin_key = find()

    def _jellyfin_notifications(self):
        for api in (self.radarr, self.sonarr):
            hook = self._schema(api, "/notification", "MediaBrowser")
            hook["name"] = "Jellyfin"
            for event in (
                "onDownload",
                "onUpgrade",
                "onRename",
                "onMovieDelete",
                "onMovieFileDelete",
                "onSeriesDelete",
                "onEpisodeFileDelete",
            ):
                if event in hook:
                    hook[event] = True
            set_fields(
                hook,
                {
                    "host": "jellyfin",
                    "port": 8096,
                    "apiKey": self.jellyfin_key,
                    "updateLibrary": True,
                },
            )
            self._save(api, "/notification", hook, "Jellyfin")

    def setup_transcoding(self, vainfo):
        """Turns on the video formats that the graphics chip really supports."""
        if "VAProfile" not in vainfo:
            return False
        decode, encode = set(), set()
        for profile, entry in re.findall(r"(VAProfile\w+)\s*:\s*(VAEntrypoint\w+)", vainfo):
            (encode if "EncSlice" in entry else decode if entry == "VAEntrypointVLD" else set()).add(profile)
        if not any(name.startswith("VAProfileH264") for name in encode):
            return False
        codecs = {
            "h264": "VAProfileH264High",
            "hevc": "VAProfileHEVCMain",
            "mpeg2video": "VAProfileMPEG2Main",
            "vc1": "VAProfileVC1Advanced",
            "vp8": "VAProfileVP8Version0_3",
            "vp9": "VAProfileVP9Profile0",
            "av1": "VAProfileAV1Profile0",
        }
        config = self.jellyfin("GET", "/System/Configuration/encoding")
        config.update(
            HardwareAccelerationType="vaapi",
            VaapiDevice="/dev/dri/renderD128",
            EnableHardwareEncoding=True,
            HardwareDecodingCodecs=[c for c, p in codecs.items() if p in decode],
            EnableDecodingColorDepth10Hevc="VAProfileHEVCMain10" in decode,
            EnableDecodingColorDepth10Vp9="VAProfileVP9Profile2" in decode,
            AllowHevcEncoding="VAProfileHEVCMain" in encode,
        )
        self.jellyfin("POST", "/System/Configuration/encoding", config)
        return True

    # ---- Seerr ----

    def setup_seerr(self):
        api = Api(self.host("http://seerr:5055") + "/api/v1")
        api.wait("/status", "Seerr")
        login = {"username": self.username, "password": self.password}
        public = api("GET", "/settings/public")
        first = {
            **login,
            "hostname": "jellyfin",
            "port": 8096,
            "useSsl": False,
            "urlBase": "",
            "email": f"{self.username}@localhost",
            "serverType": 2,
        }
        try:
            # serverType 2 is Jellyfin. The address is refused once it is set.
            api("POST", "/auth/jellyfin", login if public.get("initialized") else first)
        except ApiError as error:
            if public.get("initialized"):
                raise
            # A previous run stopped halfway: the address is already known.
            try:
                api("POST", "/auth/jellyfin", login)
            except ApiError:
                raise error from None
        if self.lan_ip:
            jellyfin = api("GET", "/settings/jellyfin")
            if not jellyfin.get("externalHostname"):
                for field in ("name", "libraries", "serverId"):
                    jellyfin.pop(field, None)
                # The "Watch" buttons must open an address your phone knows.
                jellyfin["externalHostname"] = (
                    f"http://{self.lan_ip}:{self.ports['jellyfin']}"
                )
                api("POST", "/settings/jellyfin", jellyfin)
        for library in api("POST", "/settings/jellyfin/library/sync"):
            api("PUT", f"/settings/jellyfin/library/{library['id']}", {"enabled": True})
        self._seerr_app(api, "radarr", self.radarr, 7878, self.movies)
        self._seerr_app(api, "sonarr", self.sonarr, 8989, self.shows)
        main = api("GET", "/settings/main")
        main["locale"] = "fr" if self.lang == "fr" else "en"
        api("POST", "/settings/main", {"locale": main["locale"]})
        api("POST", "/settings/initialize")

    def _seerr_app(self, api, kind, arr, port, root):
        profile = self.profile_in(arr)
        server = {
            "name": kind.capitalize(),
            "hostname": kind,
            "port": port,
            "apiKey": self.keys[kind],
            "useSsl": False,
            "baseUrl": "",
            "activeProfileId": profile["id"],
            "activeProfileName": profile["name"],
            "activeDirectory": root,
            "is4k": False,
            "isDefault": True,
            "externalUrl": f"http://{self.lan_ip}:{self.ports[kind]}" if self.lan_ip else "",
            "syncEnabled": True,
            "preventSearch": False,
            "tagRequests": False,
            "tags": [],
        }
        if kind == "radarr":
            server["minimumAvailability"] = "released"
        else:
            server.update(
                enableSeasonFolders=True,
                seriesType="standard",
                animeSeriesType="anime",
                activeAnimeProfileId=profile["id"],
                activeAnimeProfileName=profile["name"],
                activeAnimeDirectory=root,
                animeTags=[],
            )
        for existing in api("GET", f"/settings/{kind}"):
            if existing["hostname"] == kind:
                api("PUT", f"/settings/{kind}/{existing['id']}", server)
                return
        api("POST", f"/settings/{kind}", server)

    # ---- Final check ----

    def unlink_lidarr(self):
        """Once Lidarr is gone, Prowlarr must stop calling it."""
        for app in self.prowlarr("GET", "/applications"):
            if app["implementation"] == "Lidarr":
                self.prowlarr("DELETE", f"/applications/{app['id']}")

    def check(self):
        """Asks each app to test its own links. Returns the broken ones."""
        broken = []

        def test(label, action):
            try:
                if action() is False:
                    broken.append(label)
            except (ApiError, StepError, OSError, KeyError, TypeError, ValueError, StopIteration):
                broken.append(label)

        def testall(api, path):
            return all(item["isValid"] for item in api("POST", f"{path}/testall"))

        test("Radarr > qBittorrent", lambda: testall(self.radarr, "/downloadclient"))
        test("Sonarr > qBittorrent", lambda: testall(self.sonarr, "/downloadclient"))
        test("Radarr > Jellyfin", lambda: testall(self.radarr, "/notification"))
        test("Sonarr > Jellyfin", lambda: testall(self.sonarr, "/notification"))

        def applications():
            """Lidarr counts only while it is installed."""
            try:
                answer = self.prowlarr("POST", "/applications/testall")
            except ApiError as error:  # one failure is enough for a 400, with the details inside
                answer = json.loads(error.body)
            results = {item["id"]: item["isValid"] for item in answer}
            return all(results.get(app["id"]) for app in self.prowlarr("GET", "/applications")
                       if app["implementation"] != "Lidarr" or "music" in self.tools)

        test("Prowlarr > Radarr, Sonarr", applications)
        test("Prowlarr > FlareSolverr", lambda: testall(self.prowlarr, "/indexerproxy"))

        def bazarr():
            api = Api(self.host("http://bazarr:6767"), {"X-API-KEY": self.keys["bazarr"]})
            for _ in range(20):
                status = api("GET", "/api/system/status")["data"]
                if status.get("radarr_version") and status.get("sonarr_version"):
                    return True
                time.sleep(1.5)
            return False

        if "bazarr" in self.tools:
            test("Bazarr > Radarr, Sonarr", bazarr)

        def seerr():
            api = Api(self.host("http://seerr:5055") + "/api/v1")
            if self.keys.get("seerr"):
                api.headers["X-Api-Key"] = self.keys["seerr"]
            else:
                api("POST", "/auth/jellyfin", {"username": self.username, "password": self.password})
            for kind, port in (("radarr", 7878), ("sonarr", 8989)):
                result = api(
                    "POST",
                    f"/settings/{kind}/test",
                    {
                        "hostname": kind,
                        "port": port,
                        "apiKey": self.keys[kind],
                        "useSsl": False,
                        "baseUrl": "",
                    },
                )
                if self.profile_in(getattr(self, kind))["name"] not in [p["name"] for p in result["profiles"]]:
                    return False
            return all(lib["enabled"] for lib in api("GET", "/settings/jellyfin/library"))

        test("Seerr > Jellyfin, Radarr, Sonarr", seerr)
        dashboard = Api(self.host("http://dashboard:8000"), {"Host": "localhost"})
        test("Dashboard", lambda: bool(dashboard.wait("/api/state", "Dashboard", 30)))
        return broken
