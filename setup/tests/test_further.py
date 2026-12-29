"""Go further: checkup and monitoring, with a pretend Docker. No network."""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(HERE, ".."), HERE]
import checkup  # noqa: E402
import further  # noqa: E402
import jobs  # noqa: E402
import monitoring  # noqa: E402
import probe  # noqa: E402
import server  # noqa: E402
import store  # noqa: E402
from engine import EngineError, split  # noqa: E402
from stack import StepError  # noqa: E402
import test_keeper as base  # noqa: E402


def project_file(*parts):
    with open(os.path.join(PROJECT, *parts), encoding="utf-8") as handle:
        return handle.read()


class Probe(unittest.TestCase):
    """What the settings of a computer mean, on copies of real files."""

    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        patch = mock.patch.object(probe, "LOOK", box.name)
        patch.start()
        self.addCleanup(patch.stop)

    def write(self, path, text=""):
        path = probe.under(path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def test_the_first_ssh_line_wins(self):
        # Ubuntu on a rented server: cloud-init turns passwords on again.
        self.write("/etc/ssh/sshd_config", "Include /etc/ssh/sshd_config.d/*.conf\nPasswordAuthentication no\nPermitRootLogin no # mine\n")
        self.write("/etc/ssh/sshd_config.d/50-cloud-init.conf", "PasswordAuthentication yes\n")
        found = probe.ssh()
        self.assertEqual((found["passwordauthentication"], found["permitrootlogin"]), ("yes", "no"))
        self.write("/etc/ssh/sshd_config.d/00-first.conf", "PasswordAuthentication=no\nChallengeResponseAuthentication no\n")
        found = probe.ssh()
        self.assertEqual((found["passwordauthentication"], found["kbdinteractiveauthentication"]), ("no", "no"))

    def test_ssh_for_some_people_only(self):
        self.write("/etc/ssh/sshd_config", "Match User backup\n  PasswordAuthentication no\n")
        self.assertEqual(probe.ssh()["passwordauthentication"], "yes")

    def test_a_password_for_some_people(self):
        self.write("/etc/ssh/sshd_config", "PasswordAuthentication no\nMatch User scanner\n\tPasswordAuthentication yes\nMatch Address 192.0.2.0/24\n  PasswordAuthentication no\n")
        self.write("/etc/ssh/sshd_config.d/20-old.conf", "Match Group family\nKbdInteractiveAuthentication = yes\nPasswordAuthentication yes\n")
        self.write("/etc/ssh/sshd_config.d/20-old.conf.bak", "Match all\nPasswordAuthentication yes\n")
        found = probe.ssh()
        self.assertEqual((found["passwordauthentication"], found["exceptions"]), ("no", 2))

    def test_no_ssh_and_not_started(self):
        self.assertEqual(probe.ssh(), {"there": False})
        self.write("/etc/ssh/sshd_config")
        self.assertFalse(probe.ssh()["starts"])
        self.write("/etc/systemd/system/multi-user.target.wants/ssh.service")
        self.assertTrue(probe.ssh()["starts"])

    @unittest.skipIf(os.geteuid() == 0, "root reads everything")
    def test_a_closed_file_is_said(self):
        self.write("/etc/ssh/sshd_config", "Include sshd_config.d/*.conf\n")
        os.chmod(self.write("/etc/ssh/sshd_config.d/50-cloud-init.conf"), 0)
        self.assertEqual(probe.ssh()["closed"], ["/etc/ssh/sshd_config.d/50-cloud-init.conf"])

    def test_firewall_and_fixes(self):
        self.assertEqual(probe.firewall(), {"ufw": None, "other": []})
        self.write("/etc/ufw/ufw.conf", "ENABLED=yes\n")
        self.assertTrue(probe.firewall()["ufw"])
        self.assertIsNone(probe.upgrades())
        self.write("/etc/apt/apt.conf.d/20auto-upgrades", 'APT::Periodic::Unattended-Upgrade "1";\n')
        self.assertFalse(probe.upgrades())  # turned on, but not installed
        self.write("/etc/apt/apt.conf.d/50unattended-upgrades")
        self.assertTrue(probe.upgrades())
        self.write("/etc/apt/apt.conf.d/99off", 'APT::Periodic::Unattended-Upgrade "0";\n')
        self.assertFalse(probe.upgrades())

    def test_docker_on_the_network(self):
        self.assertFalse(probe.docker_open())
        self.write("/etc/docker/daemon.json", '{"hosts": ["unix:///var/run/docker.sock", "tcp://0.0.0.0:2375"]}')
        self.assertTrue(probe.docker_open())
        self.write("/etc/docker/daemon.json", "{oops")
        self.assertIsNone(probe.docker_open())


SAFE = {
    "ssh": {"there": True, "starts": True, "closed": [], "passwordauthentication": "no", "kbdinteractiveauthentication": "no", "permitrootlogin": "no"},
    "firewall": {"ufw": True, "other": []}, "upgrades": True, "reboot": False, "docker_open": False,
}
ADMIN = {"ssh": None, "ufw": True, "docker_rules": True, "fixes": 0, "ports": []}


class Judging(unittest.TestCase):
    def judge(self, **more):
        facts = {"project": "/p", "settings": SAFE, "admin": ADMIN, "doors": {"radarr": True}, "env_mode": 0o600, "vpn": "on", "updates": 0,
                 "newer": {}, "backup": 1, "https": True, "flaws": {"radarr": []},
                 "containers": [{"name": "keeper", "socket": True, "privileged": False}], **more}
        return checkup.judge(facts)

    def titles(self, part="improve", **more):
        return [one["fr"] for one in self.judge(**more)[part]]

    def test_all_is_well(self):
        found = self.judge()
        self.assertEqual(found["improve"], [])
        self.assertEqual([one["fr"] for one in found["unknown"]], ["Les ports ouverts sur ta box"])

    def test_nothing_is_guessed(self):
        found = self.judge(admin=None)
        self.assertEqual(found["improve"], [])
        self.assertIn("Ce que le pare-feu fait de tes applications", [one["fr"] for one in found["unknown"]])
        closed = {**SAFE, "ssh": {**SAFE["ssh"], "closed": ["/etc/ssh/x"], "passwordauthentication": "yes"}}
        found = self.judge(settings=closed, admin=None)
        self.assertEqual(found["improve"], [])
        self.assertIn("Les réglages de SSH", [one["fr"] for one in found["unknown"]])

    def test_the_administrator_knows_better(self):
        opened = {"there": True, "passwordauthentication": "yes", "kbdinteractiveauthentication": "no", "permitrootlogin": "yes"}
        self.assertEqual(self.titles(admin={**ADMIN, "ssh": opened, "docker_rules": False, "fixes": 2, "ports": [{"name": "smbd", "port": 445}]}), [
            "SSH accepte les mots de passe", "2 correctifs de sécurité attendent", "SSH accepte le compte root",
            "Tes applications passent devant le pare-feu", "D'autres programmes sont ouverts au réseau : smbd (445)"])

    def test_an_exception_is_said(self):
        some = {**SAFE, "ssh": {**SAFE["ssh"], "exceptions": 1}}
        for admin in (None, {**ADMIN, "ssh": {"there": True, "passwordauthentication": "no", "kbdinteractiveauthentication": "no", "permitrootlogin": "no"}}):
            found = self.judge(settings=some, admin=admin)
            self.assertEqual([one["fr"] for one in found["improve"]], ["SSH accepte encore un mot de passe dans certains cas"])
            self.assertNotIn("SSH refuse les mots de passe", [one["fr"] for one in found["good"]])

    def test_rules_in_front_of_docker(self):
        found = self.judge(admin={**ADMIN, "docker_rules": "some"})
        self.assertEqual(found["improve"], [])
        self.assertIn("Si le pare-feu retient tes applications", [one["fr"] for one in found["unknown"]])
        self.assertIn("Le pare-feu retient aussi tes applications", [one["fr"] for one in self.judge()["good"]])

    def test_a_narrow_rule_is_not_a_firewall(self):
        with open(os.path.join(PROJECT, "install.sh"), encoding="utf-8") as file:
            source = file.read()
        function = re.search(r"^docker_held\(\) \{.*?^\}", source, re.M | re.S)[0]
        base = "-N DOCKER-USER\n"
        back = "-A DOCKER-USER -m conntrack --ctstate RELATED,ESTABLISHED -j RETURN\n"
        for rules, expected in (
            ("", "false"), ("-A DOCKER-USER -j RETURN\n", "false"),
            ("-A DOCKER-USER -i eth0 -j DROP\n", "true"),
            (back + "-A DOCKER-USER -s 192.0.2.0/24 -i eth0 -j RETURN\n-A DOCKER-USER -i eth0 -m comment --comment \"home only\" -j DROP\n", "true"),
            ("-A DOCKER-USER ! -s 192.0.2.0/24 -i eth0 -j REJECT --reject-with icmp-port-unreachable\n", "true"),
            ("-A DOCKER-USER -i eth0 -m conntrack --ctstate NEW -j DROP\n", "true"),
            ("-A DOCKER-USER -i gone0 -j DROP\n", '"some"'),
            ("-A DOCKER-USER -s 203.0.113.0/24 -i eth0 -j DROP\n", '"some"'),
            ("-A DOCKER-USER -i eth0 -p tcp -m tcp --dport 8096 -j DROP\n", '"some"'),
            ("-A DOCKER-USER -m conntrack --ctstate INVALID -j DROP\n", '"some"'),
            (back + "-A DOCKER-USER -s 192.168.0.0/16 -j RETURN\n-A DOCKER-USER -p tcp -m conntrack --ctorigdstport 6881 -j RETURN\n"
             "-A DOCKER-USER -m conntrack --ctstate DNAT -j DROP\n", "true"),  # the rules of --protect, read where they are called
            ("-A DOCKER-USER -j RETURN\n-A DOCKER-USER -i eth0 -j DROP\n", "false"),
        ):
            with self.subTest(rules):
                done = subprocess.run(["bash", "-c", function + '\ndocker_held "$1"', "-", "eth0\nlo"], input=base + rules, capture_output=True, text=True)
                self.assertEqual((done.stdout.strip(), done.stderr), (expected, ""))

    def test_keys_doors_and_power(self):
        self.assertEqual(self.titles(env_mode=0o644), ["D'autres comptes peuvent lire tes clés"])
        self.assertEqual(self.titles(doors={"radarr": False, "sonarr": True}), ["Radarr s'ouvre sans mot de passe"])
        self.assertIn("Sans réponse : Radarr", self.titles("unknown", doors={"radarr": None}))
        self.assertEqual(self.titles(containers=[{"name": "stranger", "socket": True, "privileged": True}]),
                         ["Un conteneur peut commander Docker : stranger", "Un conteneur a tous les pouvoirs : stranger"])

    def test_flaws_and_updates(self):
        self.assertEqual(self.titles(flaws={"radarr": ["CVE-1"], "sonarr": ["CVE-2"], "lire": ["CVE-3"]}, newer={"radarr": True, "sonarr": False}),
                         ["Faille grave connue : Radarr", "Faille grave connue : Lire", "Faille grave connue, sans mise à jour : Sonarr"])
        self.assertIn("Les failles connues de tes applications", self.titles("unknown", flaws=None))
        self.assertIn("Les mises à jour des applications", self.titles("unknown", updates=None))

    def test_the_image_is_pinned(self):
        self.assertRegex(checkup.SCANNER, r"@sha256:[0-9a-f]{64}$")
        self.assertEqual(split(checkup.SCANNER), (checkup.SCANNER, ""))

    def test_only_debian_and_ubuntu(self):
        self.assertTrue(checkup.supported("Ubuntu 24.04.3 LTS"))
        self.assertTrue(checkup.supported("Debian GNU/Linux 13 (trixie)"))
        self.assertFalse(checkup.supported("Docker Desktop"))


class Monitoring(base.Folder):
    def job(self, engine, **options):
        job = jobs.Job("monitoring", options, engine)
        job.journal = SimpleNamespace(step=lambda *a: None, close=lambda *a, **k: None)
        return job

    def test_its_file_comes_and_goes(self):
        env = {"COMPOSE_FILE": "docker-compose.yml:docker-compose.vpn.yml"}
        added = monitoring.files(env, True)
        self.assertEqual(added, "docker-compose.yml:docker-compose.vpn.yml:docker-compose.monitoring.yml")
        self.assertEqual(monitoring.files({"COMPOSE_FILE": added}, True), added)
        self.assertEqual(monitoring.files({"COMPOSE_FILE": added}, False), env["COMPOSE_FILE"])
        self.assertFalse(monitoring.is_on(env))
        self.assertFalse(monitoring.is_on({}))

    def test_the_installer_keeps_it(self):
        answers = {"vpn": False, "layout": {"SETUP_FOLDERS": "auto"}, "tools": [], "lang": "fr", "audio": "original", "quality": "1080p", "username": "alex"}
        host = {"PUID": "1", "PGID": "1", "TZ": "UTC", **{f"{name.upper()}_PORT": "1" for name in server.PORTS}}
        keys = dict.fromkeys((*server.KEYS, "bazarr"), "k")
        for before, wanted in (("docker-compose.yml:docker-compose.monitoring.yml", True), ("docker-compose.yml", False)):
            text = server.render_env(answers, host, keys, {"COMPOSE_FILE": before, "GRAFANA_PORT": "13000"})
            line = re.search(r"^COMPOSE_FILE='(.*)'$", text, re.M).group(1)
            self.assertEqual("docker-compose.monitoring.yml" in line, wanted)
            self.assertIn("GRAFANA_PORT='13000'", text)

    def test_a_stranger_is_left_alone(self):
        engine = base.PretendDocker(loki={"Config": {"Labels": {}}, "State": {}})
        with self.assertRaises(StepError) as caught:
            monitoring.add(self.job(engine))
        self.assertIn("loki", caught.exception.fr)
        self.assertNotIn("COMPOSE_FILE", self.read(".env"))
        engine.drop = lambda *a: None
        monitoring.take_away(self.job(engine), keep=False)
        self.assertIn("loki", engine.containers)

    def test_a_busy_port(self):
        tried = []

        def run(image, command, host, ports, timeout):
            tried.append(host["PortBindings"]["80/tcp"][0]["HostPort"])
            if len(tried) == 1:
                raise EngineError(500, "Bind for 0.0.0.0:3000 failed: port is already allocated")
            return 0, ""

        self.assertEqual(monitoring.free_port(SimpleNamespace(run=run), "python", 3000), 13000)
        self.assertEqual(tried, ["3000", "13000"])

    def test_measures(self):
        listed = [{"Id": "a", "Names": ["/radarr"], "State": "running"}, {"Id": "b", "Names": ["/sonarr"], "State": "exited"}]
        stats = {"memory_stats": {"usage": 350, "stats": {"inactive_file": 100, "active_file": 50}}, "cpu_stats": {"cpu_usage": {"total_usage": 2_500_000_000}}}
        os.makedirs(store.place("metrics"))
        monitoring.measure(SimpleNamespace(json=lambda how, path, **more: listed if path == "/containers/json" else stats))
        text = self.read("state/metrics/apps.prom")
        for line in ('arr_app_up{app="radarr"} 1', 'arr_app_up{app="sonarr"} 0', 'arr_app_memory_bytes{app="radarr"} 200', 'arr_app_cpu_seconds_total{app="radarr"} 2.500'):
            self.assertIn(line + "\n", text)
        self.assertNotIn('memory_bytes{app="sonarr"}', text)
        self.assertEqual(os.stat(store.place("metrics", "apps.prom")).st_mode & 0o777, 0o644)

    def test_a_secret_is_private(self):
        monitoring.prepare()
        monitoring.write_secret("grafana", "word")
        self.assertEqual(os.stat(store.place("secrets", "grafana")).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(store.place("secrets")).st_mode & 0o777, 0o700)

    def test_alerts_in_words(self):
        said = monitoring.spoken({"DiskFull": ["media"], "AppDown": ["radarr", "lire"], "MemoryFull": [""], "TooHot": None}, checkup.tools.spelled)
        self.assertEqual(said["DiskFull"]["fr"], "Disque rempli à plus de 90 % : Médias")
        self.assertEqual(said["AppDown"]["en"], "An app has been down for 5 minutes: Radarr, Lire")
        self.assertEqual(said["MemoryFull"]["en"], "Memory almost full for 10 minutes")
        self.assertNotIn("TooHot", said)

    def test_the_door_is_waited_for(self):
        now = int(time.time())
        store.save("shown/job.json", {"action": "monitoring", "state": "failed", "started": now})
        self.assertFalse(monitoring.opening())
        store.save("shown/door.json", {"password": "x", "when": now + 1})
        self.assertTrue(monitoring.opening())

    def test_what_the_page_gets(self):
        shown = further.shown("/home/alex/homelab-platform")
        self.assertEqual((shown["user"], shown["monitoring"]["state"], shown["system"]["supported"]), ("alex", "off", None))
        store.save("shown/monitoring.json", {"state": "on", "port": 3000, "account": True})
        store.save("shown/alerts.json", {"when": 1, "found": {"DiskFull": ["media"], "MemoryFull": [], "AppDown": [], "TooHot": None}})
        self.assertEqual([one["calm"] for one in further.shown("/p")["monitoring"]["alerts"]], [False, True, True, None])


class FurtherRequests(base.Planning):
    """The page may only choose words of a list."""

    test_nothing_is_on_but_the_check = test_a_missed_time_runs_once = test_deleting_needs_a_simulation = None
    test_waits_while_somebody_watches = test_only_known_words = test_the_project_goes_first = test_a_cut_job_goes_on_then_gives_up = None

    def test_the_administrator_part_never_comes_from_the_page(self):
        one = self.keeper()
        one.answer({"what": "job", "action": "checkup", "flaws": "yes", "admin": {"ufw": True}})
        one.answer({"what": "job", "action": "checkup", "flaws": True})
        one.answer({"what": "job", "action": "unmonitoring", "keep": "no", "path": "/"})
        one.answer({"what": "job", "action": "unmonitoring", "keep": False})
        self.assertEqual([options for _, options, _ in self.started], [{"flaws": False}, {"flaws": True}, {"keep": True}, {"keep": False}])

    def test_protecting_is_not_an_action(self):
        self.assertNotIn("protect", jobs.ACTIONS)
        with self.assertRaises(ValueError):
            self.keeper().answer({"what": "job", "action": "protect"})
        for card, step in (("protect", "x"), ("checkup", "x"), ("../x", "ssh")):
            with self.assertRaises(KeyError):
                self.keeper().answer({"what": "lesson", "card": card, "step": step})
        for name in sorted(os.listdir(os.path.join(PROJECT, "setup"))):
            if name.endswith(".py"):  # the page shows the command, nothing here runs it
                text = project_file("setup", name)
                self.assertNotRegex(text, r"\[[^\]]*(protect\.sh|ansible\.sh|--protect)", name)

    def protected(self, **now):
        store.save("shown/protect.json", {"state": "off", "key": 0, "done": [], **now})

    def step(self, name):
        self.keeper().answer({"what": "lesson", "card": "protect", "step": name})
        return further.shown("/p")["guide"]["protect"]

    def test_the_steps_of_the_protection(self):
        for listens, fr in (({"there": True, "starts": True}, "L'étape suivante"), ({"there": False}, "aucun serveur SSH"), (None, "L'étape suivante")):
            with mock.patch("lessons.checkup.settings", lambda job, listens=listens: listens and {"ssh": listens}):
                self.assertIn(fr, self.step("key")["seen"]["key"]["fr"])
        with mock.patch("lessons.checkup.settings", lambda job: {"ssh": {"there": True, "starts": True}}):
            self.assertIn("Aucune connexion", self.step("proof")["problems"][0]["fr"])
        self.protected(key=1)
        self.assertIn("proof", self.step("proof")["done"])
        self.assertIn("Ansible", self.step("read")["problems"][0]["fr"])
        os.makedirs(store.place("ansible", "0123456789ab"))
        self.assertIn("read", self.step("read")["done"])
        self.assertEqual(self.step("apply")["done"], ["key", "proof", "read"])
        self.protected(state="waiting", done=["ssh", "firewall"])
        self.assertIn("2 protections", self.step("apply")["seen"]["apply"]["fr"])
        self.assertIn("NOUVELLE", self.step("confirm")["problems"][0]["fr"])
        self.protected(state="on", done=["ssh"])
        self.assertEqual(self.step("confirm")["done"], ["key", "proof", "read", "apply", "confirm"])
        self.protected(state="back", why="expired")  # what is gone is not "done" any more
        self.assertEqual(further.shown("/p")["guide"]["protect"]["done"], ["key", "proof", "read"])
        self.assertIn("revenu comme avant", self.step("apply")["problems"][0]["fr"])

    def test_the_page_and_the_terminal_say_the_same_thing(self):
        script = project_file("scripts", "protect.sh")
        self.assertEqual(sorted(set(re.findall(r"passed\+=\((\w+)\)", script))), sorted(further.PROTECTED))
        for text in further.SAMPLE.values():
            for line in text.splitlines():
                self.assertIn(re.split(r" \(| ?: fail| \[|, sauf|, except", line)[0], script)  # up to the part that varies
        self.protected(state="on", done=["ssh", "unknown"], port=2222, until=0, when=1)
        shown = further.shown("/p")["protect"]
        self.assertEqual(([one["en"] for one in shown["done"]], shown["port"]), (["SSH with a key only"], 2222))

    def test_a_step_is_checked(self):
        one = self.keeper()
        os.chmod(os.path.join(self.root, ".env"), 0o644)
        with mock.patch("lessons.store.ROOT", self.root):
            one.answer({"what": "lesson", "card": "checkup", "step": "files"})
            self.assertEqual(store.load("shown/guide.json")["checkup"]["done"], [])
            os.chmod(os.path.join(self.root, ".env"), 0o600)
            one.answer({"what": "lesson", "card": "checkup", "step": "files"})
        guide = store.load("shown/guide.json")["checkup"]
        self.assertEqual((guide["done"], guide["problems"], guide["busy"]), (["files"], [], ""))


class Files(unittest.TestCase):
    """The same words and the same charts everywhere."""

    def test_alerts_say_the_same_thing(self):
        text = project_file("monitoring", "prometheus", "rules.yml")
        for name, said in monitoring.ALERTS.items():
            block = text[text.index(f"alert: {name}"):]
            for lang in ("fr", "en"):
                self.assertEqual(re.search(rf"^\s+{lang}: (.*)$", block, re.M).group(1).strip("'\""), said[lang])

    def test_both_languages_show_the_same_charts(self):
        def shape(lang):
            board = json.loads(project_file("monitoring", "grafana", "provisioning", "dashboards", lang, "server.json"))
            return [(one["type"], one["gridPos"], [target["expr"] for target in one.get("targets", [])]) for one in board["panels"]]

        self.assertEqual(shape("fr"), shape("en"))

    def test_only_grafana_has_a_port(self):
        text = project_file("docker-compose.monitoring.yml")
        self.assertEqual(text.count("\n    ports:"), 1)
        self.assertNotIn("privileged:", text)
        self.assertEqual(sorted(re.findall(r"^    container_name: (.*)$", text, re.M)), sorted(monitoring.SERVICES))

    def test_every_guided_step_can_be_checked(self):
        import lessons
        text = project_file("setup", "web", "steps.js")
        for card, steps in lessons.STEPS.items():
            block = text[text.index(f"\n  {card}: ["):]
            self.assertEqual(re.findall(r"\{ id: \"([a-z]+)\"", block[:block.index("\n  ],")]), list(steps))


if __name__ == "__main__":
    unittest.main()
