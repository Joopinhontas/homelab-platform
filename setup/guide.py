"""Guided mode: the same installation, done by hand and explained.

Each lesson says what to do. Its check looks at the real folders, containers
and apps, and says precisely what is missing. The functions that do the work
are the ones of the automatic mode, in stack.py.
"""

import json
import re
import shlex

from folders import torrent_folders
from tools import TOOLS
from stack import PROFILES, Api, ApiError, Stack, StepError

# Lesson, and the steps of the automatic installation that it replaces.
LESSONS = (
    ("folders", ()),
    ("env", ("files",)),
    ("start", ("pull", "up")),
    ("qbittorrent", ("qbittorrent",)),
    ("radarr", ("radarr",)),
    ("sonarr", ("sonarr",)),
    ("prowlarr", ("prowlarr",)),
    ("recyclarr", ("recyclarr",)),
    ("bazarr", ("bazarr",)),
    ("jellyfin", ("jellyfin",)),
    ("seerr", ("seerr",)),
    ("check", ("check",)),
)
IDS = tuple(name for name, _ in LESSONS)
SAVED = ("lang", "audio", "quality", "username", "vpn", "vpn_country",
         "folders", "tools", "data_dir", "movies_dir", "shows_dir", "downloads_dir")


def to_save(raw, done):
    """What is kept on disk to go on later. No password and no key, ever."""
    answers = {name: raw[name] for name in SAVED if isinstance(raw.get(name), (str, bool, list))}
    return json.dumps({"answers": answers, "done": [name for name in IDS if name in done]})


def from_save(text):
    try:
        data = json.loads(text)
        answers = {name: data["answers"][name] for name in SAVED if name in data["answers"]}
        done = [name for name in IDS if name in data["done"]]
    except (ValueError, KeyError, TypeError):
        return None
    return {"answers": answers, "done": done}


def folder_list(layout):
    """Every folder that the stack needs on this computer."""
    downloads = layout["DOWNLOADS_DIR"]
    kind = layout["SETUP_FOLDERS"]
    found = [layout["MOVIES_DIR"], layout["SHOWS_DIR"]]
    found += [path for path in torrent_folders(kind, downloads).values() if path]
    if kind == "separate":
        found += [f"{layout['DATA_DIR']}/{end}" for end in ("media/movies", "media/tv-shows", "torrents")]
    return found


# ---- What the page shows ----

PASSWORD = {"fr": "le mot de passe choisi à l'étape Compte", "en": "the password chosen on the Account step"}


def action(fr, en, command="", app="", path="", values=()):
    return {"fr": fr, "en": en, "command": command, "app": app, "path": path,
            "values": [value(*item) for item in values]}


def value(name, what, secret=False):
    """A value to type in the field called `name`. PASSWORD is only a sentence."""
    said = what if isinstance(what, dict) else {"fr": str(what), "en": str(what)}
    return {"name": name, "copy": not isinstance(what, dict), "secret": secret, **said}


