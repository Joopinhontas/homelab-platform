"use strict";

/* Pictures of the guides. Written by setup/tests/shots.cjs. */
const SHOTS = {
 "radarr-import": {
  "app": "Radarr 7.1.2.11103",
  "fr": {
   "file": "shot-radarr-import-fr.webp",
   "width": 1197,
   "height": 450,
   "alt": "Radarr, import de la bibliothèque : en bas, le choix « Surveiller » puis le bouton d'import.",
   "legend": [
    "Surveiller : choisis « Aucun »",
    "Importer"
   ]
  },
  "en": {
   "file": "shot-radarr-import-en.webp",
   "width": 1196,
   "height": 450,
   "alt": "Radarr, Library Import: at the bottom, the Monitor choice, then the import button.",
   "legend": [
    "Monitor: pick \"None\"",
    "Import"
   ]
  }
 },
 "radarr-delete": {
  "app": "Radarr 7.1.2.11103",
  "fr": {
   "file": "shot-radarr-delete-fr.webp",
   "width": 1230,
   "height": 450,
   "alt": "Radarr, fenêtre de suppression d'un film : la case des fichiers, puis le bouton Supprimer.",
   "legend": [
    "Coche la suppression des fichiers",
    "Supprimer"
   ]
  },
  "en": {
   "file": "shot-radarr-delete-en.webp",
   "width": 1230,
   "height": 450,
   "alt": "Radarr, the window that deletes a movie: the files box, then the Delete button.",
   "legend": [
    "Tick the deletion of the files",
    "Delete"
   ]
  }
 },
 "qbit-delete": {
  "app": "qBittorrent 5.3.2",
  "fr": {
   "file": "shot-qbit-delete-fr.webp",
   "width": 1020,
   "height": 450,
   "alt": "qBittorrent, fenêtre de suppression : la case qui efface aussi les fichiers, puis le bouton de confirmation.",
   "legend": [
    "Coche pour effacer aussi les fichiers",
    "Confirme"
   ]
  },
  "en": {
   "file": "shot-qbit-delete-en.webp",
   "width": 1020,
   "height": 450,
   "alt": "qBittorrent, removal window: the box that also deletes the files, then the confirmation button.",
   "legend": [
    "Tick to delete the files too",
    "Confirm"
   ]
  }
 },
 "jellyfin-user": {
  "app": "Jellyfin 12.4.0",
  "fr": {
   "file": "shot-jellyfin-user-fr.webp",
   "width": 1020,
   "height": 450,
   "alt": "Jellyfin, Tableau de bord, Utilisateurs : le bouton qui ajoute un compte.",
   "legend": [
    "Ajouter un utilisateur"
   ]
  },
  "en": {
   "file": "shot-jellyfin-user-en.webp",
   "width": 1020,
   "height": 450,
   "alt": "Jellyfin, Dashboard, Users: the button that adds an account.",
   "legend": [
    "Add a user"
   ]
  }
 },
 "bazarr-providers": {
  "app": "Bazarr 1.6.3",
  "fr": {
   "file": "shot-bazarr-providers.webp",
   "width": 1668,
   "height": 705,
   "alt": "Bazarr, Settings, Providers : la carte avec un signe plus, et le bouton Save en haut.",
   "legend": [
    "La carte + ajoute une source de sous-titres",
    "Save enregistre"
   ]
  },
  "en": {
   "file": "shot-bazarr-providers.webp",
   "width": 1668,
   "height": 705,
   "alt": "Bazarr, Settings, Providers: the card with a plus sign, and the Save button at the top.",
   "legend": [
    "The + card adds a source of subtitles",
    "Save"
   ]
  }
 },
 "bazarr-profile": {
  "app": "Bazarr 1.6.3",
  "fr": {
   "file": "shot-bazarr-profile.webp",
   "width": 1020,
   "height": 450,
   "alt": "Bazarr, Settings, Languages, onglet Profiles : le bouton Create profile, en haut à droite.",
   "legend": [
    "Create profile crée un profil"
   ]
  },
  "en": {
   "file": "shot-bazarr-profile.webp",
   "width": 1020,
   "height": 450,
   "alt": "Bazarr, Settings, Languages, Profiles tab: the Create profile button, at the top right.",
   "legend": [
    "Create profile"
   ]
  }
 },
 "prowlarr-add": {
  "app": "Prowlarr 3.2.1.5871",
  "fr": {
   "file": "shot-prowlarr-add-fr.webp",
   "width": 1020,
   "height": 450,
   "alt": "Prowlarr, page Indexeurs : le bouton « Ajouter un indexeur » est en haut à gauche.",
   "legend": [
    "Ajouter un indexeur"
   ]
  },
  "en": {
   "file": "shot-prowlarr-add-en.webp",
   "width": 1020,
   "height": 450,
   "alt": "Prowlarr, Indexers page: the \"Add Indexer\" button is at the top left.",
   "legend": [
    "Add Indexer"
   ]
  }
 },
 "prowlarr-apps": {
  "app": "Prowlarr 3.2.1.5871",
  "fr": {
   "file": "shot-prowlarr-apps-fr.webp",
   "width": 1020,
   "height": 450,
   "alt": "Prowlarr, Paramètres, Applications : une grande carte avec un signe plus.",
   "legend": [
    "La carte + ajoute une application"
   ]
  },
  "en": {
   "file": "shot-prowlarr-apps-en.webp",
   "width": 1020,
   "height": 450,
   "alt": "Prowlarr, Settings, Apps: a large card with a plus sign.",
   "legend": [
    "The + card adds an app"
   ]
  }
 },
 "radarr-root": {
  "app": "Radarr 7.1.2.11103",
  "fr": {
   "file": "shot-radarr-root-fr.webp",
   "width": 1020,
   "height": 450,
   "alt": "Radarr, bas de la page Gestion des médias : la liste des dossiers racine et son bouton d'ajout.",
   "legend": [
    "Ajouter un dossier racine"
   ]
  },
  "en": {
   "file": "shot-radarr-root-en.webp",
   "width": 1020,
   "height": 450,
   "alt": "Radarr, bottom of the Media Management page: the list of root folders and its button.",
   "legend": [
    "Add Root Folder"
   ]
  }
 },
 "radarr-client": {
  "app": "Radarr 7.1.2.11103",
  "fr": {
   "file": "shot-radarr-client-fr.webp",
   "width": 1020,
   "height": 450,
   "alt": "Radarr, page des clients de téléchargement : une grande carte avec un signe plus.",
   "legend": [
    "La carte + ajoute un client"
   ]
  },
  "en": {
   "file": "shot-radarr-client-en.webp",
   "width": 1020,
   "height": 450,
   "alt": "Radarr, Download Clients page: a large card with a plus sign.",
   "legend": [
    "The + card adds a client"
   ]
  }
 },
 "qbit-category": {
  "app": "qBittorrent 5.3.2",
  "fr": {
   "file": "shot-qbit-category-fr.webp",
   "width": 1020,
   "height": 450,
   "alt": "qBittorrent, colonne de gauche : le menu du clic droit sur les catégories.",
   "legend": [
    "Ajouter une catégorie"
   ]
  },
  "en": {
   "file": "shot-qbit-category-en.webp",
   "width": 1020,
   "height": 450,
   "alt": "qBittorrent, left column: the right-click menu of the categories.",
   "legend": [
    "Add category"
   ]
  }
 },
 "jellyfin-key": {
  "app": "Jellyfin 12.4.0",
  "fr": {
   "file": "shot-jellyfin-key-fr.webp",
   "width": 1020,
   "height": 450,
   "alt": "Jellyfin, Tableau de bord, Clés API : le bouton Nouvelle clé API.",
   "legend": [
    "Nouvelle clé API"
   ]
  },
  "en": {
   "file": "shot-jellyfin-key-en.webp",
   "width": 1020,
   "height": 450,
   "alt": "Jellyfin, Dashboard, API Keys: the New API Key button.",
   "legend": [
    "New API Key"
   ]
  }
 },
 "jellyfin-forgot": {
  "app": "Jellyfin 12.4.0",
  "fr": {
   "file": "shot-jellyfin-forgot-fr.webp",
   "width": 1446,
   "height": 450,
   "alt": "Jellyfin, page de connexion : le bouton Mot de passe oublié.",
   "legend": [
    "Mot de passe oublié"
   ]
  },
  "en": {
   "file": "shot-jellyfin-forgot-en.webp",
   "width": 1446,
   "height": 450,
   "alt": "Jellyfin, login page: the Forgot Password button.",
   "legend": [
    "Forgot Password"
   ]
  }
 },
 "seerr-request": {
  "app": "Seerr 3.5.2",
  "fr": {
   "file": "shot-seerr-request-fr.webp",
   "width": 1020,
   "height": 450,
   "alt": "Seerr, page d'un film : le bouton Demander à droite du titre.",
   "legend": [
    "Demander"
   ]
  },
  "en": {
   "file": "shot-seerr-request-en.webp",
   "width": 1020,
   "height": 450,
   "alt": "Seerr, page of a movie: the Request button, right of the title.",
   "legend": [
    "Request"
   ]
  }
 },
 "seerr-import": {
  "app": "Seerr 3.5.2",
  "fr": {
   "file": "shot-seerr-import-fr.webp",
   "width": 1020,
   "height": 450,
   "alt": "Seerr, page Utilisateurs : le bouton qui importe les utilisateurs de Jellyfin.",
   "legend": [
    "Importer des utilisateurs Jellyfin"
   ]
  },
  "en": {
   "file": "shot-seerr-import-en.webp",
   "width": 1020,
   "height": 450,
   "alt": "Seerr, Users page: the button that imports the users of Jellyfin.",
   "legend": [
    "Import Jellyfin Users"
   ]
  }
 }
};
