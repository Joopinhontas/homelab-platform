"use strict";

/* The installation assistant. One question per screen, no dependency.
   Needs common.js and map.js. */

const screen = $("screen");

let info = null; // what the server knows
let step = 0;
let drawn = ""; // last installation state shown, to redraw only on change
let audioPicked = false;
let folders = null; // what the server found in the folders
const answers = {
  audio: "", folders: "auto", data_dir: "", movies_dir: "", shows_dir: "", downloads_dir: "",
  quality: "", username: "", password: "",
  vpn: true, vpn_ack: false, vpn_key: "", vpn_country: "", tools: [],
};
let guided = false; // chosen on the last question
let lesson = 0; // the one on screen in the guided mode
let afresh = false; // questions asked again instead of going on

const gigabytes = (kb) => {
  const value = kb / 1048576;
  return value >= 1000
    ? `${(value / 1024).toFixed(1).replace(".", t(",", "."))} ${t("To", "TB")}`
    : `${Math.round(value)} ${t("Go", "GB")}`;
};

async function call(path, body) {
  const response = await fetch(path, body && {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw Object.assign(new Error("refused"), { data, status: response.status });
  return data;
}

/* ---- Pieces of a screen ---- */

const heading = (title, lead) => [
  el("h1", {}, title),
  lead && el("p", { class: "lead" }, lead),
];

function choice(name, value, label, detail, current, onpick) {
  return el("label", { class: "choice" },
    el("input", {
      type: "radio", name, value, checked: current === value,
      onchange: () => onpick(value),
    }),
    el("b", {}, label),
    detail && el("small", {}, detail));
}

function field(id, label, hint, input) {
  input.id = id;
  if (hint) input.setAttribute("aria-describedby", `${id}-hint`);
  return el("div", { class: "field" },
    el("label", { class: "name", for: id }, label),
    hint && el("p", { class: "hint", id: `${id}-hint` }, hint),
    input);
}

function problem(text, detail) {
  return el("div", { class: "problem", role: "alert" },
    el("b", {}, "Attention"),
    el("p", {}, text),
    detail && el("pre", {}, detail));
}

function clearProblem() {
  screen.querySelector(".problem")?.remove();
  screen.querySelectorAll("[aria-invalid]").forEach((node) => node.removeAttribute("aria-invalid"));
}

function showProblem(text, fieldId) {
  clearProblem();
  screen.querySelector(".actions").before(problem(text));
  const input = fieldId && $(fieldId);
  if (input) {
    input.setAttribute("aria-invalid", "true");
    input.focus();
  }
}

/* A question: content, then Back and Continue. Enter means Continue. */
function question(title, lead, content, next, label) {
  const go = el("button", { class: "go", type: "submit" }, label || t("Continuer", "Continue"));
  const form = el("form", {
    novalidate: true,
    onsubmit: async (event) => {
      event.preventDefault();
      if (go.getAttribute("aria-disabled")) return;
      go.setAttribute("aria-disabled", "true");
      clearProblem();
      try {
        if ((await next()) !== false) move(1);
      } catch (error) {
        const text = error.data?.[lang]
          || t("L'assistant ne répond plus. Regarde le terminal.", "The assistant does not answer. Look at the terminal.");
        showProblem(text, error.data?.field);
      } finally {
        go.removeAttribute("aria-disabled");
      }
    },
  },
  content,
  el("div", { class: "actions" },
    step > 0 && el("button", { class: "back", type: "button", onclick: () => move(-1) }, t("Retour", "Back")),
    go));
  return [...heading(title, lead), form];
}

const group = (label, ...choices) => el("fieldset", { class: "choices" },
  el("legend", { class: "hidden" }, label), ...choices);

const sentAnswers = () => {
  const sent = { ...answers, lang };
  if (info.locked) Object.assign(sent, { folders: "auto", data_dir: "" });
  return sent;
};

/* The folders of the automatic layout, drawn as an indented list. */
function tree(root) {
  const line = (name, text, ...inside) => el("li", {}, el("code", {}, name), text && el("span", {}, text),
    inside.length > 0 && el("ul", {}, inside));
  return el("ul", { class: "tree" },
    line(root, "",
      line("media", "",
        line("movies", t("tes films", "your movies")),
        line("tv-shows", t("tes séries", "your shows"))),
      line("torrents", "",
        line("movies", t("films téléchargés", "downloaded movies")),
        line("tv-shows", t("séries téléchargées", "downloaded shows")),
        line("incomplete", t("téléchargements en cours", "unfinished downloads")))));
}

/* Second run: the apps know their folders, they stay where they are. */
function currentFolders() {
  const at = info.locked;
  return question(
    t("Tes dossiers ne bougent pas", "Your folders stay in place"),
    t("Pour les mettre ailleurs, suis le guide « Disque plein » du tableau de bord.",
      "To move them, follow the \"Disk full\" guide of the dashboard."),
    el("dl", { class: "summary" },
      [[t("Films", "Movies"), at.MOVIES_DIR], [t("Séries", "Shows"), at.SHOWS_DIR], [t("Téléchargements", "Downloads"), at.DOWNLOADS_DIR]]
        .map(([name, path]) => [el("dt", {}, name), el("dd", {}, path)])),
    async () => { folders = await call("/api/folders", sentAnswers()); });
}

/* ---- The questions ---- */

const screens = [
  function welcome() {
    const again = info.again;
    return question(
      again ? t("Modifier ton installation", "Change your installation") : t("Ta médiathèque, prête à l'emploi", "Your own media library, ready to use"),
      again
        ? t("Tes réglages actuels sont déjà remplis. Tes films, séries et comptes sont gardés.",
          "Your current settings are already filled in. Your movies, shows and accounts are kept.")
        : t("Tu demandes un film ou une série, il arrive tout seul sur ta télé, ton ordinateur et ton téléphone.",
          "Ask for a movie or a show, and it arrives by itself on your TV, computer and phone."),
      el("p", {}, t("Cinq questions, puis l'installation se fait toute seule. Compte dix à trente minutes selon ta connexion.",
        "Five questions, then everything installs by itself. Allow ten to thirty minutes depending on your connection.")),
      () => true, t("Commencer", "Start"));
  },
  function audio() {
    const pick = (value) => { answers.audio = value; audioPicked = true; };
    return question(
      t("Dans quelle langue regardes-tu ?", "Which language do you watch in?"),
      t("Les versions sont choisies d'après cette réponse.", "Releases are picked from this answer."),
      group(t("Langue", "Language"),
        choice("audio", "french", t("En français d'abord", "French first"),
          t("La version française quand elle existe, sinon la version originale sous-titrée.",
            "The French version when it exists, otherwise the original one with subtitles."), answers.audio, pick),
        choice("audio", "original", t("En version originale", "Original language"),
          t("La langue du tournage, avec des sous-titres en français.",
            "As it was filmed, with English subtitles."), answers.audio, pick)),
      () => true);
  },
  function folder() {
    if (info.locked) return currentFolders();
    const most = [...info.disks].sort((a, b) => b.free_kb - a.free_kb);
    const best = most[0];
    const input = (name, value) => el("input", {
      type: "text", value: answers[name] || value, autocomplete: "off", autocapitalize: "none", spellcheck: "false",
      oninput: (event) => { answers[name] = event.target.value; warned = ""; preview(); },
    });
    let warned = ""; // the paths whose warning has been read
    const base = input("data_dir", best.path);
    const own = (fr, en) => `${best.path}/${lang === "fr" ? fr : en}`;
    const fields = {
      movies_dir: input("movies_dir", own("films", "movies")),
      shows_dir: input("shows_dir", own("series", "shows")),
      downloads_dir: input("downloads_dir", own("telechargements", "downloads")),
    };
    const space = el("p", { class: "hint", id: "data_dir-hint" });
    const picture = el("div");
    const preview = () => {
      const disk = info.disks.find((one) => one.path === base.value.trim());
      space.textContent = disk
        ? t(`${gigabytes(disk.free_kb)} libres sur ${gigabytes(disk.total_kb)}.`, `${gigabytes(disk.free_kb)} free of ${gigabytes(disk.total_kb)}.`)
          + ` ${t("Proposé d'après tes disques, tu peux le changer.", "Suggested from your disks, you can change it.")}`
        : t("La place libre sera vérifiée à l'étape suivante.", "Free space is checked on the next step.");
      picture.replaceChildren(tree(base.value.trim() || "/"));
    };
    const others = most.filter((disk) => disk !== best);
    base.id = "data_dir";
    base.setAttribute("aria-describedby", "data_dir-hint");
    const auto = el("div", { class: "block", hidden: answers.folders === "manual" },
      el("label", { class: "name", for: "data_dir" }, t("Emplacement", "Location")), space, base,
      others.length > 0 && el("p", { class: "hint others" }, t("Autres places trouvées : ", "Other places found: "),
        others.map((disk) => el("button", {
          type: "button", class: "chip",
          onclick: () => { answers.data_dir = base.value = disk.path; preview(); },
        }, `${disk.path} (${gigabytes(disk.free_kb)})`))),
      el("p", { class: "name" }, t("Ce qui sera créé", "What will be created")), picture);
    const manual = el("div", { class: "block", hidden: answers.folders !== "manual" },
      el("p", { class: "hint" }, t("Donne trois dossiers, existants ou à créer. Tes fichiers ne sont ni déplacés, ni renommés, ni supprimés.",
        "Give three folders, existing or to create. Your files are not moved, renamed or deleted.")),
      field("movies_dir", t("Films", "Movies"), "", fields.movies_dir),
      field("shows_dir", t("Séries", "Shows"), "", fields.shows_dir),
      field("downloads_dir", t("Téléchargements", "Downloads"), t("Sur le même disque que les films, si possible.", "On the same disk as the movies, if possible."), fields.downloads_dir),
      el("p", { class: "hint" }, t("Tu as déjà des films ? Après l'installation, le guide « Importer ma bibliothèque » du tableau de bord explique comment les ajouter.",
        "Already have movies? After the installation, the guide \"Import my library\" of the dashboard shows how to add them.")));
    preview();
    const pick = (value) => {
      answers.folders = value;
      auto.hidden = value === "manual";
      manual.hidden = value !== "manual";
    };
    return question(
      t("Où ranger les films et les séries ?", "Where should movies and shows go?"),
      t("Un film pèse 5 à 25 Go : prends le disque qui a le plus de place.",
        "A movie takes 5 to 25 GB: pick the disk with the most space."),
      [group(t("Dossiers", "Folders"),
        choice("folders", "auto", t("Automatique (recommandé)", "Automatic (recommended)"),
          t("Tous les dossiers sont créés, rangés et branchés au bon endroit.", "Every folder is created, sorted and connected for you."), answers.folders, pick),
        choice("folders", "manual", t("Manuel", "Manual"),
          t("Tu as déjà une bibliothèque, ou tu veux choisir chaque dossier.", "You already have a library, or want to choose every folder."), answers.folders, pick)),
      auto, manual],
      async () => {
        answers.data_dir = base.value.trim();
        for (const [name, node] of Object.entries(fields)) answers[name] = node.value.trim();
        const typed = JSON.stringify([answers.folders, answers.data_dir, Object.values(fields).map((node) => node.value)]);
        folders = await call("/api/folders", sentAnswers());
        if (!folders.hardlinks && warned !== typed) {
          warned = typed;
          showProblem(t("Ces dossiers ne peuvent pas partager les mêmes fichiers. Un film terminé sera copié, et prendra deux fois sa place tant que le partage dure. Pour l'éviter, mets les trois sur le même disque, dans un même dossier. Sinon, appuie encore sur Continuer.",
            "These folders cannot share the same files. A finished movie will be copied, and take twice its space for as long as it is shared. To avoid it, put all three on the same disk, inside one folder. Otherwise, press Continue again."));
          return false;
        }
        return true;
      });
  },
  function quality() {
    const pick = (value) => { answers.quality = value; };
    return question(
      t("Quelle qualité d'image ?", "Which picture quality?"),
      t("Tu pourras choisir autrement film par film.", "You can still choose differently for one movie."),
      group(t("Qualité", "Quality"),
        choice("quality", "1080p", t("1080p, conseillé", "1080p, recommended"),
          t("Très belle image partout. 5 à 15 Go par film.", "Looks great everywhere. 5 to 15 GB per movie."), answers.quality, pick),
        choice("quality", "4k", "4K",
          t("Pour une grande télé 4K. 15 à 25 Go par film, et une bonne connexion.",
            "For a large 4K TV. 15 to 25 GB per movie, and a good connection."), answers.quality, pick)),
      () => true);
  },
  function account() {
    const name = el("input", {
      type: "text", value: answers.username, autocomplete: "username", autocapitalize: "none", spellcheck: "false",
      oninput: () => { answers.username = name.value; },
    });
    // The owl does not watch while you type a secret. One eye if you show it.
    const discreet = () => network.lids(password.type === "text" ? "peek" : "shut");
    const password = el("input", {
      type: "password", value: answers.password, autocomplete: info.again ? "current-password" : "new-password",
      oninput: () => { answers.password = password.value; }, onfocus: discreet, onblur: () => network.lids(password.type === "text" ? "peek" : "open"),
    });
    return question(
      info.again ? t("Ton identifiant et ton mot de passe", "Your username and password") : t("Choisis un identifiant et un mot de passe", "Choose a username and a password"),
      info.again
        ? t("Donne les mêmes que la première fois.", "Enter the same ones as the first time.")
        : t("Les mêmes ouvriront toutes les applications. Note-les : personne ne peut les retrouver à ta place.",
          "The same ones open every app. Write them down: nobody can recover them for you."),
      [field("username", t("Identifiant", "Username"), t("Lettres sans accent et chiffres.", "Plain letters and digits."), name),
        field("password", t("Mot de passe", "Password"), t("Au moins 8 caractères, sans accent.", "At least 8 characters, no accent."), password),
        el("label", { class: "reveal" },
          el("input", { type: "checkbox", onchange: (event) => { password.type = event.target.checked ? "text" : "password"; network.lids(event.target.checked ? "peek" : "open"); } }),
          t("Afficher le mot de passe", "Show the password"))],
      () => {
        answers.username = name.value.trim();
        answers.password = password.value;
        if (!/^[A-Za-z0-9][A-Za-z0-9._-]{2,31}$/.test(answers.username)) {
          showProblem(t("L'identifiant fait 3 à 32 caractères : lettres sans accent, chiffres, point ou tiret.",
            "The username has 3 to 32 characters: plain letters, digits, dot or hyphen."), "username");
          return false;
        }
        if (password.value.length < 8) {
          showProblem(t("Le mot de passe doit faire au moins 8 caractères.", "The password needs at least 8 characters."), "password");
          return false;
        }
        return true;
      });
  },
  function vpn() {
    const key = el("textarea", {
      spellcheck: "false", autocomplete: "off", oninput: () => { answers.vpn_key = key.value; },
      onfocus: () => network.lids("shut"), onblur: () => network.lids("open"),
    });
    key.value = answers.vpn_key;
    const country = el("select", {}, info.countries.map((name) => el("option", { value: name, selected: name === answers.vpn_country }, countryName(name))));
    const known = info.saved.vpn_key_known;
    const details = el("div", { class: "block", hidden: !answers.vpn },
      el("p", { class: "hint" },
        t("Dans ton compte Proton VPN : Téléchargements, Configuration WireGuard. Active « NAT-PMP (redirection de port) », crée le fichier et colle-le ici.",
          "In your Proton VPN account: Downloads, WireGuard configuration. Turn on \"NAT-PMP (port forwarding)\", create the file and paste it here.")),
      field("vpn_key", t("Fichier WireGuard, ou sa ligne PrivateKey", "WireGuard file, or its PrivateKey line"),
        known ? t("Laisse vide pour garder la clé déjà enregistrée.", "Leave empty to keep the key already saved.") : "", key),
      field("vpn_country", t("Pays de sortie", "Exit country"), "", country));
    const sure = el("input", { type: "checkbox", id: "vpn_ack", checked: answers.vpn_ack, onchange: (event) => { answers.vpn_ack = event.target.checked; } });
    const without = el("label", { class: "reveal block", hidden: answers.vpn }, sure,
      t("J'ai compris que mon adresse IP sera visible.", "I understand that my IP address will be visible."));
    const pick = (value) => {
      answers.vpn = value === "yes";
      drawMap();
      details.hidden = !answers.vpn;
      without.hidden = answers.vpn;
    };
    return question(
      t("Protège tes téléchargements avec un VPN", "Protect your downloads with a VPN"),
      "",
      [el("div", { class: "notice" },
        el("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" },
          el("path", { d: "M12 2.5l8 3v6c0 5-3.4 8.6-8 10-4.6-1.4-8-5-8-10v-6z", fill: "none", stroke: "currentColor", "stroke-width": 2, "stroke-linejoin": "round" }),
          el("path", { d: "M12 7.5v5.5M12 16v.6", fill: "none", stroke: "currentColor", "stroke-width": 2.5, "stroke-linecap": "round" })),
        el("div", {},
          el("b", {}, t("Très important : ne télécharge pas sans VPN.", "Very important: do not download without a VPN.")),
          el("p", {}, t("Sans lui, ton adresse Internet est visible par tous ceux qui partagent le même fichier. Le développeur de ce projet utilise lui-même Proton VPN.",
            "Without it, your internet address is visible to everyone who shares the same file. The developer of this project uses Proton VPN too.")),
          el("p", { class: "hint" }, t("Un VPN protège ta vie privée, il ne change pas ce qui est légal ou non.",
            "A VPN protects your privacy, it does not change what is legal or not.")))),
      group("VPN",
        choice("vpn", "yes", t("Oui, avec Proton VPN (recommandé)", "Yes, with Proton VPN (recommended)"),
          t("Il faut un abonnement payant. Si le VPN se coupe, les téléchargements s'arrêtent aussi.", "It needs a paid plan. If the VPN drops, the downloads stop too."), answers.vpn ? "yes" : "no", pick),
        choice("vpn", "no", t("Non, ou plus tard", "No, or later"),
          t("Relance l'installation quand tu veux pour l'ajouter.", "Run the installation again at any time to add it."), answers.vpn ? "yes" : "no", pick)), details, without],
      () => {
        answers.vpn_key = key.value;
        answers.vpn_country = country.value;
        if (answers.vpn && !key.value.trim() && !known) {
          showProblem(t("Colle le contenu du fichier WireGuard.", "Paste the content of the WireGuard file."), "vpn_key");
          return false;
        }
        if (!answers.vpn && !answers.vpn_ack) {
          showProblem(t("Coche la case pour continuer sans VPN.", "Tick the box to go on without a VPN."), "vpn_ack");
          return false;
        }
        return true;
      });
  },
  function summary() {
    const offer = !info.locked;
    const pick = (value) => {
      guided = value === "guide";
      screen.querySelector("#extras").hidden = guided;
      screen.querySelector("button.go").textContent = goes();
    };
    const goes = () => (offer && guided ? t("Commencer le guide", "Start the guide") : t("Installer", "Install"));
    const line = (name, value) => [el("dt", {}, name), el("dd", {}, value)];
    return question(
      t("Tout est bon ?", "All good?"),
      t("Rien n'est encore installé. Tu peux revenir en arrière.", "Nothing is installed yet. You can still go back."),
      [el("dl", { class: "summary" },
        line(t("Langue", "Language"), answers.audio === "french" ? t("Français d'abord", "French first") : t("Version originale", "Original language")),
        folders && line(t("Films", "Movies"), folders.layout.MOVIES_DIR),
        folders && line(t("Séries", "Shows"), folders.layout.SHOWS_DIR),
        folders && line(t("Téléchargements", "Downloads"), folders.layout.DOWNLOADS_DIR),
        folders && line(t("Place libre", "Free space"), gigabytes(folders.free_kb)
          + (folders.hardlinks ? "" : t(", films copiés et non partagés", ", movies copied and not shared"))),
        line(t("Qualité", "Quality"), answers.quality === "4k" ? "4K" : "1080p"),
        line(t("Identifiant", "Username"), answers.username),
        line("VPN", answers.vpn ? `Proton VPN, ${countryName(answers.vpn_country)}` : t("Non, adresse IP visible", "No, IP address visible")),
        info.gpu ? line(t("Puce graphique", "Graphics chip"), t("Détectée, utilisée pour la vidéo", "Found, used for video")) : [],
        info.moved_ports.length ? line("Ports", t("Changés, car déjà pris : ", "Changed, already in use: ") + info.moved_ports.join(", ")) : []),
      offer && el("div", { class: "block" }, group(t("Comment installer", "How to install"),
        choice("mode", "auto", t("Tout installer pour moi (recommandé)", "Install everything for me (recommended)"),
          t("Tu regardes, tout se branche tout seul.", "You watch, everything connects by itself."), guided ? "guide" : "auto", pick),
        choice("mode", "guide", t("Guide-moi, je veux apprendre", "Guide me, I want to learn"),
          t("Des étapes à faire toi-même, expliquées et vérifiées.", "Steps to do yourself, explained and checked."), guided ? "guide" : "auto", pick))),
      extraTools()],
      async () => {
        await call(offer && guided ? "/api/guide" : "/api/install", sentAnswers());
        lesson = 0;
        await refresh();
        return false;
      },
      goes());
  },
];

/* Not a question: the usual tools are right for a first installation. */
function extraTools() {
  const pick = (one) => el("label", { class: "choice" },
    el("input", { type: "checkbox", value: one.id, checked: answers.tools.includes(one.id),
      onchange: (event) => { answers.tools = event.target.checked ? [...answers.tools, one.id] : answers.tools.filter((id) => id !== one.id); } }),
    el("b", {}, one.name),
    el("small", {}, one.included ? `${one.what[lang]} ${one.note[lang]}` : `${one.what[lang]} ${t(`${one.memory} Mo de mémoire.`, `${one.memory} MB of memory.`)}`));
  const list = (included) => el("div", { class: "choices" }, info.tools.filter((one) => one.included === included).map(pick));
  return fold("tools", t("Ajouter des outils", "Add tools"),
    el("p", { class: "hint" }, t("Tu pourras aussi le faire plus tard, depuis le tableau de bord.", "You can also do it later, from the dashboard.")),
    el("div", { id: "extras", hidden: guided }, list(false)), fold("included", t("Retirer un outil inclus", "Remove an included tool"), list(true)));
}

const countryNames = {
  Switzerland: "Suisse", Netherlands: "Pays-Bas", France: "France", Belgium: "Belgique", Germany: "Allemagne",
  Sweden: "Suède", Spain: "Espagne", Italy: "Italie", "United Kingdom": "Royaume-Uni", Canada: "Canada", "United States": "États-Unis",
};
function countryName(name) { return lang === "fr" ? countryNames[name] || name : name; }

/* ---- The map ---- */

/* The apps that each question sets up: the map points at them. */
const CONCERNED = {
  audio: ["radarr", "sonarr", "bazarr"], folder: ["qbittorrent", "radarr", "sonarr", "jellyfin"],
  quality: ["recyclarr"], account: ["seerr", "jellyfin", "radarr", "sonarr", "prowlarr", "bazarr", "qbittorrent"],
  vpn: ["gluetun", "qbittorrent"],
};
/* Apps without a step of their own. */
const PART_OF = {
  flaresolverr: "prowlarr", unpackerr: "up", gluetun: "up",
  lire: "extras", kavita: "extras", audiobookshelf: "extras", lidarr: "extras", navidrome: "extras", portainer: "extras",
};

const mapWords = () => ({
  waiting: t("pas encore installé", "not installed yet"), ready: t("téléchargé", "downloaded"),
  running: t("en cours", "in progress"), on: t("prêt", "ready"), failed: t("en échec", "failed"),
});

/* The tools that you do not want are not on the map. */
function leaveOut(states) {
  for (const one of info.tools) if (!answers.tools.includes(one.id)) for (const id of one.services) delete states[id];
}

function drawMap() {
  if (info.phase === "guided") return drawLessonMap();
  const status = Object.fromEntries(info.steps.map((item) => [item.id, item.status]));
  const asking = info.phase === "questions";
  const states = {};
  for (const id of Object.keys(NODES)) {
    const own = status[PART_OF[id] || id];
    states[id] = asking ? "waiting"
      : info.phase === "done" || own === "done" ? "on"
      : own === "running" || own === "failed" ? own
      : PART_OF[id] !== "extras" && ((info.pulled || []).includes(id) || status.pull === "done") ? "ready" : "waiting";
  }
  if (!answers.vpn) delete states.gluetun;
  leaveOut(states);
  network.set(states, (link) => !asking && (info.phase === "done" || status[link.step] === "done"), mapWords());
  network.point(asking ? CONCERNED[screens[step].name] : []);
  const busy = Object.keys(NODES).find((id) => states[id] === "running" || states[id] === "failed");
  network.watch(asking ? null : busy || null);
}

/* Guided mode: what is checked is lit, what this lesson connects is pointed at. */
function drawLessonMap() {
  const status = Object.fromEntries(info.steps.map((item) => [item.id, item.status]));
  const states = {};
  for (const id of Object.keys(NODES)) {
    const own = status[PART_OF[id] || id];
    states[id] = own === "done" || own === "running" ? { done: "on", running: "running" }[own] : status.up === "done" ? "ready" : "waiting";
  }
  if (!info.guide.vpn) delete states.gluetun;
  leaveOut(states);
  network.set(states, (link) => status[link.step] === "done", mapWords());
  const id = info.guide.lessons[lesson].id;
  network.point(id === "start" ? Object.keys(states) : id === "folders" ? CONCERNED.folder : NODES[id] ? [id] : []);
  network.watch(NODES[id] ? id : null);
}

function drawProgress() {
  if (info.phase === "guided") {
    const { lessons, done } = info.guide;
    const now = t(`Étape ${lesson + 1} sur ${lessons.length}`, `Step ${lesson + 1} of ${lessons.length}`);
    $("progress").replaceChildren(
      el("span", { class: "marks", "aria-hidden": "true" }, lessons.map(({ id }) => el("i", { class: done.includes(id) ? "past" : "" }))), now);
    return;
  }
  if (info.phase === "questions" && info.resume && !afresh) return $("progress").replaceChildren();
  const done = info.steps.filter((item) => item.status === "done").length;
  const [now, all] = info.phase === "questions" ? [step + 1, screens.length] : [done, info.steps.length];
  const text = info.phase === "questions" ? t(`Étape ${now} sur ${all}`, `Step ${now} of ${all}`)
    : info.phase === "done" ? "" : t(`${now} sur ${all} faites`, `${now} of ${all} done`);
  $("progress").replaceChildren(...(text ? [
    el("span", { class: "marks", "aria-hidden": "true" }, Array.from({ length: all }, (_, i) => el("i", { class: i < now ? "past" : "" }))),
    text] : []));
}

/* ---- Guided mode ---- */

const hostName = () => (location.hostname === "127.0.0.1" ? "localhost" : location.hostname);

/* One value to type in a field. The password is only named, never shown. */
function typed(item) {
  const shown = el("span", { class: item.copy ? "" : "said" }, item.secret ? "••••••••" : item[lang]);
  const name = typeof item.name === "string" ? item.name : item.name[lang];
  return [el("dt", {}, name), el("dd", {}, shown, item.copy && copyButton(item[lang], name))];
}

function doing(item, names) {
  return el("li", {},
    el("p", {}, t(item.fr, item.en)),
    item.command && command(item.command),
    item.app && el("a", {
      class: "small", target: "_blank", rel: "noopener", href: `http://${hostName()}:${info.ports[item.app]}${item.path}`,
    }, t(`Ouvrir ${names[item.app]}`, `Open ${names[item.app]}`)),
    item.shot && picture(item.shot),
    item.values.length > 0 && el("dl", { class: "values" }, item.values.map(typed)));
}

function guiding() {
  const { lessons, done, busy, problems } = info.guide;
  const now = lessons[lesson], passed = done.includes(now.id), last = lesson === lessons.length - 1;
  const names = Object.fromEntries(Object.entries(NODES).map(([id, [name]]) => [id, name]));
  const running = info.steps.find((item) => item.status === "running" && item.note);
  const send = async (path, body) => {
    try {
      await call(path, body);
      await refresh();
    } catch {
      lost();
    }
  };
  const go = (by) => { lesson += by; info.guide.problems = []; draw(); };
  const main = passed && !last && !busy
    ? el("button", { class: "go", type: "button", onclick: () => go(1) }, t("Étape suivante", "Next step"))
    : el("button", { class: "go", type: "button", "aria-disabled": busy ? "true" : null, onclick: () => busy || send("/api/lesson", { id: now.id, how: "verify" }) },
      busy ? t("Un instant…", "One moment…") : t("Vérifier", "Check"));
  return [
    ...heading(t(now.title.fr, now.title.en), t(now.goal.fr, now.goal.en)),
    el("p", { class: "lead" }, t(now.why.fr, now.why.en)),
    el("ol", { class: "todo" }, now.actions.map((item) => doing(item, names))),
    passed && !busy && el("p", { class: "passed" }, mark("done"), t("Fait et vérifié", "Done and checked")),
    !busy && problems.length > 0 && el("div", { class: "problem", role: "alert", tabindex: "-1" },
      el("b", {}, t("Pas encore", "Not yet")),
      el("ul", {}, problems.map((item) => el("li", {}, t(item.fr, item.en), item.detail && el("pre", {}, item.detail))))),
    el("div", { class: "actions" }, main,
      now.auto && !passed && !busy && el("button", { class: "back", type: "button", onclick: () => send("/api/lesson", { id: now.id, how: "do" }) },
        t("Fais cette étape pour moi", "Do this step for me"))),
    busy && el("p", { class: "hint", role: "status" }, busy === "resume" ? t("Je regarde ce qui est déjà fait.", "Looking at what is already done.")
      : running ? running.note[lang] : t("Je regarde tes applications pour de vrai.", "Looking at your apps for real.")),
    el("details", {},
      el("summary", {}, t("En savoir plus", "Learn more")),
      el("p", {}, t(now.more.fr, now.more.en)),
      el("p", {}, el("a", { href: now.link, target: "_blank", rel: "noopener" }, t("Documentation officielle", "Official documentation")))),
    !busy && el("p", { class: "plain-actions" },
      lesson > 0 && el("button", { class: "link", type: "button", onclick: () => go(-1) }, t("Étape précédente", "Previous step")),
      el("button", { class: "link", type: "button", onclick: () => send("/api/automatic", {}) }, t("Finir automatiquement", "Finish automatically"))),
  ];
}

/* ./install.sh was started again in the middle of the guide. */
function resuming() {
  const { answers: before, done } = info.resume;
  const password = el("input", { type: "password", autocomplete: "current-password", onfocus: () => network.lids("shut"), onblur: () => network.lids("open") });
  const key = before.vpn && !info.saved.vpn_key_known && el("textarea", { spellcheck: "false", autocomplete: "off" });
  step = 0;
  return question(
    t("Reprends où tu en étais", "Pick up where you left off"),
    t(`Étapes déjà faites : ${done.length}. Je les vérifie à nouveau.`, `Steps already done: ${done.length}. I will check them again.`),
    [field("password", t("Mot de passe", "Password"), t(`Celui choisi pour ${before.username}. Il n'a pas été enregistré.`, `The one chosen for ${before.username}. It was not saved.`), password),
      key && field("vpn_key", t("Fichier WireGuard, ou sa ligne PrivateKey", "WireGuard file, or its PrivateKey line"), "", key),
      el("p", { class: "block" }, el("button", { class: "link", type: "button", onclick: () => { afresh = true; draw(); } }, t("Recommencer les questions", "Start the questions again")))],
    async () => {
      await call("/api/guide", { resume: true, password: password.value, vpn_key: key ? key.value : "" });
      lesson = -1; // the first one that is not done
      await refresh();
      return false;
    });
}

/* ---- Installation and end ---- */

const words = {
  waiting: () => t("en attente", "waiting"),
  running: () => t("en cours", "in progress"),
  done: () => t("fait", "done"),
  failed: () => t("échec", "failed"),
};

function installing() {
  const failed = info.phase === "failed";
  return [
    ...heading(
      failed ? t("Une étape a échoué", "One step failed") : t("Installation en cours", "Installing"),
      failed ? "" : t("Tu peux faire autre chose. Garde seulement le terminal ouvert.",
        "You can do something else. Just keep the terminal open.")),
    failed && problem(t(info.error.fr, info.error.en), info.error.detail),
    failed && el("div", { class: "actions" },
      el("button", { class: "back", type: "button", onclick: () => { info.phase = "questions"; step = 4; draw(); } }, t("Changer mes réponses", "Change my answers")),
      el("button", {
        class: "go", type: "button",
        onclick: async () => {
          try {
            await call("/api/install", sentAnswers());
            await refresh();
          } catch {
            // The page was reloaded: the password is no longer here.
            info.phase = "questions";
            step = 4;
            draw();
          }
        },
      }, t("Réessayer", "Try again"))),
    el("ol", { class: "steps" }, info.steps.map((item) => el("li", { class: item.status },
      mark(item.status),
      el("span", {}, t(item.fr, item.en)),
      el("span", { class: "state" }, (item.note && item.note[lang]) || words[item.status]())))),
  ];
}

function finished() {
  const here = hostName();
  const address = `http://${here}:${info.ports.dashboard}`;
  const away = info.lan_ip && info.lan_ip !== here && `http://${info.lan_ip}:${info.ports.dashboard}`;
  return [
    ...heading(t("C'est prêt", "It is ready"),
      t("Tout part maintenant de ton tableau de bord : tes applications, un aide-mémoire et les guides.",
        "Everything now starts from your dashboard: your apps, a cheat sheet and the guides.")),
    el("div", { class: "actions" }, el("a", { class: "go", href: address }, t("Ouvrir mon tableau de bord", "Open my dashboard"))),
    el("dl", { class: "summary" },
      el("dt", {}, t("Garde en favori", "Bookmark this")), el("dd", {}, address),
      away && [el("dt", {}, t("Depuis un autre appareil", "From another device")), el("dd", {}, away)]),
    info.warnings.map((one) => problem(t(one.fr, one.en))),
    el("p", { class: "lead" }, t("Il te reste une chose à faire : ajouter tes sources. Le tableau de bord t'y emmène.",
      "One thing is left to do: add your sources. The dashboard takes you there.")),
    el("p", { class: "lead" }, t("Même identifiant et même mot de passe partout. Cet assistant s'est arrêté.",
      "Same username and password everywhere. This assistant has stopped.")),
    el("p", { class: "hint after" }, t("Plus tard, si tu en as envie : ", "Later, if you feel like it: "), el("a", { href: `${address}/#more` }, t("sécurité, surveillance, nom de domaine", "security, monitoring, domain name"))),
  ];
}

/* The end of the installation opens the dashboard, unless you are busy here. */
function openDashboard() {
  const link = screen.querySelector("a.go");
  const wait = setTimeout(() => link?.click(), 6000);
  for (const event of ["pointerdown", "keydown"]) addEventListener(event, () => clearTimeout(wait), { once: true });
}

/* ---- Moving around ---- */

function move(by) {
  step = Math.max(0, Math.min(screens.length - 1, step + by));
  draw();
}

function draw(quiet = false) {
  document.documentElement.lang = lang;
  document.title = t("Médiathèque : installation", "Media stack: installation");
  document.querySelectorAll("[data-lang]").forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.lang === lang)));
  if (info.phase === "guided" && lesson < 0) lesson = Math.max(0, info.guide.lessons.findIndex(({ id }) => !info.guide.done.includes(id)));
  const again = info.phase === "questions" && info.resume && !afresh;
  const content = info.phase === "done" ? finished() : info.phase === "guided" ? guiding()
    : again ? resuming() : info.phase === "questions" ? screens[step]() : installing();
  $("stage").className = `stage ${info.phase}${info.phase === "questions" && step === 0 && !again ? " welcome" : ""}`;
  drawProgress();
  drawMap();
  network.lids("open");
  screen.classList.toggle("enter", !quiet);
  screen.replaceChildren(...content.flat(Infinity).filter(Boolean));
  if (!quiet) {
    screen.focus({ preventScroll: true });
    window.scrollTo(0, 0);
    network.blink();
  }
}