def lessons(stack, layout, root, docker="docker"):
    """The twelve lessons, with the exact values of this installation."""
    keys, user, audio = stack.keys, stack.username, stack.audio
    port = stack.ports["qbittorrent"]
    folders = folder_list(layout)
    french = stack.lang == "fr"
    profile = {"fr": "Français", "en": "English"}[stack.lang]

    def both(fr, en):
        return {"fr": fr, "en": en}

    # The names of the fields, as the apps write them.
    name_field, password_field = both("Nom d'utilisateur", "Username"), both("Mot de passe", "Password")
    host_field, key_field = both("Hôte", "Host"), both("Clé API", "API Key")
    login = [(both("Méthode d'authentification", "Authentication Method"), both("Formulaire (page de connexion)", "Forms (Login Page)")),
             (name_field, user), (password_field, PASSWORD)]

    def arr(name, app, root_folder, rename, clients):
        page = "/settings/mediamanagement"
        return [
            action(f"Ouvre {name}. La première fois, il te demande de choisir un accès.",
                   f"Open {name}. The first time, it asks you to choose how to sign in.",
                   app=app, values=login),
            action(f"Paramètres, Gestion des médias : coche « {rename['fr']} », puis enregistre en haut.",
                   f"Settings, Media Management: tick \"{rename['en']}\", then save at the top.", app=app, path=page),
            action("Même page, en bas : « Ajouter un dossier racine ».", "Same page, at the bottom: \"Add Root Folder\".",
                   values=[(both("Chemin", "Path"), root_folder)]),
            action(f"Paramètres, {clients} : bouton +, puis qBittorrent.", "Settings, Download Clients: + button, then qBittorrent.",
                   app=app, path="/settings/downloadclients",
                   values=[(host_field, "qbittorrent"), ("Port", port), (name_field, user), (password_field, PASSWORD),
                           (both("Catégorie", "Category"), app)]),
        ]

    def linked(name, app, number):
        return action(f"Paramètres, Applications : bouton +, puis {name}.", f"Settings, Apps: + button, then {name}.",
                      app="prowlarr", path="/settings/applications",
                      values=[("Prowlarr Server", "http://prowlarr:9696"), (f"{name} Server", f"http://{app}:{number}"),
                              ("API Key", keys[app], True)])

    def announce(name, app):
        return action(f"{name}, Paramètres, Connecter : bouton +, puis « Emby / Jellyfin ».",
                      f"{name}, Settings, Connect: + button, then \"Emby / Jellyfin\".",
                      app=app, path="/settings/connect",
                      values=[(host_field, "jellyfin"), ("Port", 8096),
                              (key_field, both("la clé arr-stack créée juste avant", "the arr-stack key you just created"))])

    def texts(title, goal, why, more, link):
        return {"title": title, "goal": goal, "why": why, "more": more, "link": link}

    torrents = stack.torrents
    movies, shows = both("Films", "Movies")[stack.lang], both("Séries", "Shows")[stack.lang]
    content = {
        "folders": (texts(
            both("Crée les dossiers", "Create the folders"),
            both("Donner une place à chaque chose.", "Give everything a place."),
            both("Les applications partagent ces dossiers. Bien rangés, un film passe des téléchargements à la bibliothèque sans être copié.",
                 "The apps share these folders. Well sorted, a movie goes from downloads to library without a copy.")
            if layout["HARDLINKS"] == "yes" else
            both("Les applications partagent ces dossiers. Ici, un film terminé sera copié vers la bibliothèque.",
                 "The apps share these folders. Here, a finished movie will be copied to the library."),
            both("Un hardlink, c'est deux noms pour un seul fichier. Il ne prend sa place qu'une fois, mais les deux noms doivent être sur le même disque.",
                 "A hardlink is two names for one file. It takes its space only once, but both names must be on the same disk."),
            "https://trash-guides.info/File-and-Folder-Structure/"),
            [action("Ouvre un second terminal et va dans le projet.", "Open a second terminal and go to the project.",
                    f"cd {shlex.quote(root)}"),
             action("Crée les dossiers.", "Create the folders.",
                    "mkdir -p " + " ".join(shlex.quote(path) for path in folders)),
             action("Regarde le résultat.", "Look at the result.",
                    "ls " + " ".join(shlex.quote(path) for path in dict.fromkeys((layout["MOVIES_DIR"], layout["SHOWS_DIR"], layout["DOWNLOADS_DIR"]))))]),
        "env": (texts(
            both("Pose les réglages", "Put the settings in place"),
            both("Donner à Docker tes dossiers, tes ports et tes clés.", "Give Docker your folders, ports and keys."),
            both("L'assistant a préparé les fichiers avec tes réponses et des clés tirées au hasard. Garde-les pour toi : une clé ouvre l'application.",
                 "The assistant prepared the files with your answers and random keys. Keep them private: a key opens the app."),
            both("Une clé API est un long mot de passe entre applications. Radarr s'en sert pour parler à Prowlarr sans connaître ton mot de passe.",
                 "An API key is a long password between apps. Radarr uses one to talk to Prowlarr without knowing your password."),
            "https://docs.docker.com/compose/how-tos/environment-variables/"),
            [action("Le fichier .env : tes dossiers, tes ports et tes clés. Les droits 600 le réservent à ton compte.",
                    "The .env file: your folders, ports and keys. Mode 600 keeps it for your account only.",
                    "install -m 600 .setup/env.new .env"),
             action("Les réglages de qBittorrent : ton identifiant, et l'empreinte de ton mot de passe.",
                    "The qBittorrent settings: your username, and a fingerprint of your password.",
                    "mkdir -p config/qbittorrent/qBittorrent && install -m 600 .setup/qBittorrent.conf config/qbittorrent/qBittorrent/"),
             action("Les réglages de Bazarr : sa clé.", "The Bazarr settings: its key.",
                    "mkdir -p config/bazarr/config && install -m 600 .setup/bazarr.yaml config/bazarr/config/config.yaml"),
             action("Lis tes réglages, puis quitte avec la touche q.", "Read your settings, then leave with the q key.", "less .env")]),
        "start": (texts(
            both("Démarre la stack", "Start the stack"),
            both("Télécharger puis lancer toutes les applications.", "Download, then start every app."),
            both("Le fichier docker-compose.yml décrit chaque application. Docker lit cette liste et fait le reste.",
                 "The docker-compose.yml file describes every app. Docker reads that list and does the rest."),
            both("Une image est l'application prête à l'emploi, un conteneur est cette image en marche. Un volume est un dossier de ton ordinateur ouvert au conteneur : tes réglages y survivent aux mises à jour.",
                 "An image is the ready-made app, a container is that image running. A volume is a folder of your computer opened to the container: your settings survive updates there."),
            "https://docs.docker.com/compose/"),
            [action("Télécharge les applications. C'est le plus long.", "Download the apps. This takes the longest.", f"{docker} compose pull"),
             action("Démarre-les.", "Start them.", f"{docker} compose up -d"),
             action("Vérifie l'état : tout doit être « Up ».", "Check the state: everything must be \"Up\".", f"{docker} compose ps")]),
        "qbittorrent": (texts(
            both("Range les téléchargements", "Sort the downloads"),
            both("Créer une catégorie pour les films et une pour les séries.", "Create one category for movies and one for shows."),
            both("Radarr et Sonarr marquent chaque téléchargement avec leur catégorie. qBittorrent sait alors où le poser, et chacun retrouve le sien.",
                 "Radarr and Sonarr mark each download with their category. qBittorrent then knows where to put it, and each app finds its own."),
            both("Le chemin commence par /data : c'est le nom de ton dossier vu de l'intérieur du conteneur.",
                 "The path starts with /data: that is the name of your folder seen from inside the container."),
            "https://github.com/qbittorrent/qBittorrent/wiki"),
            [action("Ouvre qBittorrent et connecte-toi.", "Open qBittorrent and sign in.", app="qbittorrent",
                    values=[(name_field, user), (password_field, PASSWORD)]),
             action("À gauche, sous « Catégories » : clic droit sur « Tous », puis « Ajouter une catégorie... ».", "On the left, under \"Categories\": right-click \"All\", then \"Add category...\".",
                    values=[(both("Catégorie", "Category"), "radarr"), (both("Chemin de sauvegarde", "Save path"), torrents["radarr"])]),
             action("Recommence pour les séries.", "Do it again for the shows.",
                    values=[(both("Catégorie", "Category"), "sonarr"), (both("Chemin de sauvegarde", "Save path"), torrents["sonarr"])])]),
        "radarr": (texts(
            both("Branche Radarr", "Connect Radarr"),
            both("Donner à Radarr un accès, un dossier de films et un téléchargeur.", "Give Radarr a login, a movies folder and a downloader."),
            both("Radarr cherche les films, les confie à qBittorrent, puis les range avec un nom propre.",
                 "Radarr finds the movies, hands them to qBittorrent, then files them under a clean name."),
            both("Entre conteneurs, l'adresse est le nom de l'application : « qbittorrent », pas localhost. Docker leur donne un réseau commun.",
                 "Between containers, the address is the name of the app: \"qbittorrent\", not localhost. Docker gives them a shared network."),
            "https://wiki.servarr.com/radarr"), arr("Radarr", "radarr", stack.movies, both("Renommer les films", "Rename Movies"), "Téléchargement")),
        "sonarr": (texts(
            both("Branche Sonarr", "Connect Sonarr"),
            both("La même chose, pour les séries.", "The same thing, for shows."),
            both("Sonarr suit chaque série épisode par épisode. Il partage qBittorrent avec Radarr, grâce à sa propre catégorie.",
                 "Sonarr follows each show episode by episode. It shares qBittorrent with Radarr, thanks to its own category."),
            both("Un réseau Docker isole la stack : les applications se parlent entre elles, le reste de la maison ne voit que les ports ouverts.",
                 "A Docker network isolates the stack: the apps talk to each other, the rest of the house only sees the open ports."),
            "https://wiki.servarr.com/sonarr"), arr("Sonarr", "sonarr", stack.shows, both("Renommer les épisodes", "Rename Episodes"), "Clients de télécharg.")),
        "prowlarr": (texts(
            both("Branche Prowlarr", "Connect Prowlarr"),
            both("Partager tes sources avec Radarr et Sonarr.", "Share your sources with Radarr and Sonarr."),
            both("Tu ajouteras tes sources une seule fois, ici. Prowlarr les recopie dans les deux autres.",
                 "You will add your sources only once, here. Prowlarr copies them to the other two."),
            both("Un indexeur est un catalogue où les applications cherchent. Certains sont protégés par une page Cloudflare : l'étiquette flaresolverr dit à Prowlarr de la passer.",
                 "An indexer is a catalog where the apps search. Some are behind a Cloudflare page: the flaresolverr tag tells Prowlarr to get past it."),
            "https://wiki.servarr.com/prowlarr"),
            [action("Ouvre Prowlarr et choisis l'accès.", "Open Prowlarr and choose how to sign in.", app="prowlarr", values=login),
             linked("Radarr", "radarr", 7878),
             linked("Sonarr", "sonarr", 8989),
             *([action("Paramètres, Indexeurs : bouton +, puis FlareSolverr.", "Settings, Indexers: + button, then FlareSolverr.",
                       app="prowlarr", path="/settings/indexers", values=[(both("Étiquettes", "Tags"), "flaresolverr"), (host_field, "http://flaresolverr:8191/")])]
               if "flaresolverr" in stack.tools else [])]),
        "recyclarr": (texts(
            both("Applique la qualité", "Apply the quality"),
            both("Remplir les profils de qualité de Radarr et Sonarr.", "Fill in the quality profiles of Radarr and Sonarr."),
            both("Régler ces notes à la main prend des heures. Recyclarr recopie celles des TRaSH Guides, puis les tient à jour chaque nuit.",
                 "Setting these scores by hand takes hours. Recyclarr copies the ones of the TRaSH Guides, then keeps them up to date every night."),
            both("Un profil dit quelles qualités accepter et laquelle préférer. En vérifiant, l'assistant y ajoute ta préférence de langue.",
                 "A profile says which qualities to accept and which one to prefer. When it checks, the assistant adds your language preference."),
            "https://recyclarr.dev/"),
            [action("Lance la synchronisation.", "Run the synchronization.", f"{docker} compose exec recyclarr recyclarr sync"),
             action(f"Regarde le profil « {stack.profile} » créé dans Radarr.", f"Look at the \"{stack.profile}\" profile created in Radarr.",
                    app="radarr", path="/settings/profiles")]),
        "bazarr": (texts(
            both("Branche Bazarr", "Connect Bazarr"),
            both("Trouver les sous-titres tout seul.", "Find the subtitles by itself."),
            both("Bazarr regarde les films de Radarr et les séries de Sonarr, puis cherche les sous-titres qui manquent.",
                 "Bazarr looks at the movies of Radarr and the shows of Sonarr, then finds the missing subtitles."),
            both("Chaque page a son bouton « Save » en haut. En vérifiant, l'assistant ajoute des sources de sous-titres sans compte.",
                 "Each page has its \"Save\" button at the top. When it checks, the assistant adds subtitle sources that need no account."),
            "https://wiki.bazarr.media/"),
            [action("Settings, Languages, Profiles : choisis ta langue, puis « Create profile » et « Apply changes ».", "Settings, Languages, Profiles: pick your language, then \"Create profile\" and \"Apply changes\".",
                    app="bazarr", path="/settings/languages/profiles", values=[("Languages Filter", "French" if french else "English"), ("Profile name", profile)]),
             action("Tout en bas, sous « Default Language Profiles » : active « Series » et « Movies » avec ce profil. Clique sur « Save ».",
                    "At the very bottom, under \"Default Language Profiles\": turn on \"Series\" and \"Movies\" with this profile. Click \"Save\"."),
             action("Settings, Library, Radarr : active-le.", "Settings, Library, Radarr: turn it on.", app="bazarr", path="/settings/library/radarr",
                    values=[("Address", "radarr"), ("Port", 7878), ("API Key", keys["radarr"], True)]),
             action("Settings, Library, Sonarr : pareil.", "Settings, Library, Sonarr: the same.", app="bazarr", path="/settings/library/sonarr",
                    values=[("Address", "sonarr"), ("Port", 8989), ("API Key", keys["sonarr"], True)]),
             action("Settings, Application, Security : protège l'accès.", "Settings, Application, Security: protect the access.",
                    app="bazarr", path="/settings/application/general",
                    values=[("Authentication", "Form"), ("Username", user), ("Password", PASSWORD)])]),
        "jellyfin": (texts(
            both("Prépare Jellyfin", "Set up Jellyfin"),
            both("Créer ton compte et tes deux bibliothèques.", "Create your account and your two libraries."),
            both("Jellyfin est ton lecteur : il montre les films rangés par Radarr et Sonarr. Ils le préviennent dès qu'un fichier arrive.",
                 "Jellyfin is your player: it shows what Radarr and Sonarr filed. They tell it as soon as a file arrives."),
            both("En vérifiant, l'assistant règle aussi la langue audio et la puce graphique, s'il y en a une.",
                 "When it checks, the assistant also sets the audio language and the graphics chip, if there is one."),
            "https://jellyfin.org/docs/"),
            [action("Ouvre Jellyfin et suis son assistant jusqu'au bout.", "Open Jellyfin and follow its assistant to the end.", app="jellyfin",
                    values=[(name_field, user), (password_field, PASSWORD)]),
             action("En chemin, ajoute deux médiathèques : une de films, une de séries.", "On the way, add two media libraries: one of movies, one of shows.",
                    values=[(movies, stack.movies), (shows, stack.shows)]),
             action("Tableau de bord, Clés API : bouton « Nouvelle clé API ».", "Dashboard, API Keys: \"New API Key\" button.", app="jellyfin", path="/web/#/dashboard/keys",
                    values=[(both("Nom de l'application", "App name"), "arr-stack")]),
             announce("Radarr", "radarr"), announce("Sonarr", "sonarr")]),
        "seerr": (texts(
            both("Branche Seerr", "Connect Seerr"),
            both("Ouvrir la page des demandes à toute la maison.", "Open the requests page to the whole house."),
            both("Seerr reconnaît les comptes de Jellyfin. Une demande part chez Radarr ou Sonarr, et le film arrive.",
                 "Seerr knows the accounts of Jellyfin. A request goes to Radarr or Sonarr, and the movie arrives."),
            both("C'est la seule page à montrer à ta famille : les réglages des autres applications restent chez toi.",
                 "It is the only page to show your family: the settings of the other apps stay with you."),
            "https://docs.seerr.dev/"),
            [action("Ouvre Seerr et clique sur « Configure Jellyfin ».", "Open Seerr and click \"Configure Jellyfin\".", app="seerr",
                    values=[("Jellyfin URL", "jellyfin"), ("Port", 8096), ("Email Address", f"{user}@localhost"), ("Username", user), ("Password", PASSWORD)]),
             action("« Sync Libraries », puis active les deux bibliothèques et « Continue ».", "\"Sync Libraries\", then turn both libraries on and \"Continue\"."),
             action("« Add Radarr Server » : coche « Default Server », remplis, clique sur « Test », puis choisis le profil et le dossier.", "\"Add Radarr Server\": tick \"Default Server\", fill in, click \"Test\", then pick the profile and the folder.",
                    values=[("Server Name", "Radarr"), ("Hostname or IP Address", "radarr"), ("Port", 7878), ("API Key", keys["radarr"], True),
                            ("Quality Profile", stack.profile), ("Root Folder", stack.movies)]),
             action("« Add Sonarr Server » : pareil.", "\"Add Sonarr Server\": the same.",
                    values=[("Server Name", "Sonarr"), ("Hostname or IP Address", "sonarr"), ("Port", 8989), ("API Key", keys["sonarr"], True),
                            ("Quality Profile", stack.profile), ("Root Folder", stack.shows)]),
             action("Termine avec « Finish Setup ».", "End with \"Finish Setup\".")]),
        "check": (texts(
            both("Vérifie tout", "Check everything"),
            both("Tester chaque liaison pour de vrai.", "Test every connection for real."),
            both("Chaque application interroge ses voisines avec les réglages que tu as saisis.",
                 "Each app calls its neighbors with the settings you typed."),
            both("Le même contrôle ferme l'installation automatique. Tu as construit exactement la même stack.",
                 "The same check ends the automatic installation. You built exactly the same stack."),
            "https://docs.docker.com/reference/cli/docker/compose/logs/"),
            [action("Si une application te semble bloquée, lis son journal.", "If an app looks stuck, read its log.",
                    f"{docker} compose logs --tail 20 radarr")]),
    }
    return [{"id": name, "auto": name != "check", **content[name][0], "actions": content[name][1]}
            for name in IDS if name not in TOOLS or name in stack.tools]


