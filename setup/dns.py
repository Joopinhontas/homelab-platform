"""Makes your name lead to this computer, at the four providers we know.

Only one thing is ever written: an address for "*.your-name". At Cloudflare,
Gandi and OVHcloud, a line that is already there and says something else is
left alone. DuckDNS cannot promise that: a name holds one address, filled in
when it is created. The one that is there is replaced, and cleared at the end.
That is why every page asks for a new name, used for nothing else. No message
holds a token.
"""

import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from stack import StepError

# What each provider needs. The names are those that Traefik reads.
KEYS = {
    "duckdns": {"token": "DUCKDNS_TOKEN"},
    "cloudflare": {"token": "CF_DNS_API_TOKEN"},
    "gandi": {"token": "GANDIV5_PERSONAL_ACCESS_TOKEN"},
    "ovh": {"key": "OVH_APPLICATION_KEY", "secret": "OVH_APPLICATION_SECRET", "consumer": "OVH_CONSUMER_KEY"},
}
NAMES = {"duckdns": "DuckDNS", "cloudflare": "Cloudflare", "gandi": "Gandi", "ovh": "OVHcloud"}
TRAEFIK = {"duckdns": "duckdns", "cloudflare": "cloudflare", "gandi": "gandiv5", "ovh": "ovh"}
LABEL = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
TTL = 300


class ByHand(Exception):
    """The provider does not let us write this line: you have to."""


def domain(provider, typed):
    """The name as we use it, or an error that says what is wrong."""
    name = str(typed).strip().lower().removeprefix("https://").removeprefix("http://").split("/")[0].strip(".")
    if provider not in KEYS:
        raise StepError("Choisis un fournisseur de la liste.", "Pick a provider from the list.")
    parts = name.split(".")
    if len(name) > 200 or not all(LABEL.fullmatch(part) for part in parts):
        raise StepError("Ce nom n'est pas valable. Des lettres, des chiffres et des tirets, comme mamaison.fr.",
                        "This name is not valid. Letters, digits and hyphens, like myhome.com.")
    if provider == "duckdns":
        if len(parts) == 1:
            name = f"{name}.duckdns.org"
        elif parts[1:] != ["duckdns", "org"]:
            raise StepError("Chez DuckDNS, le nom finit par .duckdns.org, comme mamaison.duckdns.org.",
                            "At DuckDNS, the name ends with .duckdns.org, like myhome.duckdns.org.")
    elif len(parts) < 2 or name.endswith("duckdns.org"):
        raise StepError("Écris ton domaine en entier, comme mamaison.fr.", "Type your whole domain, like myhome.com.")
    return name


def secrets(provider, given):
    """The keys to store: {name for Traefik: value}."""
    found = {}
    for key, name in KEYS[provider].items():
        value = str((given or {}).get(key, "")).strip()
        if not re.fullmatch(r"[\x21-\x7e]{8,300}", value):
            raise StepError("Une clé est vide ou mal copiée. Copie-la à nouveau en entier.", "A key is empty or badly copied. Copy it again, all of it.")
        found[name] = value
    return found


