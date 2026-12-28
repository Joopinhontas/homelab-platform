"""Dashboard: shortcuts, cheat sheet and guides, once the stack is installed.

It has no access to Docker nor to your files. Shortcuts and guides are open to
the people of the house. The keys and folders are sent only after a Jellyfin
administrator has signed in, and the password goes to Jellyfin, never to a disk.
"""

import concurrent.futures
import ipaddress
import os
import re
import secrets
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import pages
from stack import Api, ApiError

env = os.environ.get
SESSION_SECONDS = 12 * 3600
TRY_WINDOW = 300  # seconds
TRIES_EACH, TRIES_ALL = 5, 30

# name: port inside the stack, page that answers without a login
APPS = {
    "seerr": (5055, "/api/v1/status"),
    "jellyfin": (8096, "/health"),
    "prowlarr": (9696, "/ping"),
    "radarr": (7878, "/ping"),
    "sonarr": (8989, "/ping"),
    "qbittorrent": (int(env("QBITTORRENT_PORT", "8080")), "/"),
    "bazarr": (6767, "/"),
}
# Without a page of their own.
HELPERS = {"flaresolverr": 8191, "recyclarr": None, "unpackerr": None}
KEYS = ("radarr", "sonarr", "prowlarr", "bazarr")
VPN = "vpn" in env("COMPOSE_FILES", "")


def answers(name, port, path):
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://{name}:{port}{path}", timeout=4):
            return True
    except urllib.error.HTTPError as error:
        return error.code < 500  # it asks for a login: it works
    except (OSError, ValueError):
        return False


def running(name):
    """Docker only knows the name of a container that runs."""
    try:
        socket.getaddrinfo(name, None)
        return True
    except OSError:
        return False


class Watch:
    """State of the apps, asked again at most every ten seconds."""

    def __init__(self):
        self.lock, self.when, self.last = threading.Lock(), 0.0, {}

    def state(self):
        with self.lock:
            if not self.last or time.monotonic() - self.when > 10:
                self.last, self.when = self.look(), time.monotonic()
            return self.last

    @staticmethod
    def look():
        with concurrent.futures.ThreadPoolExecutor(12) as pool:
            jobs = {name: pool.submit(answers, name, *where) for name, where in APPS.items()}
            for name in [*HELPERS, *(["gluetun"] if VPN else [])]:
                jobs[name] = pool.submit(running, name)
            sources = pool.submit(Watch.sources)
            online = {name: job.result() for name, job in jobs.items()}
        return {"online": online, "sources": sources.result()}

    @staticmethod
    def sources():
        """How many indexers Prowlarr has. None when it does not answer."""
        try:
            api = Api("http://prowlarr:9696/api/v1", {"X-Api-Key": env("PROWLARR_API_KEY", "")})
            return len(api("GET", "/indexer", timeout=4))
        except (ApiError, OSError, TypeError):
            return None


class Door:
    """Sign-in: checked by Jellyfin, administrators only, few tries."""

    def __init__(self, jellyfin="http://jellyfin:8096"):
        self.jellyfin, self.lock = jellyfin, threading.Lock()
        self.sessions, self.tries = {}, []

    def wait(self, address):
        """Seconds to wait before another try. Counts this one."""
        now = time.monotonic()
        with self.lock:
            self.tries = [item for item in self.tries if now - item[0] < TRY_WINDOW]
            own = [when for when, who in self.tries if who == address]
            if len(own) >= TRIES_EACH or len(self.tries) >= TRIES_ALL:
                first = own[0] if len(own) >= TRIES_EACH else self.tries[0][0]
                return int(TRY_WINDOW - (now - first)) + 1
            self.tries.append((now, address))
        return 0

    def forgive(self, address):
        with self.lock:
            self.tries = [item for item in self.tries if item[1] != address]

    def check(self, username, password):
        """'ok', 'refused', 'not_admin' or 'offline'."""
        device = 'MediaBrowser Client="arr-stack", Device="dashboard", DeviceId="arr-stack-dashboard", Version="1"'
        api = Api(self.jellyfin, {"Authorization": device})
        try:
            answer = api(
                "POST", "/Users/AuthenticateByName", {"Username": username, "Pw": password}, timeout=15
            )
        except ApiError as error:
            return "offline" if error.status >= 500 else "refused"
        except OSError:
            return "offline"
        # Jellyfin opened a session for us. It is not needed any longer.
        api.headers["Authorization"] = f'{device}, Token="{answer["AccessToken"]}"'
        try:
            api("POST", "/Sessions/Logout", timeout=10)
        except (ApiError, OSError):
            pass
        return "ok" if answer["User"]["Policy"]["IsAdministrator"] else "not_admin"

    def open(self):
        token = secrets.token_urlsafe(32)
        now = time.monotonic()
        with self.lock:
            self.sessions = {k: end for k, end in self.sessions.items() if end > now}
            self.sessions[token] = now + SESSION_SECONDS
        return token

    def knows(self, token):
        with self.lock:
            return self.sessions.get(token, 0) > time.monotonic()

    def close(self, token):
        with self.lock:
            self.sessions.pop(token, None)