# ---- Checks ----


def missing(fr, en, detail=""):
    return {"fr": fr, "en": en, "detail": detail[-600:]}


def settings(resource):
    return {field["name"]: field.get("value") for field in resource["fields"]}


class Checks(Stack):
    """Looks at the apps without changing them. Each check returns what is missing."""

    patience = 20  # seconds given to an app that is still starting

    def verify(self, name):
        try:
            return getattr(self, f"verify_{name}")()
        except StepError as error:
            return [missing(error.fr, error.en)]
        except (ApiError, OSError) as error:
            shown = name.capitalize() if name != "qbittorrent" else "qBittorrent"
            if getattr(error, "status", 0) == 401:
                return [missing(f"{shown} refuse la clé du fichier .env. Relance « docker compose up -d ».",
                                f"{shown} refuses the key of the .env file. Run \"docker compose up -d\" again.")]
            return [missing(f"{shown} ne répond pas encore. Attends une minute et vérifie à nouveau.",
                            f"{shown} does not answer yet. Wait a minute and check again.")]

    @staticmethod
    def differs(problems, where, label, found, wanted, fr=""):
        """Says which field is wrong, what it holds and what it should hold."""
        if str(found if found is not None else "").rstrip("/") == str(wanted).rstrip("/"):
            return
        shown = str(found or "")
        if shown:
            problems.append(missing(f"{where} : « {fr or label} » contient « {shown} » au lieu de « {wanted} ».",
                                    f"{where}: \"{label}\" holds \"{shown}\" instead of \"{wanted}\"."))
        else:
            problems.append(missing(f"{where} : « {fr or label} » est vide, il faut « {wanted} ».",
                                    f"{where}: \"{label}\" is empty, it should be \"{wanted}\"."))

    def verify_qbittorrent(self):
        try:
            api = self.qbittorrent(self.patience)
        except StepError as error:
            if error.detail:
                raise
            return [missing("qBittorrent n'accepte pas l'identifiant et le mot de passe de l'étape Compte. Si tu viens de reprendre, relance ./install.sh et retape-le.",
                            "qBittorrent does not accept the username and password of the Account step. If you just came back, run ./install.sh again and retype it.")]
        problems = []
        existing = api("GET", "/api/v2/torrents/categories") or {}
        for category in ("radarr", "sonarr"):
            if category not in existing:
                problems.append(missing(f"Il manque la catégorie « {category} ».", f"The \"{category}\" category is missing."))
            else:
                self.differs(problems, f"qBittorrent, {category}", "Save path", existing[category].get("savePath"), self.torrents[category], "Chemin de sauvegarde")
        return problems

    def signs_in(self, api, name, path):
        """The login page is on, with the right username and password."""
        api.wait(path, name, self.patience)
        config = api("GET", "/config/host")
        if str(config["authenticationMethod"]).lower() != "forms":
            return [missing(f"{name} n'a pas encore de page de connexion. Choisis « Formulaire (page de connexion) ».",
                            f"{name} has no login page yet. Choose \"Forms (Login Page)\".")]
        base = Api(re.sub(r"/api/v\d+$", "", api.base))
        base("POST", "/login?returnUrl=/", form={"username": self.username, "password": self.password})
        if not isinstance(base("GET", "/initialize.json"), dict):
            return [missing(f"{name} n'accepte pas l'identifiant et le mot de passe de l'étape Compte. Corrige-les dans Paramètres, Général.",
                            f"{name} does not accept the username and password of the Account step. Fix them in Settings, General.")]
        return []

    def answers_well(self, api, path, resource, where):
        """The app's own test of a connection, as with its Test button."""
        for item in api("POST", f"{path}/testall"):
            if item["id"] == resource["id"] and not item["isValid"]:
                said = "; ".join(str(one.get("errorMessage", "")) for one in item.get("validationFailures", []))
                return [missing(f"{where} : le test échoue. {said}".strip(), f"{where}: the test fails. {said}".strip())]
        return []

    def _verify_arr(self, api, name, root, category_field, rename, label):
        problems = self.signs_in(api, name, "/system/status")
        if not api("GET", "/config/naming")[rename]:
            problems.append(missing(f"{name} : coche « {label['fr']} » et enregistre.", f"{name}: tick \"{label['en']}\" and save."))
        roots = [folder["path"].rstrip("/") for folder in api("GET", "/rootfolder")]
        if root not in roots:
            problems.append(missing(f"{name} : il manque le dossier racine « {root} ».", f"{name}: the root folder \"{root}\" is missing."))
            if roots:
                problems.append(missing(f"{name} a un autre dossier racine : « {roots[0]} ».", f"{name} has another root folder: \"{roots[0]}\"."))
        clients = [item for item in api("GET", "/downloadclient") if item["implementation"] == "QBittorrent"]
        if not clients:
            return [*problems, missing(f"{name} n'a pas de téléchargeur qBittorrent.", f"{name} has no qBittorrent download client.")]
        found, wrong = settings(clients[0]), []
        self.differs(wrong, f"{name}, qBittorrent", "Host", found.get("host"), "qbittorrent", "Hôte")
        self.differs(wrong, f"{name}, qBittorrent", "Port", found.get("port"), self.ports["qbittorrent"])
        self.differs(wrong, f"{name}, qBittorrent", "Category", found.get(category_field), api.app, "Catégorie")
        return problems + (wrong or self.answers_well(api, "/downloadclient", clients[0], f"{name}, qBittorrent"))

    def verify_radarr(self):
        return self._verify_arr(self.radarr, "Radarr", self.movies, "movieCategory", "renameMovies", missing("Renommer les films", "Rename Movies"))

    def verify_sonarr(self):
        return self._verify_arr(self.sonarr, "Sonarr", self.shows, "tvCategory", "renameEpisodes", missing("Renommer les épisodes", "Rename Episodes"))

    def verify_prowlarr(self):
        api = self.prowlarr
        problems = self.signs_in(api, "Prowlarr", "/system/status")
        have = {item["implementation"]: item for item in api("GET", "/applications")}
        for name, port in (("Radarr", 7878), ("Sonarr", 8989)):
            if name not in have:
                problems.append(missing(f"Il manque {name} dans Paramètres, Applications.", f"{name} is missing in Settings, Apps."))
                continue
            found, wrong = settings(have[name]), []
            self.differs(wrong, f"Prowlarr, {name}", "Prowlarr Server", found.get("prowlarrUrl"), "http://prowlarr:9696")
            self.differs(wrong, f"Prowlarr, {name}", f"{name} Server", found.get("baseUrl"), f"http://{name.lower()}:{port}")
            problems += wrong or self.answers_well(api, "/applications", have[name], f"Prowlarr, {name}")
        if "flaresolverr" not in self.tools:
            return problems
        proxies = [item for item in api("GET", "/indexerproxy") if item["implementation"] == "FlareSolverr"]
        if not proxies:
            return [*problems, missing("Il manque FlareSolverr dans Paramètres, Indexeurs.", "FlareSolverr is missing in Settings, Indexers.")]
        self.differs(problems, "Prowlarr, FlareSolverr", "Host", settings(proxies[0]).get("host"), "http://flaresolverr:8191", "Hôte")
        tags = {tag["id"]: tag["label"] for tag in api("GET", "/tag")}
        if "flaresolverr" not in [tags.get(one) for one in proxies[0]["tags"]]:
            problems.append(missing("FlareSolverr n'a pas l'étiquette « flaresolverr ».", "FlareSolverr does not have the \"flaresolverr\" tag."))
        return problems

    def verify_recyclarr(self):
        problems = []
        for name, api in (("Radarr", self.radarr), ("Sonarr", self.sonarr)):
            api.wait("/system/status", name, self.patience)
            have = [profile["name"] for profile in api("GET", "/qualityprofile")]
            for wanted in PROFILES.values():
                if wanted not in have:
                    problems.append(missing(f"{name} n'a pas encore le profil « {wanted} ».", f"{name} does not have the \"{wanted}\" profile yet."))
        return problems

    def verify_bazarr(self):
        api = Api(self.host("http://bazarr:6767"), {"X-API-KEY": self.keys["bazarr"]})
        api.wait("/api/system/status", "Bazarr", self.patience)
        found, problems = api("GET", "/api/system/settings"), []
        general, code = found["general"], "fr" if self.lang == "fr" else "en"
        profiles = {
            profile["profileId"]: [item["language"] for item in profile["items"]]
            for profile in api("GET", "/api/system/languages/profiles")
        }
        if not any(code in languages for languages in profiles.values()):
            problems.append(missing("Bazarr n'a pas de profil avec le français.", "Bazarr has no profile with English."))
        else:
            for kind, label in (("serie", "Series"), ("movie", "Movies")):
                chosen = str(general.get(f"{kind}_default_profile") or "")
                used = [ids for ids, languages in profiles.items() if code in languages and str(ids) == chosen]
                if not general.get(f"{kind}_default_enabled") or not used:
                    problems.append(missing(f"Bazarr : active ton profil par défaut pour « {label} ».", f"Bazarr: turn on your default profile for \"{label}\"."))
        for app, port in (("radarr", 7878), ("sonarr", 8989)):
            name = app.capitalize()
            if not general.get(f"use_{app}"):
                problems.append(missing(f"{name} n'est pas activé dans Bazarr.", f"{name} is not turned on in Bazarr."))
                continue
            self.differs(problems, f"Bazarr, {name}", "Address", found[app]["ip"], app)
            self.differs(problems, f"Bazarr, {name}", "Port", found[app]["port"], port)
            if found[app]["apikey"] != self.keys[app]:
                problems.append(missing(f"Bazarr, {name} : ce n'est pas la bonne clé API.", f"Bazarr, {name}: this is not the right API key."))
        if found["auth"]["type"] != "form" or found["auth"]["username"] != self.username:
            problems.append(missing(f"Bazarr n'est pas protégé : choisis « Form » avec l'identifiant {self.username}.",
                                    f"Bazarr is not protected: choose \"Form\" with the username {self.username}."))
        return problems

    def verify_jellyfin(self):
        info = self.jellyfin.wait("/System/Info/Public", "Jellyfin", self.patience)
        if not isinstance(info, dict) or not info.get("StartupWizardCompleted"):
            return [missing("L'assistant de Jellyfin n'est pas terminé.", "The Jellyfin assistant is not finished.")]
        self._jellyfin_login()
        problems = []
        places = [place for folder in self.jellyfin("GET", "/Library/VirtualFolders") for place in folder.get("Locations", [])]
        for path in (self.movies, self.shows):
            if path not in places:
                problems.append(missing(f"Aucune médiathèque ne contient « {path} ».", f"No media library holds \"{path}\"."))
        if "arr-stack" not in [item["AppName"] for item in self.jellyfin("GET", "/Auth/Keys")["Items"]]:
            problems.append(missing("Il manque la clé API nommée « arr-stack ».", "The API key named \"arr-stack\" is missing."))
        for name, api in (("Radarr", self.radarr), ("Sonarr", self.sonarr)):
            hooks = [item for item in api("GET", "/notification") if item["implementation"] == "MediaBrowser"]
            if not hooks:
                problems.append(missing(f"{name} ne prévient pas encore Jellyfin (Paramètres, Connecter).", f"{name} does not tell Jellyfin yet (Settings, Connect)."))
                continue
            wrong = []
            self.differs(wrong, f"{name}, Connect", "Host", settings(hooks[0]).get("host"), "jellyfin", "Hôte")
            problems += wrong or self.answers_well(api, "/notification", hooks[0], f"{name}, Connect")
        return problems

    def verify_seerr(self):
        api = Api(self.host("http://seerr:5055") + "/api/v1")
        api.wait("/status", "Seerr", self.patience)
        if not api("GET", "/settings/public").get("initialized"):
            return [missing("L'assistant de Seerr n'est pas terminé.", "The Seerr assistant is not finished.")]
        try:
            api("POST", "/auth/jellyfin", {"username": self.username, "password": self.password})
        except ApiError:
            return [missing("Seerr n'accepte pas ton compte Jellyfin.", "Seerr does not accept your Jellyfin account.")]
        problems = []
        if sum(bool(library["enabled"]) for library in api("GET", "/settings/jellyfin/library")) < 2:
            problems.append(missing("Active les deux bibliothèques (Settings, Jellyfin).", "Turn both libraries on (Settings, Jellyfin)."))
        for kind, root in (("radarr", self.movies), ("sonarr", self.shows)):
            name = kind.capitalize()
            servers = [one for one in api("GET", f"/settings/{kind}") if one["hostname"] == kind]
            if not servers:
                problems.append(missing(f"Seerr n'a pas de serveur {name} avec le nom d'hôte « {kind} ».", f"Seerr has no {name} server with the hostname \"{kind}\"."))
                continue
            self.differs(problems, f"Seerr, {name}", "Quality Profile", servers[0].get("activeProfileName"), self.profile_in(getattr(self, kind))["name"])
            self.differs(problems, f"Seerr, {name}", "Root Folder", servers[0].get("activeDirectory"), root)
            if not servers[0].get("isDefault"):
                problems.append(missing(f"Seerr : coche {name} comme serveur par défaut.", f"Seerr: tick {name} as the default server."))
        return problems

    def verify_check(self):
        return [missing(f"La liaison {name} ne répond pas.", f"The {name} connection does not answer.") for name in self.check()]


