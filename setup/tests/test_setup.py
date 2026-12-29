"""Fast checks of the assistant, without Docker.

Run with: python3 -m unittest discover -s setup/tests
"""

import http.client
import json
import os
import re
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import dashboard  # noqa: E402
import folders  # noqa: E402
import pages  # noqa: E402
import server  # noqa: E402
import stack  # noqa: E402

KEY = "A" * 43 + "="
GOOD = {
    "lang": "fr", "audio": "french", "quality": "1080p", "data_dir": "/srv/media",
    "username": "alex", "password": "Pop corn $1", "vpn": False, "vpn_ack": True,
}
LAYOUT = folders.layout("auto", ["/srv/media"], True)
HOST = {f"{name.upper()}_PORT": str(port) for name, port in server.PORTS.items()}
HOST.update(PUID="1000", PGID="1000", TZ="Etc/UTC", GPU="0")
KEYS = {name: "k" * 32 for name in server.KEYS}


class Validation(unittest.TestCase):
    def refused(self, field, **changes):
        with self.assertRaises(server.Invalid) as caught:
            server.validate({**GOOD, **changes})
        self.assertEqual(caught.exception.field, field)

    def test_account(self):
        self.refused("username", username="é")
        self.refused("username", username="a'; id")
        self.refused("password", password="short")
        self.refused("password", password="mot de passé")

    def test_no_vpn_needs_a_tick(self):
        self.refused("vpn_ack", vpn_ack=False)
        self.assertFalse(server.validate(GOOD)["vpn"])

    def test_vpn_key(self):
        self.refused("vpn_key", vpn=True, vpn_key="nope")
        whole_file = f"[Interface]\nPrivateKey = {KEY}\nAddress = 10.2.0.2/32\n"
        self.assertEqual(server.validate({**GOOD, "vpn": True, "vpn_key": whole_file})["vpn_key"], KEY)
        self.assertEqual(server.validate({**GOOD, "vpn": True, "vpn_key": ""}, KEY)["vpn_key"], KEY)
        self.refused("vpn_country", vpn=True, vpn_key=KEY, vpn_country="Nowhere'")


class Folders(unittest.TestCase):
    def refused(self, field, **raw):
        with self.assertRaises(folders.Invalid) as caught:
            folders.parse(raw, "/home/alex", "/home/alex/homelab-platform")
        self.assertEqual(caught.exception.field, field)

    def three(self, movies, shows, downloads):
        return {"folders": "manual", "movies_dir": movies, "shows_dir": shows, "downloads_dir": downloads}

    def test_paths(self):
        for path in (
            "", "/", "data", "/a:b", "/a'b", "/a$HOME", "/a\nb", "/a/../etc", "/a`id`", "/a//b",
            "/etc/media", "/var/lib/docker", "/home", "/home/alex", "/mnt", "/home/alex/homelab-platform",
        ):
            self.refused("data_dir", data_dir=path)
        good = folders.parse({"data_dir": " /mnt/My films/ "}, "/home/alex")
        self.assertEqual(good, {"mode": "auto", "paths": ["/mnt/My films"]})
        # The default place is inside the project.
        folders.parse({"data_dir": "/home/alex/homelab-platform/data"}, "/home/alex", "/home/alex/homelab-platform")

    def test_three_folders(self):
        self.refused("shows_dir", **self.three("/mnt/a", "", "/mnt/c"))
        self.refused("shows_dir", **self.three("/mnt/a", "/mnt/a/shows", "/mnt/c"))
        self.refused("downloads_dir", **self.three("/mnt/x/a", "/mnt/x/b", "/mnt/x"))
        self.refused("downloads_dir", **self.three("/mnt/a", "/mnt/b", "/mnt/a"))

    def test_automatic(self):
        self.assertEqual(LAYOUT["MOVIES_DIR"], "/srv/media/media/movies")
        self.assertEqual(LAYOUT["SHOWS_PATH"], "/data/media/tv-shows")
        self.assertEqual(LAYOUT["HARDLINKS"], "yes")
        self.assertEqual(
            folders.torrent_folders("auto", "/data/torrents"),
            {"radarr": "/data/torrents/movies", "sonarr": "/data/torrents/tv-shows",
             "incomplete": "/data/torrents/incomplete"},
        )

    def test_common_parent(self):
        paths = ["/mnt/big/films", "/mnt/big/series", "/mnt/big/dl/new"]
        layout = folders.layout("manual", paths, True, "/home/alex", "/home/alex/p")
        self.assertEqual(layout["SETUP_FOLDERS"], "manual")
        self.assertEqual(layout["DATA_DIR"], "/mnt/big")
        self.assertEqual(layout["DOWNLOADS_PATH"], "/data/dl/new")
        self.assertEqual(layout["DOWNLOADS_DIR"], "/mnt/big/dl/new")

    def test_separate(self):
        for paths, links in (
            (["/mnt/a/films", "/mnt/b/series", "/mnt/b/dl"], True),  # the parent would be /mnt
            (["/home/alex/films", "/home/alex/series", "/home/alex/dl"], True),  # the whole home
            (["/mnt/big/films", "/mnt/big/series", "/mnt/big/dl"], False),  # two disks
        ):
            layout = folders.layout("manual", paths, links, "/home/alex", "/home/alex/p")
            self.assertEqual(layout["SETUP_FOLDERS"], "separate")
            self.assertEqual(layout["HARDLINKS"], "no")
            self.assertEqual(layout["DATA_DIR"], "/home/alex/p/data")
            self.assertEqual(layout["MOVIES_DIR"], paths[0])
            self.assertEqual(layout["MOVIES_PATH"], "/data/media/movies")

    def test_older_installation(self):
        layout = folders.saved_layout({"DATA_DIR": "/mnt/big"}, "/mnt/big")
        self.assertEqual(layout["SHOWS_PATH"], "/data/media/tv")
        places = folders.torrent_folders(layout["SETUP_FOLDERS"], layout["DOWNLOADS_PATH"])
        self.assertEqual(places, {"radarr": "/data/torrents/radarr", "sonarr": "/data/torrents/sonarr", "incomplete": ""})
        self.assertEqual(folders.saved_layout(LAYOUT, "/srv/media"), LAYOUT)