async function refresh() {
  const before = info.phase;
  let fresh;
  try {
    fresh = await call("/api/state");
  } catch {
    if (before === "installing" || before === "guided") lost();
    return;
  }
  const state = JSON.stringify([fresh.phase, fresh.steps, fresh.error, fresh.guide, lang]);
  if (before === "questions" && fresh.phase === "questions") return;
  const looked = before === "guided" && info.guide?.busy === "resume" && !fresh.guide?.busy;
  info = fresh;
  if (state === drawn) return;
  drawn = state;
  if (looked) lesson = -1;
  const inside = screen.contains(document.activeElement);
  draw(before === info.phase);
  if (info.phase === "guided") {
    // Straight to what matters: what is missing, or the next step.
    const passed = info.guide.done.includes(info.guide.lessons[lesson].id);
    $("live").textContent = info.guide.busy ? "" : passed ? t("Fait et vérifié", "Done and checked") : "";
    const next = screen.querySelector(".problem") || screen.querySelector("button.go");
    if (before === "guided" && inside) next.focus({ preventScroll: true });
    if (before === "guided" && !info.guide.busy) next.scrollIntoView({ block: "nearest", behavior: calm.matches ? "auto" : "smooth" });
    return;
  }
  const running = info.steps.find((item) => item.status === "running");
  $("live").textContent = info.phase === "done" ? t("Installation terminée", "Installation finished")
    : info.phase === "failed" ? info.error[lang] : running ? running[lang] : "";
  if (info.phase === "done") {
    answers.password = answers.vpn_key = "";
    call("/api/seen", {}).catch(() => {});
    network.celebrate();
    openDashboard();
  }
}

