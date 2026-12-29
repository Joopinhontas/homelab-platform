"""What the "Go further" pages show. Read by the dashboard, which has no access
to Docker: everything here was written by the keeper or by a job."""

import re
import time

import https
import monitoring
import store


def account(project):
    """The name you use on this computer, for the commands to copy."""
    known = store.load("shown/account.json")
    if known:
        return known
    home = re.match(r"/(?:home|Users)/([^/]+)/", project)
    return home.group(1) if home else "root" if project.startswith("/root/") else "<user>"


def shown(project):
    system = store.load("shown/system.json") or {"name": "", "supported": None}  # not looked at yet
    now = store.load("shown/monitoring.json") or {"state": "off"}
    last = store.load("shown/alerts.json") or {}
    alerts = last.get("found") or {}
    return {
        "system": system, "user": account(project), "project": project, "times": {},
        "checkup": store.load("shown/checkup.json"), "guide": store.load("shown/guide.json", {}),
        "protect": {"state": "off", "sample": {"fr": "", "en": ""}, "done": []},
        "monitoring": {**now, "kept": (store.load("shown/measurements.json") or {}).get("kept") is True, "read": time.time() - last.get("when", 0) < 300, "panels": monitoring.PANELS, "alerts": [
            {**text, "calm": None if name not in alerts or alerts[name] is None else not alerts[name]} for name, text in monitoring.ALERTS.items()]},
        "https": https.now() or {"state": "off", "domain": ""},
    }
