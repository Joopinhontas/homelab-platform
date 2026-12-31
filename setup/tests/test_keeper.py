"""Updates, upkeep and schedule, with a pretend Docker. No network, no app."""

import datetime
import hashlib
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import backup  # noqa: E402
import clock  # noqa: E402
import jobs  # noqa: E402
import keeper  # noqa: E402
import links  # noqa: E402
import look  # noqa: E402
import release  # noqa: E402
import store  # noqa: E402
import tools  # noqa: E402
import upkeep  # noqa: E402
from engine import EngineError  # noqa: E402
from stack import StepError  # noqa: E402

PARIS = clock.zone("Europe/Paris")


def at(text, tz=PARIS):
    return datetime.datetime.fromisoformat(text).replace(tzinfo=tz).timestamp()


class Folder(unittest.TestCase):
    """A pretend project folder for each test."""

    def setUp(self):
        self.box = tempfile.TemporaryDirectory()
        self.addCleanup(self.box.cleanup)
        self.root = self.box.name
        for module in (store, backup, release, jobs):
            patch = mock.patch.object(module, "ROOT", self.root)
            patch.start()
            self.addCleanup(patch.stop)
        for module, name, value in ((store, "STATE", f"{self.root}/state"), (backup, "CONFIG", f"{self.root}/config")):
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        for name in store.FOLDERS:
            os.makedirs(store.place(name))
        self.write(".env", "COMPOSE_PROFILES='bazarr,keeper'\nDATA_DIR='/srv'\n")
        self.write("VERSION", "1.0.0\n")

    def write(self, name, text):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def read(self, name):
        with open(os.path.join(self.root, name), encoding="utf-8") as handle:
            return handle.read()


class Clock(unittest.TestCase):
    def next(self, every, hour, after):
        return datetime.datetime.fromtimestamp(clock.following(every, hour, at(after), PARIS), PARIS).isoformat()

    def test_next_time(self):
        self.assertEqual(self.next("night", "04:30", "2026-12-28T03:00"), "2026-12-28T04:30:00+01:00")
        self.assertEqual(self.next("night", "04:30", "2026-12-28T04:30"), "2026-12-29T04:30:00+01:00")
        self.assertEqual(self.next("week", "03:00", "2026-12-28T12:00"), "2027-01-03T03:00:00+01:00")
        self.assertEqual(self.next("month", "03:30", "2026-12-01T04:00"), "2027-01-01T03:30:00+01:00")

    def test_clock_changes(self):
        # Spring: 02:30 does not exist on March 28, 2027.
        self.assertEqual(self.next("night", "02:30", "2027-03-27T12:00"), "2027-03-28T03:30:00+02:00")
        # Autumn: 02:30 happens twice on October 31, 2027, and runs once.
        first = clock.following("night", "02:30", at("2027-10-30T12:00"), PARIS)
        second = clock.following("night", "02:30", first, PARIS)
        self.assertEqual(second - first, 25 * 3600)

    def test_words(self):
        self.assertTrue(clock.valid("night", "23:59"))
        for every, hour in (("day", "04:00"), ("night", "24:00"), ("night", "4:00"), ("night", "04:00; x"), ("night", None)):
            self.assertFalse(clock.valid(every, hour))
        self.assertEqual(str(clock.zone("Nowhere/Else")), "Etc/UTC")


class PretendDocker:
    """Containers by name, and what was asked."""

    def __init__(self, **containers):
        self.containers, self.asked, self.images = containers, [], {}

    def container(self, name):
        return self.containers.get(name)

    def running(self, name):
        state = self.containers.get(name, {}).get("State", {})
        return bool(state.get("Running") and not state.get("Restarting"))

    def remove(self, name):
        self.containers.pop(name, None)

    def image(self, name):
        return self.images.get(name)

    def tag(self, image, name):
        self.asked.append(("tag", image, name))

    def forget(self, name):
        self.asked.append(("forget", name))


