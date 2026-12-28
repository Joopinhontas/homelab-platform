"use strict";

/* The guides of the dashboard, readable without internet.
   {radarr} links to your own app, [text](address) to a page. Each item of `body`
   is a paragraph, or has one key: title, steps, list, run (a command) or note. */

const BACKUP = "docker compose stop && (umask 077; tar czf ../media-stack-backup.tgz .env config); docker compose start";

const GUIDES = [
  {
    id: "start",
    fr: {
      title: "Premiers pas",
      lead: "De la demande au film, en cinq minutes.",
      body: [
        { steps: [
          "[Ajoute au moins une source](#sources). C'est la seule chose que l'installation ne fait pas.",
          "Ouvre {seerr}, connecte-toi, cherche un film et appuie sur **Demander**.",
          "{radarr} choisit la meilleure version, {qbittorrent} la télécharge, puis le film est rangé et {bazarr} cherche les sous-titres.",
          "Regarde-le dans {jellyfin}.",
        ] },
        "Pour une série, c'est pareil, avec {sonarr} à la place de Radarr.",
        { title: "Les mots à connaître" },
        { list: [
          "**Source** (ou indexeur) : un site où chercher.",
          "**Partage** (ou seed) : après le téléchargement, ton ordinateur envoie le fichier aux autres. Certains sites l'exigent.",
          "**Hardlink** : un seul fichier, visible à deux endroits. Le film est à la fois partagé et rangé, sans prendre deux fois sa place.",
        ] },
      ],
    },
    en: {
      title: "First steps",
      lead: "From the request to the movie, in five minutes.",
      body: [
        { steps: [
          "[Add at least one source](#sources). It is the only thing the installation does not do.",
          "Open {seerr}, sign in, search for a movie and press **Request**.",
          "{radarr} picks the best version, {qbittorrent} downloads it, then the movie is sorted and {bazarr} looks for subtitles.",
          "Watch it in {jellyfin}.",
        ] },
        "Shows work the same way, with {sonarr} instead of Radarr.",
        { title: "Words to know" },
        { list: [
          "**Source** (or indexer): a site to search on.",
          "**Sharing** (or seeding): after a download, your computer sends the file to others. Some sites require it.",
          "**Hardlink**: one file, visible in two places. The movie is shared and sorted at once, without taking its space twice.",
        ] },
      ],
    },
    docs: [["Seerr", "https://docs.seerr.dev"], ["Jellyfin", "https://jellyfin.org/docs/"]],
  },
  {
    id: "sources",
    fr: {
      title: "Ajouter ses sources",
      lead: "À faire une fois, dans Prowlarr. Il les donne ensuite à Radarr et Sonarr.",
      body: [
        { steps: [
          "Ouvre {prowlarr}, puis **Indexers** et **Add Indexer**.",
          "Choisis un site auquel tu as le droit d'accéder. Un site **Public** marche tout de suite, un site **Private** demande ton compte.",
          "Appuie sur **Test**, puis sur **Save**.",
          "Attends une minute : la source apparaît seule dans {radarr} et {sonarr}, dans **Settings**, **Indexers**.",
        ] },
        { title: "Le test échoue" },
        { list: [
          "Le message parle de **Cloudflare** : dans la fiche de la source, ajoute l'étiquette `flaresolverr` dans **Tags**.",
          "Le site est bloqué par ton fournisseur Internet, ou en panne : essaie-le dans ton navigateur.",
        ] },
        { note: "utilise des sources et des contenus que tu as le droit d'obtenir dans ton pays." },
      ],
    },
    en: {
      title: "Add your sources",
      lead: "To do once, in Prowlarr. It then hands them to Radarr and Sonarr.",
      body: [
        { steps: [
          "Open {prowlarr}, then **Indexers** and **Add Indexer**.",
          "Pick a site you are allowed to use. A **Public** site works at once, a **Private** one asks for your account.",
          "Press **Test**, then **Save**.",
          "Wait a minute: the source shows up by itself in {radarr} and {sonarr}, under **Settings**, **Indexers**.",
        ] },
        { title: "The test fails" },
        { list: [
          "The message mentions **Cloudflare**: in the settings of the source, add the tag `flaresolverr` under **Tags**.",
          "The site is blocked by your internet provider, or down: try it in your browser.",
        ] },
        { note: "use sources and content you are allowed to get in your country." },
      ],
    },
    docs: [["Prowlarr", "https://wiki.servarr.com/prowlarr"]],
  },
  {
    id: "watch",
    fr: {
      title: "Demander et regarder en famille",
      lead: "Un compte par personne, chacun avec sa reprise de lecture.",
      body: [
        { title: "Créer un compte" },
        { steps: [
          "Dans {jellyfin}, ouvre **Tableau de bord**, **Utilisateurs**, puis le bouton **+**.",
          "Donne un nom et un mot de passe. Laisse la case administrateur vide.",
          "Dans {seerr}, ouvre **Utilisateurs**, **Importer des utilisateurs Jellyfin**.",
        ] },
        "La personne se connecte partout avec ce compte. Elle voit les raccourcis de cette page, mais pas l'aide-mémoire : il est réservé aux administrateurs.",
        { title: "Accepter les demandes" },
        "Par défaut, tu valides chaque demande des autres dans {seerr}, onglet **Demandes**. Pour accepter d'office, donne le droit **Approbation automatique** à l'utilisateur.",
      ],
    },
    en: {
      title: "Request and watch as a family",
      lead: "One account each, so everyone resumes where they stopped.",
      body: [
        { title: "Create an account" },
        { steps: [
          "In {jellyfin}, open **Dashboard**, **Users**, then the **+** button.",
          "Enter a name and a password. Leave the administrator box empty.",
          "In {seerr}, open **Users**, **Import Jellyfin Users**.",
        ] },
        "That person signs in everywhere with this account. They see the shortcuts of this page, but not the cheat sheet: it is for administrators only.",
        { title: "Approve requests" },
        "By default, you approve the requests of others in {seerr}, **Requests** tab. To accept them all, give the **Auto-Approve** permission to the user.",
      ],
    },
    docs: [["Seerr", "https://docs.seerr.dev"], ["Jellyfin", "https://jellyfin.org/docs/general/server/users/"]],
  },
  {
    id: "devices",
    fr: {
      title: "Télé et téléphone",
      lead: "L'application Jellyfin est gratuite. Il suffit de lui donner l'adresse de ton serveur.",
      body: [
        { steps: [
          "Installe **Jellyfin** depuis la boutique de ta télé, de ton boîtier ou de ton téléphone.",
          "Quand elle demande un serveur, tape l'adresse « Depuis la maison » de Jellyfin. Elle est dans l'[aide-mémoire](#sheet).",
          "Connecte-toi avec ton compte.",
        ] },
        { list: [
          "Pas d'application pour ta télé ? Un boîtier Android TV, Google TV ou Fire TV fait l'affaire.",
          "L'image saccade ? Dans l'application, baisse la qualité, ou relie la télé par câble plutôt qu'en Wi-Fi.",
          "L'adresse ne répond plus un jour ? Ta box l'a changée. Relance `./install.sh`, puis réserve l'adresse du serveur dans les réglages DHCP de la box.",
        ] },
      ],
    },
    en: {
      title: "TV and phone",
      lead: "The Jellyfin app is free. Just give it the address of your server.",
      body: [
        { steps: [
          "Install **Jellyfin** from the store of your TV, streaming stick or phone.",
          "When it asks for a server, type the \"From your home\" address of Jellyfin. It is in the [cheat sheet](#sheet).",
          "Sign in with your account.",
        ] },
        { list: [
          "No app for your TV? An Android TV, Google TV or Fire TV stick does the job.",
          "The picture stutters? Lower the quality in the app, or connect the TV with a cable instead of Wi-Fi.",
          "The address stops answering one day? Your router changed it. Run `./install.sh` again, then reserve the address of the server in the DHCP settings of the router.",
        ] },
      ],
    },
    docs: [["Applications Jellyfin / Jellyfin apps", "https://jellyfin.org/downloads/clients/"]],
  },
  {
    id: "subtitles",
    fr: {
      title: "Sous-titres",
      lead: "Bazarr les cherche tout seul après chaque téléchargement.",
      body: [
        "Des sources sans compte sont déjà actives. Pour en trouver bien plus, ajoute un compte gratuit :",
        { steps: [
          "Crée un compte sur [opensubtitles.com](https://www.opensubtitles.com).",
          "Dans {bazarr}, ouvre **Settings**, **Providers**, et ajoute **OpenSubtitles.com** avec ce compte.",
          "Appuie sur **Save** en haut de la page.",
        ] },
        { title: "Il manque des sous-titres" },
        { list: [
          "Dans Bazarr, ouvre le film et appuie sur la loupe pour voir ce qui existe.",
          "Ils sont décalés ? Dans le même écran, choisis **Sync** sur le sous-titre.",
          "Un film sorti hier n'en a souvent pas encore. Bazarr réessaie tout seul.",
        ] },
      ],
    },
    en: {
      title: "Subtitles",
      lead: "Bazarr looks for them by itself after each download.",
      body: [
        "Sources without an account are already on. To find many more, add a free account:",
        { steps: [
          "Create an account on [opensubtitles.com](https://www.opensubtitles.com).",
          "In {bazarr}, open **Settings**, **Providers**, and add **OpenSubtitles.com** with this account.",
          "Press **Save** at the top of the page.",
        ] },
        { title: "Subtitles are missing" },
        { list: [
          "In Bazarr, open the movie and press the magnifying glass to see what exists.",
          "They are out of sync? On the same screen, pick **Sync** on the subtitle.",
          "A movie released yesterday often has none yet. Bazarr tries again by itself.",
        ] },
      ],
    },
    docs: [["Bazarr", "https://wiki.bazarr.media"]],
  },
  {
    id: "vpn",
    fr: {
      title: "VPN : l'ajouter, le vérifier",
      lead: "Très important : sans VPN, ton adresse Internet est visible par tous ceux qui partagent le même fichier.",
      body: [
        "Le développeur de ce projet utilise lui-même Proton VPN. Il faut un abonnement payant : l'offre gratuite n'accepte pas ce type de téléchargement.",
        { title: "L'ajouter" },
        { steps: [
          "Dans ton compte Proton VPN, ouvre **Téléchargements**, **Configuration WireGuard**.",
          "Active **NAT-PMP (redirection de port)** et crée le fichier.",
          ["Relance l'installation. Tes données sont gardées.", { run: "./install.sh" }],
          "À l'écran VPN, choisis **Oui** et colle le contenu du fichier.",
        ] },
        { title: "Le vérifier" },
        "Compare l'adresse des téléchargements et celle de ta maison. Elles doivent être différentes.",
        { run: "docker compose exec qbittorrent curl -s https://ipinfo.io/ip" },
        { run: "curl -s https://ipinfo.io/ip" },
        "Si le VPN se coupe, les téléchargements s'arrêtent : rien ne sort sans protection.",
        { note: "un VPN protège ta vie privée, il ne change pas ce qui est légal ou non." },
      ],
    },
    en: {
      title: "VPN: add it, check it",
      lead: "Very important: without a VPN, your internet address is visible to everyone who shares the same file.",
      body: [
        "The developer of this project uses Proton VPN too. It needs a paid plan: the free one does not accept this kind of download.",
        { title: "Add it" },
        { steps: [
          "In your Proton VPN account, open **Downloads**, **WireGuard configuration**.",
          "Turn on **NAT-PMP (port forwarding)** and create the file.",
          ["Run the installation again. Your data is kept.", { run: "./install.sh" }],
          "On the VPN screen, choose **Yes** and paste the content of the file.",
        ] },
        { title: "Check it" },
        "Compare the address of the downloads with the one of your home. They must be different.",
        { run: "docker compose exec qbittorrent curl -s https://ipinfo.io/ip" },
        { run: "curl -s https://ipinfo.io/ip" },
        "If the VPN drops, the downloads stop: nothing leaves without protection.",
        { note: "a VPN protects your privacy, it does not change what is legal or not." },
      ],
    },
    docs: [["Proton VPN, WireGuard", "https://protonvpn.com/support/wireguard-configurations/"], ["Gluetun", "https://github.com/qdm12/gluetun-wiki"]],
  },
  {
    id: "import",
    fr: {
      title: "Importer ma bibliothèque",
      lead: "Tes films et séries déjà présents entrent dans Radarr et Sonarr, sans bouger.",
      body: [
        "Range un film par dossier, par exemple `Le Voyage dans la Lune (1902)`. Pour les séries, un dossier par série, avec ses saisons dedans.",
        { steps: [
          "Pose-les dans ton dossier de films ou de séries. Leur chemin est dans l'[aide-mémoire](#sheet). S'ils y sont déjà, ne touche à rien.",
          "Dans {radarr}, ouvre **Movies**, **Library Import**, et choisis le dossier proposé.",
          "Vérifie les titres reconnus et corrige ceux qui sont faux.",
          "En bas, mets **Monitor** sur **None**, puis appuie sur **Import**.",
          "Fais pareil dans {sonarr}, avec **Series**, **Library Import**.",
        ] },
        { note: "avec **Monitor** sur **None**, tes fichiers restent tels quels. Sinon, Radarr et Sonarr cherchent une meilleure version et remplacent la tienne quand ils la trouvent." },
        "Jellyfin les montre après sa prochaine analyse : **Tableau de bord**, **Analyser toutes les médiathèques**.",
        "Un message de droits refusés ? Le dossier du film appartient à un autre compte de l'ordinateur. L'installation ne change jamais les droits de tes fichiers, c'est à toi de le faire.",
      ],
    },
    en: {
      title: "Import my library",
      lead: "The movies and shows you already have join Radarr and Sonarr, without moving.",
      body: [
        "Keep one folder per movie, for example `A Trip to the Moon (1902)`. For shows, one folder per show, with its seasons inside.",
        { steps: [
          "Put them in your movies or shows folder. Its path is in the [cheat sheet](#sheet). If they are already there, leave them.",
          "In {radarr}, open **Movies**, **Library Import**, and pick the folder it offers.",
          "Check the titles it recognized and correct the wrong ones.",
          "At the bottom, set **Monitor** to **None**, then press **Import**.",
          "Do the same in {sonarr}, with **Series**, **Library Import**.",
        ] },
        { note: "with **Monitor** set to **None**, your files stay as they are. Otherwise, Radarr and Sonarr look for a better version and replace yours when they find one." },
        "Jellyfin shows them after its next scan: **Dashboard**, **Scan All Libraries**.",
        "Permission denied? The folder of the movie belongs to another account of the computer. The installation never changes the rights of your files, that is up to you.",
      ],
    },
    docs: [["Radarr", "https://wiki.servarr.com/radarr"], ["Sonarr", "https://wiki.servarr.com/sonarr"], ["Jellyfin", "https://jellyfin.org/docs/general/server/media/movies/"]],
  },
  {
    id: "disk",
    fr: {
      title: "Disque plein",
      lead: "Fais de la place, ou passe sur un disque plus grand.",
      body: [
        { title: "Faire de la place" },
        "Un film rangé et encore partagé est un seul fichier, visible à deux endroits. La place revient quand il est supprimé des deux côtés.",
        { steps: [
          "Dans {radarr} ou {sonarr}, supprime le titre en cochant **Delete files**.",
          "Dans {qbittorrent}, supprime le même téléchargement avec ses fichiers.",
        ] },
        { title: "Passer sur un autre disque" },
        "Lance ces commandes dans le dossier du projet. Remplace `/ancien` et `/nouveau` par tes chemins. L'ancien est dans l'[aide-mémoire](#sheet).",
        { steps: [
          ["Arrête tout.", { run: "docker compose stop" }],
          ["Copie. C'est long, et rien n'est effacé.", { run: "mkdir -p \"/nouveau\" && cp -a \"/ancien/.\" \"/nouveau/\"" }],
          ["Change l'adresse du dossier dans les réglages.", { run: "sed -i.previous \"s|='/ancien|='/nouveau|\" .env" }],
          ["Redémarre.", { run: "docker compose up -d" }],
          "Vérifie qu'un film se lit dans {jellyfin}. Efface l'ancien dossier seulement après.",
        ] },
        { note: "`/ancien` est le dossier qui contient à la fois `media` et `torrents`. Garde-les ensemble, sinon chaque film prend deux fois sa place." },
      ],
    },
    en: {
      title: "Disk full",
      lead: "Make room, or move to a bigger disk.",
      body: [
        { title: "Make room" },
        "A movie that is sorted and still shared is one file, visible in two places. Its space comes back once it is deleted from both.",
        { steps: [
          "In {radarr} or {sonarr}, delete the title and tick **Delete files**.",
          "In {qbittorrent}, delete the same download with its files.",
        ] },
        { title: "Move to another disk" },
        "Run these commands in the project folder. Replace `/old` and `/new` with your paths. The old one is in the [cheat sheet](#sheet).",
        { steps: [
          ["Stop everything.", { run: "docker compose stop" }],
          ["Copy. It takes a while, and nothing is deleted.", { run: "mkdir -p \"/new\" && cp -a \"/old/.\" \"/new/\"" }],
          ["Change the folder in the settings.", { run: "sed -i.previous \"s|='/old|='/new|\" .env" }],
          ["Start again.", { run: "docker compose up -d" }],
          "Check that a movie plays in {jellyfin}. Delete the old folder only after that.",
        ] },
        { note: "`/old` is the folder that holds both `media` and `torrents`. Keep them together, or each movie takes its space twice." },
      ],
    },
    docs: [["TRaSH Guides, hardlinks", "https://trash-guides.info/File-and-Folder-Structure/"]],
  },
  {
    id: "update",
    fr: {
      title: "Mettre à jour",
      lead: "Une fois par mois suffit. Fais une sauvegarde avant.",
      body: [
        { title: "Les applications" },
        "Dans le dossier du projet :",
        { run: "docker compose pull && docker compose up -d" },
        "Les anciennes versions prennent de la place. Pour les effacer :",
        { run: "docker image prune" },
        { title: "Ce projet" },
        "Pour recevoir les améliorations de l'installation et de ce tableau de bord :",
        { run: "git pull && ./install.sh" },
        "Tes réponses sont déjà remplies, tes films et tes réglages sont gardés.",
      ],
    },
    en: {
      title: "Update",
      lead: "Once a month is enough. Back up first.",
      body: [
        { title: "The apps" },
        "In the project folder:",
        { run: "docker compose pull && docker compose up -d" },
        "Old versions take space. To delete them:",
        { run: "docker image prune" },
        { title: "This project" },
        "To get the improvements of the installation and of this dashboard:",
        { run: "git pull && ./install.sh" },
        "Your answers are already filled in, your movies and settings are kept.",
      ],
    },
    docs: [["Docker Compose", "https://docs.docker.com/reference/cli/docker/compose/"]],
  },
  {
    id: "backup",
    fr: {
      title: "Sauvegarder et restaurer",
      lead: "Un petit fichier contient tous tes réglages. Les films n'y sont pas.",
      body: [
        { title: "Sauvegarder" },
        "Dans le dossier du projet. Tout s'arrête un instant, puis repart.",
        { run: BACKUP },
        "Le fichier `media-stack-backup.tgz` se trouve à côté du dossier du projet. Copie-le sur un autre disque.",
        { note: "il contient tes clés privées. Ne l'envoie à personne." },
        { title: "Restaurer" },
        "Sur une machine neuve, avec les films au même endroit, télécharge le projet, pose la sauvegarde à côté de son dossier, puis lance dans ce dossier :",
        { run: "tar xzf ../media-stack-backup.tgz && ./install.sh" },
      ],
    },
    en: {
      title: "Back up and restore",
      lead: "One small file holds all your settings. The movies are not in it.",
      body: [
        { title: "Back up" },
        "In the project folder. Everything stops for a moment, then starts again.",
        { run: BACKUP },
        "The file `media-stack-backup.tgz` is next to the project folder. Copy it to another disk.",
        { note: "it holds your private keys. Do not send it to anyone." },
        { title: "Restore" },
        "On a new machine, with the movies in the same place, download the project, put the backup next to its folder, then run in that folder:",
        { run: "tar xzf ../media-stack-backup.tgz && ./install.sh" },
      ],
    },
    docs: [["Jellyfin", "https://jellyfin.org/docs/general/administration/backup-and-restore/"]],
  },
  {
    id: "away",
    fr: {
      title: "Regarder hors de chez soi",
      lead: "Sans ouvrir les ports de tes applications sur Internet.",
      body: [
        "Ces applications sont faites pour la maison. Ouvertes sur Internet, elles sont attaquées en quelques heures. Passe plutôt par un tunnel privé vers chez toi.",
        { list: [
          "**Ta box sait peut-être le faire.** Cherche « serveur VPN » ou « WireGuard » dans ses réglages, crée un accès par appareil, et installe l'application WireGuard sur ton téléphone.",
          "**Sinon, Tailscale.** Installe-le sur le serveur et sur ton téléphone avec le même compte. Aucun réglage sur la box, gratuit pour un usage personnel.",
        ] },
        "Une fois le tunnel actif, l'adresse « Depuis la maison » marche avec la box. Avec Tailscale, utilise l'adresse en 100. qu'il donne au serveur.",
        { note: "ce tunnel n'a rien à voir avec Proton VPN. L'un te ramène chez toi, l'autre protège tes téléchargements." },
      ],
    },
    en: {
      title: "Watch away from home",
      lead: "Without opening the ports of your apps to the internet.",
      body: [
        "These apps are made for your home. Open to the internet, they are attacked within hours. Use a private tunnel to your home instead.",
        { list: [
          "**Your router may do it already.** Look for \"VPN server\" or \"WireGuard\" in its settings, create one access per device, and install the WireGuard app on your phone.",
          "**Otherwise, Tailscale.** Install it on the server and on your phone with the same account. Nothing to set on the router, free for personal use.",
        ] },
        "Once the tunnel is on, the \"From your home\" address works with the router. With Tailscale, use the address starting with 100. that it gives to the server.",
        { note: "this tunnel has nothing to do with Proton VPN. One brings you home, the other protects your downloads." },
      ],
    },
    docs: [["WireGuard", "https://www.wireguard.com/install/"], ["Tailscale", "https://tailscale.com/kb/1017/install"]],
  },
  {
    id: "trouble",
    fr: {
      title: "Dépannage",
      lead: "Regarde l'état sur la page des raccourcis, puis cherche ton cas.",
      body: [
        { title: "Une application est hors ligne" },
        { steps: [
          ["Regarde ce qui tourne.", { run: "docker compose ps" }],
          ["Relance-la, ici Radarr.", { run: "docker compose restart radarr" }],
          ["Toujours rien ? Lis son journal.", { run: "docker compose logs --tail 100 radarr" }],
        ] },
        { title: "Un film reste demandé" },
        { steps: [
          "Dans {prowlarr}, vérifie qu'une source au moins répond.",
          "Dans {radarr}, ouvre le film et appuie sur **Interactive Search**. Chaque version refusée dit pourquoi.",
          "Rien ne correspond ? Le film n'est peut-être pas encore sorti dans ta langue.",
        ] },
        { title: "Le téléchargement est fini mais le film n'apparaît pas" },
        "Dans {radarr}, ouvre **Activity**, **Queue** : la ligne en attente explique ce qui bloque.",
        { title: "qBittorrent ne démarre plus avec le VPN" },
        "La clé est fausse ou expirée. Crée un nouveau fichier chez Proton VPN et relance `./install.sh`. La raison exacte est ici :",
        { run: "docker compose logs --tail 50 gluetun" },
        { title: "Repartir des bons réglages" },
        "Relancer l'installation répare les liaisons entre applications, sans toucher à tes films.",
        { run: "./install.sh" },
      ],
    },
    en: {
      title: "Something is wrong",
      lead: "Look at the state on the shortcuts page, then find your case.",
      body: [
        { title: "An app is offline" },
        { steps: [
          ["See what is running.", { run: "docker compose ps" }],
          ["Restart it, here Radarr.", { run: "docker compose restart radarr" }],
          ["Still nothing? Read its log.", { run: "docker compose logs --tail 100 radarr" }],
        ] },
        { title: "A movie stays requested" },
        { steps: [
          "In {prowlarr}, check that at least one source answers.",
          "In {radarr}, open the movie and press **Interactive Search**. Each refused version says why.",
          "Nothing fits? The movie may not be out in your language yet.",
        ] },
        { title: "The download is done but the movie does not show up" },
        "In {radarr}, open **Activity**, **Queue**: the waiting line explains what is blocking.",
        { title: "qBittorrent no longer starts with the VPN" },
        "The key is wrong or expired. Create a new file at Proton VPN and run `./install.sh` again. The exact reason is here:",
        { run: "docker compose logs --tail 50 gluetun" },
        { title: "Go back to good settings" },
        "Running the installation again repairs the links between the apps, without touching your movies.",
        { run: "./install.sh" },
      ],
    },
    docs: [["Radarr", "https://wiki.servarr.com/radarr/troubleshooting"], ["qBittorrent", "https://github.com/qbittorrent/qBittorrent/wiki"], ["Recyclarr", "https://recyclarr.dev"], ["Unpackerr", "https://unpackerr.zip"], ["FlareSolverr", "https://github.com/FlareSolverr/FlareSolverr"]],
  },
  {
    id: "password",
    fr: {
      title: "Mot de passe oublié",
      lead: "Il n'est écrit nulle part, donc personne ne peut te le redonner. Tu peux en choisir un nouveau.",
      body: [
        { steps: [
          "Ouvre {jellyfin} depuis la maison. Sur la page de connexion, appuie sur **Mot de passe oublié** et donne ton identifiant.",
          ["Jellyfin écrit un code dans un fichier. Affiche-le depuis le dossier du projet :", { run: "cat config/jellyfin/data/passwordreset*.json" }],
          "Tape ce code, celui de la ligne **Pin**, dans la page. Il devient ton mot de passe provisoire. Il expire au bout de 30 minutes.",
          "Connecte-toi avec ce code, ouvre ton profil et choisis un nouveau mot de passe.",
          ["Fais oublier l'ancien à qBittorrent. Tes téléchargements restent.", { run: "docker compose stop qbittorrent && mv config/qbittorrent/qBittorrent/qBittorrent.conf config/qbittorrent/qBittorrent/qBittorrent.old" }],
          ["Relance l'installation, avec le même identifiant et le nouveau mot de passe. Elle le donne à toutes les applications.", { run: "./install.sh" }],
        ] },
      ],
    },
    en: {
      title: "Forgotten password",
      lead: "It is not written anywhere, so nobody can give it back to you. You can choose a new one.",
      body: [
        { steps: [
          "Open {jellyfin} from your home. On the login page, press **Forgot Password** and enter your username.",
          ["Jellyfin writes a code in a file. Show it from the project folder:", { run: "cat config/jellyfin/data/passwordreset*.json" }],
          "Type this code, the one on the **Pin** line, in the page. It becomes your temporary password. It expires after 30 minutes.",
          "Sign in with this code, open your profile and choose a new password.",
          ["Make qBittorrent forget the old one. Your downloads stay.", { run: "docker compose stop qbittorrent && mv config/qbittorrent/qBittorrent/qBittorrent.conf config/qbittorrent/qBittorrent/qBittorrent.old" }],
          ["Run the installation again, with the same username and the new password. It hands it to every app.", { run: "./install.sh" }],
        ] },
      ],
    },
    docs: [["Jellyfin", "https://jellyfin.org/docs/general/server/users/"]],
  },
];
