"""Domain name and HTTPS: names, keys and the four DNS providers, with pretend
answers. No network and no Docker. The whole path runs in tests/https."""

import json
import os
import re
import stat
import sys
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(HERE, ".."), HERE]
import dashboard  # noqa: E402
import dns  # noqa: E402
import https  # noqa: E402
import jobs  # noqa: E402
import keeper  # noqa: E402
import lessons  # noqa: E402
import store  # noqa: E402
import test_keeper as base  # noqa: E402
from stack import StepError  # noqa: E402

TOKEN = "not-a-real-token-not-a-real-token"
HOME = "192.168.7.20"


def project_file(*parts):
    with open(os.path.join(PROJECT, *parts), encoding="utf-8") as handle:
        return handle.read()


class Sandbox(base.Folder):
    def setUp(self):
        super().setUp()
        for name, path in (("FOLDER", f"{self.root}/terraform"), ("KEYS", store.place("secrets", "dns")),
                           ("NEW", store.place("secrets", "dns.new")), ("OLD", store.place("secrets", "dns.old"))):
            patch = mock.patch.object(https, name, path)
            patch.start()
            self.addCleanup(patch.stop)


class Names(unittest.TestCase):
    def test_what_people_type(self):
        self.assertEqual(dns.domain("duckdns", " https://MyHome.duckdns.org/ "), "myhome.duckdns.org")
        self.assertEqual(dns.domain("duckdns", "myhome"), "myhome.duckdns.org")
        self.assertEqual(dns.domain("ovh", "home.example.com."), "home.example.com")
        for provider, typed in (("duckdns", "a.b.duckdns.org"), ("duckdns", "example.com"), ("ovh", "example"), ("ovh", ""), ("ovh", "a b.com"),
                                ("ovh", "x`||`.com"), ("gandi", "-a.com"), ("gandi", "a.duckdns.org"), ("other", "a.com"), ("ovh", "a..com"), ("ovh", "a.com\nb")):
            with self.assertRaises(StepError, msg=typed):
                dns.domain(provider, typed)

    def test_the_same_ports_as_the_dashboard(self):
        self.assertEqual({name: port for name, (port, _) in dashboard.APPS.items()}, https.PORTS)

    def test_only_the_apps_that_are_there(self):
        env = {"SETUP_LANG": "fr", "COMPOSE_PROFILES": "bazarr,music"}
        names = https.names(env, "myhome.duckdns.org")
        self.assertEqual(names["dashboard"], "accueil.myhome.duckdns.org")
        self.assertIn("lidarr", names)
        self.assertNotIn("grafana", names)
        self.assertNotIn("lire", names)
        self.assertIn("grafana", https.names({**env, "COMPOSE_FILE": "docker-compose.yml:docker-compose.monitoring.yml"}, "x.com"))
        text = https.apps_file({**env, "QBITTORRENT_PORT": "8181"}, "myhome.duckdns.org")
        self.assertIn("Host(`lidarr.myhome.duckdns.org`)", text)
        self.assertIn("url: http://qbittorrent:8181", text)
        self.assertIn("url: http://dashboard:8000", text)

    def test_only_an_address_of_the_house(self):
        self.assertTrue(https.private(HOME))
        for address in ("", "127.0.0.1", "8.8.8.8", "fe80::1", "myhome"):
            self.assertFalse(https.private(address), address)