def ports():
    names = [*APPS, "torrent", "dashboard"]
    return {name: int(env(f"{name.upper()}_PORT", "0") or 0) for name in names}


def public():
    return {
        "lang": env("SETUP_LANG", "en"),
        "lan_ip": env("LAN_IP", ""),
        "ports": ports(),
        "vpn": VPN,
    }


def private():
    """The cheat sheet. Only for a signed in administrator."""
    return {
        "username": env("SETUP_USERNAME", ""),
        "project": env("PROJECT_DIR", ""),
        "vpn_country": env("VPN_COUNTRY", "") if VPN else "",
        "folders": {
            name: [env(f"{name.upper()}_DIR", ""), env(f"{name.upper()}_PATH", "")]
            for name in ("movies", "shows", "downloads")
        },
        "inside": {name: f"http://{name}:{port}" for name, (port, _) in APPS.items()}
        | {"flaresolverr": "http://flaresolverr:8191"},
        "keys": {name: env(f"{name.upper()}_API_KEY", "") for name in KEYS},
    }


def host_allowed(host):
    """An address, this computer or a name you chose.

    Any other name could belong to a web site that points it at your network
    to read this page (DNS rebinding).
    """
    match = re.fullmatch(r"(\[[0-9a-fA-F:.]+\]|[A-Za-z0-9.-]+)(:\d{1,5})?", host)
    if not match:
        return False
    name = match.group(1).strip("[]").lower()
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        own = env("DASHBOARD_HOSTS", "").replace(",", " ").lower().split()
        return name == "localhost" or name.endswith(".local") or name in own


class Handler(pages.Handler):
    server_version = "dashboard"
    watch, door = Watch(), Door()

    def token(self):
        for part in self.headers.get("Cookie", "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "arr_dashboard":
                return value
        return ""

    def do_GET(self):
        if not host_allowed(self.headers.get("Host", "")):
            return self.reply(403, {"error": "host"})
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/state":
            signed = self.door.knows(self.token())
            return self.reply(200, public() | {"signed_in": signed})
        if path == "/api/status":
            return self.reply(200, self.watch.state())
        if path == "/api/sheet":
            if not self.door.knows(self.token()):
                return self.reply(401, {"error": "login"})
            return self.reply(200, private())
        return self.page("dashboard.html" if path == "/" else path[1:])

    do_HEAD = do_GET

    def do_POST(self):
        data = self.json_body()
        if data is None:
            return
        host, origin = self.headers.get("Host", ""), self.headers.get("Origin")
        if not host_allowed(host):
            return self.reply(403, {"error": "host"})
        if origin is not None and urllib.parse.urlsplit(origin).netloc != host:
            return self.reply(403, {"error": "origin"})
        if self.path == "/api/logout":
            self.door.close(self.token())
            return self.reply(200, {"ok": True}, headers=[self.cookie("", 0)])
        if self.path != "/api/login":
            return self.reply(404, {"error": "not found"})
        address = self.client_address[0]
        wait = self.door.wait(address)
        if wait:
            return self.reply(429, {"error": "wait", "seconds": wait}, headers=[("Retry-After", str(wait))])
        result = self.door.check(str(data.get("username", ""))[:64], str(data.get("password", ""))[:256])
        if result != "ok":
            status = {"refused": 401, "not_admin": 403, "offline": 503}[result]
            return self.reply(status, {"error": result})
        self.door.forgive(address)
        return self.reply(200, {"ok": True}, headers=[self.cookie(self.door.open(), SESSION_SECONDS)])

    @staticmethod
    def cookie(value, seconds):
        return (
            "Set-Cookie",
            f"arr_dashboard={value}; HttpOnly; SameSite=Strict; Path=/; Max-Age={seconds}",
        )


if __name__ == "__main__":
    pages.Server(("0.0.0.0", 8000), Handler).serve_forever()