class Settings(unittest.TestCase):
    def render(self, current=None, **changes):
        layout = changes.pop("layout", LAYOUT)
        answers = {**server.validate({**GOOD, **changes}), "layout": layout}
        return server.render_env(answers, HOST, KEYS, current or {})

    def test_password_is_not_saved(self):
        self.assertNotIn(GOOD["password"], self.render())
        self.assertNotIn(GOOD["password"], stack.qbittorrent_conf("alex", GOOD["password"], 8080, 6881, LAYOUT))

    def test_vpn_adds_its_file(self):
        self.assertNotIn("vpn.yml", self.render())
        with_vpn = server.parse_env(self.render(vpn=True, vpn_key=KEY))
        self.assertEqual(with_vpn["COMPOSE_FILE"], "docker-compose.yml:docker-compose.vpn.yml")
        without = server.parse_env(self.render(current=with_vpn))
        self.assertEqual(without["COMPOSE_FILE"], "docker-compose.yml")
        self.assertEqual(without["WIREGUARD_PRIVATE_KEY"], KEY)

    def test_separate_folders_add_their_file(self):
        layout = folders.layout("manual", ["/mnt/a/x", "/mnt/b/y", "/mnt/c/z"], False, "", "/p")
        self.assertIn("docker-compose.folders.yml", self.render(layout=layout))
        self.assertNotIn("docker-compose.folders.yml", self.render())

    def test_temporary_folder(self):
        conf = stack.qbittorrent_conf("alex", "Pop corn $1", 8080, 6881, LAYOUT)
        self.assertIn("Session\\TempPath=/data/torrents/incomplete\n", conf)
        self.assertIn("Session\\TempPathEnabled=true\n", conf)

    def test_own_lines_are_kept(self):
        self.assertIn("GRAFANA_PORT='3001'", self.render(current={"GRAFANA_PORT": "3001"}))

    def test_qbittorrent_hash(self):
        # salt and key, 16 and 64 bytes, in base64
        self.assertRegex(
            stack.qbittorrent_hash("x"),
            r"^@ByteArray\([A-Za-z0-9+/]{22}==:[A-Za-z0-9+/]{86}==\)$",
        )