class Keys(Sandbox):
    def test_one_closed_file_per_key(self):
        options = https.accept({"provider": "duckdns", "domain": "myhome", "secrets": {"token": f" {TOKEN}\n"}})
        self.assertEqual(options, {"provider": "duckdns", "domain": "myhome.duckdns.org"})
        path = os.path.join(https.NEW, "DUCKDNS_TOKEN")
        with open(path, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), TOKEN)
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(https.NEW).st_mode), 0o700)
        self.assertEqual(https.clean(f"GET /update?token={TOKEN}"), "GET /update?token=***")

    def test_a_missing_key_stores_nothing(self):
        for given in (None, {}, {"key": "a" * 16, "secret": "b" * 32}, {"key": "a" * 16, "secret": "b" * 32, "consumer": "two words here"}):
            with self.assertRaises(StepError):
                https.accept({"provider": "ovh", "domain": "example.com", "secrets": given})
        self.assertFalse(os.path.exists(https.NEW))

    def test_the_keeper_never_hands_a_key_to_a_job(self):
        started = []
        with mock.patch.object(jobs, "launch", lambda engine, action, options: started.append((action, options))):
            keeper.Keeper(engine=mock.Mock(), now=time.time).answer(
                {"what": "job", "action": "https", "provider": "duckdns", "domain": "myhome", "secrets": {"token": TOKEN}, "prepare": True})
        self.assertEqual(started, [("https", {"provider": "duckdns", "domain": "myhome.duckdns.org"})])
        for folder, _, files in os.walk(store.STATE):
            for name in files:
                with open(os.path.join(folder, name), encoding="utf-8") as handle:
                    self.assertEqual(TOKEN in handle.read(), folder == https.NEW, name)

    def test_new_keys_wait_for_the_old_ones(self):
        https.keep({"DUCKDNS_TOKEN": "old-old-old"}, https.KEYS)
        https.keep({"DUCKDNS_TOKEN": TOKEN})
        https.promote()
        self.assertEqual(https.read_keys("duckdns"), {"DUCKDNS_TOKEN": TOKEN})
        self.assertTrue(os.path.isdir(https.OLD))
        https.promote()  # after a power cut: nothing more to do
        self.assertEqual(https.read_keys("duckdns"), {"DUCKDNS_TOKEN": TOKEN})


class Refused(Sandbox):
    """Nothing of yours is lost, whatever stops us."""

    YOURS = 'domain = "lab.local"\nacme_email = "me@lab.local"\n'

    def setUp(self):
        super().setUp()
        os.makedirs(os.path.join(https.FOLDER, ".terraform"))
        self.values = os.path.join(https.FOLDER, "terraform.tfvars")
        with open(self.values, "w", encoding="utf-8") as handle:
            handle.write(self.YOURS)
        https.keep({"DUCKDNS_TOKEN": TOKEN})

    def job(self, address=HOME, container=None, taken=()):
        job = mock.Mock(options={"provider": "duckdns", "domain": "myhome"}, memo={}, env={"LAN_IP": address})
        job.note = lambda stage, **more: job.memo.update(more)
        job.engine.container.return_value = container
        job.engine.json.return_value = [{"Names": ["/other"], "Ports": [{"PublicPort": port}]} for port in taken]
        return job

    def left(self):
        with open(self.values, encoding="utf-8") as handle:
            return handle.read()

    def test_a_refusal_only_drops_the_new_keys(self):
        stranger = {"Config": {"Labels": {}, "Image": "traefik:v3.1"}, "State": {"Running": True}}
        for case in ({"address": ""}, {"container": stranger}, {"taken": (443,)}, {"state": True}):
            with self.subTest(case=str(case)):
                https.keep({"DUCKDNS_TOKEN": TOKEN})
                old = os.path.join(https.FOLDER, "terraform.tfstate")
                if case.pop("state", False):
                    with open(old, "w", encoding="utf-8") as handle:
                        handle.write("{}")
                job = self.job(**case)
                with self.assertRaises(StepError) as caught:
                    https.add(job)
                self.assertIn("Rien n'a été changé", caught.exception.fr)
                self.assertEqual(self.left(), self.YOURS)
                self.assertTrue(os.path.isdir(os.path.join(https.FOLDER, ".terraform")))
                self.assertFalse(os.path.isdir(https.NEW))
                self.assertFalse(os.path.isdir(https.KEYS))
                job.engine.remove.assert_not_called()

    def test_a_refusal_keeps_what_was_prepared(self):
        https.keep({"DUCKDNS_TOKEN": "older-older"}, https.KEYS)
        store.save("private/https.json", {"provider": "duckdns", "domain": "myhome.duckdns.org"})
        with self.assertRaises(StepError):
            https.add(self.job(taken=(443,)))
        self.assertEqual(https.read_keys("duckdns"), {"DUCKDNS_TOKEN": "older-older"})

    def test_your_values_wait_aside_then_come_back(self):
        job = self.job()
        job.options["prepare"] = True
        https.add(job)
        self.assertTrue(self.left().startswith(https.MARK))
        aside = os.path.join(https.FOLDER, "before-https.tfvars")
        with open(aside, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), self.YOURS)
        self.assertIn("before-https.tfvars", job.close.call_args[0][1]["fr"])
        with mock.patch.object(dns.DuckDNS, "forget"):
            https.take_away(job, store.load("private/https.json"))
        self.assertEqual(self.left(), self.YOURS)
        self.assertFalse(os.path.exists(aside))

    def test_a_failure_after_the_first_change_brings_them_back(self):
        with mock.patch.object(https, "point", return_value=False), \
                mock.patch.object(https, "apply", side_effect=StepError("non", "no")):
            with self.assertRaises(StepError):
                https.add(self.job())
        self.assertEqual(self.left(), self.YOURS)
        self.assertFalse(os.path.isdir(https.KEYS))