class Planning(Folder):
    def setUp(self):
        super().setUp()
        self.now = at("2026-12-28T12:00")
        os.environ["TZ"] = "Europe/Paris"
        self.addCleanup(os.environ.pop, "TZ")
        self.started = []
        patch = mock.patch.object(jobs, "launch", lambda engine, action, options=None, resume=False: self.started.append((action, options, resume)))
        patch.start()
        self.addCleanup(patch.stop)

    def keeper(self, watching=0):
        one = keeper.Keeper(PretendDocker(), now=lambda: self.now)
        one.watching, one.downloading = lambda: watching, lambda: 0
        return one

    def test_nothing_is_on_but_the_check(self):
        one = self.keeper()
        self.assertEqual([name for name, line in one.plan.items() if line["on"]], ["check"])
        self.now += 3600
        one.turn()
        self.assertEqual(self.started, [])

    def test_a_missed_time_runs_once(self):
        one = self.keeper()
        one.set_task({"task": "stuck", "on": True})
        one.show()
        self.now += 5 * 86400  # the computer was off for five days
        again = self.keeper()
        again.turn()
        again.turn()
        again.turn()
        self.assertEqual(sorted(name for name, _, _ in self.started), ["check", "stuck"])
        self.assertGreater(again.plan["stuck"]["next"], self.now)

    def test_deleting_needs_a_simulation(self):
        one = self.keeper()
        with self.assertRaises(StepError):
            one.set_task({"task": "seeded", "on": True, "confirmed": True})
        store.save("private/simulated.json", {"seeded": {"when": 1, "ids": []}})
        with self.assertRaises(StepError):
            one.set_task({"task": "seeded", "on": True})
        one.set_task({"task": "seeded", "on": True, "confirmed": True})
        self.assertTrue(one.plan["seeded"]["on"])
        self.assertNotIn("seeded", keeper.SAFE)
        self.assertNotIn("orphans", keeper.SAFE)

    def test_waits_while_somebody_watches(self):
        one = self.keeper(watching=1)
        one.set_task({"task": "backup", "on": True})
        self.now = one.plan["backup"]["next"]
        one.turn()
        self.assertNotIn("backup", [name for name, _, _ in self.started])
        self.assertEqual(one.plan["backup"]["next"], int(self.now + keeper.LATER))

    def test_only_known_words(self):
        one = self.keeper()
        for bad in ({"what": "job", "action": "rm"}, {"what": "exec"}, {"what": "job", "action": "options", "tools": ["../x"]},
                    {"what": "task", "task": "disk", "on": True, "at": "99:99"}):
            with self.assertRaises((ValueError, KeyError)):
                one.answer(bad)
        with open(store.place("inbox", "1.json"), "w") as handle:
            handle.write("not json")
        one.requests()
        self.assertEqual(os.listdir(store.place("inbox")), [])
        self.assertEqual(self.started, [])

    def test_the_project_goes_first(self):
        store.save("shown/updates.json", {"project": {"latest": {"newer": True}}, "apps": {}})
        one = self.keeper()
        one.answer({"what": "job", "action": "update"})
        self.assertEqual([name for name, _, _ in self.started], ["project"])
        # The update restarts the keeper: the new one goes on with the apps.
        store.save("shown/job.json", {"action": "project", "state": "done", "steps": []})
        self.keeper().turn()
        self.assertEqual([name for name, _, _ in self.started], ["project", "apps"])

    def test_a_cut_job_goes_on_then_gives_up(self):
        steps = [{"id": "restart", "status": "running", "note": None}]
        store.save("shown/job.json", {"action": "apps", "state": "running", "steps": steps})
        store.save("private/job.json", {"action": "apps", "options": {}, "stage": "restart"})
        for _ in range(3):
            self.keeper().recover()
        self.assertEqual(self.started, [("apps", {}, True)] * 2)
        self.assertEqual(store.load("shown/job.json")["state"], "failed")


def archive(top="homelab-platform-1.1.0", version="1.1.0", extra=(), without=()):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as box:
        for name, text in {"VERSION": version, "docker-compose.yml": "new", "setup/jobs.py": "new", "docs/a.md": "a"}.items():
            if name in without:
                continue
            info = tarfile.TarInfo(f"{top}/{name}")
            info.size = len(text)
            box.addfile(info, io.BytesIO(text.encode()))
        for info in extra:
            box.addfile(info, io.BytesIO(b"\0" * info.size))
    return raw.getvalue()


