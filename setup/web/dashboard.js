"use strict";

/* The dashboard: shortcuts, cheat sheet and guides.
   Needs common.js, map.js and guides.js. */

const screen = $("screen");
let info = null; // ports and addresses, open to the house
let status = null; // which apps answer
let sheet = null; // folders and keys, only after signing in

const apps = {
  seerr: ["Seerr", () => t("Demander un film ou une série", "Ask for a movie or a show")],
  jellyfin: ["Jellyfin", () => t("Regarder", "Watch")],
  prowlarr: ["Prowlarr", () => t("Tes sources, partagées à Radarr et Sonarr", "Your sources, shared with Radarr and Sonarr")],
  radarr: ["Radarr", () => t("Cherche et range les films", "Finds and sorts movies")],
  sonarr: ["Sonarr", () => t("Cherche et range les séries", "Finds and sorts shows")],
  qbittorrent: ["qBittorrent", () => t("Télécharge", "Downloads")],
  bazarr: ["Bazarr", () => t("Trouve les sous-titres", "Finds subtitles")],
  gluetun: ["Gluetun", () => t("Le VPN des téléchargements", "The VPN of the downloads")],
  flaresolverr: ["FlareSolverr", () => t("Passe la page Cloudflare de certains sites", "Gets past the Cloudflare page of some sites")],
  recyclarr: ["Recyclarr", () => t("Règle la qualité d'image chaque nuit", "Sets the picture quality every night")],
  unpackerr: ["Unpackerr", () => t("Décompresse les archives", "Unpacks archives")],
};
const nameOf = (id) => apps[id][0];
const address = (id, host = location.hostname) => `http://${host.includes(":") && host[0] !== "[" ? `[${host}]` : host}:${info.ports[id]}`;
const outside = (href, label) => el("a", { href, target: "_blank", rel: "noopener" }, label);

