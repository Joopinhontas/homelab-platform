"""The apps that you may add or leave out.

The name of a tool is also its compose profile: the ones that are turned on are
listed in COMPOSE_PROFILES, in .env. Nothing outside this list can be added.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Tool:
    name: str
    services: tuple  # containers, the one you open first
    fr: str  # what it is for, in one sentence
    en: str
    fr_note: str  # included: what you lose without it. Extra: who it is for
    en_note: str
    memory: int  # MB at rest, measured
    space: int  # MB of images, measured
    folders: tuple = ()  # below the library folder
    root: bool = False  # may control this computer
    docs: str = ""


# How the containers spell their names.
SPELLED = {"qbittorrent": "qBittorrent", "flaresolverr": "FlareSolverr", "gluetun": "VPN"}


def spelled(service):
    return SPELLED.get(service, service.capitalize())


INCLUDED = {
    "bazarr": Tool(
        "Bazarr", ("bazarr",), "Trouve les sous-titres tout seul.", "Finds subtitles by itself.",
        "Sans lui, tu cherches les sous-titres toi-même.", "Without it, you look for subtitles yourself.", 260, 656,
        docs="https://wiki.bazarr.media/"),
    "recyclarr": Tool(
        "Recyclarr", ("recyclarr",), "Règle la qualité d'image d'après les conseils de la communauté.",
        "Sets the picture quality from the advice of the community.",
        "Sans lui, Radarr et Sonarr gardent leurs réglages d'origine, sans préférence de langue ni de version.",
        "Without it, Radarr and Sonarr keep their factory settings, with no preference of language or release.", 165, 259,
        docs="https://recyclarr.dev/"),
    "unpackerr": Tool(
        "Unpackerr", ("unpackerr",), "Décompresse les téléchargements en archive.", "Unpacks downloads that come as archives.",
        "Sans lui, un film livré en archive reste bloqué.", "Without it, a movie that comes as an archive stays stuck.", 6, 60,
        docs="https://unpackerr.zip/"),
    "flaresolverr": Tool(
        "FlareSolverr", ("flaresolverr",), "Passe la page de vérification de certaines sources.",
        "Gets past the check page of some sources.",
        "Sans lui, quelques sources refusent de répondre.", "Without it, a few sources refuse to answer.", 135, 1070,
        docs="https://github.com/FlareSolverr/FlareSolverr"),
    "keeper": Tool(
        "Keeper", ("keeper",), "Met à jour, sauvegarde et fait le ménage depuis le tableau de bord.",
        "Updates, backs up and cleans from the dashboard.",
        "Sans lui, tu tapes les commandes toi-même. Il contrôle Docker, donc tout cet ordinateur.",
        "Without it, you type the commands yourself. It controls Docker, so this whole computer.", 24, 0, root=True),
}
EXTRAS = {
    "reading": Tool(
        "Lire + Kavita", ("lire", "kavita"), "Demande et lis tes mangas, BD et livres.", "Ask for and read your manga, comics and books.",
        "Pour lire sur tablette, téléphone ou ordinateur.", "For reading on a tablet, phone or computer.", 490, 1000,
        ("manga", "comics", "books"), docs="https://github.com/Joopinhontas/lire"),
    "audiobookshelf": Tool(
        "Audiobookshelf", ("audiobookshelf",), "Écoute tes livres audio et podcasts, et reprend où tu en étais.",
        "Plays your audiobooks and podcasts, and remembers where you were.",
        "Pour la voiture, le train ou le soir. Applications mobiles.", "For the car, the train or the evening. Mobile apps.", 75, 653,
        ("audiobooks", "podcasts"), docs="https://www.audiobookshelf.org/docs/"),
    "music": Tool(
        "Lidarr + Navidrome", ("navidrome", "lidarr"), "Range ta musique et l'écoute partout.", "Sorts your music and plays it everywhere.",
        "Pour ceux qui ont une collection d'albums.", "For people who own a collection of albums.", 110, 784,
        ("music",), docs="https://www.navidrome.org/docs/"),
    "portainer": Tool(
        "Portainer", ("portainer",), "Montre et pilote les conteneurs depuis une page.", "Shows and controls the containers from a page.",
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
         "what": {"fr": tool.fr, "en": tool.en}, "note": {"fr": tool.fr_note, "en": tool.en_note},
         "memory": tool.memory, "space": tool.space, "root": tool.root, "docs": tool.docs}
        for key, tool in TOOLS.items()
    ]
