"""The look of Joopin's Lab in Jellyfin and Portainer: optional, reversible.

Only settings that both apps offer for this. Your own style in Jellyfin is
kept: ours stands between marks, added or taken away. It is in two pieces,
because an @import only counts at the very top, and our rules come last.
"""

import os
import re

from links import same_login
from stack import Api, ApiError

BEGIN, END = "/* Joopin's Lab: start */", "/* Joopin's Lab: end */"
DEVICE = 'MediaBrowser Client="arr-stack", Device="dashboard", DeviceId="arr-stack-dashboard", Version="1"'


def without(css):
    return re.sub(rf"\n?{re.escape(BEGIN)}.*?{re.escape(END)}\n?", "", css or "", flags=re.S)


def dressed(css, on):
    """Your style, with ours around it or not."""
    if not on:
        return without(css)
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "jellyfin.css"), encoding="utf-8") as handle:
        first, rules = re.fullmatch(r"(.*?@import url[^\n]*\n)(.*)", handle.read(), re.S).groups()
    return f"{BEGIN}\n{first}{END}\n{without(css)}\n{BEGIN}\n{rules}{END}\n"


def is_on():
    """None when Jellyfin does not answer."""
    try:
        return BEGIN in (Api("http://jellyfin:8096")("GET", "/Branding/Configuration", timeout=4).get("CustomCss") or "")
    except (ApiError, OSError, AttributeError):
        return None


def jellyfin(on, username, password):
    api = Api("http://jellyfin:8096", {"Authorization": DEVICE})
    try:
        token = api("POST", "/Users/AuthenticateByName", {"Username": username, "Pw": password})["AccessToken"]
    except ApiError:
        raise same_login("Jellyfin") from None
    api.headers["Authorization"] = f'{DEVICE}, Token="{token}"'
    try:
        now = api("GET", "/System/Configuration/branding")
        api("POST", "/System/Configuration/branding", {**now, "CustomCss": dressed(now.get("CustomCss"), on)})
    finally:
        api("POST", "/Sessions/Logout")


def portainer(on, username, password):
    """Its dark mode for your account, and the logo of Joopin's Lab."""
    api = Api("http://portainer:9000/api", cookies=False)
    try:
        api.headers["Authorization"] = f"Bearer {api('POST', '/auth', {'Username': username, 'Password': password})['jwt']}"
    except ApiError:
        raise same_login("Portainer") from None
    me = next(one["Id"] for one in api("GET", "/users") if one["Username"] == username)
    api("PUT", f"/users/{me}", {"theme": {"color": "dark" if on else "auto"}})
    logo = f"http://{os.environ.get('LAN_IP') or 'localhost'}:{os.environ.get('DASHBOARD_PORT', '8090')}/joopinslab.svg"
    now = api("GET", "/settings").get("LogoURL") or ""
    if now.endswith("/joopinslab.svg") or on and not now:  # a logo of your own stays
        api("PUT", "/settings", {"LogoURL": logo if on else ""})


def wear(on, username, password, tools):
    jellyfin(on, username, password)
    if "portainer" in tools:
        portainer(on, username, password)