async function ask(path, body) {
  const response = await fetch(path, body && {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return { code: response.status, data: await response.json().catch(() => ({})) };
}

const say = (text) => { $("live").textContent = text; };

/* On a home network the page has no https, where browsers hide the modern
   clipboard: fall back on the older way. */
async function copy(text, button) {
  let done = false;
  try {
    await navigator.clipboard.writeText(text);
    done = true;
  } catch {
    const box = el("textarea", { class: "hidden", readonly: true });
    box.value = text;
    document.body.append(box);
    box.select();
    done = document.execCommand("copy");
    box.remove();
    button.focus();
  }
  const label = button.textContent;
  if (button.dataset.busy) return;
  button.dataset.busy = "1";
  button.textContent = done ? t("Copié", "Copied") : t("Copie refusée", "Copy refused");
  say(button.textContent);
  setTimeout(() => { button.textContent = label; delete button.dataset.busy; }, 1600);
}
const copyButton = (text, name) => el("button", {
  type: "button", class: "small", "aria-label": `${t("Copier", "Copy")} ${name}`,
  onclick: (event) => copy(text, event.currentTarget),
}, t("Copier", "Copy"));

const command = (text) => el("div", { class: "command" }, el("code", {}, text), copyButton(text, text));

/* ---- Shortcuts ---- */

/* The same map as the installation, with what really answers now. */
function drawMap() {
  const states = {};
  for (const [id, node] of Object.entries(network.nodes)) {
    if (id === "gluetun" && !info.vpn) continue;
    const known = status?.online?.[id];
    states[id] = known === undefined ? "waiting" : known ? "on" : "failed";
    if (info.ports[id]) Object.assign(node, { href: address(id), target: "_blank", rel: "noopener" });
  }
  network.set(states, (link) => states[link.a] === "on" && states[link.b] === "on");
}

function row(id) {
  const known = status?.online?.[id];
  const [icon, word] = known === undefined ? ["waiting", t("vérification", "checking")]
    : known ? ["done", t("en ligne", "online")] : ["failed", t("hors ligne", "offline")];
  const enter = () => { network.point([id]); network.watch(id); };
  const leave = () => { network.point(); network.watch(null); };
  return el("li", { class: `app ${icon}`, onmouseenter: enter, onmouseleave: leave, onfocusin: enter, onfocusout: leave },
    el("div", {},
      info.ports[id] ? outside(address(id), nameOf(id)) : el("b", {}, nameOf(id)),
      el("p", {}, apps[id][1]())),
    el("span", { class: "state" }, mark(icon), word));
}

function home() {
  const online = status?.online || {};
  const down = Object.keys(online).filter((id) => !online[id]);
  const count = Object.keys(online).length;
  const list = (title, ids) => [el("h2", {}, title), el("ul", { class: "apps" }, ids.map(row))];
  return [
    el("h1", { class: "display" }, !status ? t("Je vérifie tes applications", "Checking your apps")
      : down.length === 0 ? t("Tout est en ligne", "Everything is online")
      : down.length === 1 ? t(`${nameOf(down[0])} ne répond pas`, `${nameOf(down[0])} does not answer`)
      : t(`${down.length} applications ne répondent pas`, `${down.length} apps do not answer`)),
    down.length > 0
      ? el("p", { class: "lead" }, t("Après un démarrage, attends deux minutes. Sinon, suis le guide ", "After a start, wait two minutes. Otherwise, follow the guide "),
        el("a", { href: "#trouble" }, t("Dépannage", "Something is wrong")), ".")
      : el("p", { class: "lead" }, t("Garde cette page en favori, tout part d'ici.", "Bookmark this page, everything starts here.")),
    count > 0 && el("p", { class: "tally" }, t(`${count - down.length} applications en ligne sur ${count}`, `${count - down.length} apps online out of ${count}`)),
    status?.sources === 0 && el("section", { class: "first" },
      el("h2", {}, t("Dernière étape : ajoute tes sources", "Last step: add your sources")),
      el("p", {}, t("Sans elles, aucune recherche ne trouve rien. Deux minutes suffisent.", "Without them, no search finds anything. It takes two minutes.")),
      el("a", { class: "go", href: "#sources" }, t("Ajouter mes sources", "Add my sources"))),
    list(t("Tous les jours", "Every day"), ["seerr", "jellyfin"]),
    list(t("Réglages", "Settings"), ["prowlarr", "radarr", "sonarr", "qbittorrent", "bazarr"]),
    list(t("En coulisses, rien à ouvrir", "Behind the scenes, nothing to open"),
      [...(info.vpn ? ["gluetun"] : []), "flaresolverr", "recyclarr", "unpackerr"]),
  ];
}

/* ---- Cheat sheet ---- */

function signIn() {
  const username = el("input", { type: "text", id: "username", autocomplete: "username", autocapitalize: "none", spellcheck: "false" });
  const password = el("input", { type: "password", id: "password", autocomplete: "current-password",
    onfocus: () => network.lids("shut"), onblur: () => network.lids("open"), // the owl does not watch
  });
  const go = el("button", { class: "go", type: "submit" }, t("Se connecter", "Sign in"));
  const form = el("form", {
    novalidate: true,
    onsubmit: async (event) => {
      event.preventDefault();
      if (go.getAttribute("aria-disabled")) return;
      go.setAttribute("aria-disabled", "true");
      form.querySelector(".problem")?.remove();
      const { code, data } = await ask("/api/login", { username: username.value.trim(), password: password.value })
        .catch(() => ({ code: 0, data: {} }));
      password.value = "";
      go.removeAttribute("aria-disabled");
      if (code === 200) return draw();
      const minutes = Math.ceil((data.seconds || 60) / 60);
      const reason = {
        401: t("Identifiant ou mot de passe refusé.", "Wrong username or password."),
        403: t("Ce compte n'est pas administrateur de Jellyfin.", "This account is not a Jellyfin administrator."),
        429: t(`Trop d'essais. Réessaie dans ${minutes} min.`, `Too many tries. Try again in ${minutes} min.`),
        503: t("Jellyfin ne répond pas, il vérifie les mots de passe. Attends qu'il soit en ligne.", "Jellyfin does not answer, and it checks the passwords. Wait until it is online."),
      }[code] || t("Le tableau de bord ne répond pas.", "The dashboard does not answer.");
      go.parentNode.before(el("div", { class: "problem", role: "alert" }, el("b", {}, "Attention"), el("p", {}, reason)));
      password.focus();
    },
  },
  el("div", { class: "field" }, el("label", { class: "name", for: "username" }, t("Identifiant", "Username")), username),
  el("div", { class: "field" }, el("label", { class: "name", for: "password" }, t("Mot de passe", "Password")), password),
  el("div", { class: "actions" }, go));
  return [
    el("h1", {}, t("Aide-mémoire", "Cheat sheet")),
    el("p", { class: "lead" }, t("Il contient tes clés. Connecte-toi avec l'identifiant choisi à l'installation.",
      "It holds your keys. Sign in with the username chosen during the installation.")),
    form,
    el("p", { class: "hint after" }, el("a", { href: "#password" }, t("Mot de passe oublié", "Forgotten password"))),
  ];
}

function keyRow(name, value) {
  const shown = el("code", {}, "•".repeat(12));
  const toggle = el("button", {
    type: "button", class: "small", "aria-pressed": "false", "aria-label": `${t("Afficher la clé", "Show the key")} ${nameOf(name)}`,
    onclick: () => {
      const open = toggle.getAttribute("aria-pressed") !== "true";
      toggle.setAttribute("aria-pressed", String(open));
      toggle.textContent = open ? t("Masquer", "Hide") : t("Afficher", "Show");
      shown.textContent = open ? value : "•".repeat(12);
    },
  }, t("Afficher", "Show"));
  return [el("dt", {}, nameOf(name)), el("dd", { class: "key" }, shown, toggle, copyButton(value, nameOf(name)))];
}

const commands = () => [
  [t("Aller dans le dossier du projet, à faire en premier", "Go to the project folder, always first"), `cd "${sheet.project}"`],
  [t("Mettre à jour les applications", "Update the apps"), "docker compose pull && docker compose up -d"],
  [t("Arrêter", "Stop"), "docker compose stop"],
  [t("Démarrer", "Start"), "docker compose up -d"],
  [t("Relancer une application", "Restart one app"), "docker compose restart radarr"],
  [t("Voir le journal d'une application", "Read the log of an app"), "docker compose logs --tail 100 radarr"],
  [t("Sauvegarder les réglages (garde ce fichier pour toi, il contient tes clés)", "Back up the settings (keep this file private, it holds your keys)"), BACKUP],
  [t("Changer une réponse de l'installation", "Change an answer of the installation"), "./install.sh"],
];

function cheatSheet() {
  const part = (title, ...content) => el("section", { class: "part" }, el("h2", {}, title), content);
  const where = (label, text) => el("div", {}, el("small", {}, label), el("code", {}, text));
  const folder = { movies: t("Films", "Movies"), shows: t("Séries", "Shows"), downloads: t("Téléchargements", "Downloads") };
  return [
    el("div", { class: "top" }, el("h1", {}, t("Aide-mémoire", "Cheat sheet")),
      el("button", { type: "button", class: "small", onclick: async () => { sheet = null; await ask("/api/logout", {}); draw(); } }, t("Se déconnecter", "Sign out"))),
    part(t("Connexion", "Login"),
      el("dl", { class: "summary" },
        el("dt", {}, t("Identifiant", "Username")), el("dd", {}, sheet.username),
        el("dt", {}, t("Mot de passe", "Password")),
        el("dd", { class: "plain" }, t("Celui choisi à l'installation, le même partout. Il n'est écrit nulle part, donc cette page ne peut pas te le montrer. ",
          "The one chosen during the installation, the same everywhere. It is not written anywhere, so this page cannot show it. "),
        el("a", { href: "#password" }, t("Je l'ai oublié", "I forgot it"))))),
    part(t("Adresses", "Addresses"),
      el("p", { class: "hint" }, t("Dans les réglages d'une application, utilise toujours l'adresse « entre applications ».",
        "In the settings of an app, always use the \"between apps\" address.")),
      el("ul", { class: "places" }, Object.keys(sheet.inside).map((id) => el("li", {},
        el("b", {}, nameOf(id)),
        info.ports[id] > 0 && where(t("Sur cet ordinateur", "On the server itself"), address(id, "localhost")),
        info.ports[id] > 0 && info.lan_ip && where(t("Depuis la maison", "From your home"), address(id, info.lan_ip)),
        where(t("Entre applications", "Between apps"), sheet.inside[id])))),
      el("p", { class: "hint" }, info.vpn
        ? t("Le port des téléchargements est ouvert par le VPN, tu n'as rien à régler.", "The download port is opened by the VPN, nothing to set.")
        : `${t("Port des téléchargements :", "Download port:")} ${info.ports.torrent}`)),
    part(t("Clés d'API", "API keys"),
      el("p", { class: "hint" }, t("Une clé donne tous les droits sur l'application. Ne la partage pas.", "A key gives full rights over the app. Do not share it.")),
      el("dl", { class: "summary" }, Object.entries(sheet.keys).filter(([, value]) => value).map(([name, value]) => keyRow(name, value)))),
    part(t("Dossiers", "Folders"),
      el("ul", { class: "places two" }, Object.entries(sheet.folders).map(([name, [host, inside]]) => el("li", {},
        el("b", {}, folder[name]), where(t("Sur cet ordinateur", "On the server itself"), host), where(t("Vu par les applications", "Seen by the apps"), inside))))),
    info.vpn && part("VPN", el("p", {}, t(`Proton VPN, sortie : ${sheet.vpn_country}. `, `Proton VPN, exit country: ${sheet.vpn_country}. `),
      el("a", { href: "#vpn" }, t("Vérifier qu'il protège bien", "Check that it protects you")))),
    part(t("Commandes utiles", "Useful commands"),
      commands().map(([label, text]) => el("div", { class: "line" }, el("p", {}, label), command(text)))),
  ];
}

/* ---- Guides ---- */

/* **bold**, `code`, [text](address) and {app}: nothing else, built as nodes. */
function rich(text) {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\)|\{[a-z]+\})/).filter(Boolean).map((piece) => {
    if (piece.startsWith("**")) return el("b", {}, piece.slice(2, -2));
    if (piece.startsWith("`")) return el("code", {}, piece.slice(1, -1));
    if (piece.startsWith("{")) {
      const id = piece.slice(1, -1);
      return outside(address(id), nameOf(id));
    }
    const link = piece.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
    if (link) return link[2].startsWith("#") ? el("a", { href: link[2] }, link[1]) : outside(link[2], link[1]);
    return lang === "fr" ? spaced(piece) : piece;
  });
}