class Provider(unittest.TestCase):
    """A pretend list of lines, asked like the real services."""

    def play(self, answer):
        self.asked = []

        def ask(method, address, headers=None, body=None):
            self.asked.append((method, address, body))
            self.headers = headers
            return answer(method, address, body)
        patch = mock.patch.object(dns, "ask", ask)
        patch.start()
        self.addCleanup(patch.stop)

    def test_zones(self):
        self.assertEqual(dns.zones("home.example.co.uk"), ["home.example.co.uk", "example.co.uk", "co.uk"])

    def test_duckdns(self):
        said = ["OK"]
        self.play(lambda *_: (200, said[0]))
        service = dns.DuckDNS({"DUCKDNS_TOKEN": TOKEN})
        line = service.point("myhome.duckdns.org", HOME, None)
        self.assertIn("domains=myhome&", self.asked[0][1])
        self.assertIn(f"ip={HOME}", self.asked[0][1])
        service.forget("myhome.duckdns.org", line)
        self.assertIn("clear=true", self.asked[1][1])
        said[0] = "KO"
        with self.assertRaises(StepError) as refused:
            service.point("myhome.duckdns.org", HOME, None)
        self.assertNotIn(TOKEN, str(refused.exception) + refused.exception.fr + refused.exception.detail)

    def cloudflare(self, lines):
        def answer(method, address, body):
            if "/zones?" in address:
                return 200, {"success": True, "result": [{"id": "z1"}] if address.endswith("name=example.com") else []}
            if method == "GET":
                return 200, {"success": True, "result": [one for one in lines if f"name=%2A.home.example.com" in address]}
            if method == "POST":
                lines.append({"id": "new", "type": body["type"], "content": body["content"]})
                return 200, {"success": True, "result": {"id": "new"}}
            lines[:] = [one for one in lines if not address.endswith(one["id"])]
            return 200, {"success": True, "result": {}}
        self.play(answer)
        return dns.Cloudflare({"CF_DNS_API_TOKEN": TOKEN})

    def test_cloudflare(self):
        lines = []
        service = self.cloudflare(lines)
        mine = service.point("home.example.com", HOME, None)
        self.assertEqual(mine, {"zone": "example.com", "first": "*.home", "id": "new"})
        self.assertIs(self.asked[-1][2]["proxied"], False)
        self.assertEqual(service.point("home.example.com", HOME, mine), mine)  # nothing to do twice
        self.assertEqual(sum(one[0] == "POST" for one in self.asked), 1)
        service.point("home.example.com", "192.168.7.21", mine)  # this computer has moved
        self.assertEqual([one["content"] for one in lines], ["192.168.7.21"])
        service.forget("home.example.com", mine)
        self.assertEqual(lines, [])

    def test_someone_elses_line_is_left_alone(self):
        for kind, value in (("A", "203.0.113.4"), ("CNAME", "other.example.com"), ("AAAA", "2001:db8::1")):
            lines = [{"id": "x", "type": kind, "content": value}]
            service = self.cloudflare(lines)
            with self.assertRaises(StepError) as error:
                service.point("home.example.com", HOME, None)
            self.assertIn(value, error.exception.fr)
            self.assertEqual(len(lines), 1)
        lines = [{"id": "x", "type": "A", "content": HOME}]
        self.assertEqual(self.cloudflare(lines).point("home.example.com", HOME, None), {})  # right, but not ours to delete

    def test_unknown_domain_and_refused_key(self):
        self.play(lambda *_: (200, {"success": True, "result": []}))
        with self.assertRaises(StepError):
            dns.Cloudflare({"CF_DNS_API_TOKEN": TOKEN}).point("example.com", HOME, None)
        for name, keys, code in (("cloudflare", {"CF_DNS_API_TOKEN": TOKEN}, 403), ("cloudflare", {"CF_DNS_API_TOKEN": TOKEN}, 400),
                                 ("gandi", {"GANDIV5_PERSONAL_ACCESS_TOKEN": TOKEN}, 401), ("ovh", dict.fromkeys(dns.KEYS["ovh"].values(), TOKEN), 403)):
            self.play(lambda *_, code=code: (code, {"message": "This credential does not exist"}))
            with self.assertRaises(StepError) as error:
                dns.PROVIDERS[name](keys).point("example.com", HOME, None)
            self.assertIn("refuse", error.exception.fr)

    def test_gandi(self):
        lines = {}

        def answer(method, address, body):
            path = address.split("/domains/")[1]
            if path.split("/")[0] != "example.com":
                return 404, {}
            if "/records/" not in path:
                return 200, {"fqdn": "example.com"}
            if method == "GET":
                return 200, list(lines.values())
            if method == "POST":
                lines["A"] = body
                return 201, {}
            lines.pop(path.rsplit("/", 1)[1])
            return 204, None
        self.play(answer)
        service = dns.Gandi({"GANDIV5_PERSONAL_ACCESS_TOKEN": TOKEN})
        mine = service.point("home.example.com", HOME, None)
        self.assertEqual(self.headers["Authorization"], f"Bearer {TOKEN}")
        self.assertIn("/example.com/records/*.home", self.asked[-1][1])
        self.assertEqual(mine["id"], f"A {HOME}")
        service.point("home.example.com", HOME, mine)
        service.forget("home.example.com", mine)
        self.assertEqual(lines, {})

    def test_ovh(self):
        lines = {}

        def answer(method, address, body):
            path = address.split("/1.0")[1]
            if path == "/auth/time":
                return 200, int(time.time()) + 120
            if not path.startswith("/domain/zone/example.com"):
                return 404, {}
            if method == "POST" and body:
                lines[7] = {**body, "id": 7}
                return 200, lines[7]
            if method == "DELETE":
                del lines[int(path.rsplit("/", 1)[1])]
            if "?" in path:
                return 200, list(lines)
            return 200, lines.get(7) if path.endswith("/7") else {}
        self.play(answer)
        service = dns.OVH(dict(zip(dns.KEYS["ovh"].values(), ("key", "secret", "consumer"))))
        mine = service.point("example.com", HOME, None)
        self.assertEqual(mine, {"zone": "example.com", "first": "*", "id": 7})
        self.assertAlmostEqual(int(self.headers["X-Ovh-Timestamp"]), time.time() + 120, delta=3)  # their clock
        self.assertRegex(self.headers["X-Ovh-Signature"], r"^\$1\$[0-9a-f]{40}$")
        self.assertTrue(self.asked[-1][1].endswith("/refresh"))
        service.forget("example.com", mine)
        self.assertEqual(lines, {})
        self.play(lambda *_: (403, {"message": "This call has not been granted"}))
        service.late = 0
        with self.assertRaises(dns.ByHand):
            service.point("example.com", HOME, None)