def ask(method, address, headers=None, body=None):
    """(code, answer). A refusal is an answer; silence is an error."""
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(address, data=data, method=method,
                                     headers={"User-Agent": "homelab-platform", "Accept": "application/json", "Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            code, text = response.status, response.read(2_000_000)
    except urllib.error.HTTPError as error:
        code, text = error.code, error.read(100_000)
    except OSError:
        host = urllib.parse.urlsplit(address).hostname
        raise StepError(f"{host} ne répond pas. Vérifie ta connexion Internet, puis recommence.",
                        f"{host} does not answer. Check your internet connection, then try again.") from None
    try:
        return code, json.loads(text) if text else None
    except ValueError:
        return code, text.decode("utf-8", "replace")


def refused(provider):
    return StepError(f"{NAMES[provider]} refuse cette clé. Vérifie qu'elle est entière et qu'elle a les droits demandés.",
                     f"{NAMES[provider]} refuses this key. Check that it is complete and has the rights we ask for.")


def taken(name, there):
    return StepError(
        f"*.{name} mène déjà à {there}. Je n'y touche pas. Choisis un autre nom, comme maison.{name}.",
        f"*.{name} already leads to {there}. I leave it alone. Pick another name, like home.{name}.")


def zones(name):
    """home.example.com: the zone is example.com, or home.example.com itself."""
    parts = name.split(".")
    return [".".join(parts[at:]) for at in range(len(parts) - 1)]


class DuckDNS:
    def __init__(self, keys):
        self.token = keys["DUCKDNS_TOKEN"]

    def update(self, name, **more):
        query = urllib.parse.urlencode({"domains": name.split(".")[0], "token": self.token, **more})
        code, said = ask("GET", f"https://www.duckdns.org/update?{query}")
        if code != 200 or not str(said).startswith("OK"):
            raise StepError("DuckDNS refuse. Le nom doit être créé dans ton compte, et le jeton copié en entier.",
                            "DuckDNS refuses. The name must be created in your account, and the token copied whole.")

    def point(self, name, address, mine):
        self.update(name, ip=address)  # everything in front of the name follows
        return {"zone": name, "id": name}

    def forget(self, name, line):
        self.update(name, clear="true")


class Listed:
    """Providers where a zone holds a list of lines."""

    name = ""

    def point(self, name, address, mine):
        """Writes the line. `mine` is the one that we wrote before, if any."""
        zone = next((zone for zone in zones(name) if self.has(zone)), None)
        if not zone:
            raise StepError(f"{NAMES[self.name]} ne montre pas {name} à cette clé. Vérifie le nom, et les droits de la clé : ils sont listés sur la page.",
                            f"{NAMES[self.name]} does not show {name} to this key. Check the name, and the rights of the key: they are listed on the page.")
        first = f"*.{name}".removesuffix(f".{zone}")
        there = self.lines(zone, first)
        others = [line for line in there if line["value"] != address or line["type"] != "A"]
        if [line["id"] for line in others] == [(mine or {}).get("id")] and others[0]["type"] == "A":
            self.erase(zone, first, others[0])  # the address of this computer has changed
            there = others = []
        if others:
            raise taken(name, others[0]["value"])
        if there:
            return mine or {}  # already right, and not written by us
        return {"zone": zone, "first": first, "id": self.write(zone, first, address)}

    def forget(self, name, line):
        for one in self.lines(line["zone"], line["first"]):
            if one["id"] == line["id"]:
                self.erase(line["zone"], line["first"], one)


class Cloudflare(Listed):
    name = "cloudflare"
    base = "https://api.cloudflare.com/client/v4"

    def __init__(self, keys):
        self.headers, self.ids = {"Authorization": f"Bearer {keys['CF_DNS_API_TOKEN']}"}, {}

    def call(self, method, path, body=None):
        code, said = ask(method, self.base + path, self.headers, body)
        # It answers 400 or 403, not 401, to a key that it does not know.
        if code == 401 or (code in (400, 403) and path.startswith("/zones?")):
            raise refused(self.name)
        if code == 403:
            raise ByHand
        if code >= 400 or not isinstance(said, dict) or not said.get("success"):
            raise StepError("Cloudflare n'a pas accepté la demande.", "Cloudflare did not accept the request.", f"HTTP {code}")
        return said["result"]

    def has(self, zone):
        found = self.call("GET", f"/zones?{urllib.parse.urlencode({'name': zone})}")
        self.ids[zone] = found[0]["id"] if found else None
        return bool(found)

    def lines(self, zone, first):
        if zone not in self.ids:
            self.has(zone)
        found = self.call("GET", f"/zones/{self.ids[zone]}/dns_records?{urllib.parse.urlencode({'name': f'{first}.{zone}'})}")
        return [{"id": one["id"], "type": one["type"], "value": one["content"]} for one in found if one["type"] in ("A", "AAAA", "CNAME")]

    def write(self, zone, first, address):
        body = {"type": "A", "name": f"{first}.{zone}", "content": address, "proxied": False, "ttl": TTL}
        return self.call("POST", f"/zones/{self.ids[zone]}/dns_records", body)["id"]

    def erase(self, zone, first, line):
        self.call("DELETE", f"/zones/{self.ids[zone]}/dns_records/{line['id']}")


class Gandi(Listed):
    name = "gandi"
    base = "https://api.gandi.net/v5/livedns/domains"

    def __init__(self, keys):
        self.headers = {"Authorization": f"Bearer {keys['GANDIV5_PERSONAL_ACCESS_TOKEN']}"}

    def call(self, method, path, body=None):
        code, said = ask(method, self.base + path, self.headers, body)
        if code == 401:
            raise refused(self.name)
        if code == 403 and body:
            raise ByHand
        if code in (403, 404):
            return None
        if code >= 400:
            raise StepError("Gandi n'a pas accepté la demande.", "Gandi did not accept the request.", f"HTTP {code}")
        return said

    def has(self, zone):
        return self.call("GET", f"/{zone}") is not None

    def lines(self, zone, first):
        found = self.call("GET", f"/{zone}/records/{urllib.parse.quote(first, safe="*")}") or []
        # A list has no number for each line: its content stands for it.
        return [{"id": f"{one['rrset_type']} {value}", "type": one["rrset_type"], "value": value}
                for one in found if one["rrset_type"] in ("A", "AAAA", "CNAME") for value in one["rrset_values"]]

    def write(self, zone, first, address):
        self.call("POST", f"/{zone}/records/{urllib.parse.quote(first, safe="*")}", {"rrset_type": "A", "rrset_values": [address], "rrset_ttl": TTL})
        return f"A {address}"

    def erase(self, zone, first, line):
        self.call("DELETE", f"/{zone}/records/{urllib.parse.quote(first, safe="*")}/A")


class OVH(Listed):
    name = "ovh"
    base = "https://api.eu.ovhcloud.com/1.0"

    def __init__(self, keys):
        self.key, self.secret, self.consumer = (keys[name] for name in KEYS["ovh"].values())
        self.late = None  # their clock against ours

    def call(self, method, path, body=None):
        if self.late is None:
            code, now = ask("GET", f"{self.base}/auth/time")
            self.late = int(now) - int(time.time()) if code == 200 else 0
        address, when = self.base + path, str(int(time.time()) + self.late)
        text = json.dumps(body) if body is not None else ""
        signed = hashlib.sha1("+".join((self.secret, self.consumer, method, address, text, when)).encode()).hexdigest()
        code, said = ask(method, address, {"X-Ovh-Application": self.key, "X-Ovh-Consumer": self.consumer, "X-Ovh-Timestamp": when, "X-Ovh-Signature": f"$1${signed}"}, body)
        if code == 404:
            return None
        if code in (400, 401) or (code == 403 and "not been granted" not in str(said) and "not granted" not in str(said)):
            raise refused(self.name)
        if code == 403:
            raise ByHand
        if code >= 400:
            raise StepError("OVHcloud n'a pas accepté la demande.", "OVHcloud did not accept the request.", f"HTTP {code}")
        return said

    def has(self, zone):
        return self.call("GET", f"/domain/zone/{zone}") is not None

    def lines(self, zone, first):
        numbers = self.call("GET", f"/domain/zone/{zone}/record?{urllib.parse.urlencode({'subDomain': first})}") or []
        found = [self.call("GET", f"/domain/zone/{zone}/record/{number}") for number in numbers]
        return [{"id": one["id"], "type": one["fieldType"], "value": one["target"]} for one in found if one and one["fieldType"] in ("A", "AAAA", "CNAME")]

    def write(self, zone, first, address):
        made = self.call("POST", f"/domain/zone/{zone}/record", {"fieldType": "A", "subDomain": first, "target": address, "ttl": TTL})
        self.call("POST", f"/domain/zone/{zone}/refresh")
        return made["id"]

    def erase(self, zone, first, line):
        self.call("DELETE", f"/domain/zone/{zone}/record/{line['id']}")
        self.call("POST", f"/domain/zone/{zone}/refresh")


PROVIDERS = {"duckdns": DuckDNS, "cloudflare": Cloudflare, "gandi": Gandi, "ovh": OVH}


def seen(name):
    """The addresses that the internet knows for this name, asked to a public
    directory: the router of the house has no say in it."""
    code, said = ask("GET", f"https://cloudflare-dns.com/dns-query?{urllib.parse.urlencode({'name': name, 'type': 'A'})}", {"Accept": "application/dns-json"})
    if code != 200 or not isinstance(said, dict):
        return []
    return [one["data"] for one in said.get("Answer", []) if one.get("type") == 1]
