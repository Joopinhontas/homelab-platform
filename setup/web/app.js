"use strict";

/* The installation assistant. One question per screen, no dependency.
   Everything is built with textContent: nothing typed is ever read as HTML. */

const $ = (id) => document.getElementById(id);
const screen = $("screen");
let lang = (navigator.language || "en").startsWith("fr") ? "fr" : "en";
const t = (fr, en) => (lang === "fr" ? spaced(fr) : en);
/* French typography: no line break before ? : » or after «. */
const spaced = (text) => text.replace(/ ([?!:;»])/g, "\u00a0$1").replace(/« /g, "«\u00a0");

let info = null; // what the server knows
let step = 0;
let drawn = ""; // last installation state shown, to redraw only on change
let folderChoice = "";
const answers = {
  audio: "", data_dir: "", quality: "", username: "", password: "",
  vpn: false, vpn_key: "", vpn_country: "",
};

function el(tag, attributes = {}, ...children) {
  const svg = ["svg", "path", "circle"].includes(tag);
  const node = svg
    ? document.createElementNS("http://www.w3.org/2000/svg", tag)
    : document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (value === true) node.setAttribute(name, "");
    else if (value !== false && value != null) node.setAttribute(name, value);
  }
  node.append(...children.flat().filter((child) => child != null && child !== false));
  return node;
}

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

/* ---- Film leader ---- */

function leader(text, share) {
  const count = $("count");
  count.textContent = text;
  count.classList.toggle("word", String(text).length > 2);
  const angle = Math.min(share, 0.9999) * 2 * Math.PI;
  const x = 200 + 283 * Math.sin(angle);
  const y = 200 - 283 * Math.cos(angle);
  $("sweep").setAttribute(
    "d",
    share <= 0 ? "" : `M200 200V-83A283 283 0 ${angle > Math.PI ? 1 : 0} 1 ${x} ${y}Z`,
  );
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
    el("b", {}, t("Attention : ", "Attention: ") + text),
    detail && el("pre", {}, detail));
}

