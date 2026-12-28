"""Connects an optional tool: your account, then its links with the others.

Runs with your password in memory, right after you typed it. Each function can
be run again: it keeps what is already right.
"""

import time
import urllib.parse

from stack import Api, ApiError, Stack, StepError
from folders import saved_layout

FOLDER = "/data/media"


def connect(name, username, password, env):
    LINKS[name](username, password, env)


def basic_stack(username, password, env):
    """The functions of the installer, for the tools that it already knows."""
    answers = {
        "username": username, "password": password, "audio": env("SETUP_AUDIO", "original"),
        "lang": env("SETUP_LANG", "en"), "quality": env("SETUP_QUALITY", "1080p"),
        "layout": saved_layout({name: env(name, "") for name in (
            "SETUP_FOLDERS", "DATA_DIR", "MOVIES_DIR", "MOVIES_PATH", "SHOWS_DIR", "SHOWS_PATH", "DOWNLOADS_DIR", "DOWNLOADS_PATH")},
            env("DATA_DIR", "")),
    }
    keys = {name: env(f"{name.upper()}_API_KEY", "") for name in ("radarr", "sonarr", "prowlarr", "bazarr")}
    return Stack(answers, keys, {"qbittorrent": int(env("QBITTORRENT_PORT", "8080"))})


def bazarr(username, password, env):
    basic_stack(username, password, env).setup_bazarr()


def flaresolverr(username, password, env):
    basic_stack(username, password, env).setup_prowlarr()


LINKS = {"bazarr": bazarr, "flaresolverr": flaresolverr}
