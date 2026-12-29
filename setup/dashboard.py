"""Dashboard: shortcuts, cheat sheet and guides, once the stack is installed.

It has no access to Docker nor to your files. Shortcuts and guides are open to
the people of the house. The keys and folders are sent only after a Jellyfin
administrator has signed in, and the password goes to Jellyfin, never to a disk.

Updates, tools and upkeep are only asked for here: a request from a fixed list
is left in ./state/inbox, and the keeper does the work (keeper.py).
"""

import concurrent.futures
import ipaddress
import json
import os
import re
import secrets
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import further
import https
import links
import look
import monitoring
import pages
import store
import tools
from stack import Api, ApiError, StepError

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
    "lire": (8160, "/healthz"),
    "kavita": (5000, "/api/health"),
    "audiobookshelf": (8000, "/healthcheck"),
    "lidarr": (8686, "/ping"),
    "navidrome": (4533, "/ping"),
    "portainer": (9000, "/api/system/status"),
    "grafana": (monitoring.PORT, "/api/health"),
}
# Without a page of their own.
HELPERS = {"flaresolverr": 8191, "recyclarr": None, "unpackerr": None}
KEYS = ("radarr", "sonarr", "prowlarr", "bazarr", "lidarr")
# The password is asked again before these: they change the apps.
SERIOUS = ("update", "apps", "project", "undo", "restore", "options", "forget", "monitoring", "unmonitoring", "https", "unhttps")
VPN = env("VPN") == "on"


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


def chosen():
    """The optional tools that are turned on now."""
    return store.load("shown/tools.json", list(tools.INCLUDED))


def monitored():
    """Port and state of the monitoring, or None when it is off."""
    return store.load("shown/monitoring.json")


def here(name):
    """Is this app part of the stack, with the choices you made?"""
    if name == "grafana":
        return monitored() is not None
    owner = next((key for key, tool in tools.TOOLS.items() if name in tool.services), None)
    return owner is None or owner in chosen()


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
            jobs = {name: pool.submit(answers, name, *where) for name, where in APPS.items() if here(name)}
            for name in [*filter(here, HELPERS), *(["gluetun"] if VPN else [])]:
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

    def open(self, username):
        token = secrets.token_urlsafe(32)
        now = time.monotonic()
        with self.lock:
            self.sessions = {k: one for k, one in self.sessions.items() if one[0] > now}
            self.sessions[token] = (now + SESSION_SECONDS, username)
        return token

    def knows(self, token):
        """The name of who is signed in, or an empty text."""
        with self.lock:
            end, username = self.sessions.get(token, (0, ""))
            return username if end > time.monotonic() else ""

    def close(self, token):
        with self.lock:
            self.sessions.pop(token, None)


def ports():
    names = [*filter(here, APPS), "torrent", "dashboard"]
    found = {name: int(env(f"{name.upper()}_PORT", "0") or 0) for name in names}
    if monitored():
        found["grafana"] = monitored()["port"]  # added later: not known when this page started
    return found


def measured_alerts():
    """Those of the monitoring. Old ones are not believed."""
    last = store.load("shown/alerts.json") or {}
    if not monitored() or time.time() - last.get("when", 0) > 300:
        return {}
    return monitoring.spoken(last["found"], tools.spelled)


def public():
    updates = store.load("shown/updates.json") or {}
    tasks = store.load("shown/tasks.json", {})
    job = store.load("shown/job.json")
    return {
        "lang": env("SETUP_LANG", "en"),
        "lan_ip": env("LAN_IP", ""),
        "ports": ports(),
        "vpn": VPN,
        "tools": chosen(),
        "catalogue": tools.catalogue(),
        # Only what helps the house: how many, never which versions.
        "updates": sum(bool(app["newer"]) for app in updates.get("apps", {}).values())
        + bool(((updates.get("project") or {}).get("latest") or {}).get("newer")),
        "alerts": {name: one["message"] for name, one in tasks.items() if one.get("level", "ok") != "ok" or one["state"] == "failed"} | measured_alerts() | https.warning(),
        "names": (https.now() or {}).get("names", {}),
        "job": {key: job.get(key) for key in ("id", "action", "state", "started", "finished", "message", "steps")} if job else None,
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
        "inside": {name: f"http://{name}:{port}" for name, (port, _) in APPS.items() if here(name)}
        | ({"flaresolverr": "http://flaresolverr:8191"} if here("flaresolverr") else {}),
        "keys": {name: env(f"{name.upper()}_API_KEY", "") for name in KEYS if here(name)},
    }


