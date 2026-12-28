"""Guided mode: its texts, what it saves and what it says is missing."""

import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import folders  # noqa: E402
import guide  # noqa: E402
import server  # noqa: E402

PASSWORD = 'Pop"corn $1 %='
ANSWERS = {
    "lang": "fr", "audio": "french", "quality": "1080p", "username": "alex", "password": PASSWORD,
    "layout": folders.layout("auto", ["/srv/my media"], True),
}
KEYS = {name: name[0] * 32 for name in (*server.KEYS, "bazarr")}


def lessons(lang="fr"):
    stack = guide.Checks({**ANSWERS, "lang": lang}, KEYS, server.PORTS)
    return guide.lessons(stack, ANSWERS["layout"], "/home/alex/homelab platform")


class Lessons(unittest.TestCase):
    def test_every_lesson_is_complete(self):
        steps = []
        for lang in ("fr", "en"):
            for lesson, (name, replaced) in zip(lessons(lang), guide.LESSONS):
                self.assertEqual(lesson["id"], name)
                steps += replaced if lang == "fr" else ()
                for part in ("title", "goal", "why", "more"):
                    self.assertTrue(lesson[part]["fr"] and lesson[part]["en"], (name, part))
                self.assertLessEqual(len(lesson["actions"]), 5, name)
                self.assertTrue(lesson["link"].startswith("https://"), name)
                if name != "check":
                    self.assertTrue(callable(getattr(guide.Checks, f"verify_{name}", None))
                                    or name in ("folders", "env", "start"), name)
        # Nothing of the automatic mode is forgotten. Extra tools are added from the dashboard.
        self.assertEqual(sorted(steps + ["extras"]), sorted(step[0] for step in server.STEPS))

    def test_the_password_is_never_shown(self):
        text = json.dumps(lessons())
        self.assertNotIn(json.dumps(PASSWORD)[1:-1], text)
        self.assertIn("le mot de passe choisi", text)

    def test_paths_survive_the_shell(self):
        commands = [action["command"] for action in lessons()[0]["actions"]]
        self.assertEqual(commands[0], "cd '/home/alex/homelab platform'")
        self.assertIn("'/srv/my media/media/movies'", commands[1])


class Progress(unittest.TestCase):
    def test_no_secret_on_disk(self):
        raw = {**ANSWERS, "vpn": True, "vpn_key": "SECRETKEY", "data_dir": "/srv/x", "vpn_ack": True}
        text = guide.to_save(raw, {"env", "folders", "nonsense"})
        self.assertNotIn("SECRETKEY", text)
        self.assertNotIn("Pop", text)
        self.assertEqual(guide.from_save(text)["done"], ["folders", "env"])

    def test_a_damaged_file_starts_over(self):
        for text in ("", "nope", "[]", "{}", '{"answers": 3, "done": []}'):
            self.assertIsNone(guide.from_save(text), text)


class Facts(unittest.TestCase):
    def test_folders_and_settings(self):
        found = guide.read_facts("nofolder\t/srv/x\nclosed\t/srv/y\nopenenv\nline\tPUID\nnoconf\tconfig/a\n")
        self.assertIn("/srv/x", found["folders"][0]["fr"])
        self.assertEqual(len(found["folders"]), 2)
        self.assertIn("chmod 600", found["env"][0]["en"])
        self.assertEqual(len(found["env"]), 3)
        self.assertEqual(guide.read_facts(""), {"folders": [], "env": []})

    def test_containers(self):
        self.assertEqual(guide.read_containers("radarr\trunning\nsonarr\trunning"), [])
        found = guide.read_containers("radarr\t\nsonarr\tcreated\njellyfin\texited")
        self.assertIn("radarr, sonarr", found[0]["fr"])
        self.assertIn("jellyfin", found[1]["en"])


class Session(unittest.TestCase):
    """The guided mode in the assistant, with answers instead of install.sh."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        server.RUN = self.folder.name
        host = {f"{name.upper()}_PORT": port for name, port in server.PORTS.items()}
        host.update(PUID=1000, PGID=1000, TZ="Etc/UTC", GPU=0, ROOT="/home/alex/p", HOME="/home/alex")
        server.write("host.env", "\n".join(f"{k}='{v}'" for k, v in host.items()))
        self.facts = "nofolder\t/srv/m/media/movies\n"
        self.assistant = self.open()

    def open(self):
        assistant = server.Assistant()
        asked = {"folders": "ok\t/srv/m\t9000000\t9000000\tno\nlinks\tyes", "folders_make": ""}
        assistant.ask_host = lambda word, argument="", **_: (0, asked.get(word, self.facts))
        return assistant

    def start(self, assistant, **more):
        assistant.start_guide({**ANSWERS, "folders": "auto", "data_dir": "/srv/m", "vpn_ack": True, **more})

    def settle(self, assistant):
        for _ in range(200):
            if not assistant.busy:
                return
            time.sleep(0.02)
        self.fail("still busy")

    def test_refused_then_passed_then_resumed(self):
        one = self.assistant
        self.start(one)
        one.work("folders", "verify")
        self.settle(one)
        self.assertIn("/srv/m/media/movies", one.problems[0]["fr"])
        self.assertEqual(one.done, set())
        self.facts = ""
        one.work("folders", "verify")
        self.settle(one)
        self.assertEqual((one.done, one.problems), ({"folders"}, []))
        kept = server.read("guide")
        self.assertNotIn("Pop", kept)
        # Closed and opened again: the folder went away meanwhile.
        server.write("guide.saved", kept)
        self.facts = "nofolder\t/srv/m/media/movies\n"
        two = self.open()
        self.assertEqual(two.describe()["resume"]["done"], ["folders"])
        two.start_guide({"resume": True, "password": PASSWORD})
        self.settle(two)
        self.assertEqual(two.done, set())
        self.assertTrue(two.problems)

    def test_unknown_requests(self):
        self.start(self.assistant)
        for name, how in (("nope", "verify"), ("folders", "nope"), ("check", "do")):
            with self.assertRaises(ValueError):
                self.assistant.work(name, how)

    def test_to_the_automatic_mode(self):
        self.start(self.assistant)
        begun = []
        self.assistant.begin = begun.append
        self.assistant.go_automatic()
        self.assertEqual(begun[0]["answers"]["layout"]["DATA_DIR"], "/srv/m")


if __name__ == "__main__":
    unittest.main()
