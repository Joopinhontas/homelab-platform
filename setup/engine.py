"""The few Docker actions that the keeper needs, through its local socket.

Python standard library only. Nothing here is reachable from the network.
"""

import http.client
import json
import os
import shutil
import socket
import struct
import time
import urllib.parse

SOCKET = "/var/run/docker.sock"
CLI = "docker:cli"  # official image, for the compose command


class EngineError(Exception):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message[:600])


class _Local(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(SOCKET)


class Engine:
    def ask(self, method, path, body=None, timeout=120, **query):
        """One request. Returns the raw answer."""
        if query:
            path += "?" + urllib.parse.urlencode(query)
        connection = _Local("docker", timeout=timeout)
        try:
            data = None if body is None else json.dumps(body)
            connection.request(method, path, data, {"Content-Type": "application/json"})
            response = connection.getresponse()
            raw = response.read()
        finally:
            connection.close()
        if response.status >= 400:
            try:
                message = json.loads(raw)["message"]
            except (ValueError, KeyError, TypeError):
                message = raw.decode("utf-8", "replace")
            raise EngineError(response.status, message)
        return raw

    def json(self, method, path, body=None, **more):
        raw = self.ask(method, path, body, **more)
        return json.loads(raw) if raw else None

    def info(self):
        """The system that Docker runs on, its version and its settings."""
        return self.json("GET", "/info")

    def drop(self, kind, name):
        """Removes a volume or a network, unless something still uses it."""
        try:
            self.ask("DELETE", f"/{kind}/{name}")
        except EngineError as error:
            if error.status not in (403, 404, 409):
                raise

    # ---- Containers ----

    def container(self, name):
        """What Docker knows of a container, or None."""
        try:
            return self.json("GET", f"/containers/{name}/json")
        except EngineError as error:
            if error.status == 404:
                return None
            raise

    def running(self, name):
        found = self.container(name)
        # Docker also calls "running" an app that falls and restarts in a loop.
        return bool(found and found["State"]["Running"] and not found["State"].get("Restarting"))

    def remove(self, name):
        try:
            self.ask("DELETE", f"/containers/{name}", force="true")
        except EngineError as error:
            if error.status not in (404, 409):
                raise

    def start(self, name, image, command, host, env=(), user="", workdir="", network="", ports=()):
        """Creates and starts a container. Fails if one already has this name."""
        body = {
            "Image": image, "Cmd": command, "Env": list(env), "User": user,
            "WorkingDir": workdir, "HostConfig": host, "ExposedPorts": {port: {} for port in ports},
        }
        if network:
            host["NetworkMode"] = network
        made = self.json("POST", "/containers/create", body, **({"name": name} if name else {}))
        try:
            self.ask("POST", f"/containers/{made['Id']}/start")
        except EngineError:
            if not name:  # nobody could find it again
                self.remove(made["Id"])
            raise
        return made["Id"]

    def run(self, image, command, host, timeout=900, **more):
        """Runs a container to its end. Returns its code and what it printed."""
        self.need(image)
        one = self.start("", image, command, host, **more)
        try:
            code = self.json("POST", f"/containers/{one}/wait", timeout=timeout)["StatusCode"]
            return code, self.logs(one)
        finally:
            self.remove(one)

    def logs(self, name, tail="all", since=0):
        raw = self.ask("GET", f"/containers/{name}/logs", stdout=1, stderr=1, tail=tail, since=since)
        return b"".join(text for _, text in frames(raw)).decode("utf-8", "replace")

    def execute(self, name, command, timeout=60):
        """Runs a command inside a running container. Returns code and output."""
        made = self.json("POST", f"/containers/{name}/exec",
                         {"Cmd": command, "AttachStdout": True, "AttachStderr": False})
        raw = self.ask("POST", f"/exec/{made['Id']}/start", {"Detach": False, "Tty": False}, timeout=timeout)
        code = self.json("GET", f"/exec/{made['Id']}/json")["ExitCode"]
        return code, b"".join(text for _, text in frames(raw))

    # ---- Images ----

    def image(self, name):
        try:
            return self.json("GET", f"/images/{urllib.parse.quote(name)}/json")
        except EngineError as error:
            if error.status == 404:
                return None
            raise

    def pull(self, name, tries=(3, 5, 8, 12, 20, 30, 40, 0)):
        """Registries sometimes refuse for a minute or two: tries again, slower."""
        place, tag = split(name)
        for pause in tries:
            try:
                raw = self.ask("POST", "/images/create", timeout=3600, fromImage=place, tag=tag)
                last = json.loads(raw.strip().splitlines()[-1]) if raw.strip() else {}
                if "error" not in last:
                    return
                problem = EngineError(500, last["error"])
            except (EngineError, OSError) as error:
                problem = error
            if pause:
                time.sleep(pause)
        raise problem

    def need(self, name):
        if self.image(name) is None:
            self.pull(name)

    def save(self, name, path):
        """Writes a copy of an image to a file."""
        connection = _Local("docker", timeout=900)
        try:
            connection.request("GET", f"/images/{urllib.parse.quote(name)}/get")
            response = connection.getresponse()
            if response.status >= 400:
                raise EngineError(response.status, response.read(600).decode("utf-8", "replace"))
            with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as handle:
                shutil.copyfileobj(response, handle, 1 << 20)
        finally:
            connection.close()

    def tag(self, image, name):
        place, tag = split(name)
        self.ask("POST", f"/images/{image}/tag", repo=place, tag=tag)

    def forget(self, name):
        """Removes one image, unless something still uses it."""
        try:
            self.ask("DELETE", f"/images/{urllib.parse.quote(name)}")
        except EngineError as error:
            if error.status not in (404, 409):
                raise

    def newer(self, name):
        """Does the registry hold another image than ours? Downloads nothing."""
        mine = self.image(name)
        there = self.json("GET", f"/distribution/{urllib.parse.quote(name)}/json")["Descriptor"]["digest"]
        known = [item.rpartition("@")[2] for item in (mine or {}).get("RepoDigests") or []]
        return there not in known


def split(name):
    if "@" in name:  # pinned by its fingerprint
        return name, ""
    place, _, tag = name.rpartition(":")
    return (place, tag) if place and "/" not in tag else (name, "latest")


def frames(raw):
    """Docker mixes the two outputs of a container in one stream."""
    at = 0
    while at + 8 <= len(raw):
        kind, size = struct.unpack(">BxxxL", raw[at:at + 8])
        yield kind, raw[at + 8:at + 8 + size]
        at += 8 + size