def read_facts(text):
    """Turns what install.sh saw of the folders and settings into problems."""
    problems = {"folders": [], "env": []}
    for line in text.splitlines():
        kind, _, rest = line.partition("\t")
        if kind == "nofolder":
            problems["folders"].append(missing(f"Ce dossier n'existe pas : {rest}", f"This folder does not exist: {rest}"))
        elif kind == "closed":
            problems["folders"].append(missing(f"Ton compte ne peut pas écrire dans {rest}", f"Your account cannot write to {rest}"))
        elif kind == "noenv":
            problems["env"].append(missing("Le fichier .env n'est pas encore là.", "The .env file is not there yet."))
        elif kind == "openenv":
            problems["env"].append(missing("Le fichier .env est lisible par d'autres comptes. Lance : chmod 600 .env",
                                           "Other accounts can read the .env file. Run: chmod 600 .env"))
        elif kind == "line":
            problems["env"].append(missing(f"Dans .env, la ligne {rest} manque ou a changé.", f"In .env, the {rest} line is missing or has changed."))
        elif kind == "noconf":
            problems["env"].append(missing(f"Ce fichier manque : {rest}", f"This file is missing: {rest}"))
    return problems


def read_containers(text):
    states = dict(line.partition("\t")[::2] for line in text.splitlines())
    absent = [name for name, state in states.items() if state in ("", "created")]
    problems = [
        missing(f"{name} est arrêté ({state}). Lis son journal : docker compose logs {name}",
                f"{name} is stopped ({state}). Read its log: docker compose logs {name}")
        for name, state in states.items() if name not in absent and state != "running"
    ]
    if absent:
        problems.insert(0, missing(f"Pas encore démarré : {', '.join(absent)}.", f"Not started yet: {', '.join(absent)}."))
    return problems