function block(item) {
  if (typeof item === "string") return el("p", {}, rich(item));
  if (item.title) return el("h2", {}, item.title);
  if (item.run) return command(item.run);
  if (item.note) return el("p", { class: "note" }, el("b", {}, t("À savoir : ", "Good to know: ")), rich(item.note));
  return el(item.steps ? "ol" : "ul", {}, (item.steps || item.list).map((line) => el("li", {},
    [line].flat().map((part) => (typeof part === "string" ? el("p", {}, rich(part)) : block(part))))));
}

function guides() {
  return [
    el("h1", {}, "Guides"),
    el("p", { class: "lead" }, t("Ils marchent même sans Internet. Les liens mènent aux documentations officielles.",
      "They work even without internet. The links go to the official documentation.")),
    el("ol", { class: "index" }, GUIDES.map((guide) => el("li", {},
      el("a", { href: `#${guide.id}` }, guide[lang].title), el("p", {}, guide[lang].lead)))),
  ];
}

function guide(page) {
  const next = GUIDES[GUIDES.indexOf(page) + 1];
  return [
    el("p", { class: "crumb" }, el("a", { href: "#guides" }, t("Tous les guides", "All guides"))),
    el("h1", {}, page[lang].title),
    el("p", { class: "lead" }, page[lang].lead),
    el("div", { class: "guide" }, page[lang].body.map(block)),
    page.docs && el("section", { class: "part" }, el("h2", {}, t("Documentation officielle", "Official documentation")),
      el("ul", { class: "docs" }, page.docs.map(([label, href]) => el("li", {}, outside(href, label))))),
    next && el("p", { class: "crumb" }, t("Ensuite : ", "Next: "), el("a", { href: `#${next.id}` }, next[lang].title)),
  ];
}