def entry(name, kind=tarfile.REGTYPE, target=""):
    info = tarfile.TarInfo(name)
    info.type, info.linkname = kind, target
    return info


class Releases(Folder):
    def serve(self, files):
        def fetch(address, limit=0):
            for end, body in files.items():
                if address.endswith(end):
                    return body
            raise OSError(address)
        patch = mock.patch.object(release, "fetch", fetch)
        patch.start()
        self.addCleanup(patch.stop)

    def test_checksum(self):
        good = archive()
        self.serve({".sha256": (hashlib.sha256(good).hexdigest() + "  x\n").encode(), ".tar.gz": good})
        self.assertEqual(release.download("1.1.0"), good)
        self.serve({".sha256": b"0" * 64, ".tar.gz": good})
        with self.assertRaises(StepError):
            release.download("1.1.0")
        self.serve({".sha256": b"", ".tar.gz": good})
        with self.assertRaises(StepError):
            release.download("1.1.0")
        with self.assertRaises(StepError):
            release.download("../../1.1.0")

    def test_good_archive(self):
        found = jobs.Job.unpack(archive())
        self.assertEqual(found["docker-compose.yml"], (b"new", 0o644))
        self.assertEqual(os.listdir(store.place("private")), [])

    def test_unsafe_archives(self):
        top = "homelab-platform-1.1.0"
        for info in (entry(f"{top}/../../x"), entry("/etc/x"), entry(f"{top}/x", tarfile.SYMTYPE, "/etc/passwd"),
                     entry(f"{top}/x", tarfile.LNKTYPE, f"{top}/VERSION"), entry(f"{top}/x", tarfile.CHRTYPE), entry("other/x"),
                     entry(f"{top}/.env"), entry(f"{top}/state/shown/x"), entry(f"{top}/config/radarr/config.xml"), entry(f"{top}/.git/hooks/x")):
            with self.assertRaises(StepError, msg=info.name):
                jobs.Job.unpack(archive(extra=[info]))
        for body in (b"not an archive", archive()[:100], archive(without=("VERSION",))):
            with self.assertRaises(StepError):
                jobs.Job.unpack(body)

    def test_only_github_over_https(self):
        for address in ("http://github.com/x", "https://github.com.evil.example/x", "https://evil.example/x", "file:///etc/passwd"):
            with self.assertRaises(StepError):
                release.allowed(address)
        for address in (release.API, release.FILES):
            release.allowed(address)

    def test_versions(self):
        self.serve({"/latest": json.dumps({"tag_name": "v1.0.10", "body": "x"}).encode()})
        self.assertTrue(release.latest()["newer"])
        self.serve({"/latest": json.dumps({"tag_name": "v0.9.9", "body": "x"}).encode()})
        self.assertFalse(release.latest()["newer"])
        self.serve({"/latest": json.dumps({"tag_name": "nightly"}).encode()})
        self.assertIsNone(release.latest())

    def test_your_edits_are_seen(self):
        self.write("docker-compose.yml", "mine")
        self.write("docs/a.md", "old")
        before = {"docker-compose.yml": (b"old", 0o644), "docs/a.md": (b"old", 0o644)}
        after = {"docker-compose.yml": (b"new", 0o644), "docs/a.md": (b"new", 0o644), "new.md": (b"n", 0o644)}
        self.assertEqual(release.changed_by_you(before, after), ["docker-compose.yml"])
        self.assertEqual(release.changed_by_you({}, after), ["docker-compose.yml", "docs/a.md"])

    def test_files_go_and_come_back(self):
        self.write("docker-compose.yml", "mine")
        self.write("old.md", "old")
        before = {"docker-compose.yml": (b"old", 0o644), "old.md": (b"old", 0o644)}
        after = {"docker-compose.yml": (b"new", 0o644), "setup/new.sh": (b"n", 0o755), "VERSION": (b"1.1.0", 0o644)}
        job = jobs.Job("project", {}, PretendDocker())
        job.memo["files"] = job.keep_files(before, after)
        job.put_files(before, after, ["docker-compose.yml"])
        self.assertEqual((self.read("docker-compose.yml"), self.read("VERSION")), ("new", "1.1.0"))
        self.assertTrue(os.access(os.path.join(self.root, "setup/new.sh"), os.X_OK))
        self.assertFalse(os.path.exists(os.path.join(self.root, "old.md")))
        job.put_files_back()
        self.assertEqual((self.read("docker-compose.yml"), self.read("VERSION"), self.read("old.md")), ("mine", "1.0.0\n", "old"))
        self.assertFalse(os.path.exists(os.path.join(self.root, "setup")))

    def test_a_link_in_the_way_is_refused(self):
        os.symlink("/etc/hostname", os.path.join(self.root, "docker-compose.yml"))
        with self.assertRaises(StepError):
            jobs.Job.put_files({}, {"docker-compose.yml": (b"new", 0o644)}, [])