# ---- Requests to the keeper ----


def keeper():
    """Everything that the upkeep and tools pages show."""
    alive = (store.load("shown/alive.json") or {}).get("when", 0)
    shown = {name: store.load(f"shown/{name}.json") for name in
             ("job", "history", "updates", "undo", "tasks", "plan", "now", "said", "backups", "waiting", "linked", "left")}
    return {**shown, "on": "keeper" in chosen(), "awake": time.time() - alive < 30, "linking": sorted(LINKER.busy), "look": look.is_on(),
            "more": further.shown(env("PROJECT_DIR", ""))}


def log_lines():
    try:
        with open(store.place("shown", "log.txt"), encoding="utf-8") as handle:
            return handle.read()[-60000:]
    except FileNotFoundError:
        return ""


def leave(request):
    """One small file for the keeper, which checks it again on its side."""
    path = store.place("inbox", f"{time.time_ns()}-{secrets.token_hex(4)}")
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as handle:
        json.dump(request, handle)
    os.rename(path, path + ".json")


WORDS = ("what", "action", "idle", "backup", "tools", "tool", "go", "search", "task", "on", "every", "at", "limits", "confirmed",
         "flaws", "keep", "card", "step", "provider", "domain", "secrets")


def lend(app, username, hashed):
    leave({"what": "login", "app": app, "username": username, "hash": hashed})


class Linker:
    """Creates your account in a tool that was just added, and connects it.

    It needs your password, so it happens here, in memory, right after you
    typed it. Nothing is written down.
    """

    def __init__(self):
        self.busy = set()

    def later(self, names, username, password):
        if names:
            self.busy.update(names)
            threading.Thread(target=self.work, args=(names, username, password), daemon=True).start()

    def work(self, names, username, password):
        try:
            asked = time.time()
            while time.time() - asked < 1800:
                job = store.load("shown/job.json") or {}
                mine = job.get("action") == "options" and job.get("started", 0) >= int(asked) - 1
                if mine and job["state"] != "running":
                    break
                if not mine and time.time() - asked > 60 and job.get("state") != "running":
                    return  # refused, or stopped before the start
                time.sleep(1)
            for name in names:
                if name in chosen():
                    self.link(name, username, password)
        finally:
            self.busy.difference_update(names)

    def monitoring(self, username, password):
        self.busy.add("grafana")
        try:
            if monitoring.opening():
                self.link("grafana", username, password)
        finally:
            self.busy.discard("grafana")

    def link(self, name, username, password):
        try:
            links.connect(name, username, password, env, lend)
            leave({"what": "linked", "tool": name, "ok": True})
        except Exception as error:  # shown on the page, with a way to retry
            said = str(getattr(error, "fr", "") or f"{type(error).__name__}: {error}")
            leave({"what": "linked", "tool": name, "ok": False, "why": said.replace(password, "***")[:300]})
        finally:
            self.busy.discard(name)


LINKER = Linker()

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
        return name == "localhost" or name.endswith(".local") or name in own or name == (https.now() or {}).get("home")