class Certificate(Sandbox):
    def engine(self, logs, began="2026-12-29T10:00:00.1Z"):
        engine = mock.Mock()
        engine.logs.return_value = logs
        engine.container.return_value = {"State": {"StartedAt": began}}
        return engine

    def test_what_went_wrong_is_said(self):
        line = "2026-12-29T10:00:05Z ERR Unable to obtain ACME certificate for domains error=\"{}\" providerName=home.acme"
        self.assertIsNone(https.refusal(self.engine("2026-12-29T10:00:05Z INF Register...")))
        for said, words in (("acme: error: 429 :: urn:ietf:params:acme:error:rateLimited", "trop de demandes"),
                            ("duckdns: request to change TXT record for DuckDNS returned the following result (KO)", "refusé la clé"),
                            ("[status code: 401] 10000: Authentication error", "refusé la clé"),
                            ("propagation: time limit exceeded", "la preuve"), ("dial tcp: lookup acme: no such host", "Internet"), ("something new", "pas donné")):
            engine = self.engine(line.format(said))
            self.assertIn(words, https.refusal(engine).fr, said)
        self.assertEqual(engine.logs.call_args.kwargs["since"], 1798538400)  # not those of an earlier try

    def test_it_is_seen_on_the_disk(self):
        self.assertFalse(https.arrived("example.com"))
        https.write(store.place("certificates", "acme.json"), json.dumps({"home": {"Account": {}, "Certificates": None}}))
        self.assertFalse(https.arrived("example.com"))
        https.write(store.place("certificates", "acme.json"), json.dumps({"home": {"Certificates": [{"domain": {"main": "*.example.com"}}]}}))
        self.assertTrue(https.arrived("example.com"))

    def test_why_a_name_does_not_lead_here(self):
        found = lambda address: [(2, 1, 6, "", (address, 443))]
        with mock.patch.object(https.socket, "getaddrinfo", return_value=found(HOME)), mock.patch.object(https, "end_of", return_value=1):
            self.assertIsNone(https.there("home.example.com", HOME))
        with mock.patch.object(https.socket, "getaddrinfo", return_value=found(HOME)), mock.patch.object(https, "end_of", side_effect=OSError):
            self.assertEqual(https.there("home.example.com", HOME), "closed")
        with mock.patch.object(https.socket, "getaddrinfo", side_effect=OSError):
            with mock.patch.object(dns, "seen", return_value=[HOME]):
                self.assertEqual(https.there("home.example.com", HOME), "router")
            with mock.patch.object(dns, "seen", return_value=[]):
                self.assertEqual(https.there("home.example.com", HOME), "record")

    def test_nothing_without_a_name(self):
        https.write_names({})
        https.look(None)
        https.refresh(None)
        self.assertEqual(https.warning(), {})
        self.assertFalse(os.path.exists(store.place("traefik")))

    def test_a_warning_before_the_end(self):
        shown = {"state": "on", "domain": "example.com", "home": "home.example.com", "until": time.time() + 60 * 86400, "names": {}}
        store.save("shown/https.json", shown)
        self.assertEqual(https.warning(), {})
        store.save("shown/https.json", {**shown, "until": time.time() + 10.5 * 86400})
        self.assertIn("10 jours", https.warning()["https"]["fr"])

    def test_the_page_opens_by_its_name(self):
        self.assertFalse(dashboard.host_allowed("home.example.com"))
        store.save("shown/https.json", {"home": "home.example.com", "until": 0, "domain": "example.com", "names": {}})
        self.assertTrue(dashboard.host_allowed("home.example.com"))
        self.assertFalse(dashboard.host_allowed("other.example.com"))


class Files(unittest.TestCase):
    def test_one_version_of_terraform(self):
        self.assertIn(f"IMAGE={https.TERRAFORM}\n", project_file("scripts", "terraform.sh"))

    def test_no_secret_reaches_terraform(self):
        text = https.values_file({"TZ": "Europe/Paris"}, {"provider": "ovh", "domain": "example.com"}, False)
        self.assertRegex(text, r"redirect_http += false")
        self.assertIn('"OVH_CONSUMER_KEY"', text)
        declared = set(re.findall(r'^variable "(\w+)"', project_file("terraform", "variables.tf"), re.M))
        self.assertLessEqual(set(re.findall(r"^(\w+) +=", text, re.M)), declared)
        self.assertEqual({name for name in declared if re.search("token|password|email|key", name)}, set())
        self.assertNotIn("docker.sock", project_file("terraform", "main.tf"))

    def test_every_step_can_be_checked(self):
        self.assertEqual(list(lessons.STEPS["https"]), ["token", "name", "plan", "apply"])


if __name__ == "__main__":
    unittest.main()
