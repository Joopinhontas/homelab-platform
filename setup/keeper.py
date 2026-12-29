"""The keeper: the only service of the stack that may talk to Docker.

It has no port and no web page. It reads small requests left by the dashboard
in ./state/inbox, runs what is on a fixed list, and nothing else. It is also
the clock of the automatic tasks. Whoever controls it controls this computer:
see SECURITY.md, and turn it off in ./install.sh if you prefer to type the
commands yourself.
"""

import json
import os
import sys
import time

import checkup
import clock
import https
import jobs
import lessons
import monitoring
import store
import tools
import upkeep
from engine import Engine, EngineError
from stack import Api, ApiError, StepError
from store import both

LATER = 1800  # seconds before asking again when somebody is watching
AT_MOST = 6 * 3600  # a task that waited this long is left for the next time
CHECK = upkeep.Task("Recherche de mises à jour", "Look for updates", at="05:45", seconds=900)
TASKS = {"check": CHECK, **upkeep.TASKS}
# Turned on together by "recommended settings": they never delete anything.
SAFE = [name for name, task in TASKS.items() if not task.deletes and name != "heavy"]


class Keeper:
    def __init__(self, engine=None, now=time.time):
        self.engine, self.now = engine or Engine(), now
        self.tz = clock.zone(os.environ.get("TZ"))
        self.plan = self.read_plan()
        self.looked, self.seen, self.measured = 0, {}, 0
        self.waiting = store.load("private/waiting.json")
        self._after = store.load("private/after.json")

    @property
    def after(self):
        """What comes right after the current job. Written down, because an
        update of the project restarts this very service."""
        return self._after

    @after.setter
    def after(self, action):
        self._after = action
        if action:
            store.save("private/after.json", action)
        else:
            store.drop("private/after.json")

    # ---- Schedule ----

    def read_plan(self):
        kept = store.load("private/plan.json", {})
        plan = {}
        for name, task in TASKS.items():
            mine = kept.get(name) or {}
            every, at = mine.get("every", task.every), mine.get("at", task.at)
            if not clock.valid(every, at):
                every, at = task.every, task.at
            plan[name] = {"on": bool(mine.get("on", False)), "every": every, "at": at, "limits": mine.get("limits") or {},
                          "next": mine.get("next") or 0, "since": 0}
            if not kept and name == "check":
                plan[name]["on"] = True  # looks once a day, installs nothing
            # A time that has passed while we were off is kept: it runs once.
            if plan[name]["on"] and not plan[name]["next"]:
                self.arm(plan[name])
        return plan

    def arm(self, line):
        line["next"] = clock.following(line["every"], line["at"], self.now(), self.tz)
        line["since"] = 0

    def show(self):
        store.save("private/plan.json", self.plan)
        store.save("shown/plan.json", {
            name: {**{k: line[k] for k in ("on", "every", "at", "next")}, "fr": TASKS[name].fr, "en": TASKS[name].en,
                   "deletes": TASKS[name].deletes, "safe": name in SAFE,
                   "limits": {key: {"value": line["limits"].get(key, first), "min": low, "max": high}
                              for key, (first, low, high) in TASKS[name].limits.items()}}
            for name, line in self.plan.items()
        })

    def set_task(self, data):
        """Turns one task on or off, or changes its time or its limits."""
        name = data.get("task")
        if name not in TASKS:
            raise ValueError("task")
        line = self.plan[name]
        every, at = data.get("every", line["every"]), data.get("at", line["at"])
        if not clock.valid(every, at):
            raise ValueError("time")
        wanted = {**line["limits"], **(data.get("limits") or {})}
        wanted = {key: value for key, value in wanted.items() if key in TASKS[name].limits}
        if name in upkeep.TASKS:
            upkeep.limits(name, wanted)
        on = bool(data.get("on", line["on"]))
        if on and TASKS[name].deletes and not line["on"]:
            if name not in store.load("private/simulated.json", {}) or data.get("confirmed") is not True:
                raise StepError("Lance d'abord la simulation, puis confirme.", "Run the simulation first, then confirm.")
        line.update(on=on, every=every, at=at, limits=wanted)
        if on:
            self.arm(line)
        else:
            line["next"] = 0

    # ---- Requests of the dashboard ----

    def requests(self):
        folder = store.place("inbox")
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if not name.endswith(".json"):
                continue
            try:
                with open(path, encoding="utf-8") as handle:
                    data = json.loads(handle.read(20000))
            except (OSError, ValueError):
                data = None
            os.remove(path)
            if isinstance(data, dict):
                try:
                    self.answer(data)
                except (StepError, EngineError, ValueError, TypeError, KeyError) as error:
                    self.say(both(getattr(error, "fr", "Demande refusée."), getattr(error, "en", "Request refused.")))

    def say(self, message):
        store.save("shown/said.json", {"when": int(self.now()), "message": message})

    def answer(self, data):
        what = data.get("what")
        if what == "task":
            self.set_task(data)
        elif what == "recommended":
            for name in SAFE:
                if not self.plan[name]["on"]:
                    self.set_task({"task": name, "on": True})
        elif what == "linked":
            # The dashboard says which tools it could connect.
            done = store.load("shown/linked.json", {})
            if data.get("tool") in (*tools.TOOLS, "grafana"):
                done[data["tool"]] = {"ok": data.get("ok") is True, "why": str(data.get("why", ""))[:300], "when": int(self.now())}
                store.save("shown/linked.json", done)
        elif what == "login":
            # Only Lire needs it, and its script checks both words again.
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "lire_login.py"), encoding="utf-8") as handle:
                self.engine.execute("lire", ["python", "-c", handle.read(), str(data["username"])[:64], str(data["hash"])[:120]])
        elif what == "lesson":
            lessons.verify(self.engine, jobs.settings(), data["card"], data["step"])
        elif what == "cancel":
            self.wait(None)
        elif what == "job" and data.get("action") == "update":
            # The project first, then the apps: one button for both.
            newer = (((store.load("shown/updates.json") or {}).get("project") or {}).get("latest") or {}).get("newer")
            first = {"action": "project" if newer else "apps", "options": {}, "then": "apps" if newer else None}
            if data.get("idle"):
                self.wait(first)
            else:
                self.after = first["then"]
                self.start(first["action"], {})
        elif what == "job":
            action, options = data.get("action"), self.options(data)
            if data.get("idle"):
                self.wait({"action": action, "options": options})
            else:
                try:
                    self.start(action, options)
                except (StepError, EngineError):
                    https.forget_new()
                    raise
        else:
            raise ValueError("what")
        self.show()

    def wait(self, what):
        """An update that starts once nobody is watching."""
        self.waiting = what
        if what:
            store.save("private/waiting.json", what)
            store.save("shown/waiting.json", {"action": what["action"], "when": int(self.now())})
        else:
            store.drop("private/waiting.json")
            store.drop("shown/waiting.json")

    def options(self, data):
        """Only known words get through."""
        action = data.get("action")
        if action not in jobs.ACTIONS:
            raise ValueError("action")
        if action == "restore":
            return {"backup": str(data.get("backup", ""))[:60]}
        if action == "options":
            return {"tools": tools.chosen(data.get("tools"))}
        if action == "forget":
            return {"tool": data.get("tool") if data.get("tool") in tools.EXTRAS else ""}
        if action == "checkup":
            return {"flaws": data.get("flaws") is True}
        if action == "unmonitoring":
            return {"keep": data.get("keep") is not False}
        if action == "https":
            return https.accept(data)  # the keys go to their files, not to the job
        if action in upkeep.TASKS:
            line = self.plan[action]
            return {"go": data.get("go") is True, "search": data.get("search") is True, "limits": line["limits"]}
        return {}

    # ---- Jobs ----

    def busy(self):
        found = self.engine.container(jobs.NAME)
        return bool(found and found["State"]["Status"] in ("running", "created", "restarting"))

    def start(self, action, options):
        try:
            jobs.launch(self.engine, action, options)
            limit = TASKS[action].seconds if action in TASKS else jobs.MAX_SECONDS
            store.save("private/limit.json", {"until": self.now() + limit, "action": action})
        except EngineError as error:
            if error.status != 409:
                raise
            raise StepError("Un autre travail est déjà en cours.", "Another job is already running.") from None
        except StepError as error:
            if action in TASKS:
                upkeep.failed(action, both(error.fr, error.en))
            raise

    def recover(self):
        """A job was cut (power, reboot, time limit): ends it properly."""
        limit = store.load("private/limit.json")
        if self.busy():
            if limit and self.now() > limit["until"]:
                self.engine.remove(jobs.NAME)
                if limit["action"] in TASKS:
                    self.over(limit["action"], "Trop long : la tâche a été arrêtée.", "Too long: the task was stopped.")
            return
        shown = store.load("shown/job.json") or {}
        if shown.get("state") != "running":
            return
        memo = store.load("private/job.json")
        if memo and memo.get("tries", 0) < 2:
            memo["tries"] = memo.get("tries", 0) + 1
            store.save("private/job.json", memo)
            jobs.launch(self.engine, memo["action"], memo.get("options"), resume=True)
            store.save("private/limit.json", {"until": self.now() + jobs.MAX_SECONDS, "action": memo["action"]})
        else:
            self.over(shown["action"], "Interrompue en plein passage. Relance-la.", "Cut in the middle. Run it again.")

    def over(self, action, fr, en):
        journal = store.Journal.again()
        journal.close("failed", both(fr, en))
        if action in TASKS:
            upkeep.failed(action, both(fr, en))

    # ---- Is somebody using the stack? ----

    def presence(self):
        """Movies being watched and downloads in progress, once a minute."""
        if self.now() - self.looked < 60:
            return self.seen
        self.looked = self.now()
        self.seen = {"when": int(self.now()), "watching": self.watching(), "downloading": self.downloading()}
        store.save("shown/now.json", self.seen)
        return self.seen

    @staticmethod
    def watching():
        """None when Jellyfin does not answer."""
        try:
            with open(os.path.join(store.ROOT, "config/seerr/settings.json"), encoding="utf-8") as handle:
                key = json.load(handle)["jellyfin"]["apiKey"]
            sessions = Api("http://jellyfin:8096", {"Authorization": f'MediaBrowser Token="{key}"'})("GET", "/Sessions?activeWithinSeconds=300", timeout=8)
            return sum(1 for one in sessions if one.get("NowPlayingItem") and not one.get("PlayState", {}).get("IsPaused"))
        except (OSError, ValueError, KeyError, TypeError, ApiError):
            return None

    def downloading(self):
        try:
            port = os.environ.get("QBITTORRENT_PORT", "8080")
            code, said = self.engine.execute("qbittorrent", ["curl", "-sf", "-m", "8", f"http://127.0.0.1:{port}/api/v2/torrents/info?filter=downloading"])
            return None if code else sum(1 for one in json.loads(said) if one["state"] in ("downloading", "forcedDL", "metaDL"))
        except (EngineError, OSError, ValueError):
            return None

    # ---- Monitoring, when it is on ----

    def measure(self):
        """What each app takes, for Prometheus, and its alerts for the page."""
        if self.now() - self.measured < 30 or not store.load("shown/monitoring.json"):
            return
        self.measured = self.now()
        try:
            monitoring.measure(self.engine)
            store.save("shown/alerts.json", {"when": int(self.now()), "found": monitoring.alerts()})
        except (EngineError, ApiError, OSError, ValueError, KeyError, TypeError):
            pass  # it is starting, or being removed: the next turn tries again

    # ---- One turn, every second ----

    def turn(self):
        self.recover()
        self.requests()
        self.measure()
        seen = self.presence()
        if self.busy():
            return
        if self.after:
            after, self.after = self.after, None
            if (store.load("shown/job.json") or {}).get("state") == "done":
                self.start(after, {})
            return
        if self.waiting:
            if not seen.get("watching") and not seen.get("downloading"):
                waiting = self.waiting
                self.wait(None)
                self.after = waiting.get("then")
                self.start(waiting["action"], waiting["options"])
            return
        for name, line in sorted(self.plan.items(), key=lambda item: item[1]["next"]):
            if not line["on"] or self.now() < line["next"]:
                continue
            if TASKS[name].heavy and seen.get("watching"):
                line["since"] = line["since"] or self.now()
                if self.now() - line["since"] < AT_MOST:
                    line["next"] = int(self.now() + LATER)
                else:
                    self.arm(line)
                self.show()
                continue
            # The next time is written first: a task that crashes the machine
            # does not start again and again.
            self.arm(line)
            self.show()
            try:
                self.start(name, {"go": TASKS[name].deletes, "automatic": True, "limits": line["limits"]})
            except (StepError, EngineError) as error:
                self.say(both(getattr(error, "fr", str(error)), getattr(error, "en", str(error))))
            return


def main():
    for name in store.FOLDERS:
        os.makedirs(store.place(name), mode=0o700, exist_ok=True)
    store.save("shown/tools.json", tools.chosen(jobs.settings().get("COMPOSE_PROFILES", tools.INCLUDED)))
    keeper = Keeper()
    keeper.show()
    try:
        system = keeper.engine.info()["OperatingSystem"]
        store.save("shown/system.json", {"name": system, "supported": checkup.supported(system)})
    except (EngineError, OSError) as error:
        print(f"docker: {error}", file=sys.stderr, flush=True)
    while True:
        try:
            store.save("shown/alive.json", {"when": int(time.time())}) if int(time.time()) % 5 == 0 else None
            keeper.turn()
        except (EngineError, OSError) as error:
            print(f"docker: {error}", file=sys.stderr, flush=True)
            time.sleep(5)
        time.sleep(1)


if __name__ == "__main__":
    main()
