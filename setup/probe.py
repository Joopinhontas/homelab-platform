"""Reads a few settings of the computer, for the security checkup.

Runs in a container of its own: no network, no right, and only the files listed
in checkup.py, mounted read only. It prints facts, never the content of a file.
"""

import fnmatch
import json
import os
import re
import shlex

LOOK = os.environ.get("LOOK_DIR", "/look")


def under(path):
    return LOOK + path


def text_of(path):
    """None when the file is missing. Raises PermissionError when it is closed."""
    try:
        with open(under(path), encoding="utf-8", errors="replace") as handle:
            return handle.read(200000)
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
        return None


def names(path):
    try:
        return sorted(os.listdir(under(path)))
    except (FileNotFoundError, NotADirectoryError):
        return []


# ---- SSH ----

# What OpenSSH does when no line says otherwise.
SSH = {"passwordauthentication": "yes", "kbdinteractiveauthentication": "yes", "permitrootlogin": "prohibit-password"}


def ssh_lines(path, closed, depth=0):
    """The global lines in the order SSH reads them. The first one wins."""
    try:
        text = text_of(path)
    except PermissionError:
        closed.append(path)
        return
    for line in (text or "").splitlines():
        parts = re.split(r"[\s=]+", line.strip(), maxsplit=1)
        word = parts[0].lower()
        if word == "match":
            return  # only for some people: not looked at here
        if word == "include" and len(parts) == 2 and depth < 4:
            for pattern in shlex.split(parts[1], comments=True):
                pattern = pattern if pattern.startswith("/") else f"/etc/ssh/{pattern}"
                folder, wanted = os.path.split(pattern)
                for name in names(folder):
                    if fnmatch.fnmatch(name, wanted):
                        yield from ssh_lines(f"{folder}/{name}", closed, depth + 1)
        elif word and not word.startswith("#") and len(parts) == 2:
            yield word.replace("challengeresponse", "kbdinteractive"), parts[1].split("#")[0].strip().strip('"').lower()


def exceptions():
    """How many "Match" blocks take passwords for some people, some places."""
    count = 0
    for path in ("/etc/ssh/sshd_config", *(f"/etc/ssh/sshd_config.d/{name}" for name in names("/etc/ssh/sshd_config.d") if name.endswith(".conf"))):
        try:
            text = text_of(path) or ""
        except PermissionError:
            continue  # already in the list of the closed ones
        inside = False
        for line in text.splitlines():
            word, _, value = re.sub(r"[\s=]+", " ", line.strip().lower()).partition(" ")
            if word == "match":
                inside = True
            elif inside and word in ("passwordauthentication", "kbdinteractiveauthentication") and value.startswith("yes"):
                count, inside = count + 1, False
    return count


def ssh():
    closed, found = [], {}
    if text_of("/etc/ssh/sshd_config") is None:
        return {"there": False}
    for word, value in ssh_lines("/etc/ssh/sshd_config", closed):
        found.setdefault(word, value)
    return {"there": True, "starts": starts("ssh.service", "sshd.service", "ssh.socket", "sshd.socket"), "closed": closed,
            "exceptions": exceptions(), **{word: found.get(word, usual) for word, usual in SSH.items()}}


def starts(*units):
    """Is one of these started with the computer?"""
    there = {name for folder in ("multi-user", "sockets", "sysinit", "basic") for name in names(f"/etc/systemd/system/{folder}.target.wants")}
    return bool(there & set(units))


# ---- The rest ----


def firewall():
    text = text_of("/etc/ufw/ufw.conf")
    ufw = None if text is None else bool(re.search(r"^\s*ENABLED\s*=\s*yes\b", text, re.M | re.I))
    return {"ufw": ufw, "other": [name for name in ("firewalld", "nftables") if starts(f"{name}.service")]}


def upgrades():
    """Debian and Ubuntu only. The last line wins, unlike SSH."""
    found = names("/etc/apt/apt.conf.d")
    if not found:
        return None
    value = "0"
    for name in found:
        try:
            for line in (text_of(f"/etc/apt/apt.conf.d/{name}") or "").splitlines():
                match = re.match(r'\s*APT::Periodic::Unattended-Upgrade\s+"(\d+)"', line)
                value = match.group(1) if match else value
        except PermissionError:
            continue
    return value != "0" and any("unattended-upgrades" in name for name in found)


def docker_open():
    """Does Docker take orders from the network?"""
    try:
        return "tcp://" in json.dumps(json.loads(text_of("/etc/docker/daemon.json") or "{}").get("hosts") or [])
    except (ValueError, AttributeError, PermissionError):
        return None


def account(number):
    for line in (text_of("/etc/passwd") or "").splitlines():
        parts = line.split(":")
        if len(parts) > 2 and parts[2] == number:
            return parts[0]
    return ""


def main():
    facts = {}
    for name, ask in (("ssh", ssh), ("firewall", firewall), ("upgrades", upgrades), ("docker_open", docker_open),
                      ("reboot", lambda: os.path.exists(under("/run/reboot-required"))), ("account", lambda: account(os.environ.get("ACCOUNT", "")))):
        try:
            facts[name] = ask()
        except OSError as error:
            facts[name] = None
            facts.setdefault("problems", []).append(f"{name}: {type(error).__name__}")
    print(json.dumps(facts))


if __name__ == "__main__":
    main()