class Handler(pages.Handler):
    server_version = "dashboard"
    watch, door = Watch(), Door()

    def token(self):
        for part in self.headers.get("Cookie", "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "arr_dashboard":
                return value
        return ""

    def policy(self):
        """The page of the padlock also tries your name from where you are."""
        mine = https.now()
        return pages.POLICY.replace("connect-src 'self'", f"connect-src 'self' https://{mine['home']}") if mine else pages.POLICY

    def behind(self):
        """Did this come through Traefik? Only it may say who is asking."""
        if not https.now():
            return False
        try:
            return self.client_address[0] == socket.gethostbyname("traefik")
        except OSError:
            return False

    def do_GET(self):
        if not host_allowed(self.headers.get("Host", "")):
            return self.reply(403, {"error": "host"})
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/state":
            signed = self.door.knows(self.token())
            return self.reply(200, public() | {"signed_in": bool(signed)})
        if path == "/api/status":
            return self.reply(200, self.watch.state())
        if path == "/api/sheet":
            if not self.door.knows(self.token()):
                return self.reply(401, {"error": "login"})
            return self.reply(200, private())
        if path in ("/api/keeper", "/api/log"):
            if not self.door.knows(self.token()):
                return self.reply(401, {"error": "login"})
            return self.reply(200, keeper() if path == "/api/keeper" else {"text": log_lines()})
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
        if self.path == "/api/ask":
            return self.ask_keeper(data)
        if self.path != "/api/login":
            return self.reply(404, {"error": "not found"})
        username = str(data.get("username", ""))[:64]
        if not self.checked(username, data):
            return None
        return self.reply(200, {"ok": True}, headers=[self.cookie(self.door.open(username), SESSION_SECONDS)])

    def checked(self, username, data):
        """Is the password right? Answers the page itself when it is not."""
        address = self.headers.get("X-Real-Ip", "") if self.behind() else self.client_address[0]
        wait = self.door.wait(address)
        if wait:
            self.reply(429, {"error": "wait", "seconds": wait}, headers=[("Retry-After", str(wait))])
            return False
        result = self.door.check(username, str(data.get("password", ""))[:256])
        if result != "ok":
            status = {"refused": 401, "not_admin": 403, "offline": 503}[result]
            self.reply(status, {"error": result})
            return False
        self.door.forgive(address)
        return True

    def ask_keeper(self, data):
        username = self.door.knows(self.token())
        if not username:
            return self.reply(401, {"error": "login"})
        if data.get("what") == "look":
            return self.dress(username, data)
        linking = data.get("what") == "link"
        try:
            wanted = tools.chosen(data.get("tools", []))
        except ValueError:
            return self.reply(400, {"error": "bad request"})
        if (linking or data.get("action") in SERIOUS) and not self.checked(username, data):
            return None
        password = str(data.get("password", ""))[:256]
        if linking:
            if data.get("tool") not in chosen():
                return self.reply(400, {"error": "bad request"})
            LINKER.busy.add(data["tool"])
            threading.Thread(target=LINKER.link, args=(data["tool"], username, password), daemon=True).start()
            return self.reply(202, {"ok": True})
        if len(os.listdir(store.place("inbox"))) > 50:
            return self.reply(503, {"error": "keeper"})
        leave({key: data[key] for key in WORDS if key in data})
        if data.get("action") == "monitoring":
            threading.Thread(target=LINKER.monitoring, args=(username, password), daemon=True).start()
        if data.get("action") == "options":
            LINKER.later([name for name in wanted if name not in chosen() and name in links.LINKS], username, password)
        return self.reply(202, {"ok": True})

    def dress(self, username, data):
        if not self.checked(username, data):
            return None
        try:
            look.wear(data.get("on") is True, username, str(data.get("password", ""))[:256], chosen())
        except (StepError, ApiError, OSError, KeyError, StopIteration) as error:
            print(f"look: {type(error).__name__}", flush=True)
            return self.reply(502, {"error": "look"})
        return self.reply(202, {"ok": True})

    def cookie(self, value, seconds):
        safe = "; Secure" if self.behind() else ""
        return (
            "Set-Cookie",
            f"arr_dashboard={value}; HttpOnly; SameSite=Strict; Path=/; Max-Age={seconds}{safe}",
        )


if __name__ == "__main__":
    pages.Server(("0.0.0.0", 8000), Handler).serve_forever()
