"use strict";

/* The dashboard: home, upkeep, tools, and what there is to learn.
   Needs common.js, words.js, map.js, guides.js and upkeep.js. */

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
  lire: ["Lire", () => t("Demander un manga, une BD ou un livre", "Ask for a manga, a comic or a book")],
  kavita: ["Kavita", () => t("Lire", "Read")],
  audiobookshelf: ["Audiobookshelf", () => t("Écouter tes livres audio et podcasts", "Listen to your audiobooks and podcasts")],
  navidrome: ["Navidrome", () => t("Écouter ta musique", "Listen to your music")],
  lidarr: ["Lidarr", () => t("Cherche et range la musique", "Finds and sorts music")],
  portainer: ["Portainer", () => t("Voir les conteneurs", "See the containers")],
  dashboard: ["Dashboard", () => t("Cette page", "This page")],
  keeper: ["Keeper", () => t("Met à jour et entretient", "Updates and looks after everything")],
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

/* ---- Shortcuts ---- */

/* The same map as the installation, with what really answers now. */
function drawMap() {
  const states = {};
  for (const [id, node] of Object.entries(network.nodes)) {
    if (id === "gluetun" && !info.vpn) continue;
    const owner = info.catalogue.find((one) => one.services.includes(id));
    if (owner && !info.tools.includes(owner.id)) continue;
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
  const enter = () => { network.point([id]); network.watch(network.nodes[id] ? id : null); };
  const leave = () => { network.point(); network.watch(null); };
  return el("li", { class: `app ${icon}`, onmouseenter: enter, onmouseleave: leave, onfocusin: enter, onfocusout: leave },
    el("div", {},
      info.ports[id] ? outside(address(id), nameOf(id)) : el("b", {}, nameOf(id)),
      el("p", {}, apps[id][1]())),
    el("span", { class: "state" }, mark(icon), word));
}

/* One sentence: all is well, or what is wrong and the button that fixes it. */
function health() {
  const online = status?.online || {};
  const down = Object.keys(online).filter((id) => !online[id]);
  if (!status) return { title: t("Je regarde si tout va bien", "Checking that all is well") };
  if (info.job?.state === "running" && info.job.steps.length) {
    return { title: t("Travail en cours", "Work in progress"), lead: jobs[info.job.action]?.(), go: ["#upkeep", t("Suivre", "Follow it")] };
  }
  if (down.length) {
    return {
      title: down.length === 1 ? t(`${nameOf(down[0])} ne répond pas`, `${nameOf(down[0])} does not answer`) : t(`${down.length} applications ne répondent pas`, `${down.length} apps do not answer`),
      lead: t("Juste après un démarrage, attends deux minutes.", "Right after a start, wait two minutes."),
      go: info.tools.includes("keeper") ? ["#repair", t("Relancer les applications", "Restart the apps")] : ["#trouble", t("Voir quoi faire", "See what to do")],
    };
  }
  if (status.sources === 0) {
    return { title: t("Il manque tes sources", "Your sources are missing"), lead: t("Sans elles, aucune recherche ne trouve rien. Deux minutes suffisent.", "Without them, no search finds anything. It takes two minutes."), go: ["#sources", t("Ajouter mes sources", "Add my sources")] };
  }
  const [alert] = Object.entries(info.alerts);
  if (alert) return { title: alert[0] === "disk" ? t("Le disque se remplit", "The disk is filling up") : t("Un point à regarder", "One thing to look at"), lead: both(alert[1]), go: ["#upkeep", t("Voir l'entretien", "Open upkeep")] };
  return { title: t("Tout va bien", "All is well"), good: true };
}

function home() {
  const now = health();
  const daily = ["lire", "kavita", "audiobookshelf", "navidrome"].filter((id) => info.ports[id] > 0);
  const rest = ["prowlarr", "radarr", "sonarr", "bazarr", "qbittorrent", "lidarr", "portainer", ...(info.vpn ? ["gluetun"] : []), "flaresolverr", "recyclarr", "unpackerr"]
    .filter((id) => info.ports[id] > 0 || status?.online?.[id] !== undefined);
  const door = (id, label) => outside(address(id), label);
  const [ask_, watch] = [door("seerr", t("Demander un film ou une série", "Ask for a movie or a show")), door("jellyfin", t("Regarder", "Watch"))];
  ask_.className = now.go ? "back" : "go";
  watch.className = "back";
  return [
    el("h1", { class: "display" }, now.title),
    now.lead && el("p", { class: "lead" }, now.lead),
    now.go && el("div", { class: "actions" }, el("a", { class: "go", href: now.go[0] }, now.go[1])),
    el("div", { class: "actions doors" }, ask_, watch),
    daily.length > 0 && el("ul", { class: "apps" }, daily.map(row)),
    now.good && info.updates > 0 && el("p", { class: "news" }, mark("waiting"),
      el("a", { href: "#upkeep" }, info.updates > 1 ? t(`${info.updates} mises à jour disponibles`, `${info.updates} updates available`) : t("Une mise à jour disponible", "One update available"))),
    fold("all", t("Toutes les applications", "All the apps"), el("ul", { class: "apps" }, rest.map(row))),
  ];
}

/* ---- Cheat sheet ---- */

function signIn(title, lead) {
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
    el("h1", {}, title), el("p", { class: "lead" }, lead),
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
      el("button", { type: "button", class: "small", onclick: async () => { sheet = kept = null; await ask("/api/logout", {}); draw(); } }, t("Se déconnecter", "Sign out"))),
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
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\)|\{[a-z]+\}|\{\?[a-z]+\|[^}]+\})/).filter(Boolean).map((piece) => {
    if (piece.startsWith("**")) return el("b", {}, piece.slice(2, -2));
    if (piece.startsWith("`")) return el("code", {}, piece.slice(1, -1));
    if (piece.startsWith("{?")) return tell(piece);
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

function learn() {
  return [
    el("h1", {}, t("Apprendre", "Learn")),
    el("p", { class: "lead" }, t("Des guides courts, même sans Internet.", "Short guides, even without internet.")),
    el("ol", { class: "index" }, GUIDES.map((guide) => el("li", {},
      el("a", { href: `#${guide.id}` }, guide[lang].title), el("p", {}, guide[lang].lead)))),
    el("section", { class: "part folds" },
      fold("words", t("Les mots du métier", "The words of the trade"), el("dl", { class: "glossary" }, Object.values(WORDS).map((one) => [el("dt", {}, one[lang][0]), el("dd", {}, one[lang][1])]))),
      el("p", { class: "crumb" }, el("a", { href: "#sheet" }, t("Aide-mémoire : adresses, clés et commandes", "Cheat sheet: addresses, keys and commands")))),
  ];
}

function guide(page) {
  const next = GUIDES[GUIDES.indexOf(page) + 1];
  return [
    el("p", { class: "crumb" }, el("a", { href: "#learn" }, t("Apprendre", "Learn"))),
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

const DOORS = {
  sheet: () => [t("Aide-mémoire", "Cheat sheet"), t("Il contient tes clés. Connecte-toi avec l'identifiant choisi à l'installation.", "It holds your keys. Sign in with the username chosen during the installation.")],
  upkeep: () => [t("Entretien", "Upkeep"), t("Connecte-toi avec l'identifiant choisi à l'installation.", "Sign in with the username chosen during the installation.")],
  tools: () => [t("Outils", "Tools"), t("Connecte-toi avec l'identifiant choisi à l'installation.", "Sign in with the username chosen during the installation.")],
};

/* What a page needs before it can be drawn. False when you must sign in. */
async function ready(view) {
  if (view === "sheet") {
    if (!sheet) {
      const answer = await ask("/api/sheet").catch(() => ({ code: 0 }));
      if (answer.code === 200) sheet = answer.data;
    }
    return Boolean(sheet);
  }
  if (view === "upkeep" || view === "tools") {
    if (!kept) {
      const answer = await ask("/api/keeper").catch(() => ({ code: 0 }));
      if (answer.code === 200) kept = answer.data;
    }
    return Boolean(kept);
  }
  return true;
}

async function draw(quiet = false) {
  let at = place();
  const repair = at === "repair";
  if (repair) at = "upkeep";
  const page = GUIDES.find((item) => item.id === at);
  const view = page ? "learn" : ["upkeep", "tools", "learn", "sheet"].includes(at) ? at : "home";
  const open = await ready(view);
  if (place() !== at && !repair) return;
  // The dashboard is updated too: its work stays visible while it comes back.
  const running = !open && view !== "sheet" && info.job?.state === "running" && info.job.steps.length > 0;
  const content = page ? guide(page) : view === "learn" ? learn() : view === "home" ? home()
    : running ? [el("h1", {}, t("Je m'en occupe", "Working on it")), progress(info.job)]
      : !open ? signIn(...DOORS[view]()) : view === "sheet" ? cheatSheet() : view === "tools" ? toolbox() : upkeep();
  const names = { home: t("Accueil", "Home"), upkeep: t("Entretien", "Upkeep"), tools: t("Outils", "Tools"), learn: t("Apprendre", "Learn") };
  document.documentElement.lang = lang;
  document.title = `${page ? page[lang].title : names[view] || t("Aide-mémoire", "Cheat sheet")} · Media stack`;
  document.querySelectorAll("[data-lang]").forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.lang === lang)));
  $("nav").setAttribute("aria-label", t("Pages", "Pages"));
  $("nav").replaceChildren(...Object.entries(names)
    .map(([id, label]) => el("a", { href: `#${id}`, "aria-current": id === view || (id === "learn" && view === "sheet") ? "page" : false }, label)));
  const closed = !open && !running;
  $("stage").classList.toggle("reading", view !== "home" && !closed);
  $("stage").classList.toggle("door", closed);
  if (view === "home" || closed) drawMap();
  network.lids("open");
  const typing = quiet && document.activeElement?.id;
  screen.classList.toggle("enter", !quiet);
  screen.replaceChildren(...content.flat(Infinity).filter(Boolean));
  if (typing) $(typing)?.focus({ preventScroll: true });
  if (!quiet) {
    screen.focus({ preventScroll: true });
    window.scrollTo(0, 0);
    follow();
  }
  if (repair && kept) {
    history.replaceState(null, "", "#upkeep");
    request({ what: "job", action: "repair" });
  }
}

async function look() {
  const mine = await ask("/api/state").catch(() => null);
  const changed = mine?.code === 200 && JSON.stringify(mine.data) !== JSON.stringify(info);
  if (changed) info = mine.data;
  const answer = await ask("/api/status").catch(() => null);
  const fresh = answer?.code === 200 ? answer.data : null;
  if (!changed && JSON.stringify(fresh) === JSON.stringify(status)) return;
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
