"use strict";

/* Upkeep (updates included) and tools. Every button leaves one request for the
   keeper; what is shown is what the keeper really did. */

let kept = null; // what the keeper says, only after signing in
let asked = 0; // until when we wait for it to pick up a request
const both = (value) => (value ? t(value.fr, value.en) : "");
const size = (bytes) => {
  const big = bytes >= 1e8;
  return `${(big ? bytes / 1e9 : bytes / 1e6).toFixed(big ? 1 : 0).replace(".", t(",", "."))} ${big ? t("Go", "GB") : t("Mo", "MB")}`;
};
const moment = (seconds) => new Date(seconds * 1000).toLocaleString(lang, { weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
function ago(seconds) {
  const past = Math.max(0, Date.now() / 1000 - seconds);
  const [value, unit] = past < 5400 ? [Math.round(past / 60), "minute"] : past < 129600 ? [Math.round(past / 3600), "hour"] : [Math.round(past / 86400), "day"];
  return value === 0 ? t("à l'instant", "just now") : new Intl.RelativeTimeFormat(lang).format(-value, unit);
}

const tasks = {
  check: () => t("Prévient, n'installe rien.", "Tells you, installs nothing."),
  backup: () => t("Garde les sept dernières copies.", "Keeps the last seven copies."),
  disk: () => t("Prévient avant que le disque soit plein.", "Warns before the disk is full."),
  stuck: () => t("Repère ceux qui n'avancent plus.", "Spots the ones that no longer move."),
  seeded: () => t("Retire les téléchargements déjà rangés et assez partagés. Le film reste dans ta bibliothèque.",
    "Removes downloads already in your library and shared for long enough. The movie stays in your library."),
  orphans: () => t("Retire les restes que plus aucun téléchargement n'utilise.", "Removes leftovers that no download uses any more."),
  heavy: () => t("Montre les films qui prennent le plus de place. Ne supprime rien.", "Shows the movies that take the most space. Deletes nothing."),
};
const jobs = {
  apps: () => t("Mise à jour des applications", "Update of the apps"),
  project: () => t("Mise à jour du projet", "Update of the project"),
  undo: () => t("Retour à la version d'avant", "Back to the version from before"),
  restore: () => t("Remise d'une sauvegarde", "Restore of a backup"),
  options: () => t("Changement d'outils", "Change of tools"),
  forget: () => t("Suppression de réglages", "Deletion of settings"),
  repair: () => t("Relance des applications", "Restart of the apps"),
  checkup: () => t("Bilan de sécurité", "Security checkup"),
  monitoring: () => t("Ajout de la surveillance", "Adding monitoring"),
  unmonitoring: () => t("Retrait de la surveillance", "Removing monitoring"),
  https: () => t("Nom de domaine et HTTPS", "Domain name and HTTPS"),
  unhttps: () => t("Retrait du nom et du HTTPS", "Removing the name and HTTPS"),
  names: () => t("Vérification des adresses", "Check of the addresses"),
};

/* ---- Asking ---- */

const refusals = (code, data) => ({
  401: t("Mot de passe refusé.", "Wrong password."),
  403: t("Ce compte n'est pas administrateur de Jellyfin.", "This account is not a Jellyfin administrator."),
  429: t(`Trop d'essais. Réessaie dans ${Math.ceil((data.seconds || 60) / 60)} min.`, `Too many tries. Try again in ${Math.ceil((data.seconds || 60) / 60)} min.`),
  503: t("Jellyfin ne répond pas, il vérifie les mots de passe. Attends qu'il soit en ligne.", "Jellyfin does not answer, and it checks the passwords. Wait until it is online."),
}[code] || t("Le tableau de bord ne répond pas.", "The dashboard does not answer."));

async function request(body) {
  const answer = await ask("/api/ask", body).catch(() => ({ code: 0, data: {} }));
  if (answer.code === 202) {
    asked = Date.now() + 6000;
    follow();
  }
  return answer;
}

/* Before anything that matters: what will happen, then one button. */
function confirm({ title, text, go, body, password = false, busy = false, done = () => {} }) {
  const secret = password && el("input", { type: "password", id: "again", autocomplete: "current-password" });
  const button = el("button", { class: "go", type: "submit" }, go);
  const watched = busy && kept.now && (kept.now.watching > 0 || kept.now.downloading > 0);
  const wait = watched && el("input", { type: "checkbox", id: "idle", checked: true });
  const box = el("dialog", { "aria-labelledby": "ask-title", onclose: () => box.remove() },
    el("form", {
      novalidate: true,
      onsubmit: async (event) => {
        event.preventDefault();
        if (button.getAttribute("aria-disabled")) return;
        button.setAttribute("aria-disabled", "true");
        box.querySelector(".problem")?.remove();
        const { code, data } = await request({ ...body, ...(secret && { password: secret.value }), ...(wait && { idle: wait.checked }) });
        button.removeAttribute("aria-disabled");
        if (code === 202) { done(); return box.close(); }
        box.querySelector(".actions").before(el("div", { class: "problem", role: "alert" }, el("b", {}, "Attention"), el("p", {}, refusals(code, data))));
        secret?.select();
        return null;
      },
    },
    el("h2", { id: "ask-title" }, title),
    [text].flat().filter(Boolean).map((line) => el("p", {}, tell(line))),
    watched && el("div", { class: "notice" }, el("div", {},
      el("b", {}, kept.now.watching ? t("Quelqu'un regarde un film.", "Somebody is watching a movie.") : t("Un téléchargement est en cours.", "A download is in progress.")),
      el("label", { class: "reveal" }, wait, t("Attendre que ce soit fini", "Wait until it is over")))),
    secret && el("div", { class: "field" }, el("label", { class: "name", for: "again" }, t("Ton mot de passe", "Your password")), secret),
    el("div", { class: "actions" }, el("button", { class: "back", type: "button", onclick: () => box.close() }, t("Annuler", "Cancel")), button)));
  document.body.append(box);
  box.showModal();
}

/* ---- Pieces ---- */

const state = (icon, text) => el("span", { class: "state" }, mark(icon), text);

function progress(job) {
  const running = job.state === "running";
  return el("section", { class: "work" },
    el("h2", {}, jobs[job.action]?.() || t("Travail en cours", "Work in progress")),
    el("p", { class: "hint" }, t("Tu peux fermer cette page, le travail continue.", "You can close this page, the work goes on.")),
    el("ol", { class: "steps" }, job.steps.map((item) => el("li", { class: item.status === "skipped" ? "done" : item.status },
      mark(item.status === "skipped" ? "done" : running || item.status !== "running" ? item.status : "waiting"),
      el("span", {}, t(item.fr, item.en)),
      el("span", { class: "state" }, both(item.note) || { waiting: t("en attente", "waiting"), running: t("en cours", "in progress"), done: t("fait", "done"), skipped: t("rien à faire", "nothing to do"), failed: t("échec", "failed") }[item.status])))));
}

/* The end of the last job, until you read it. */
let read = "";
try { read = localStorage.getItem("read") || ""; } catch { /* private window */ }
function outcome(job) {
  if (!job?.steps?.length || job.state === "running" || job.id === read || Date.now() / 1000 - job.finished > 86400) return null;
  const good = job.state === "done";
  return el("section", { class: `outcome ${good ? "" : "problem"}` },
    el("h2", {}, mark(good ? "done" : "failed"), good ? t("C'est fait", "Done") : job.state === "back" ? t("Retour en arrière réussi", "Safely back to before") : t("Ça n'a pas marché", "It did not work")),
    el("p", {}, both(job.message)),
    job.detail && !good && fold("why", t("Détail technique", "Technical detail"), el("pre", {}, job.detail)),
    el("button", { type: "button", class: "small", onclick: () => { read = job.id; try { localStorage.setItem("read", read); } catch { /* private window */ } draw(true); } }, t("J'ai compris", "Got it")));
}

const refused = () => kept.said && Date.now() / 1000 - kept.said.when < 120 && el("div", { class: "problem", role: "alert" }, el("b", {}, "Attention"), el("p", {}, both(kept.said.message)));
const asleep = () => el("div", { class: "problem", role: "alert" }, el("b", {}, "Attention"), el("p", {}, t("Le service d'entretien ne répond pas. Il redémarre peut-être, attends une minute.", "The upkeep service does not answer. It may be restarting, wait a minute.")));

function off() {
  return [
    el("p", { class: "lead" }, t("Tu as retiré le service qui fait ce travail. Tape ces commandes dans le dossier du projet, ou relance ./install.sh pour le remettre.",
      "You removed the service that does this work. Type these commands in the project folder, or run ./install.sh to bring it back.")),
    [[t("Mettre à jour", "Update"), "./install.sh --update"], [t("Revenir en arrière", "Go back"), "./install.sh --undo"],
      [t("Sauvegarder les réglages", "Back up the settings"), "./install.sh --task backup"], [t("Voir la place prise", "See the space used"), "./install.sh --task disk"]]
      .map(([label, text]) => el("div", { class: "line" }, el("p", {}, label), command(text))),
  ];
}

/* ---- Upkeep ---- */

const waiting = () => Object.entries(kept.updates?.apps || {}).filter(([, app]) => app.newer);
const project = () => (kept.updates?.project?.latest?.newer ? kept.updates.project : null);

function askUpdate() {
  const last = (kept.history || []).find((item) => ["apps", "project"].includes(item.action) && item.state === "done" && item.seconds);
  const mine = project()?.changed || [];
  confirm({
    title: t("Tout mettre à jour", "Update everything"), password: true, busy: true, go: t("Mettre à jour", "Update"),
    body: { what: "job", action: "update" },
    text: [
      t("Tes réglages sont sauvegardés avant. Si une application ne repart pas, l'ancienne version revient toute seule.",
        "Your settings are saved first. If an app does not come back, the older version returns by itself."),
      last && t(`La dernière fois, les applications ont été coupées ${last.seconds} secondes.`, `Last time, the apps were down for ${last.seconds} seconds.`),
      mine.length > 0 && t(`Tu as modifié ${mine.join(", ")} : ta version sera gardée dans state/backups.`, `You edited ${mine.join(", ")}: your version will be kept in state/backups.`),
    ],
  });
}

/* A switch moves at once. If the keeper refuses or stays silent, it goes back
   to where it was, with a message under the task. */
const hopes = {}, lost = {}, shownAs = {};
let settled = 0; // until when a switch is sliding: the page is not drawn again before

function flip(name, on) {
  shownAs[name] = on;
  settled = Date.now() + 260;
  document.querySelectorAll(`#on-${name}`).forEach((one) => one.setAttribute("aria-checked", String(on)));
}

function hope(name, on) {
  delete lost[name];
  hopes[name] = { on, until: Date.now() + 9000 };
  flip(name, on);
}

function giveUp(name) {
  delete hopes[name];
  lost[name] = Date.now();
  flip(name, kept?.plan?.[name]?.on ?? false);
}

/* After each answer of the keeper. */
function settle() {
  for (const [name, { on, until }] of Object.entries(hopes)) {
    if (kept?.plan?.[name]?.on === on) delete hopes[name];
    else if (Date.now() > until) giveUp(name);
  }
}

async function turn(name, on) {
  hope(name, on);
  const { code } = await request({ what: "task", task: name, on });
  if (code !== 202 && hopes[name]) {
    giveUp(name);
    setTimeout(() => draw(true), 260);
  }
}

function toggle(name) {
  const line = kept.plan[name], on = hopes[name]?.on ?? line.on;
  const before = shownAs[name] ?? on;
  // Changed elsewhere (recommended upkeep, another tab): it slides too.
  if (before !== on) requestAnimationFrame(() => requestAnimationFrame(() => flip(name, on)));
  return el("button", {
    type: "button", role: "switch", id: `on-${name}`, class: "switch", "aria-checked": String(before), "aria-label": `${t("Automatique", "Automatic")}${t(" : ", ": ")}${both(line)}`,
    onclick: () => {
      const now = hopes[name]?.on ?? line.on;
      if (now || !line.deletes) return turn(name, !now);
      const caps = kept.plan[name].limits;
      const seen = kept.tasks?.[name];
      if (!seen?.simulated) return simulateFirst(name);
      return confirm({
        title: t("Laisser faire automatiquement ?", "Let it run by itself?"), go: t("Activer", "Turn on"),
        text: [both(seen.message), t(`À chaque passage, elle s'arrête sans rien supprimer au-delà de ${caps.max_items.value} éléments ou ${caps.max_gb.value} Go.`,
          `On each run, it stops without deleting anything beyond ${caps.max_items.value} items or ${caps.max_gb.value} GB.`)],
        body: { what: "task", task: name, on: true, confirmed: true }, done: () => hope(name, true),
      });
    },
  }, el("i", {}, el("u", {}, mark("done"))));
}

const notTaken = (name) => lost[name] && Date.now() - lost[name] < 30000
  && el("p", { class: "last", role: "alert" }, mark("failed"), t("Le changement n'a pas été pris. Réessaie.", "The change was not taken. Try again."));

function simulateFirst(name) {
  confirm({
    title: t("D'abord, une simulation", "First, a simulation"), go: t("Lancer la simulation", "Run the simulation"),
    text: t("Elle montre ce qui serait supprimé, sans rien toucher. Tu décides ensuite.", "It shows what would be deleted, without touching anything. Then you decide."),
    body: { what: "job", action: name },
  });
}

function result(name, details = false) {
  const last = kept.tasks?.[name], line = kept.plan[name];
  return [
    last && el("p", { class: last.level !== "ok" || last.state === "failed" ? "last warn" : "last" }, last.level !== "ok" || last.state === "failed" ? mark("failed") : mark("done"),
      el("span", {}, `${both(last.message)} `, el("small", {}, ago(last.when)))),
    details && line.on && line.next > 0 && el("p", { class: "hint" }, t(`Prochain passage : ${moment(line.next)}.`, `Next run: ${moment(line.next)}.`)),
  ];
}

const nowButton = (name, label) => el("button", { type: "button", class: "small", id: `now-${name}`, "aria-label": `${label} ${both(kept.plan[name])}`,
  onclick: () => request({ what: "job", action: name }) }, label);

function safeTask(name) {
  return el("li", { class: "task" },
    el("div", {}, el("b", {}, both(kept.plan[name])), el("p", {}, tasks[name]()), result(name), notTaken(name)),
    el("div", { class: "hands steady" }, toggle(name), nowButton(name, t("Lancer", "Run"))));
}

/* A task that frees space: look first, then decide. */
function roomTask(name) {
  const last = kept.tasks?.[name], items = last?.items || [];
  const fresh = last?.simulated && items.length > 0 && Date.now() / 1000 - last.when < 3600;
  const remove = () => confirm({
    title: t(`Supprimer ces ${items.length} éléments ?`, `Delete these ${items.length} items?`), go: t("Supprimer", "Delete"),
    text: [t(`${size(last.freed || 0)} seront rendus. Rien n'est supprimé dans tes films ni tes séries.`, `${size(last.freed || 0)} will be given back. Nothing is deleted from your movies or shows.`),
      last.freed === 0 && t("Zéro, car ces fichiers sont aussi dans ta bibliothèque ({?hardlink|hardlink}).", "Zero, because these files are also in your library ({?hardlink|hardlink}).")],
    body: { what: "job", action: name, go: true },
  });
  return el("li", { class: "task" },
    el("div", {}, el("b", {}, both(kept.plan[name])), el("p", {}, tasks[name]()), result(name),
      items.length > 0 && fold(`list-${name}`, t(`Voir la liste (${last.count})`, `See the list (${last.count})`),
        el("ul", { class: "found" }, items.map((item) => el("li", {},
          item.link ? outside(address("radarr") + item.link, item.name) : el("span", {}, item.name), el("b", {}, size(item.size)), el("small", {}, both(item.note))))))),
    el("div", { class: "hands" },
      fresh && kept.plan[name].deletes ? el("button", { type: "button", class: "small strong", onclick: remove }, t("Supprimer", "Delete")) : null,
      name === "heavy" && items.length > 0
        ? el("button", { type: "button", class: "small", onclick: () => request({ what: "job", action: name, search: true }) }, t("Chercher plus léger", "Look for lighter ones")) : null,
      nowButton(name, last ? t("Regarder à nouveau", "Look again") : t("Regarder", "Look"))));
}

/* Time and limits of each task: plain choices. */
function schedule(name) {
  const line = kept.plan[name];
  const pick = (id, options, value, onpick) => el("select", { id: `${id}-${name}`, "aria-label": `${both(line)}, ${id === "every" ? t("quand", "when") : t("à quelle heure", "at what time")}`, onchange: (event) => onpick(event.target.value) },
    options.map(([key, label]) => el("option", { value: key, selected: key === value }, label)));
  const hours = Array.from({ length: 48 }, (_, i) => `${String(i >> 1).padStart(2, "0")}:${i % 2 ? "30" : "00"}`);
  if (!hours.includes(line.at)) hours.push(line.at);
  const send = (change) => request({ what: "task", task: name, ...change });
  const labels = {
    warn: t("Prévenir à (% rempli)", "Warn at (% full)"), alarm: t("Alerte à (% rempli)", "Alarm at (% full)"), hours: t("Bloqué après (heures)", "Stuck after (hours)"),
    days: t("Partager au moins (jours)", "Share for at least (days)"), age: t("Plus vieux que (jours)", "Older than (days)"), max_items: t("Plafond d'éléments par passage", "Most items per run"),
    max_gb: t("Plafond de Go par passage", "Most GB per run"), gb_hour: t("Lourd au-delà de (Go par heure)", "Large beyond (GB per hour)"),
  };
  return el("li", { class: "plan" },
    el("b", {}, both(line)), line.deletes && el("div", { class: "auto" }, el("span", {}, t("Automatique", "Automatic")), toggle(name)), notTaken(name), result(name, true).at(-1),
    el("div", { class: "when" },
      pick("every", [["night", t("Chaque nuit", "Every night")], ["week", t("Chaque semaine", "Every week")], ["month", t("Chaque mois", "Every month")]], line.every, (every) => send({ every })),
      pick("at", hours.sort().map((one) => [one, one]), line.at, (at) => send({ at }))),
    Object.entries(line.limits).map(([key, limit]) => el("label", { class: "limit" }, labels[key],
      el("input", { type: "number", id: `${key}-${name}`, value: limit.value, min: limit.min, max: limit.max, inputmode: "numeric",
        onchange: (event) => { if (event.target.checkValidity() && event.target.value) send({ limits: { [key]: Number(event.target.value) } }); else event.target.reportValidity(); } }))));
}

/* A full disk opens the list that frees space by itself. */
function lackOfRoom() {
  if ((kept.tasks?.disk?.level || "ok") !== "ok" && !lackOfRoom.done) { opened.add("room"); lackOfRoom.done = true; }
}

const SAFE = ["check", "backup", "disk", "stuck"], ROOM = ["heavy", "seeded", "orphans"];

/* What pressing "Go back" does, in one or two sentences. */
function wayBack({ from, to, changed }) {
  const apps = changed.filter((name) => !["dashboard", "keeper"].includes(name)).map(nameOf).join(", ");
  if (!from) return t(`Annuler la dernière mise à jour (${apps}). Les réglages faits depuis seront perdus.`, `Undo the last update (${apps}). Settings made since then will be lost.`);
  const project_ = t(`Annuler la dernière mise à jour : ce projet repasse de la version ${to} à la ${from}.`, `Undo the last update: this project goes back from version ${to} to ${from}.`);
  return `${project_} ${apps ? t(`Ces applications aussi : ${apps}. Leurs réglages faits depuis seront perdus.`, `So do these apps: ${apps}. Their settings made since then will be lost.`)
    : t("Les réglages de tes applications ne changent pas.", "The settings of your apps do not change.")}`;
}

function upkeep() {
  if (!kept.on) return [el("h1", {}, t("Entretien", "Upkeep")), off()];
  const job = kept.job;
  if (job?.state === "running" && job.steps.length > 0) return [el("h1", {}, t("Je m'en occupe", "Working on it")), progress(job)];
  lackOfRoom();
  const count = waiting().length + (project() ? 1 : 0), all = SAFE.every((name) => kept.plan?.[name]?.on);
  const small = job?.state === "running";
  const title = count > 0 ? t(count > 1 ? `${count} mises à jour t'attendent` : "Une mise à jour t'attend", count > 1 ? `${count} updates are waiting` : "One update is waiting")
    : all ? t("Tout est à jour", "Everything is up to date") : t("Laisse-la s'entretenir seule", "Let it look after itself");
  const lead = count > 0 ? t("Tes réglages sont sauvegardés avant, et tout revient en arrière si ça échoue.", "Your settings are saved first, and everything goes back if it fails.")
    : all ? t("L'entretien se fait tout seul la nuit. Rien ne s'installe sans toi.", "Upkeep runs by itself at night. Nothing installs without you.")
      : t("Sauvegarde, place, téléchargements bloqués, nouveautés : chaque nuit, sans rien supprimer.", "Backup, space, stuck downloads, new versions: every night, without deleting anything.");
  const [undo, backups, project_] = [kept.undo, kept.backups || [], kept.updates?.project];
  const known = Object.entries(kept.updates?.apps || {});
  return [
    el("h1", {}, title), el("p", { class: "lead" }, lead),
    !kept.awake && asleep(),
    refused(),
    outcome(job),
    kept.waiting ? el("div", { class: "notice" }, el("div", {}, el("p", {}, el("b", {}, t("La mise à jour attend que plus personne ne regarde.", "The update waits until nobody is watching."))),
      el("button", { type: "button", class: "small", onclick: () => request({ what: "cancel" }) }, t("Annuler", "Cancel"))))
      : count > 0 ? el("div", { class: "actions" }, el("button", { type: "button", class: "go", id: "update", onclick: askUpdate }, t("Tout mettre à jour", "Update everything")))
        : el("div", { class: "actions" }, all ? el("p", { class: "calm" }, mark("done"), t("Rien à faire", "Nothing to do"))
          : el("button", { type: "button", class: "go", id: "recommended", onclick: () => { SAFE.forEach((name) => hope(name, true)); request({ what: "recommended" }); } }, t("Activer l'entretien conseillé", "Turn on recommended upkeep"))),
    small && el("p", { class: "hint", role: "status" }, t(`En cours : ${both(kept.plan[job.action])}`, `Running: ${both(kept.plan[job.action])}`)),
    el("section", { class: "part" }, el("h2", {}, t("Automatique", "Automatic")), el("ul", { class: "tasks" }, SAFE.map(safeTask))),
    el("section", { class: "part folds" },
      fold("room", t("Faire de la place", "Make room"), el("ul", { class: "tasks" }, ROOM.map(roomTask))),
      fold("versions", t("Versions installées", "Installed versions"),
        el("p", { class: "hint" }, tell(t("Chaque application est un {?container|conteneur}, créé à partir d'une {?image|image}.", "Each app is a {?container|container}, made from an {?image|image}."))),
        el("ul", { class: "found" }, known.map(([name, app]) => el("li", {}, outside(NOTES[name] || `https://${app.image.split(":")[0]}`, nameOf(name)), el("b", {}, app.version || "·"),
          el("small", {}, app.newer ? t("nouvelle version disponible", "new version available") : app.newer === false ? t("à jour", "up to date") : t("pas vérifiée", "not checked"))))),
        project_ && el("p", {}, t(`Ce projet : version ${project_.installed}.`, `This project: version ${project_.installed}.`)),
        project_?.latest?.notes && [el("p", { class: "name" }, t(`Nouveautés de la version ${project_.latest.version}`, `What is new in version ${project_.latest.version}`)), el("pre", { class: "notes", tabindex: "0" }, project_.latest.notes)]),
      fold("backups", t("Revenir en arrière", "Go back"),
        undo ? el("div", { class: "line" }, el("p", {}, wayBack(undo)),
          el("button", { type: "button", class: "small", onclick: () => confirm({ title: t("Revenir à la version d'avant ?", "Go back to the version from before?"), password: true, go: t("Revenir en arrière", "Go back"),
            text: undo.from ? t(`Tout redevient comme avant la version ${undo.to}. Ce qu'elle a ajouté est retiré, comme la surveillance. Tes films et séries ne bougent pas.`, `Everything becomes as it was before version ${undo.to}. What it added is removed, such as monitoring. Your movies and shows do not move.`) + (["on", "waiting"].includes(kept.more?.protect?.state) ? t(" La protection du serveur, elle, reste en place.", " The protection of the server stays in place.") : "")
              : t("Les anciennes applications et leurs réglages reviennent. Tes films et séries ne bougent pas.", "The older apps and their settings come back. Your movies and shows do not move."), body: { what: "job", action: "undo" } }) }, t("Revenir en arrière", "Go back")))
          : el("p", { class: "hint" }, t("Aucune mise à jour à annuler.", "No update to undo.")),
        el("p", { class: "name" }, t("Sauvegardes des réglages", "Backups of the settings")),
        backups.length === 0 ? el("p", { class: "hint" }, t("Aucune pour l'instant.", "None yet."))
          : el("ul", { class: "found" }, backups.map((one) => el("li", {}, el("span", {}, moment(one.when)), el("b", {}, size(one.size)),
            el("button", { type: "button", class: "small", "aria-label": `${t("Remettre", "Restore")} ${moment(one.when)}`, onclick: () => confirm({ title: t("Remettre cette sauvegarde ?", "Restore this backup?"), password: true, go: t("Remettre", "Restore"),
              text: t(`Tes réglages reviennent à ceux de ${moment(one.when)}. Les actuels sont sauvegardés avant.`, `Your settings go back to ${moment(one.when)}. The current ones are saved first.`), body: { what: "job", action: "restore", backup: one.name } }) }, t("Remettre", "Restore")))))),
      fold("times", t("Horaires et limites", "Times and limits"),
        el("ul", { class: "plans" }, [...SAFE, ...ROOM].map(schedule))),
      fold("history", t("Historique", "History"),
        el("ul", { class: "found" }, (kept.history || []).slice(0, 12).map((item) => el("li", {}, el("span", {}, both(item.message)), el("small", {}, `${jobs[item.action]?.() || ""}, ${ago(item.finished)}`)))),
        el("button", { type: "button", class: "small", onclick: async (event) => {
          const { data } = await ask("/api/log");
          event.target.replaceWith(el("pre", { class: "notes", tabindex: "0" }, data.text || t("Rien n'a encore été supprimé.", "Nothing has been deleted yet.")));
        } }, t("Voir ce qui a été supprimé", "See what was deleted")))),
  ];
}

const NOTES = {
  seerr: "https://github.com/seerr-team/seerr/releases", jellyfin: "https://github.com/jellyfin/jellyfin/releases", prowlarr: "https://github.com/Prowlarr/Prowlarr/releases",
  radarr: "https://github.com/Radarr/Radarr/releases", sonarr: "https://github.com/Sonarr/Sonarr/releases", bazarr: "https://github.com/morpheus65535/bazarr/releases",
  qbittorrent: "https://www.qbittorrent.org/news", recyclarr: "https://github.com/recyclarr/recyclarr/releases", unpackerr: "https://github.com/Unpackerr/unpackerr/releases",
  flaresolverr: "https://github.com/FlareSolverr/FlareSolverr/releases", gluetun: "https://github.com/qdm12/gluetun/releases", lire: "https://github.com/Joopinhontas/lire/releases",
  kavita: "https://github.com/Kareadita/Kavita/releases", audiobookshelf: "https://github.com/advplyr/audiobookshelf/releases", lidarr: "https://github.com/Lidarr/Lidarr/releases",
  grafana: "https://github.com/grafana/grafana/releases", prometheus: "https://github.com/prometheus/prometheus/releases", loki: "https://github.com/grafana/loki/releases",
  alloy: "https://github.com/grafana/alloy/releases", "node-exporter": "https://github.com/prometheus/node_exporter/releases", "docker-reader": "https://github.com/wollomatic/socket-proxy/releases",
  navidrome: "https://github.com/navidrome/navidrome/releases", portainer: "https://github.com/portainer/portainer/releases", dashboard: "https://hub.docker.com/_/python", keeper: "https://hub.docker.com/_/python",
};

/* ---- Tools ---- */

function tool(one) {
  const on = info.tools.includes(one.id), linked = kept.linked?.[one.id], linking = kept.linking.includes(one.id);
  const change = () => confirm({
    title: on ? t(`Retirer ${one.name} ?`, `Remove ${one.name}?`) : t(`Ajouter ${one.name} ?`, `Add ${one.name}?`),
    password: true, go: on ? t("Retirer", "Remove") : t("Ajouter", "Add"),
    text: on ? [one.included && both(one.note), t("Ses réglages et tes fichiers sont gardés. Tu pourras le remettre.", "Its settings and your files are kept. You can bring it back.")]
      : [!one.included && both(one.note), one.space > 0 && t(`Il prend ${one.memory} Mo de mémoire et ${size(one.space * 1e6)} sur le disque.`, `It takes ${one.memory} MB of memory and ${size(one.space * 1e6)} on disk.`),
        t("Il s'installe, puis ton compte y est créé avec le même mot de passe.", "It is installed, then your account is created in it with the same password.")],
    body: { what: "job", action: "options", tools: on ? info.tools.filter((id) => id !== one.id) : [...info.tools, one.id] },
  });
  return el("li", { class: "task" },
    el("div", {},
      el("b", {}, one.name), el("p", {}, both(one.what)), one.included && el("p", { class: "hint" }, both(one.note)),
      on && !one.included && el("p", { class: "last" }, mark(linking ? "running" : linked && !linked.ok ? "failed" : "done"), el("span", {},
        linking ? t("Je crée ton compte.", "Creating your account.") : linked && !linked.ok ? t("Installé, mais ton compte n'est pas créé.", "Installed, but your account is not created.") : t("Installé", "Installed"))),
      on && !linking && linked && !linked.ok && el("button", { type: "button", class: "small", onclick: () => confirm({ title: t(`Finir de brancher ${one.name}`, `Finish connecting ${one.name}`), password: true, go: t("Brancher", "Connect"), text: linked.why, body: { what: "link", tool: one.id } }) }, t("Finir de le brancher", "Finish connecting it"))),
    el("div", { class: "hands" },
      on && !one.included && info.ports[one.services[0]] > 0 && outside(address(one.services[0]), t("Ouvrir", "Open")),
      el("button", { type: "button", class: "small", id: `tool-${one.id}`, "aria-label": `${on ? t("Retirer", "Remove") : t("Ajouter", "Add")} ${one.name}`, onclick: change }, on ? t("Retirer", "Remove") : t("Ajouter", "Add"))));
}

/* The colors of Joopin's Lab in Jellyfin (and Portainer): optional. */
function dress() {
  const on = kept.look === true;
  return fold("look", t("Habillage Joopin's Lab", "Joopin's Lab look"),
    el("div", { class: "line" }, el("p", {}, t("Jellyfin prend un fond graphite, des titres plus grands et la chouette. Portainer passe en mode sombre, avec la chouette. Ton propre style et ton logo sont gardés. Ce style charge un fichier depuis Internet (jsDelivr) et des polices de Google.",
      "Jellyfin gets a graphite background, larger titles and the owl. Portainer goes dark, with the owl. Your own style and your logo are kept. This style loads a file from the Internet (jsDelivr) and fonts from Google.")),
      kept.look === null ? el("p", { class: "hint" }, t("Jellyfin ne répond pas.", "Jellyfin does not answer."))
        : el("button", { type: "button", class: "small", onclick: () => confirm({
          title: on ? t("Retirer l'habillage ?", "Remove the look?") : t("Mettre l'habillage ?", "Apply the look?"), password: true, go: on ? t("Retirer", "Remove") : t("Appliquer", "Apply"),
          text: t("Recharge la page de Jellyfin pour voir le résultat.", "Reload the Jellyfin page to see the result."), body: { what: "look", on: !on } }) }, on ? t("Retirer", "Remove") : t("Appliquer", "Apply"))));
}

function toolbox() {
  const lead = t("Ajoute seulement ce qui te sert. Tout se branche tout seul.", "Add only what you need. Everything connects by itself.");
  if (!kept.on) {
    return [el("h1", {}, t("Outils", "Tools")), el("p", { class: "lead" }, t("Pour ajouter ou retirer un outil, relance l'installation dans le dossier du projet.", "To add or remove a tool, run the installation again in the project folder.")), command("./install.sh"),
      el("section", { class: "part folds" }, dress())];
  }
  const job = kept.job;
  if (job?.state === "running" && job.steps.length > 0) return [el("h1", {}, t("Je m'en occupe", "Working on it")), progress(job)];
  const left = (kept.left || []).filter((id) => !info.tools.includes(id));
  return [
    el("h1", {}, t("Outils", "Tools")), el("p", { class: "lead" }, lead), outcome(job),
    el("ul", { class: "tasks" }, info.catalogue.filter((one) => !one.included).map(tool)),
    el("section", { class: "part folds" },
      fold("included", t("Déjà inclus dans ton installation", "Already part of your installation"), el("ul", { class: "tasks" }, info.catalogue.filter((one) => one.included).map(tool))),
      left.length > 0 && fold("left", t("Réglages d'outils retirés", "Settings of removed tools"),
        left.map((id) => {
          const one = info.catalogue.find((item) => item.id === id);
          return el("div", { class: "line" }, el("p", {}, one.name), el("button", { type: "button", class: "small", onclick: () => confirm({ title: t(`Supprimer les réglages de ${one.name} ?`, `Delete the settings of ${one.name}?`), password: true, go: t("Supprimer", "Delete"),
            text: t("Tes fichiers (livres, musique) ne sont pas touchés.", "Your files (books, music) are not touched."), body: { what: "job", action: "forget", tool: id } }) }, t("Supprimer ses réglages", "Delete its settings")));
        })),
      dress()),
  ];
}

/* ---- Following the keeper ---- */

let timer = 0;
async function follow() {
  clearTimeout(timer);
  if (!["upkeep", "tools"].includes(place()) && !advancedAt(place())) return;
  const before = JSON.stringify([kept && { ...kept, now: 0, awake: kept.awake }, info.tools, info.job, Object.keys(lost)]);
  const [fresh, mine] = await Promise.all([ask("/api/state").catch(() => null), ask("/api/keeper").catch(() => null)]);
  if (fresh?.code === 200) info = fresh.data;
  if (mine?.code === 200) kept = mine.data;
  else if (mine?.code === 401) kept = null; // the dashboard itself was updated
  settle();
  const busy = Object.keys(hopes).length > 0 || info.job?.state === "running" || kept?.linking.length > 0 || Date.now() < asked;
  timer = setTimeout(follow, busy ? 1500 : 10000);
  if (JSON.stringify([kept && { ...kept, now: 0, awake: kept.awake }, info.tools, info.job, Object.keys(lost)]) !== before && !document.hidden) {
    const left = settled - Date.now();
    if (left > 0) await new Promise((go) => setTimeout(go, left));
    await draw(true);
  }
}
