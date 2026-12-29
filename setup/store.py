"""Files shared by the dashboard, the keeper and its jobs, under ./state.

inbox    what the dashboard asks for (one file, one action of a fixed list)
shown    what the dashboard may read: progress, results, history, no secret
private  what is needed to go on after a power cut
backups  settings of the apps and replaced files, for your account only
"""

import json
import os
import time

ROOT = os.environ.get("PROJECT_DIR") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.environ.get("STATE_DIR") or os.path.join(ROOT, "state")
FOLDERS = ("inbox", "shown", "private", "backups")


def place(*parts):
    return os.path.join(STATE, *parts)


def load(name, default=None):
    try:
        with open(place(name), encoding="utf-8") as handle:
            return json.load(handle)
    except (FileNotFoundError, NotADirectoryError, ValueError):
        return default


def save(name, data):
    """Whole file or nothing: a power cut never leaves half of it."""
    path = place(name)
    descriptor = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(path + ".tmp", path)


def drop(name):
    try:
        os.remove(place(name))
    except FileNotFoundError:
        pass


def unlearn(card):
    """The guided steps of something that was removed start again from the first."""
    guide = load("shown/guide.json")
    if guide and guide.pop(card, None):
        save("shown/guide.json", guide)


def both(fr, en):
    return {"fr": fr, "en": en}


class Journal:
    """Progress of the current job, read by the dashboard and the terminal."""

    def __init__(self, action, steps):
        self.data = {
            "id": f"{int(time.time())}", "action": action, "state": "running",
            "started": int(time.time()), "finished": 0, "message": None, "detail": "",
            "steps": [{"id": key, "fr": fr, "en": en, "status": "waiting", "note": None} for key, fr, en in steps],
        }
        self.keep()

    @classmethod
    def again(cls):
        """The journal of a job that was cut."""
        journal = cls.__new__(cls)
        journal.data = {**load("shown/job.json"), "state": "running"}
        return journal

    def keep(self):
        save("shown/job.json", self.data)

    def step(self, name, status="running", note=None):
        for step in self.data["steps"]:
            if step["id"] == name:
                step.update(status=status, note=note or step["note"])
        self.keep()

    def add(self, name, fr, en):
        self.data["steps"] = [step for step in self.data["steps"] if step["id"] != name]
        self.data["steps"].append({"id": name, "fr": fr, "en": en, "status": "waiting", "note": None})

    def close(self, state, message, detail="", **more):
        """Writes the end, and adds it to the history."""
        self.data.update(state=state, message=message, detail=detail[-1500:], finished=int(time.time()), **more)
        for step in self.data["steps"]:
            if step["status"] == "running":
                step["status"] = "failed" if state != "done" else "done"
        self.keep()
        if not self.data["steps"]:
            return  # an upkeep task has its own card and log
        kept = {k: v for k, v in self.data.items() if k not in ("steps", "items")}
        history = [kept, *load("shown/history.json", [])]
        save("shown/history.json", history[:40])