function lost() {
  if (screen.querySelector(".problem")) return;
  screen.append(problem(t("L'assistant ne répond plus. Regarde le terminal, ou relance ./install.sh : il reprend où il en était.",
    "The assistant does not answer. Look at the terminal, or run ./install.sh again: it picks up where it stopped.")));
}

document.querySelectorAll("[data-lang]").forEach((button) => button.addEventListener("click", () => {
  lang = button.dataset.lang;
  if (!audioPicked && !info.saved.audio) answers.audio = lang === "fr" ? "french" : "original";
  draw(true);
}));

(async () => {
  info = await call("/api/state");
  const { saved } = info;
  if (saved.lang) lang = saved.lang;
  answers.audio = saved.audio || (lang === "fr" ? "french" : "original");
  answers.quality = saved.quality || "1080p";
  answers.username = saved.username;
  answers.tools = [...saved.tools];
  answers.folders = ["manual", "separate"].includes(saved.folders) ? "manual" : "auto";
  answers.data_dir = answers.folders === "auto" ? saved.data_dir : "";
  if (answers.folders === "manual") for (const name of ["movies_dir", "shows_dir", "downloads_dir"]) answers[name] = saved[name];
  answers.vpn = saved.vpn || !info.again;
  answers.vpn_country = saved.vpn_country || info.countries[0];
  lesson = -1;
  draw();
  // Opened again after the end: the terminal can close too.
  if (info.phase === "done") call("/api/seen", {}).catch(() => {});
  setInterval(() => { if (info.phase === "installing" || info.guide?.busy) refresh(); }, 1000);
})();
