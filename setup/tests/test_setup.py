"""Fast checks of the assistant, without Docker.

Run with: python3 -m unittest discover -s setup/tests
"""

import http.client
import json
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import server  # noqa: E402
import stack  # noqa: E402

KEY = "A" * 43 + "="
GOOD = {
    "lang": "fr", "audio": "french", "quality": "1080p", "data_dir": "/srv/media",
    "username": "alex", "password": "Pop corn $1", "vpn": False,
}
HOST = {f"{name.upper()}_PORT": str(port) for name, port in server.PORTS.items()}
HOST.update(PUID="1000", PGID="1000", TZ="Etc/UTC", GPU="0")
KEYS = {name: "k" * 32 for name in server.KEYS}


class Validation(unittest.TestCase):
    def refused(self, field, **changes):
        with self.assertRaises(server.Invalid) as caught:
            server.validate({**GOOD, **changes})
        self.assertEqual(caught.exception.field, field)

    def test_good_answers(self):
        self.assertEqual(server.validate(GOOD)["data_dir"], "/srv/media")

    def test_paths(self):
        for path in ("", "/", "data", "/a:b", "/a'b", "/a$HOME", "/a\nb", "/a/../etc", "/a`id`"):
            self.refused("data_dir", data_dir=path)
        self.assertEqual(server.validate_path("/mnt/My films/"), "/mnt/My films")

    def test_account(self):
        self.refused("username", username="é")
        self.refused("username", username="a'; id")
        self.refused("password", password="short")
        self.refused("password", password="mot de passé")

    def test_vpn_key(self):
        self.refused("vpn_key", vpn=True, vpn_key="nope")
        whole_file = f"[Interface]\nPrivateKey = {KEY}\nAddress = 10.2.0.2/32\n"
        self.assertEqual(server.validate({**GOOD, "vpn": True, "vpn_key": whole_file})["vpn_key"], KEY)
        self.assertEqual(server.validate({**GOOD, "vpn": True, "vpn_key": ""}, KEY)["vpn_key"], KEY)
        self.refused("vpn_country", vpn=True, vpn_key=KEY, vpn_country="Nowhere'")


class Settings(unittest.TestCase):
    def render(self, current=None, **changes):
        answers = server.validate({**GOOD, **changes})
        return server.render_env(answers, HOST, KEYS, current or {})

    def test_password_is_not_saved(self):
        self.assertNotIn(GOOD["password"], self.render())
        self.assertNotIn(GOOD["password"], stack.qbittorrent_conf("alex", GOOD["password"], 8080, 6881))

    def test_vpn_adds_its_file(self):
        self.assertNotIn("vpn.yml", self.render())
        with_vpn = server.parse_env(self.render(vpn=True, vpn_key=KEY))
        self.assertEqual(with_vpn["COMPOSE_FILE"], "docker-compose.yml:docker-compose.vpn.yml")
        without = server.parse_env(self.render(current=with_vpn))
        self.assertEqual(without["COMPOSE_FILE"], "docker-compose.yml")
        self.assertEqual(without["WIREGUARD_PRIVATE_KEY"], KEY)

    def test_own_lines_are_kept(self):
        self.assertIn("GRAFANA_PORT='3001'", self.render(current={"GRAFANA_PORT": "3001"}))

    def test_qbittorrent_hash(self):
        # salt and key, 16 and 64 bytes, in base64
        self.assertRegex(
            stack.qbittorrent_hash("x"),
            r"^@ByteArray\([A-Za-z0-9+/]{22}==:[A-Za-z0-9+/]{86}==\)$",
        )


class Doors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        server.RUN = cls.folder.name
        server.write("host.env", "\n".join(f"{k}='{v}'" for k, v in HOST.items()))
        server.Handler.assistant = server.Assistant()
        server.Handler.link_token, server.Handler.cli_token = "link", "cli"
        cls.httpd = server.Server(("127.0.0.1", 0), server.Handler)
        cls.host = f"127.0.0.1:{cls.httpd.server_port}"
        server.Handler.allowed_hosts = {cls.host}
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.folder.cleanup()

    def ask(self, method, path, headers=None, body=None):
        connection = http.client.HTTPConnection(self.host, timeout=5)
        connection.request(method, path, body, headers or {})
        response = connection.getresponse()
        text = response.read()
        connection.close()
        return response, text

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


if __name__ == "__main__":
    unittest.main()