function showProblem(text, fieldId) {
  screen.querySelector(".problem")?.remove();
  screen.querySelectorAll("[aria-invalid]").forEach((node) => node.removeAttribute("aria-invalid"));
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
    const pick = (value) => { answers.audio = value; };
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
    const other = el("input", {
      type: "text", value: folderChoice === "other" ? answers.data_dir : "",
      placeholder: "/media/films", autocomplete: "off", spellcheck: "false",
    });
    const custom = el("div", { class: "field", hidden: folderChoice !== "other" },
      el("label", { class: "name", for: "data_dir" }, t("Chemin complet du dossier", "Full path of the folder")), other);
    other.id = "data_dir";
    const pick = (value) => {
      folderChoice = value;
      custom.hidden = value !== "other";
      if (value === "other") other.focus();
    };
    return question(
      t("Où ranger les films et les séries ?", "Where should movies and shows go?"),
      t("Un film pèse 5 à 25 Go. Prends le disque qui a le plus de place.",
        "A movie takes 5 to 25 GB. Pick the disk with the most space."),
      [group(t("Dossier", "Folder"),
        ...info.disks.map((disk) => choice("disk", disk.path, disk.path,
          t(`${gigabytes(disk.free_kb)} libres sur ${gigabytes(disk.total_kb)}`,
            `${gigabytes(disk.free_kb)} free of ${gigabytes(disk.total_kb)}`)
          + (info.again && disk.path === info.saved.data_dir ? t(", dossier actuel", ", current folder") : ""),
          folderChoice, pick)),
        choice("disk", "other", t("Un autre dossier", "Another folder"), "", folderChoice, pick)), custom],
      async () => {
        const path = folderChoice === "other" ? other.value : folderChoice;
        const found = await call("/api/folder", { path });
        answers.data_dir = found.path;
        answers.free_kb = found.free_kb;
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
    const name = el("input", { type: "text", value: answers.username, autocomplete: "username", autocapitalize: "none", spellcheck: "false" });
    const password = el("input", { type: "password", value: answers.password, autocomplete: info.again ? "current-password" : "new-password" });
    return question(
      info.again ? t("Ton identifiant et ton mot de passe", "Your username and password") : t("Choisis un identifiant et un mot de passe", "Choose a username and a password"),
      info.again
        ? t("Donne les mêmes que la première fois.", "Enter the same ones as the first time.")
        : t("Les mêmes ouvriront toutes les applications. Note-les : personne ne peut les retrouver à ta place.",
          "The same ones open every app. Write them down: nobody can recover them for you."),
      [field("username", t("Identifiant", "Username"), t("Lettres sans accent et chiffres.", "Plain letters and digits."), name),
        field("password", t("Mot de passe", "Password"), t("Au moins 8 caractères, sans accent.", "At least 8 characters, no accent."), password),
        el("label", { class: "reveal" },
          el("input", { type: "checkbox", onchange: (event) => { password.type = event.target.checked ? "text" : "password"; } }),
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
    const key = el("textarea", { spellcheck: "false", autocomplete: "off" });
    key.value = answers.vpn_key;
    const country = el("select", {}, info.countries.map((name) => el("option", { value: name, selected: name === answers.vpn_country }, countryName(name))));
    const known = info.saved.vpn_key_known;
    const details = el("div", { class: "block", hidden: !answers.vpn },
      el("p", { class: "hint" },
        t("Sur ton compte Proton VPN, va dans Téléchargements, Configuration WireGuard. Active « NAT-PMP (redirection de port) », crée le fichier, puis colle ici tout son contenu.",
          "In your Proton VPN account, open Downloads, WireGuard configuration. Turn on \"NAT-PMP (port forwarding)\", create the file, then paste all of its content here.")),
      field("vpn_key", t("Fichier WireGuard, ou sa ligne PrivateKey", "WireGuard file, or its PrivateKey line"),
        known ? t("Laisse vide pour garder la clé déjà enregistrée.", "Leave empty to keep the key already saved.") : "", key),
      field("vpn_country", t("Pays de sortie", "Exit country"), "", country));
    const pick = (value) => {
      answers.vpn = value === "yes";
      details.hidden = !answers.vpn;
    };
    return question(
      t("Protéger les téléchargements avec un VPN ?", "Protect the downloads with a VPN?"),
      t("Sans VPN, ton adresse Internet est visible par les autres pendant un téléchargement. Il faut un abonnement Proton VPN payant.",
        "Without a VPN, others can see your internet address during a download. It needs a paid Proton VPN plan."),
      [group("VPN",
        choice("vpn", "yes", t("Oui, avec Proton VPN", "Yes, with Proton VPN"),
          t("Si le VPN se coupe, les téléchargements s'arrêtent aussi.", "If the VPN drops, the downloads stop too."), answers.vpn ? "yes" : "no", pick),
        choice("vpn", "no", t("Non, ou plus tard", "No, or later"),
          t("Relance l'installation quand tu veux pour l'ajouter.", "Run the installation again at any time to add it."), answers.vpn ? "yes" : "no", pick)), details],
      () => {
        answers.vpn_key = key.value;
        answers.vpn_country = country.value;
        if (answers.vpn && !key.value.trim() && !known) {
          showProblem(t("Colle le contenu du fichier WireGuard.", "Paste the content of the WireGuard file."), "vpn_key");
          return false;
        }
        return true;
      });
  },
  function summary() {
    const line = (name, value) => [el("dt", {}, name), el("dd", {}, value)];
    return question(
      t("Tout est bon ?", "All good?"),
      t("Rien n'est encore installé. Tu peux revenir en arrière.", "Nothing is installed yet. You can still go back."),
      el("dl", { class: "summary" },
        line(t("Langue", "Language"), answers.audio === "french" ? t("Français d'abord", "French first") : t("Version originale", "Original language")),
        line(t("Dossier", "Folder"), answers.data_dir + (answers.free_kb ? ` (${gigabytes(answers.free_kb)} ${t("libres", "free")})` : "")),
        line(t("Qualité", "Quality"), answers.quality === "4k" ? "4K" : "1080p"),
        line(t("Identifiant", "Username"), answers.username),
        line("VPN", answers.vpn ? `Proton VPN, ${countryName(answers.vpn_country)}` : t("Non", "No")),
        info.gpu ? line(t("Puce graphique", "Graphics chip"), t("Détectée, utilisée pour la vidéo", "Found, used for video")) : [],
        info.moved_ports.length ? line("Ports", t("Changés, car déjà pris : ", "Changed, already in use: ") + info.moved_ports.join(", ")) : []),
      async () => {
        const { free_kb: _, ...sent } = answers;
        await call("/api/install", { ...sent, lang });
        await refresh();
        return false;
      },
      t("Installer", "Install"));
  },
];

const countryNames = {
  Switzerland: "Suisse", Netherlands: "Pays-Bas", France: "France", Belgium: "Belgique", Germany: "Allemagne",
  Sweden: "Suède", Spain: "Espagne", Italy: "Italie", "United Kingdom": "Royaume-Uni", Canada: "Canada", "United States": "États-Unis",
};
function countryName(name) { return lang === "fr" ? countryNames[name] || name : name; }

/* ---- Installation and end ---- */

const marks = {
  waiting: () => el("circle", { cx: 10, cy: 10, r: 7, fill: "none", stroke: "currentColor", "stroke-width": 1.5 }),
  running: () => el("path", { d: "M10 3a7 7 0 1 1-7 7", fill: "none", stroke: "currentColor", "stroke-width": 3, "stroke-linecap": "round" }),
  done: () => el("path", { d: "M3 10.5l5 5L17 5", fill: "none", stroke: "currentColor", "stroke-width": 3, "stroke-linecap": "round", "stroke-linejoin": "round" }),
  failed: () => el("path", { d: "M4 4l12 12M16 4L4 16", fill: "none", stroke: "currentColor", "stroke-width": 3, "stroke-linecap": "round" }),
};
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
          const { free_kb: _, ...sent } = answers;
          try {
            await call("/api/install", { ...sent, lang });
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
      el("svg", { viewBox: "0 0 20 20", "aria-hidden": "true" }, marks[item.status]()),
      el("span", {}, t(item.fr, item.en)),
      el("span", { class: "state" }, (item.note && item.note[lang]) || words[item.status]())))),
  ];
}