class Backups(Folder):
    def test_round_trip(self):
        path = self.write("config/radarr/config.xml", "key")
        base = os.path.join(self.root, "config/radarr/radarr.db")
        with sqlite3.connect(base) as data:
            data.execute("CREATE TABLE movies (title)")
            data.execute("INSERT INTO movies VALUES ('Nosferatu')")
        data.close()
        self.write("config/radarr/logs/x.txt", "noise")
        self.write("data/media/movies/film.mkv", "film")
        name = backup.make()
        self.assertEqual(os.stat(store.place("backups", name)).st_mode & 0o777, 0o600)
        with tarfile.open(store.place("backups", name)) as box:
            self.assertEqual(sorted(box.getnames()), [".env", "config/radarr/config.xml", "config/radarr/radarr.db"])
        with open(base, "w") as handle:
            handle.write("converted by a newer version")
        self.write("config/radarr/radarr.db-wal", "x")
        self.write("config/radarr/added.json", "x")
        os.remove(path)
        backup.restore(name, ["radarr"])
        with sqlite3.connect(base) as data:
            self.assertEqual(data.execute("SELECT title FROM movies").fetchone(), ("Nosferatu",))
        data.close()
        self.assertEqual(self.read("config/radarr/config.xml"), "key")
        self.assertFalse(os.path.exists(os.path.join(self.root, "config/radarr/added.json")))

    def test_a_limited_number_is_kept(self):
        self.write("config/radarr/config.xml", "key")
        names = [backup.make(1_700_000_000 + 60 * turn) for turn in range(backup.KEEP + 3)]
        self.assertEqual([item["name"] for item in backup.existing()], names[:-backup.KEEP - 1:-1])
        with self.assertRaises(StepError):
            backup.restore("../../etc/passwd")


class GoingBack(Folder):
    """An update that breaks an app: old image and old settings come back."""

    def test_apps(self):
        self.write("config/radarr/radarr.db", "good")
        engine = PretendDocker(radarr={"Image": "old", "State": {"Running": True}})
        engine.images = {"radarr:latest": {"Id": "old"}}
        engine.pull = lambda image: engine.images.update({"radarr:latest": {"Id": "new"}})
        job = jobs.Job("apps", {}, engine)
        job.services = lambda: {"radarr": "radarr:latest"}
        calls = []

        def compose(*command, **_):
            calls.append(command)
            if command[0] == "up" and len(calls) == 1:
                self.write("config/radarr/radarr.db", "converted")
            return ""
        job.compose = compose
        answers = iter([[], ["radarr"], []])  # before, after the update, after going back
        job.broken = lambda services, patience=1: next(answers)
        job.enough_space = lambda more=0: None
        job.run()
        shown = store.load("shown/job.json")
        self.assertEqual(shown["state"], "back")
        self.assertEqual(self.read("config/radarr/radarr.db"), "good")
        self.assertIn(("tag", "old", "radarr:latest"), engine.asked)
        self.assertIn(("stop", "radarr"), calls)
        self.assertIsNone(store.load("private/job.json"))

    def test_an_app_that_falls_again_and_again(self):
        engine = PretendDocker(radarr={"RestartCount": 9, "State": {"Running": True, "Restarting": True}})
        began = time.monotonic()
        self.assertEqual(jobs.Job("apps", {}, engine).broken(["radarr"], 300), ["radarr"])
        self.assertLess(time.monotonic() - began, 2)

    def test_quality_settings_are_tried_again(self):
        for codes, restarts in (([0], 0), ([1, 0], 1), ([1, 1, 1], 2)):
            engine = PretendDocker(recyclarr={"State": {"Running": True, "Health": {"Status": "healthy"}}})
            engine.execute = mock.Mock(side_effect=[(code, b"") for code in codes])
            job = jobs.Job("options", {}, engine)
            job.compose = mock.Mock()
            if codes[-1]:
                self.assertRaises(StepError, job.sync_quality)
            else:
                job.sync_quality()
            self.assertEqual(job.compose.call_count, restarts)