/* ---- Moving around ---- */

const place = () => location.hash.slice(1) || "home";

async function draw(quiet = false) {
  const at = place();
  const page = GUIDES.find((item) => item.id === at);
  const view = page || at === "guides" ? "guides" : at === "sheet" ? "sheet" : "home";
  if (view === "sheet" && !sheet) {
    const answer = await ask("/api/sheet").catch(() => ({ code: 0 }));
    if (answer.code === 200) sheet = answer.data;
    if (place() !== at) return;
  }
  const content = page ? guide(page) : view === "guides" ? guides()
    : view === "sheet" ? (sheet ? cheatSheet() : signIn()) : home();
  document.documentElement.lang = lang;
  document.title = `${page ? page[lang].title : { home: t("Tableau de bord", "Dashboard"), sheet: t("Aide-mémoire", "Cheat sheet"), guides: "Guides" }[view]} · Media stack`;
  document.querySelectorAll("[data-lang]").forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.lang === lang)));
  $("nav").setAttribute("aria-label", t("Pages", "Pages"));
  $("nav").replaceChildren(...[["home", t("Raccourcis", "Shortcuts")], ["sheet", t("Aide-mémoire", "Cheat sheet")], ["guides", "Guides"]]
    .map(([id, label]) => el("a", { href: `#${id}`, "aria-current": id === view ? "page" : false }, label)));
  const closed = view === "sheet" && !sheet;
  $("stage").classList.toggle("reading", view !== "home" && !closed);
  $("stage").classList.toggle("door", closed);
  if (view === "home" || closed) drawMap();
  network.lids("open");
  screen.classList.toggle("enter", !quiet);
  screen.replaceChildren(...content.flat(Infinity).filter(Boolean));
  if (!quiet) {
    screen.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
}

async function look() {
  const answer = await ask("/api/status").catch(() => null);
  const fresh = answer?.code === 200 ? answer.data : null;
  if (JSON.stringify(fresh) === JSON.stringify(status)) return;
  status = fresh;
  if (place() === "home") draw(true);
  else if (network.nodes.seerr.offsetParent) drawMap();
}

document.querySelectorAll("[data-lang]").forEach((button) => button.addEventListener("click", () => {
  lang = button.dataset.lang;
  try { localStorage.setItem("lang", lang); } catch { /* private window */ }
  draw(true);
}));
addEventListener("hashchange", () => draw());

(async () => {
  info = (await ask("/api/state")).data;
  let chosen = null;
  try { chosen = localStorage.getItem("lang"); } catch { /* private window */ }
  lang = chosen === "fr" || chosen === "en" ? chosen : info.lang;
  await draw();
  await look();
  setInterval(() => { if (!document.hidden && place() === "home") look(); }, 15000);
})();