function finished() {
  const here = ["127.0.0.1", "localhost"].includes(location.hostname) ? "localhost" : location.hostname;
  const link = (app) => `http://${here}:${info.ports[app]}`;
  const lan = (app) => info.lan_ip && `http://${info.lan_ip}:${info.ports[app]}`;
  const door = (app, title, text) => el("div", { class: "door" },
    el("a", { href: link(app), target: "_blank", rel: "noopener" }, title),
    el("p", {}, text));
  return [
    ...heading(t("C'est prêt", "It is ready"),
      t("Il reste une chose à faire, et toi seul peux la faire.", "One thing is left, and only you can do it.")),
    el("section", { class: "door last block" },
      el("h2", {}, t("Dernière étape : ajouter tes sources", "Last step: add your sources")),
      el("p", {}, t("Sans source, la recherche ne trouve rien.", "Without a source, searching finds nothing.")),
      el("ol", {},
        el("li", {}, t("Ouvre ", "Open "), el("a", { href: link("prowlarr"), target: "_blank", rel: "noopener" }, "Prowlarr"),
          t(" et connecte-toi.", " and sign in.")),
        el("li", {}, t("Indexers, puis Add Indexer : choisis des sites auxquels tu as le droit d'accéder.",
          "Indexers, then Add Indexer: pick sites you are allowed to use.")),
        el("li", {}, t("Si un site affiche une page Cloudflare, ajoute-lui l'étiquette flaresolverr.",
          "If a site shows a Cloudflare page, give it the flaresolverr tag.")))),
    el("div", { class: "doors" },
      door("seerr", t("Demander un film ou une série", "Request a movie or a show"),
        t("Seerr, avec le même identifiant et le même mot de passe.", "Seerr, with the same username and password.")),
      door("jellyfin", t("Regarder", "Watch"),
        lan("jellyfin")
          ? t(`Jellyfin. Sur la télé ou le téléphone, installe l'application Jellyfin et donne l'adresse ${lan("jellyfin")}`,
            `Jellyfin. On your TV or phone, install the Jellyfin app and enter ${lan("jellyfin")}`)
          : "Jellyfin.")),
    el("details", {},
      el("summary", {}, t("Les autres applications", "The other apps")),
      el("ul", {}, [["radarr", t("Radarr, les films", "Radarr, movies")], ["sonarr", t("Sonarr, les séries", "Sonarr, shows")],
        ["bazarr", t("Bazarr, les sous-titres", "Bazarr, subtitles")], ["qbittorrent", t("qBittorrent, les téléchargements", "qBittorrent, downloads")]]
        .map(([app, text]) => el("li", {}, el("a", { href: link(app), target: "_blank", rel: "noopener" }, text))))),
    el("p", { class: "lead" }, t("Même identifiant et même mot de passe partout. L'assistant s'est arrêté : garde cette page ouverte ou ajoute ces adresses à tes favoris.",
      "Same username and password everywhere. The assistant has stopped: keep this page open, or bookmark these addresses.")),
  ];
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
  let content;
  if (info.phase === "done") {
    content = finished();
    leader(t("Prêt", "Ready"), 0);
  } else if (info.phase === "questions") {
    content = screens[step]();
    leader(screens.length - step, step / screens.length);
  } else {
    content = installing();
    const done = info.steps.filter((item) => item.status === "done").length;
    leader(info.steps.length - done, done / info.steps.length);
  }
  screen.classList.toggle("enter", !quiet);
  screen.replaceChildren(...content.flat().filter(Boolean));
  if (!quiet) {
    screen.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
}

async function refresh() {
  const before = info.phase;
  let fresh;
  try {
    fresh = await call("/api/state");
  } catch {
    if (before === "installing") lost();
    return;
  }
  const state = JSON.stringify([fresh.phase, fresh.steps, fresh.error, lang]);
  if (before === "questions" && fresh.phase === "questions") return;
  info = fresh;
  if (state === drawn) return;
  drawn = state;
  draw(before === info.phase);
  const running = info.steps.find((item) => item.status === "running");
  $("live").textContent = info.phase === "done" ? t("Installation terminée", "Installation finished")
    : info.phase === "failed" ? info.error[lang] : running ? running[lang] : "";
  if (info.phase === "done") {
    answers.password = answers.vpn_key = "";
    call("/api/seen", {}).catch(() => {});
  }
}

function lost() {
  if (screen.querySelector(".problem")) return;
  screen.append(problem(t("L'assistant ne répond plus. Regarde le terminal, ou relance ./install.sh : il reprend où il en était.",
    "The assistant does not answer. Look at the terminal, or run ./install.sh again: it picks up where it stopped.")));
}

document.querySelectorAll("[data-lang]").forEach((button) => button.addEventListener("click", () => {
  lang = button.dataset.lang;
  draw(true);
}));

(async () => {
  info = await call("/api/state");
  const { saved } = info;
  if (saved.lang) lang = saved.lang;
  answers.audio = saved.audio || (lang === "fr" ? "french" : "original");
  answers.quality = saved.quality || "1080p";
  answers.username = saved.username;
  answers.vpn = saved.vpn;
  answers.vpn_country = saved.vpn_country || info.countries[0];
  folderChoice = info.disks[0]?.path || "other";
  draw();
  setInterval(() => { if (info.phase === "installing") refresh(); }, 1000);
})();
