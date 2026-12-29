"use strict";

/* The apps: name, and what each one is for, in one sentence for a beginner.
   The only list: the map, the shortcuts, the tools and the guided lessons use it.
   Strict JSON between the outer braces, because tools.py reads it too. */

const ABOUT = {
  "seerr": {"name": "Seerr", "fr": "La page où demander un film ou une série. Le reste se fait tout seul.", "en": "The page where you ask for a movie or a show. The rest happens by itself."},
  "jellyfin": {"name": "Jellyfin", "fr": "Ton lecteur : tes films et tes séries, sur la télé, l'ordinateur ou le téléphone.", "en": "Your player: your movies and shows, on the TV, the computer or the phone."},
  "prowlarr": {"name": "Prowlarr", "fr": "Garde la liste de tes sources et la donne à Radarr et Sonarr.", "en": "Keeps the list of your sources and hands it to Radarr and Sonarr."},
  "radarr": {"name": "Radarr", "fr": "Cherche les films demandés, les fait télécharger, puis les range.", "en": "Looks for the movies you asked for, has them downloaded, then files them."},
  "sonarr": {"name": "Sonarr", "fr": "Cherche les épisodes de tes séries, les fait télécharger, puis les range.", "en": "Looks for the episodes of your shows, has them downloaded, then files them."},
  "qbittorrent": {"name": "qBittorrent", "fr": "Télécharge ce que Radarr et Sonarr ont trouvé.", "en": "Downloads what Radarr and Sonarr found."},
  "bazarr": {"name": "Bazarr", "fr": "Trouve les sous-titres de tes films et séries, tout seul.", "en": "Finds the subtitles of your movies and shows, by itself."},
  "gluetun": {"name": "VPN", "fr": "Cache ton adresse Internet pendant les téléchargements.", "en": "Hides your internet address during downloads."},
  "recyclarr": {"name": "Recyclarr", "fr": "Apprend à Radarr et Sonarr quelle qualité d'image choisir.", "en": "Teaches Radarr and Sonarr which picture quality to pick."},
  "unpackerr": {"name": "Unpackerr", "fr": "Décompresse les téléchargements pour que Radarr et Sonarr puissent les ranger.", "en": "Unpacks the downloads so that Radarr and Sonarr can file them."},
  "flaresolverr": {"name": "FlareSolverr", "fr": "Aide Prowlarr à ouvrir les sources qui vérifient leurs visiteurs.", "en": "Helps Prowlarr open the sources that check their visitors."},
  "lire": {"name": "Lire", "fr": "La page où demander un manga, une BD ou un livre.", "en": "The page where you ask for a manga, a comic or a book."},
  "kavita": {"name": "Kavita", "fr": "Ta bibliothèque, pour lire tes mangas, BD et livres.", "en": "Your library, to read your manga, comics and books."},
  "audiobookshelf": {"name": "Audiobookshelf", "fr": "Joue tes livres audio et podcasts, et reprend où tu en étais.", "en": "Plays your audiobooks and podcasts, and remembers where you were."},
  "navidrome": {"name": "Navidrome", "fr": "Joue ta musique, à la maison comme dehors.", "en": "Plays your music, at home and outside."},
  "lidarr": {"name": "Lidarr", "fr": "Cherche les albums que tu veux, les fait télécharger, puis les range.", "en": "Looks for the albums you want, has them downloaded, then files them."},
  "portainer": {"name": "Portainer", "fr": "Montre les conteneurs de cet ordinateur et permet de les piloter.", "en": "Shows the containers of this computer and lets you control them."},
  "grafana": {"name": "Grafana", "fr": "Dessine les courbes de cet ordinateur et de tes applications.", "en": "Draws the charts of this computer and of your apps."},
  "dashboard": {"name": "Dashboard", "fr": "Cette page.", "en": "This page."},
  "keeper": {"name": "Keeper", "fr": "Met à jour, sauvegarde et fait le ménage depuis le tableau de bord.", "en": "Updates, backs up and cleans from the dashboard."}
};