class UndoingTheProject(Folder):
    """Project and apps go back together, from what was saved."""

    def setUp(self):
        super().setUp()
        self.engine = PretendDocker(lire={"Image": "lire-old", "State": {"Running": True}}, radarr={"Image": "radarr-old", "State": {"Running": True}})
        self.engine.images = {"lire:3.3": {"Id": "lire-old"}, "lire:3.5": {"Id": "lire-new"}, "radarr:latest": {"Id": "radarr-old"},
                              "lire-old": {"Id": "lire-old"}, "radarr-old": {"Id": "radarr-old"}}
        self.engine.need = lambda image: None
        self.write("docker-compose.yml", "lire:3.3")
        self.write("config/lire/lire.db", "old format")
        self.write("config/radarr/radarr.db", "mine")
        self.calls = []

    def job(self, action):
        job = jobs.Job(action, {}, self.engine)

        def compose(*command, **_):
            self.calls.append(command)
            if command[0] == "--project-directory":
                with open(command[command.index("-f") + 1], encoding="utf-8") as handle:
                    return json.dumps({"services": {"lire": {"image": handle.read()}, "radarr": {"image": "radarr:latest"}}})
            return ""
        job.compose = compose
        job.services = lambda: {"lire": self.read("docker-compose.yml"), "radarr": "radarr:latest"}
        job.broken = lambda services, patience=1: []
        job.enough_space = lambda more=0: None
        job.room = lambda more=0: None
        return job

    def update(self, by_1_1=True, **more):
        """1.0.0 to 1.1.0: new files, and an app that converts its database."""
        before = {"docker-compose.yml": (b"lire:3.3", 0o644), "VERSION": (b"1.0.0", 0o644)}
        after = {"docker-compose.yml": (b"lire:3.5", 0o644), "VERSION": (b"1.1.0", 0o644), "docker-compose.new.yml": (b"new", 0o644), **more}
        job = self.job("project")
        job.compare = lambda version: ([], before, after)
        with mock.patch.object(release, "latest", lambda: {"version": "1.1.0", "newer": True}):
            self.assertTrue(job.run())
        self.engine.containers["lire"]["Image"] = "lire-new"
        self.write("config/lire/lire.db", "new format")
        if not by_1_1:  # versions before 1.1 left no note
            store.drop("private/previous.json")
            store.drop("shown/undo.json")

    def update_apps(self):
        job = self.job("apps")
        self.engine.pull = lambda image: self.engine.images.update({"radarr:latest": {"Id": "radarr-new"}})
        self.assertTrue(job.run())
        self.engine.containers["radarr"]["Image"] = "radarr-new"
        self.write("config/radarr/radarr.db", "converted")

    def check_all_back(self, *apps):
        self.engine.asked.clear()
        self.assertTrue(self.job("undo").run())
        self.assertEqual((self.read("VERSION"), self.read("docker-compose.yml")), ("1.0.0\n", "lire:3.3"))
        self.assertFalse(os.path.exists(os.path.join(self.root, "docker-compose.new.yml")))
        self.assertEqual(self.read("config/lire/lire.db"), "old format")
        self.assertIn(("tag", "lire-old", "lire:3.3"), self.engine.asked)
        self.assertIn(("stop", *apps), self.calls)
        self.assertIsNone(store.load("shown/undo.json"))
        self.assertFalse(self.job("undo").run())  # only one way back
        self.assertEqual(self.read("VERSION"), "1.0.0\n")

    def test_the_project_alone(self):
        self.update()
        self.assertEqual(store.load("shown/undo.json")["changed"], ["lire"])
        self.check_all_back("lire")
        self.assertEqual(self.read("config/radarr/radarr.db"), "mine")

    def test_the_protection_outlives_the_version_that_knows_it(self):
        self.update(**{"scripts/protect.sh": (b"#!/bin/bash", 0o755)})
        now = {"why": "", "when": 1, "key": 1, "port": 22, "exceptions": 0, "done": ["ssh", "firewall"]}
        # Not confirmed yet: the older version could not do it.
        store.save("shown/protect.json", {**now, "state": "waiting", "until": time.time() + 300})
        self.assertFalse(self.job("undo").run())
        self.assertIn("Confirm it", store.load("shown/history.json")[0]["message"]["en"])
        self.assertEqual(self.read("VERSION"), "1.1.0")
        # In place: it stays, and the command that still works is given.
        store.save("shown/protect.json", {**now, "state": "on", "until": 0})
        self.assertTrue(self.job("undo").run())
        self.assertEqual(self.read("VERSION"), "1.0.0\n")
        self.assertFalse(os.path.exists(os.path.join(self.root, "scripts/protect.sh")))
        for words in store.load("shown/history.json")[0]["message"].values():
            self.assertIn("sudo /usr/local/lib/arr-stack/protect.sh undo", words)

    def test_no_word_about_a_protection_that_is_not_there(self):
        self.update(**{"scripts/protect.sh": (b"#!/bin/bash", 0o755)})
        self.assertTrue(self.job("undo").run())
        self.assertNotIn("protect", store.load("shown/history.json")[0]["message"]["en"])

    def test_the_apps_right_after_are_part_of_it(self):
        self.update()
        self.update_apps()
        self.assertEqual({**store.load("shown/undo.json"), "when": 0}, {"when": 0, "changed": ["lire", "radarr"], "from": "1.0.0", "to": "1.1.0"})
        self.check_all_back("lire", "radarr")
        self.assertIn(("tag", "radarr-old", "radarr:latest"), self.engine.asked)
        self.assertEqual(self.read("config/radarr/radarr.db"), "mine")

    def test_a_version_that_left_no_note(self):
        self.update(by_1_1=False)
        self.update_apps()
        self.check_all_back("lire", "radarr")
        self.assertEqual(self.read("config/radarr/radarr.db"), "mine")

    def test_apps_updated_much_later_go_back_alone(self):
        self.update()
        store.save("private/previous.json", {**store.load("private/previous.json"), "when": time.time() - 86400})
        self.update_apps()
        self.assertEqual(store.load("shown/undo.json")["changed"], ["radarr"])
        self.assertTrue(self.job("undo").run())
        self.assertEqual((self.read("VERSION"), self.read("config/lire/lire.db")), ("1.1.0", "new format"))
        self.assertFalse(self.job("undo").run())

    def test_nothing_is_stopped_when_a_piece_is_missing(self):
        self.update()
        self.calls.clear()
        os.remove(store.place("backups", store.load("private/previous.json")["backup"]))
        self.assertFalse(self.job("undo").run())
        self.assertEqual((self.calls, self.read("VERSION")), ([], "1.1.0"))
        self.assertIn("Rien n'a été changé", store.load("shown/job.json")["message"]["fr"])

    def test_an_older_image_that_is_gone(self):
        self.update()
        self.engine.images = {"lire:3.5": {"Id": "lire-new"}, "radarr:latest": {"Id": "radarr-old"}}
        self.engine.need = lambda image: self.engine.images.update({image: {"Id": "lire-old"}})
        self.check_all_back("lire")
        self.update()
        self.update_apps()
        self.engine.images = {"lire:3.3": {"Id": "lire-old"}, "lire-old": {"Id": "lire-old"}, "radarr:latest": {"Id": "radarr-new"}}
        self.calls.clear()
        self.assertFalse(self.job("undo").run())
        self.assertEqual(self.calls, [])

    def test_the_backup_it_needs_is_not_tidied(self):
        self.update()
        needed = store.load("private/previous.json")["backup"]
        for turn in range(1, backup.KEEP + 3):
            backup.make(time.time() + 60 * turn)
        self.assertEqual((len(backup.existing()), backup.existing()[-1]["name"]), (backup.KEEP + 1, needed))
        self.check_all_back("lire")

    def test_monitoring_leaves_first(self):
        self.update()
        self.write(".env", "COMPOSE_FILE='docker-compose.yml:docker-compose.monitoring.yml:docker-compose.new.yml'\n")
        with mock.patch.object(jobs.monitoring, "take_away") as gone:
            self.check_all_back("lire")
        gone.assert_called_once()
        self.assertEqual(self.read(".env"), "COMPOSE_FILE='docker-compose.yml'\n")

    def test_cut_in_the_middle(self):
        self.update()
        with mock.patch.object(jobs.Job, "put_files_back", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.job("undo").run()
        self.assertEqual(store.load("private/job.json")["stage"], "undo")
        self.assertTrue(self.job("undo").run(resume=True))
        self.assertEqual((self.read("VERSION"), self.read("config/lire/lire.db")), ("1.0.0\n", "old format"))


class Upkeep(Folder):
    def job(self, name, **options):
        job = jobs.Job(name, options, PretendDocker())
        for key in ("movies", "tv-shows", "torrents"):
            os.makedirs(os.path.join(self.root, "disk", key), exist_ok=True)
        job.env.update(MOVIES_PATH=f"{self.root}/disk/movies", SHOWS_PATH=f"{self.root}/disk/tv-shows", DOWNLOADS_PATH=f"{self.root}/disk/torrents")
        known = {"/movie": [{"hasFile": True}] if options.get("known") else [], "/series": []}
        job.stack = lambda: mock.Mock(radarr=lambda method, path: known[path], sonarr=lambda method, path: known[path])
        return job

    def old_file(self, name):
        path = self.write(f"disk/torrents/{name}", "x" * 5000)
        os.utime(path, (1, 1))
        return path

    def orphans(self, now=None, **options):
        self.torrents = getattr(self, "torrents", [{"hash": "a", "name": "kept", "save_path": f"{self.root}/disk/torrents"}])
        reply = lambda job, path, form=None: self.torrents if path == "torrents/info" else [{"name": "kept.mkv"}]
        later = time.time() + 10 * upkeep.DAY  # a file cannot be given an old "changed" date
        with mock.patch.object(upkeep, "qbittorrent", reply), mock.patch.object(upkeep.time, "time", lambda: now or later):
            self.job("orphans", **options).run()
        return store.load("shown/job.json")

    def test_simulation_first(self):
        path = self.old_file("movies/Forgotten/film.mkv")
        kept = self.old_file("kept.mkv")
        refused = self.orphans(go=True)
        self.assertEqual(refused["state"], "failed")
        self.assertTrue(os.path.exists(path))
        self.assertEqual([item["name"] for item in self.orphans()["items"]], ["movies/Forgotten"])
        self.assertTrue(os.path.exists(path))
        late = self.old_file("movies/Arrived later/film.mkv")
        self.assertEqual(self.orphans(go=True)["state"], "done")
        self.assertFalse(os.path.exists(path))
        self.assertTrue(os.path.exists(late), "it was not on the list")
        self.assertTrue(os.path.exists(kept))
        self.assertIn("movies/Forgotten", store.load("shown/tasks.json")["orphans"]["items"][0]["name"])
        self.assertEqual(self.orphans(go=True)["state"], "failed", "one simulation, one removal")

    def test_the_limit_stops_a_scheduled_task(self):
        paths = [self.old_file(f"movies/Film {turn}/film.mkv") for turn in range(3)]
        self.orphans()
        done = self.orphans(go=True, automatic=True, limits={"max_items": 2})
        self.assertEqual(done["state"], "failed")
        self.assertTrue(all(map(os.path.exists, paths)))
        self.assertEqual(self.orphans(go=True, automatic=True, limits={"max_items": 3})["state"], "done")
        self.assertFalse(any(map(os.path.exists, paths)))

    def test_no_torrent_at_all_looks_wrong(self):
        path = self.old_file("movies/Film/film.mkv")
        self.orphans()
        self.torrents = []
        self.assertEqual(self.orphans(go=True, automatic=True)["state"], "failed")
        self.assertTrue(os.path.exists(path))

    def test_missing_disk(self):
        path = self.old_file("movies/Film/film.mkv")
        done = self.orphans(known=True)  # Radarr knows a movie, the folder is empty
        self.assertEqual(done["state"], "failed")
        self.assertIn("vide", done["message"]["fr"])
        self.assertTrue(os.path.exists(path))

    def test_hardlinks_give_nothing_back(self):
        path = self.old_file("movies/Film/film.mkv")
        alone = upkeep.given_back([path])
        self.assertGreater(alone, 0)
        os.link(path, os.path.join(self.root, "same"))
        self.assertEqual(upkeep.given_back([path]), 0)

    def test_limits(self):
        for asked in ({"max_items": 0}, {"max_items": "5"}, {"max_gb": 1e9}, {"max_items": True}):
            with self.assertRaises(StepError):
                upkeep.limits("orphans", asked)

    def test_a_missing_folder_is_a_clear_message(self):
        class NoDisk(PretendDocker):
            def need(self, image):
                pass

            def start(self, *_, **__):
                raise EngineError(400, "bind source path does not exist: /mnt/disk")

        with mock.patch.object(jobs, "identity", lambda env: {"user": "1:1", "host": {}}), self.assertRaises(StepError) as raised:
            jobs.launch(NoDisk(), "check")
        self.assertIn("disque", raised.exception.fr)


class Tools(Folder):
    def test_only_known_tools(self):
        self.assertEqual(tools.chosen("keeper bazarr"), ["bazarr", "keeper"])
        for bad in (["bazarr", "x"], [1], 3, "../x"):
            with self.assertRaises(ValueError):
                tools.chosen(bad)
        self.assertEqual({name for name, tool in tools.EXTRAS.items() if tool.root}, {"portainer"})

    def test_every_extra_is_connected(self):
        self.assertLessEqual(set(tools.EXTRAS), set(links.LINKS))

    def test_lire_login(self):
        base = os.path.join(self.root, "lire.db")
        with sqlite3.connect(base) as data:
            data.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, username, pw_hash, role)")
            data.executemany("INSERT INTO users (username, pw_hash, role) VALUES (?, 'old', ?)", [("setup", "admin"), ("sam", "user")])
        data.close()
        with open(os.path.join(HERE, "..", "lire_login.py"), encoding="utf-8") as handle:
            script = handle.read().replace("/state/lire.db", base)
        run = lambda *words: subprocess.run([sys.executable, "-c", script, *words], capture_output=True).returncode
        self.assertEqual(run("Alex", links.lire_hash("secret")), 0)
        for words in (("alex'; DROP", links.lire_hash("x")), ("alex", "scrypt$zz$zz")):
            self.assertNotEqual(run(*words), 0)
        with sqlite3.connect(base) as data:
            self.assertEqual([row[0] for row in data.execute("SELECT username FROM users ORDER BY id")], ["alex", "sam"])
        data.close()

    def test_the_look_keeps_your_style(self):
        for mine in ("", ".mine { color: red; }", "\n@import url('x.css');\n.mine { color: red; }\n\n"):
            dressed = look.dressed(mine, True)
            self.assertIn(mine, dressed)
            self.assertEqual(look.dressed(dressed, True), dressed, "applied twice, there once")
            self.assertEqual(look.dressed(dressed, False), mine)

    def test_the_look_starts_with_its_import(self):
        # After any other rule, a browser ignores an @import.
        dressed = look.dressed(".mine { color: red; }", True)
        bare = re.sub(r"/\*.*?\*/", "", dressed, flags=re.S)
        self.assertRegex(bare, r"^\s*@import url\(\"https://cdn\.jsdelivr\.net/gh/lscambo13/ElegantFin@[0-9a-f]{40}/")
        self.assertEqual(bare.count("@import"), 1)
        self.assertLess(dressed.index("@import"), dressed.index(".mine"))
        self.assertLess(dressed.index(".mine"), dressed.index("--accentColor"))
        # Nothing else from outside: the owl is inside the file.
        self.assertEqual(re.findall(r"url\(\"(\w+):", bare), ["https", "data"])


if __name__ == "__main__":
    unittest.main()