class Client:
    def ask(self, method, path, headers=None, body=None):
        connection = http.client.HTTPConnection(self.host, timeout=5)
        connection.request(method, path, body, headers or {})
        response = connection.getresponse()
        text = response.read()
        connection.close()
        return response, text


class Doors(Client, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        server.RUN = cls.folder.name
        server.write("host.env", "\n".join(f"{k}='{v}'" for k, v in HOST.items()))
        server.Handler.assistant = server.Assistant()
        server.Handler.link_token, server.Handler.cli_token = "link", "cli"
        cls.httpd = pages.Server(("127.0.0.1", 0), server.Handler)
        cls.host = f"127.0.0.1:{cls.httpd.server_port}"
        server.Handler.allowed_hosts = {cls.host}
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.folder.cleanup()

    def test_doors(self):
        cli = {"Authorization": "Bearer cli", "Content-Type": "application/json"}
        self.assertEqual(self.ask("GET", "/api/state")[0].status, 403)
        self.assertEqual(self.ask("GET", "/api/state", {"Authorization": "Bearer "})[0].status, 403)
        self.assertEqual(self.ask("GET", "/?token=wrong")[0].status, 403)
        self.assertEqual(self.ask("GET", "/", {**cli, "Host": "evil.example"})[0].status, 403)
        self.assertEqual(
            self.ask("POST", "/api/install", {**cli, "Origin": "http://evil.example"}, "{}")[0].status, 403
        )
        self.assertEqual(self.ask("GET", "/..%2fserver.py", cli)[0].status, 404)
        self.assertEqual(self.ask("GET", "/../server.py", cli)[0].status, 404)
        # The link works once, then only for the browser that opened it.
        opened, _ = self.ask("GET", "/?token=link")
        self.assertEqual(opened.status, 303)
        cookie = opened.getheader("Set-Cookie")
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        self.assertEqual(self.ask("GET", "/?token=link")[0].status, 403)
        state, text = self.ask("GET", "/api/state", {"Cookie": cookie.split(";")[0]})
        self.assertEqual(state.status, 200)
        self.assertEqual(json.loads(text)["phase"], "questions")
        self.assertEqual(self.ask("POST", "/api/install", cli, json.dumps({**GOOD, "username": "x"}))[0].status, 422)


class JellyfinName(unittest.TestCase):
    def named(self, name, lang):
        """The name after the installation, and how many times it was written."""
        server, written = {"ServerName": name, "Other": 1}, []

        def api(method, path, data=None):
            self.assertEqual(path, "/System/Configuration")
            if method == "POST":
                written.append(data)
                server.update(data)
            return dict(server)

        one = object.__new__(stack.Stack)
        one.jellyfin, one.lang = api, lang
        one.name_jellyfin()
        self.assertEqual(server["Other"], 1, "the other settings stay")
        return server["ServerName"], len(written)

    def test_no_name_or_the_id_of_the_container(self):
        for name in ("", None, " ", "a84b5be29488"):
            self.assertEqual(self.named(name, "fr"), ("Médiathèque", 1))
            self.assertEqual(self.named(name, "en"), ("Media library", 1))

    def test_a_chosen_name_stays(self):
        for name in ("Chez Alex", "a84b5be2948", "A84B5BE29488", "a84b5be29488 2", "Médiathèque", "Media library"):
            for lang in ("fr", "en"):
                self.assertEqual(self.named(name, lang), (name, 0))


class FakeDoor(dashboard.Door):
    """Answers instead of Jellyfin."""

    def check(self, username, password):
        if password != "right":
            return "refused"
        return "ok" if username == "alex" else "not_admin"


class Dashboard(Client, unittest.TestCase):
    SECRET = "s3cr3t" * 5

    def setUp(self):
        for name in dashboard.KEYS:
            os.environ[f"{name.upper()}_API_KEY"] = self.SECRET
        dashboard.Handler.door = FakeDoor()
        self.httpd = pages.Server(("127.0.0.1", 0), dashboard.Handler)
        self.host = f"127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def login(self, username="alex", password="right", **headers):
        headers = {"Content-Type": "application/json", **headers}
        return self.ask("POST", "/api/login", headers, json.dumps({"username": username, "password": password}))

    def test_keys_need_a_login(self):
        refused, text = self.ask("GET", "/api/sheet")
        self.assertEqual(refused.status, 401)
        for path in ("/", "/api/state", "/dashboard.js"):
            response, text = self.ask("GET", path)
            self.assertEqual(response.status, 200)
            self.assertNotIn(self.SECRET, text.decode())
        opened, _ = self.login()
        self.assertEqual(opened.status, 200)
        cookie = opened.getheader("Set-Cookie")
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        mine = {"Cookie": cookie.split(";")[0]}
        sheet, text = self.ask("GET", "/api/sheet", mine)
        self.assertEqual(json.loads(text)["keys"]["radarr"], self.SECRET)
        self.assertEqual(sheet.getheader("Cache-Control"), "no-store")
        self.assertIn("default-src 'none'", sheet.getheader("Content-Security-Policy"))
        self.ask("POST", "/api/logout", {**mine, "Content-Type": "application/json"}, "{}")
        self.assertEqual(self.ask("GET", "/api/sheet", mine)[0].status, 401)

    def test_refusals(self):
        self.assertEqual(self.login(password="wrong")[0].status, 401)
        self.assertEqual(self.login(username="guest")[0].status, 403)
        self.assertIsNone(self.login(username="guest")[0].getheader("Set-Cookie"))
        self.assertEqual(self.login(Host="evil.example")[0].status, 403)
        self.assertEqual(self.login(Origin="http://evil.example")[0].status, 403)
        self.assertEqual(self.ask("GET", "/api/state", {"Host": "evil.example"})[0].status, 403)
        self.assertEqual(self.ask("POST", "/api/login", {}, "{}")[0].status, 415)
        self.assertEqual(self.ask("GET", "/../dashboard.py")[0].status, 404)

    def test_tries_are_limited(self):
        for _ in range(dashboard.TRIES_EACH):
            self.assertEqual(self.login(password="wrong")[0].status, 401)
        blocked, text = self.login()  # even the right one has to wait
        self.assertEqual(blocked.status, 429)
        self.assertGreater(json.loads(text)["seconds"], 0)

    def test_hosts(self):
        for host in ("192.0.2.4:8090", "localhost", "[::1]:8090", "media.local:8090"):
            self.assertTrue(dashboard.host_allowed(host), host)
        for host in ("", "evil.example", "local", "a b", "192.0.2.4.evil.example:8090"):
            self.assertFalse(dashboard.host_allowed(host), host)


class Guides(unittest.TestCase):
    def test_links_lead_somewhere(self):
        with open(os.path.join(pages.WEB, "guides.js"), encoding="utf-8") as handle:
            text = handle.read()
        known = set(re.findall(r'^    id: "([a-z]+)"', text, re.M)) | {"sheet", "upkeep", "tools"}
        self.assertEqual(len(known), 16)
        self.assertLessEqual(set(re.findall(r"\]\(#([a-z]+)\)", text)), known)
        self.assertLessEqual(set(re.findall(r"(?<!\$)\{([a-z]+)\}", text)), set(dashboard.APPS))

    def test_pictures(self):
        def text(name):
            with open(os.path.join(pages.WEB, name), encoding="utf-8") as handle:
                return handle.read()
        shots = json.loads(text("shots.js").split("const SHOTS = ", 1)[1].rstrip().rstrip(";"))
        with open(os.path.join(pages.WEB, "..", "guide.py"), encoding="utf-8") as handle:
            lessons = set(re.findall(r'shot="([a-z-]+)"', handle.read()))
        used = set(re.findall(r'shot: "([a-z-]+)"', text("guides.js"))) | lessons
        self.assertEqual(used, set(shots), "every picture is used, every name exists")
        files = set()
        for one in shots.values():
            self.assertRegex(one["app"], r"^[A-Za-z]+ \d")
            for lang in ("fr", "en"):
                self.assertTrue(one[lang]["alt"] and one[lang]["legend"] and one[lang]["width"] and one[lang]["height"])
                files.add(one[lang]["file"])
        there = {name for name in os.listdir(pages.WEB) if name.endswith(".webp")}
        self.assertEqual(files, there)
        self.assertLess(sum(os.path.getsize(os.path.join(pages.WEB, name)) for name in there), 4_000_000)


if __name__ == "__main__":
    unittest.main()
