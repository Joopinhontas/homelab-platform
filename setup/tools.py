"""The apps that you may add or leave out.

The name of a tool is also its compose profile: the ones that are turned on are
listed in COMPOSE_PROFILES, in .env. Nothing outside this list can be added.
"""

import json
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Tool:
    name: str
    services: tuple  # containers, the one you open first
    fr_note: str  # included: what you lose without it. Extra: who it is for
    en_note: str
    memory: int  # MB at rest, measured
    space: int  # MB of images, measured
    folders: tuple = ()  # below the library folder
    root: bool = False  # may control this computer
    docs: str = ""

    def what(self, lang):
        """What it is for, in the words of the only list."""
        return " ".join(ABOUT[service][lang] for service in self.services)


def about():
    """The names and sentences of web/apps.js, which the pages use too."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "apps.js"), encoding="utf-8") as handle:
        text = handle.read()
    return json.loads(text[text.index("= {") + 2:text.rindex("}") + 1])


ABOUT = about()


def spelled(service):
    return ABOUT.get(service, {}).get("name", service)


INCLUDED = {
    "bazarr": Tool(
        "Bazarr", ("bazarr",),
        "Sans lui, tu cherches les sous-titres toi-même.", "Without it, you look for subtitles yourself.", 260, 656,
        docs="https://wiki.bazarr.media/"),
    "recyclarr": Tool(
        "Recyclarr", ("recyclarr",),
        "Sans lui, Radarr et Sonarr gardent leurs réglages d'origine, sans préférence de langue ni de version.",
        "Without it, Radarr and Sonarr keep their factory settings, with no preference of language or release.", 165, 259,
        docs="https://recyclarr.dev/"),
    "unpackerr": Tool(
        "Unpackerr", ("unpackerr",),
        "Sans lui, un film livré en archive reste bloqué.", "Without it, a movie that comes as an archive stays stuck.", 6, 60,
        docs="https://unpackerr.zip/"),
    "flaresolverr": Tool(
        "FlareSolverr", ("flaresolverr",),
        "Sans lui, quelques sources refusent de répondre.", "Without it, a few sources refuse to answer.", 135, 1070,
        docs="https://github.com/FlareSolverr/FlareSolverr"),
    "keeper": Tool(
        "Keeper", ("keeper",),
        "Sans lui, tu tapes les commandes toi-même. Il contrôle Docker, donc tout cet ordinateur.",
        "Without it, you type the commands yourself. It controls Docker, so this whole computer.", 24, 0, root=True),
}
EXTRAS = {
    "reading": Tool(
        "Lire + Kavita", ("lire", "kavita"),
        "Pour lire sur tablette, téléphone ou ordinateur.", "For reading on a tablet, phone or computer.", 530, 985,
        ("manga", "comics", "books"), docs="https://github.com/Joopinhontas/lire"),
    "audiobookshelf": Tool(
        "Audiobookshelf", ("audiobookshelf",),
        "Pour la voiture, le train ou le soir. Applications mobiles.", "For the car, the train or the evening. Mobile apps.", 120, 653,
        ("audiobooks", "podcasts"), docs="https://www.audiobookshelf.org/docs/"),
    "music": Tool(
        "Lidarr + Navidrome", ("navidrome", "lidarr"),
        "Pour ceux qui ont une collection d'albums.", "For people who own a collection of albums.", 130, 784,
        ("music",), docs="https://www.navidrome.org/docs/"),
    "portainer": Tool(
        "Portainer", ("portainer",),
        "Pour apprendre Docker. Son compte contrôle tout cet ordinateur : garde son mot de passe pour toi.",
        "For learning Docker. Its account controls this whole computer: keep its password to yourself.", 25, 202, root=True,
        docs="https://docs.portainer.io/"),
}
TOOLS = {**INCLUDED, **EXTRAS}


def chosen(text):
    """The tools of a COMPOSE_PROFILES line, or of what the page sent."""
    names = text.replace(",", " ").split() if isinstance(text, str) else text
    if not isinstance(names, (list, tuple, set, dict)):
        raise ValueError("tools")
    unknown = [name for name in names if not isinstance(name, str) or name not in TOOLS]
    if unknown:
        raise ValueError(str(unknown[0])[:40])
    return [name for name in TOOLS if name in names]


def catalogue():
    """The list, as the pages show it."""
    return [
        {"id": key, "name": tool.name, "included": key in INCLUDED, "services": tool.services,
         "what": {"fr": tool.what("fr"), "en": tool.what("en")}, "note": {"fr": tool.fr_note, "en": tool.en_note},
         "memory": tool.memory, "space": tool.space, "root": tool.root, "docs": tool.docs}
        for key, tool in TOOLS.items()
    ]
