"use strict";

/* Go further: four optional cards, for those who want them. Nothing here is
   needed to watch a movie. What is shown comes from the keeper (kept.more).
   Protecting the server is never started from a page: only explained. */

const more = () => kept.more;

const CARDS = {
  checkup: {
    name: () => t("Bilan de sécurité", "Security checkup"),
    what: () => t("Il dit ce qui va et ce qui est à améliorer, le plus important d'abord.", "It says what is fine and what to improve, the most important first."),
    changes: () => t("Rien. Il lit des réglages, il n'en modifie aucun.", "Nothing. It reads settings and changes none."),
    risk: () => t("Aucun.", "None."),
    undo: () => t("Rien à annuler.", "Nothing to undo."),
  },
  protect: {
    name: () => t("Protéger le serveur", "Protect the server"),
    what: () => t("Ferme les portes inutiles et installe les correctifs de sécurité tout seul.", "Closes the doors you do not need and installs security fixes by itself."),
    changes: () => [
      t("{?ssh|SSH} n'accepte plus que ta {?key|clé}, et bloque ceux qui insistent.", "{?ssh|SSH} only accepts your {?key|key}, and blocks those who keep trying."),
      t("Un {?firewall|pare-feu} arrête ce qui vient d'Internet. Ta maison garde l'accès aux applications.", "A {?firewall|firewall} stops what comes from the internet. Your home keeps access to the apps."),
      t("Les correctifs de sécurité s'installent chaque jour.", "Security fixes are installed every day."),
    ],
    risk: () => t("Te fermer la porte à toi-même. Pour l'éviter, tout revient comme avant si tu ne confirmes pas en 10 minutes.", "Locking yourself out. To avoid it, everything goes back to before if you do not confirm within 10 minutes."),
    undo: () => t("Une commande remet les réglages d'avant, même des mois plus tard.", "One command brings the earlier settings back, even months later."),
  },
  monitoring: {
    name: () => t("Surveillance", "Monitoring"),
    what: () => t("Des courbes pour le disque, la mémoire et chaque application, et une alerte quand ça ne va pas.", "Charts for the disk, the memory and each app, and an alert when something is wrong."),
    changes: () => t("Ajoute Grafana, la page des courbes, et les services qui mesurent. Seule Grafana s'ouvre, avec ton mot de passe.", "Adds Grafana, the page with the charts, and the services that measure. Only Grafana can be opened, with your password."),
    risk: () => t("Faible. Elle prend 450 Mo de mémoire et 3,5 Go de disque, puis 2 Go au plus pour les mesures.", "Low. It takes 450 MB of memory and 3.5 GB of disk, then 2 GB at most for the measurements."),
    undo: () => t("Un bouton la retire. Tu choisis de garder ou d'effacer les mesures.", "One button removes it. You choose to keep or delete the measurements."),
  },
  https: {
    name: () => t("Nom de domaine et HTTPS", "Domain name and HTTPS"),
    what: () => t("Des adresses simples avec le cadenas, comme jellyfin.mamaison.fr, à la place des chiffres.", "Simple addresses with the padlock, like jellyfin.myhome.com, instead of numbers."),
    changes: () => [
      t("Ajoute Traefik, un {?proxy|aiguilleur} : il reçoit les visites et les envoie à la bonne application.", "Adds Traefik, a {?proxy|reverse proxy}: it receives the visits and sends them to the right app."),
      t("Rien ne s'ouvre sur ta box. Ces adresses marchent à la maison.", "Nothing is opened on your router. These addresses work at home."),
    ],
    risk: () => t("Faible. Les adresses actuelles marchent toujours. Le nom devient public, mais il ne mène nulle part depuis Internet.", "Low. The current addresses still work. The name becomes public, but leads nowhere from the internet."),
    undo: () => t("Un bouton retire tout. Les adresses actuelles n'ont pas bougé.", "One button removes everything. The current addresses did not move."),
  },
};

const STATES = {
  off: () => ["waiting", t("pas fait", "not done")],
  on: () => ["done", t("en place", "in place")],
  waiting: () => ["running", t("à confirmer", "to confirm")],
  back: () => ["failed", t("remis comme avant", "put back as before")],
  blocked: () => ["failed", t("à finir", "to finish")],
  no: () => ["failed", t("pas pour cet ordinateur", "not for this computer")],
};
const stateOf = (id) => {
  if (id === "checkup") {
    const last = more().checkup;
    if (!last) return ["waiting", t("jamais fait", "never done")];
    return last.improve.length ? ["failed", t(`${last.improve.length} à améliorer`, `${last.improve.length} to improve`)] : ["done", t("tout va bien", "all is well")];
  }
  return STATES[id === "protect" && more().system.supported === false ? "no" : more()[id].state]();
};

/* Which card and which part a page address names: "https-guide", "protect-go"... */
function advancedAt(at) {
  if (at === "more") return { card: null };
  const [card, part = ""] = at.split("-");
  return CARDS[card] && ["", "go", "guide"].includes(part) ? { card, part } : null;
}

const lines = (value) => [value].flat().map((line) => el("p", {}, tell(line)));
const crumb = (href, label) => el("p", { class: "crumb" }, el("a", { href }, label));
const home_ = () => crumb("#more", t("Aller plus loin", "Go further"));

function facts(id) {
  const card = CARDS[id], time = more().times?.[id];
  return el("dl", { class: "facts" },
    el("dt", {}, t("Ce que ça change", "What it changes")), el("dd", {}, lines(card.changes())),
    el("dt", {}, t("Risque", "Risk")), el("dd", {}, lines(card.risk())),
    time && [el("dt", {}, t("Durée", "Time")), el("dd", {}, lines(both(time)))],
    el("dt", {}, t("Revenir en arrière", "Going back")), el("dd", {}, lines(card.undo())));
}

/* Without the keeper, this page can only show: the terminal does the work. */
const inProject = (text) => `cd "${more().project}" && ${text}`;
const byHand = (line) => el("section", { class: "part" }, el("p", {}, t("Dans un terminal, sur le serveur :", "In a terminal, on the server:")), command(inProject(line)));

/* How the last job of this card ended, until you read it. */
const ended = (...actions) => actions.includes(kept.job?.action) && outcome(kept.job);

/* The same choice as during the installation. */
const twoWays = (go, guide, line) => !kept.on && line ? [byHand(line), el("div", { class: "actions" }, el("a", { class: "back", href: guide }, t("Guide-moi, je veux apprendre", "Guide me, I want to learn")))] : el("div", { class: "actions ways" },
  typeof go === "string" ? el("a", { class: "go", href: go }, t("Fais-le pour moi", "Do it for me")) : el("button", { type: "button", class: "go", id: "do-it", onclick: go }, t("Fais-le pour moi", "Do it for me")),
  el("a", { class: "back", href: guide }, t("Guide-moi, je veux apprendre", "Guide me, I want to learn")));

/* ---- The four cards ---- */

function cards() {
  return [
    el("h1", {}, t("Aller plus loin", "Go further")),
    el("p", { class: "lead" }, t("Quatre options, quand tu veux. Ta médiathèque marche très bien sans.", "Four options, whenever you want. Your media library works fine without them.")),
    el("ul", { class: "cards" }, Object.entries(CARDS).map(([id, card]) => el("li", {},
      el("h2", {}, el("a", { href: `#${id}` }, card.name())),
      el("p", {}, card.what()),
      state(...stateOf(id))))),
  ];
}

/* ---- 1. Checkup: reads, changes nothing ---- */

const LEVELS = {
  first: () => t("En premier", "First"), next: () => t("Ensuite", "Then"), maybe: () => t("Si tu veux", "If you like"),
};
const fixes = (id) => (id === "upkeep" ? t("Entretien", "Upkeep") : id === "vpn" ? t("Le guide du VPN", "The VPN guide") : CARDS[id].name());

let deep = false; // also look for known flaws: never on by itself
const deepBox = () => kept.on && el("div", { class: "field" },
  el("label", { class: "reveal" }, el("input", { type: "checkbox", id: "deep", checked: deep, "aria-describedby": "deep-why", onchange: (event) => { deep = event.target.checked; } }),
    t("Chercher aussi les failles connues de mes applications", "Also look for the known flaws of my apps")),
  el("p", { class: "hint", id: "deep-why" }, t("Compare avec une liste publique, à télécharger (230 Mo). Elle prend 1,9 Go, effacés à la fin. Le bilan dure plus longtemps.", "Compares with a public list to download (230 MB). It takes 1.9 GB, deleted at the end. The checkup takes longer.")));

function checkup() {
  const last = more().checkup;
  const run = () => request({ what: "job", action: "checkup", flaws: deep });
  const wrong = kept.job?.state !== "done" && ended("checkup");
  if (!last) {
    return [home_(), el("h1", {}, CARDS.checkup.name()), el("p", { class: "lead" }, CARDS.checkup.what()), wrong, facts("checkup"), deepBox(), twoWays(run, "#checkup-guide", "./install.sh --checkup")];
  }
  const count = last.improve.length;
  const point = (item) => el("li", { class: "point" },
    el("div", {}, el("b", {}, both(item)), el("p", {}, tell(both(item.why))), item.run && command(item.run),
      item.go && el("p", {}, el("a", { href: `#${item.go}` }, `${t("Corriger : ", "Fix it: ")}${fixes(item.go)}`))));
  return [
    home_(), wrong,
    el("h1", {}, count === 0 ? t("Rien à améliorer", "Nothing to improve") : count === 1 ? t("Un point à améliorer", "One thing to improve") : t(`${count} points à améliorer`, `${count} things to improve`)),
    el("p", { class: "lead" }, t(`${last.good.length} points vont bien. ${last.unknown.length} n'ont pas pu être vérifiés.`, `${last.good.length} things are fine. ${last.unknown.length} could not be checked.`)),
    el("p", { class: "hint" }, t(`Bilan fait ${ago(last.when)}. Il n'a rien modifié.`, `Checkup done ${ago(last.when)}. It changed nothing.`)),
    Object.keys(LEVELS).map((level) => {
      const some = last.improve.filter((item) => item.level === level);
      return some.length > 0 && el("section", { class: "part level" }, el("h2", {}, LEVELS[level]()), el("ul", { class: "points" }, some.map(point)));
    }),
    last.unknown.length > 0 && el("section", { class: "part level" }, el("h2", {}, t("Pas pu vérifier", "Could not check")),
      el("ul", { class: "points" }, last.unknown.map((item) => el("li", { class: "point" }, el("div", {}, el("b", {}, both(item)), el("p", {}, tell(both(item.why))), item.run && command(item.run)))))),
    el("section", { class: "part folds" },
      fold("fine", t(`Ce qui va bien (${last.good.length})`, `What is fine (${last.good.length})`),
        el("ul", { class: "points" }, last.good.map((item) => el("li", { class: "point fine" }, mark("done"), el("div", {}, el("b", {}, both(item)), el("p", {}, tell(both(item.why)))))))),
      fold("how-checkup", t("Comment il regarde", "How it looks"),
        el("p", {}, t("Un conteneur sans Internet lit les réglages, puis disparaît. Si tu demandes les failles, un second compare tes applications à une liste publique.", "A container without internet reads the settings, then goes away. If you ask for the flaws, a second one compares your apps with a public list.")))),
    deepBox(), !kept.on && byHand("./install.sh --checkup"),
    el("div", { class: "actions" }, kept.on && el("button", { type: "button", class: "back", id: "again-checkup", onclick: run }, t("Refaire le bilan", "Run it again")), el("a", { class: "back", href: "#checkup-guide" }, t("Apprendre à le faire", "Learn to do it"))),
  ];
}

/* ---- 2. Protect: this page explains, the terminal does ---- */

const sshPlace = () => { // your account on the server, and the port when it is not the usual one
  const port = more().protect.port || 22;
  return `${port === 22 ? "" : `-p ${port} `}${more().user}@${info.lan_ip}`;
};
const sshLine = () => `ssh ${sshPlace()}`;
const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
const left = () => Math.max(0, Math.round(more().protect.until - Date.now() / 1000));
setInterval(() => { const node = $("countdown"); if (node && kept?.more) node.textContent = clock(left()); }, 1000);

function unsupported() {
  const { name } = more().system;
  return [
    el("div", { class: "problem" }, el("b", {}, t("Pas pour cet ordinateur", "Not for this computer")),
      el("p", {}, t(`Il tourne sous ${name}. Cette protection connaît seulement Debian et Ubuntu, et ne touche à rien ailleurs.`, `It runs ${name}. This protection only knows Debian and Ubuntu, and touches nothing elsewhere.`))),
    el("section", { class: "part" }, el("h2", {}, t("Ce que tu peux faire", "What you can do")),
      el("ul", { class: "plainlist" },
        el("li", {}, t("Active les mises à jour automatiques de ton système.", "Turn on the automatic updates of your system.")),
        el("li", {}, t("Garde son pare-feu allumé.", "Keep its firewall on.")),
        el("li", {}, t("N'ouvre aucun port sur ta box.", "Open no port on your router."))),
      el("p", {}, el("a", { href: "#checkup" }, t("Faire le bilan de sécurité", "Run the security checkup")))),
  ];
}

function confirming() {
  const { remote } = more().protect; // without an SSH server, there is no connection to prove
  return el("section", { class: "outcome" },
    el("h2", {}, remote ? t("Confirme que tu peux encore entrer", "Confirm that you can still get in") : t("Confirme que tout marche", "Confirm that everything works")),
    el("p", { class: "timer" }, el("span", { id: "countdown" }, clock(left())), " ", t("avant le retour en arrière", "before it all goes back")),
    el("ol", { class: "todo" }, remote ? [
      el("li", {}, el("p", {}, t("Garde le premier terminal ouvert.", "Keep the first terminal open."))),
      el("li", {}, el("p", {}, t("Sur ton ordinateur, ouvre un NOUVEAU terminal et connecte-toi.", "On your own computer, open a NEW terminal and connect.")), command(sshLine())),
      el("li", {}, el("p", {}, t("Dans ce nouveau terminal, confirme.", "In this new terminal, confirm.")), command(inProject("./install.sh --protect --confirm"))),
    ] : [
      el("li", {}, el("p", {}, t("Ouvre cette page depuis un autre appareil de la maison.", "Open this page from another device at home."))),
      el("li", {}, el("p", {}, t("Elle répond ? Confirme dans le terminal du serveur.", "Does it answer? Confirm in the terminal of the server.")), command(inProject("./install.sh --protect --confirm"))),
    ]),
    el("p", {}, t("Tu n'y arrives pas ? Ne fais rien. Tout revient comme avant, même si l'ordinateur redémarre.", "It does not work? Do nothing. Everything goes back to before, even if the computer restarts.")));
}

function protectedNow() {
  const { done, when, exceptions } = more().protect;
  return [
    el("p", { class: "passed" }, mark("done"), t("Serveur protégé", "Server protected")),
    el("ul", { class: "points" }, done.map((item) => el("li", { class: "point fine" }, mark("done"), el("div", {}, el("b", {}, both(item)), el("p", {}, tell(both(item.why))))))),
    exceptions > 0 && el("div", { class: "problem" }, el("b", {}, t("SSH accepte encore un mot de passe dans certains cas", "SSH still accepts a password in some cases")),
      el("p", {}, t("Tes réglages le demandent dans un bloc « Match ». La protection n'y a pas touché : à toi de voir s'il sert encore.", "Your settings ask for it in a \"Match\" block. The protection left it alone: see if you still need it."))),
    el("p", { class: "hint after" }, t(`En place depuis ${moment(when)}.`, `In place since ${moment(when)}.`)),
    el("section", { class: "part folds" },
      fold("undo-protect", t("Revenir en arrière", "Go back"), el("p", {}, t("Cette commande remet les réglages d'avant.", "This command brings the earlier settings back.")), command(inProject("./install.sh --protect --undo")),
        el("p", {}, t("Si le dossier du projet a disparu, ou est revenu à une version plus ancienne, celle-ci marche toujours.", "If the folder of the project is gone, or back to an older version, this one still works.")), command("sudo /usr/local/lib/arr-stack/protect.sh undo")),
      fold("not-protect", t("Ce que ça ne fait pas", "What it does not do"),
        el("p", {}, t("Tes applications ne répondent plus depuis Internet, même si ta box leur ouvre un port. Pour y accéder de loin, passe par un tunnel.", "Your apps no longer answer from the internet, even if your router opens a port for them. To reach them from afar, use a tunnel.")),
        el("p", {}, t("Ça ne remplace ni un bon mot de passe, ni les mises à jour des applications, ni les réglages de ta box.", "It does not replace a good password, the updates of the apps, or the settings of your router.")))),
  ];
}

function protect(part) {
  const { state: now, why } = more().protect, title = [home_(), el("h1", {}, CARDS.protect.name())];
  if (more().system.supported === false) return [title, el("p", { class: "lead" }, CARDS.protect.what()), unsupported()];
  if (now === "waiting") return [title, confirming()];
  if (now === "on") return [title, protectedNow()];
  const back = now === "back" && el("section", { class: "outcome problem" },
    el("h2", {}, mark("failed"), t("Tout est revenu comme avant", "Everything is back to before")),
    el("p", {}, why === "failed"
      ? t("L'installation s'est arrêtée en route. Rien n'a été perdu. Le détail est dans /var/log/arr-stack-protect.log sur le serveur.", "It stopped on the way. Nothing was lost. The details are in /var/log/arr-stack-protect.log on the server.")
      : t("Personne n'a confirmé dans les 10 minutes. Rien n'a été perdu, tu peux recommencer.", "Nobody confirmed within 10 minutes. Nothing was lost, you can start again.")));
  if (part !== "go") return [title, el("p", { class: "lead" }, CARDS.protect.what()), back, facts("protect"), twoWays("#protect-go", "#protect-guide")];
  return [
    crumb("#protect", CARDS.protect.name()),
    el("h1", {}, t("Une commande, dans le terminal", "One command, in the terminal")),
    el("p", { class: "lead" }, t("Aucun bouton ici, exprès : une page web ne doit jamais pouvoir toucher à la sécurité de l'ordinateur.", "No button here, on purpose: a web page must never be able to touch the security of the computer.")),
    command(inProject("./install.sh --protect")),
    el("p", { class: "hint", role: "status" }, t("Dès qu'elle tourne, la suite s'affiche ici.", "As soon as it runs, what comes next shows up here.")),
    el("section", { class: "part" }, el("h2", {}, t("Ce qu'elle fait", "What it does")),
      el("ol", { class: "todo" }, [
        t("Elle demande le mot de passe de l'ordinateur et copie les réglages actuels.", "It asks for the password of the computer and copies the current settings."),
        t("Elle attend une vraie connexion avec ta {?key|clé}. Sans cette preuve, elle ne coupe pas les mots de passe.", "It waits for a real connection with your {?key|key}. Without that proof, passwords stay on."),
        t("Elle montre la liste des changements et te demande si tu es d'accord.", "It shows the list of changes and asks if you agree."),
        t("Elle les applique, puis te laisse 10 minutes pour confirmer depuis une nouvelle connexion.", "It applies them, then gives you 10 minutes to confirm from a new connection."),
      ].map((line) => el("li", {}, el("p", {}, tell(line)))))),
    el("section", { class: "part folds" },
      fold("terminal", t("Ouvrir un terminal", "Open a terminal"),
        el("p", {}, t("Sur le serveur : cherche « Terminal » dans les applications. Depuis un autre ordinateur (Terminal sur Mac, PowerShell sur Windows) :", "On the server: look for \"Terminal\" in the apps. From another computer (Terminal on a Mac, PowerShell on Windows):")), command(sshLine()),
        el("p", { class: "hint" }, t("Tu as changé le port de SSH ? Ajoute -p et son numéro.", "Did you change the port of SSH? Add -p and its number."))),
      fold("looks", t("Voir à quoi ça ressemble", "See what it looks like"), el("pre", { class: "notes", tabindex: "0" }, both(more().protect.sample)))),
    el("p", { class: "after" }, el("a", { href: "#protect-guide" }, t("Je préfère être guidé, pour apprendre", "I would rather be guided, to learn"))),
  ];
}

/* ---- 3. Monitoring ---- */

function monitoring() {
  const now = more().monitoring, title = [home_(), el("h1", {}, CARDS.monitoring.name())];
  const add = () => confirm({
    title: now.state === "on" ? t("Remettre ton mot de passe dans Grafana ?", "Put your password back in Grafana?") : t("Ajouter la surveillance ?", "Add monitoring?"), password: true, go: now.state === "on" ? t("Remettre", "Put it back") : t("Ajouter", "Add"), body: { what: "job", action: "monitoring" },
    text: t("Ce même mot de passe ouvrira Grafana.", "The same password will open Grafana."),
  });
  if (now.state !== "on") return [title, el("p", { class: "lead" }, CARDS.monitoring.what()), ended("monitoring", "unmonitoring"), facts("monitoring"), twoWays(add, "#monitoring-guide", "./install.sh --monitoring"),
    now.kept && el("section", { class: "part folds" }, fold("old-data", t("Mesures gardées la dernière fois", "Measurements kept the last time"),
      el("p", {}, t("Elles reviennent si tu remets la surveillance.", "They come back if you add monitoring again.")),
      kept.on ? el("button", { type: "button", class: "small", onclick: () => confirm({ title: t("Effacer ces mesures ?", "Delete these measurements?"), password: true, go: t("Effacer", "Delete"), body: { what: "job", action: "unmonitoring", keep: false },
        text: t("Les mesures sont effacées pour toujours.", "The measurements are deleted for good.") }) }, t("Effacer", "Delete")) : command(inProject("./install.sh --no-monitoring --delete"))))];
  const retry = kept.on ? el("button", { type: "button", class: "small", id: "again-grafana", onclick: add }, t("Remettre mon mot de passe", "Put my password back")) : command(inProject("./install.sh --monitoring"));
  const keep = el("input", { type: "checkbox", id: "keep-data", checked: true });
  return [
    title, el("p", { class: "lead" }, t("Tes courbes sont prêtes, avec ton identifiant habituel.", "Your charts are ready, with your usual login.")), ended("monitoring"),
    now.account === false && el("section", { class: "outcome problem" }, el("h2", {}, mark("failed"), t("Ton compte n'est pas créé dans Grafana", "Your account is not created in Grafana")),
      el("p", {}, t("Les mesures arrivent bien. Il manque seulement ton mot de passe.", "Measurements come in. Only your password is missing.")), retry),
    el("div", { class: "actions" }, el("a", { class: "go", href: address("grafana"), target: "_blank", rel: "noopener" }, t("Ouvrir Grafana", "Open Grafana"))),
    el("section", { class: "part" }, el("h2", {}, t("Tu y vois", "What you see there")),
      el("ul", { class: "plainlist" }, now.panels.map((one) => el("li", {}, both(one))))),
    el("section", { class: "part" }, el("h2", {}, t("Alertes", "Alerts")),
      el("p", { class: "hint" }, kept.on ? t("Elles s'affichent aussi sur l'accueil du tableau de bord.", "They also show on the home page of the dashboard.") : t("Sans keeper, elles se lisent dans Grafana, page Alerting.", "Without keeper, read them in Grafana, on the Alerting page.")),
      el("ul", { class: "found alerts" }, now.alerts.map((one) => el("li", {}, el("span", {}, both(one)), state(...(!now.read ? ["waiting", t("pas encore lue", "not read yet")] : one.calm === null ? ["waiting", t("pas de capteur", "no sensor")] : one.calm ? ["done", t("calme", "quiet")] : ["failed", t("à regarder", "look at it")])))))),
    el("section", { class: "part folds" },
      now.account !== false && fold("grafana-password", t("Grafana refuse mon mot de passe", "Grafana refuses my password"), el("p", {}, t("Cela arrive si tu l'as changé ailleurs.", "It happens if you changed it elsewhere.")), retry),
      fold("undo-monitoring", t("Retirer la surveillance", "Remove monitoring"),
      !kept.on ? [el("p", {}, t("Les mesures sont gardées. Ajoute --delete pour les effacer aussi.", "The measurements are kept. Add --delete to delete them too.")), command(inProject("./install.sh --no-monitoring"))]
      : [el("label", { class: "reveal" }, keep, t("Garder les mesures", "Keep the measurements")),
      el("button", { type: "button", class: "small", onclick: () => confirm({ title: t("Retirer la surveillance ?", "Remove monitoring?"), password: true, go: t("Retirer", "Remove"), body: { what: "job", action: "unmonitoring", keep: keep.checked },
        text: keep.checked ? t("Les mesures sont gardées. Tu les retrouveras si tu la remets.", "The measurements are kept. They come back if you add it again.") : t("Les mesures sont effacées pour toujours.", "The measurements are deleted for good.") }) }, t("Retirer", "Remove"))])),
  ];
}

/* ---- 4. Domain name and HTTPS ---- */

const PROVIDERS = {
  duckdns: { name: "DuckDNS", fields: [["token", "Token"]], end: ".duckdns.org", page: "https://www.duckdns.org",
    how: () => t("Connecte-toi sur duckdns.org et crée un nom nouveau, qui ne sert à rien d'autre : son adresse sera remplacée. Copie ensuite le « token » en haut de la page.", "Sign in on duckdns.org and create a new name for this, that you use for nothing else: its address will be replaced. Then copy the \"token\" at the top of the page.") },
  cloudflare: { name: "Cloudflare", fields: [["token", "API token"]], page: "https://dash.cloudflare.com/profile/api-tokens",
    how: () => t("Crée un jeton avec le modèle « Edit zone DNS ». Ajoute-lui la permission Zone, Zone, Read. Limite-le à ton domaine.", "Create a token with the \"Edit zone DNS\" template. Add the permission Zone, Zone, Read to it. Limit it to your domain.") },
  gandi: { name: "Gandi", fields: [["token", "Personal Access Token"]], page: "https://admin.gandi.net",
    how: () => t("Crée un jeton d'accès personnel, limité à ce domaine, avec le droit de gérer sa configuration technique. Note sa date de fin : il faudra le changer avant.", "Create a personal access token, limited to this domain, with the right to manage its technical configurations. Write down when it ends: you will have to change it before.") },
  ovh: { name: "OVHcloud", fields: [["key", "Application key"], ["secret", "Application secret"], ["consumer", "Consumer key"]],
    page: "https://auth.eu.ovhcloud.com/api/createToken?GET=/domain/zone/*&POST=/domain/zone/*&DELETE=/domain/zone/*",
    how: () => t("La page s'ouvre avec les bons droits déjà remplis, sur tes noms de domaine seulement. Choisis « Unlimited » comme durée.", "The page opens with the right permissions already filled in, on your domain names only. Pick \"Unlimited\" as the validity.") },
};
const draft = { provider: "duckdns", name: "", secrets: {} }; // kept while you move around, gone with the page

function domain() {
  const typed = draft.name.trim().toLowerCase().replace(/^https?:\/\//, "").replace(/\/.*$/, "");
  const end = PROVIDERS[draft.provider].end;
  return end ? `${typed.replace(end, "") || t("mamaison", "myhome")}${end}` : typed || t("mamaison.fr", "myhome.com");
}
const placeOf = (id) => (id === "dashboard" ? t("Tableau de bord", "Dashboard") : nameOf(id));

function domainForm(now) {
  const again = now.state !== "off"; // same name, new key
  const provider = PROVIDERS[draft.provider];
  const preview = el("ul", { class: "found addresses" });
  const show = () => preview.replaceChildren(...[["dashboard", info.lang === "fr" ? "accueil" : "home"], ["jellyfin", "jellyfin"], ["seerr", "seerr"]]
    .map(([id, first]) => el("li", {}, el("span", {}, placeOf(id)), el("b", {}, `https://${first}.${domain()}`))));
  show();
  const input = (id, label, value, oninput, extra = {}) => el("div", { class: "field" }, el("label", { class: "name", for: id }, label), el("input", { type: "text", id, value, autocapitalize: "none", autocomplete: "off", spellcheck: "false", oninput, ...extra }));
  const pick = (id, label, note) => el("label", { class: "choice" }, el("input", { type: "radio", name: "provider", value: id, id: `provider-${id}`, checked: draft.provider === id,
    onchange: () => { Object.assign(draft, { provider: id, secrets: {} }); draw(true).then(() => $(`provider-${id}`)?.focus()); } }), el("b", {}, label), el("small", {}, note));
  const form = el("form", {
    novalidate: true,
    onsubmit: (event) => {
      event.preventDefault();
      form.querySelector(".problem")?.remove();
      const empty = [...form.querySelectorAll("input:not([type=radio])")].find((one) => !one.value.trim());
      form.querySelectorAll("[aria-invalid]").forEach((one) => one.removeAttribute("aria-invalid"));
      if (empty) {
        empty.setAttribute("aria-invalid", "true");
        form.querySelector(".actions").before(el("div", { class: "problem", role: "alert" }, el("b", {}, "Attention"), el("p", {}, t(`Il manque : ${empty.labels[0].textContent}.`, `Missing: ${empty.labels[0].textContent}.`))));
        return empty.focus();
      }
      return confirm({
        title: again ? t("Changer la clé ?", "Change the key?") : t("Mettre en place ces adresses ?", "Set up these addresses?"), password: true, go: t("C'est parti", "Go"),
        text: [t(`${domain()} mènera à cet ordinateur, à la maison seulement.`, `${domain()} will lead to this computer, at home only.`), t("Les adresses actuelles continuent de marcher.", "The current addresses keep working.")],
        body: { what: "job", action: "https", provider: draft.provider, domain: domain(), secrets: draft.secrets }, done: () => { draft.secrets = {}; tried = null; location.hash = "#https"; },
      });
    },
  },
  el("fieldset", { class: "choices" }, el("legend", { class: "name" }, t("Ton nom de domaine", "Your domain name")),
    pick("duckdns", t("Je n'en ai pas, j'en veux un gratuit", "I have none, I want a free one"), t("Chez DuckDNS, un jeton à copier", "At DuckDNS, one token to copy")),
    ["cloudflare", "gandi", "ovh"].map((id) => pick(id, t(`J'en ai un chez ${PROVIDERS[id].name}`, `I have one at ${PROVIDERS[id].name}`), PROVIDERS[id].fields.length > 1 ? t(`${PROVIDERS[id].fields.length} clés à copier`, `${PROVIDERS[id].fields.length} keys to copy`) : t("Un jeton à copier", "One token to copy")))),
  el("p", { class: "hint after" }, provider.how(), " ", outside(provider.page, t(`Ouvrir ${provider.name}`, `Open ${provider.name}`))),
  input("domain", provider.end ? t("Le nom choisi", "The name you chose") : t("Ton domaine", "Your domain"), draft.name, (event) => { draft.name = event.target.value; show(); }, { placeholder: t(provider.end ? "mamaison" : "mamaison.fr", provider.end ? "myhome" : "myhome.com") }),
  provider.fields.map(([key, label]) => input(`dns-${key}`, label, draft.secrets[key] || "", (event) => { draft.secrets[key] = event.target.value; }, { type: "password" })),
  el("p", { class: "hint" }, t("Rangé dans un fichier que toi seul peux lire. Jamais affiché ensuite.", "Stored in a file that only you can read. Never shown again.")),
  el("p", { class: "name" }, t("Tu auras", "You will get")), preview,
  el("div", { class: "actions" }, el("button", { class: "go", type: "submit", id: "https-start" }, t("Continuer", "Continue"))));
  return [crumb("#https", CARDS.https.name()), el("h1", {}, again ? t("Change la clé", "Change the key") : t("Choisis ton nom", "Choose your name")), form];
}

/* The name may work on the server and not on this device: tries it from here. */
let tried = null; // null: not yet
let forbidden = false; // a page opened before the name existed may not try it
document.addEventListener("securitypolicyviolation", () => { forbidden = true; });
async function tryFromHere(home) {
  tried = "busy";
  const opened = await fetch(`https://${home}/icon.svg`, { mode: "no-cors", cache: "no-store" }).then(() => true, () => false);
  await new Promise((next) => setTimeout(next, 100));
  tried = opened || (forbidden ? "unknown" : false);
  if (location.hash.startsWith("#https")) draw(true);
}

const onTheRouter = (name) => el("ol", { class: "todo" },
  el("li", {}, el("p", {}, t("Dans la page de ta box, cherche « DNS rebinding » et ajoute ton nom aux exceptions.", "In the page of your router, look for \"DNS rebinding\" and add your name to the exceptions.")), command(name)),
  el("li", {}, el("p", {}, t("Pas de réglage de ce genre ? Change le DNS de tes appareils.", "No such setting? Change the DNS of your devices.")), command("9.9.9.9")));

/* Why the name does not work yet, and what to do. */
const STUCK = {
  router: (now) => [t("Ta box bloque ce nom", "Your router blocks this name"),
    t(`Le certificat est prêt, mais ${now.domain} ne répond pas chez toi. Certaines box refusent un nom qui mène à la maison. C'est une protection, pas une panne.`, `The certificate is ready, but ${now.domain} gets no answer at home. Some routers refuse a name that leads home. It is a protection, not a failure.`),
    onTheRouter(now.domain)],
  record: (now) => [t("Le nom ne mène pas encore ici", "The name does not lead here yet"),
    t(`Le certificat est prêt. Il manque une ligne chez ${PROVIDERS[now.provider].name}. Si elle vient d'être créée, attends quelques minutes.`, `The certificate is ready. A line is missing at ${PROVIDERS[now.provider].name}. If it was just created, wait a few minutes.`),
    now.provider === "duckdns"
      ? el("ol", { class: "todo" }, el("li", {}, el("p", {}, rich(t("Sur [duckdns.org](https://www.duckdns.org), mets cette adresse dans « current ip », puis **update ip**.", "On [duckdns.org](https://www.duckdns.org), put this address in \"current ip\", then **update ip**."))), command(now.record.value)))
      : el("ol", { class: "todo" },
        el("li", {}, el("p", {}, rich(t("Ajoute un enregistrement de type `A` avec ce nom. Certaines pages veulent seulement ce qui vient avant ton domaine.", "Add a record of type `A` with this name. Some pages only want what comes before your domain."))), command(now.record.name)),
        el("li", {}, el("p", {}, t("Comme valeur, l'adresse de cet ordinateur. Pas de proxy, pas de nuage orange.", "As its value, the address of this computer. No proxy, no orange cloud.")), command(now.record.value)))],
  closed: () => [t("Le nom mène ici, mais personne ne répond", "The name leads here, but nobody answers"),
    t("Un pare-feu bloque sans doute le port 443 de cet ordinateur.", "A firewall probably blocks port 443 of this computer."),
    el("ol", { class: "todo" }, el("li", {}, el("p", {}, t("Vois si Traefik tourne.", "See if Traefik is running.")), command("docker ps --filter name=traefik")))],
};

function https(part) {
  const now = more().https, title = [home_(), el("h1", {}, CARDS.https.name())];
  if (part === "go") return domainForm(now);
  if (now.state === "blocked") {
    const [name, why, todo] = STUCK[now.why](now);
    return [title, el("section", { class: "outcome problem" }, el("h2", {}, mark("failed"), name), el("p", {}, why), todo,
      kept.on ? el("button", { type: "button", class: "small", id: "again-https", onclick: () => request({ what: "job", action: "names" }) }, t("Vérifier à nouveau", "Check again")) : command(inProject("./install.sh --https --check"))),
    el("p", { class: "hint after" }, t("En attendant, les adresses habituelles marchent.", "Meanwhile, the usual addresses work.")), afterHttps(now)];
  }
  if (now.state === "on") {
    const late = now.until * 1000 - Date.now() < 20 * 86400e3;
    if (tried === null) tryFromHere(now.home);
    return [title, kept.job?.finished >= now.since && ended("https", "names"),
      late ? el("section", { class: "outcome problem" }, el("h2", {}, mark("failed"), t("Le certificat n'est plus renouvelé", "The certificate is no longer renewed")),
        el("p", {}, t(`Il s'arrête le ${moment(now.until)}. La clé de ${PROVIDERS[now.provider].name} n'est sans doute plus bonne : change-la.`, `It stops on ${moment(now.until)}. The key of ${PROVIDERS[now.provider].name} is probably no longer good: change it.`)), el("div", { class: "actions" }, newKey(now)))
        : el("p", { class: "passed" }, mark("done"), t("Cadenas en place, renouvelé tout seul", "Padlock in place, renewed by itself")),
      tried === false && el("section", { class: "outcome problem", role: "status" }, el("h2", {}, mark("failed"), t("Pas depuis cet appareil", "Not from this device")),
        el("p", {}, t("Le serveur ouvre bien ces adresses, mais pas l'appareil que tu utilises. Sa box ou son DNS bloque sans doute le nom.", "The server opens these addresses, but the device you are using does not. Its router or its DNS probably blocks the name.")), onTheRouter(now.domain),
        el("button", { type: "button", class: "small", id: "try-here", onclick: () => tryFromHere(now.home) }, t("Réessayer", "Try again"))),
      el("ul", { class: "found addresses" }, Object.entries(now.names).map(([id, name]) => el("li", {}, el("span", {}, placeOf(id)), outside(`https://${name}`, name)))),
      el("p", { class: "note" }, el("b", {}, t("À savoir : ", "Good to know: ")), t(`Dans ta box, réserve l'adresse ${info.lan_ip} pour cet ordinateur. Si elle change, ces noms ne mènent plus nulle part.`, `In your router, reserve the address ${info.lan_ip} for this computer. If it changes, these names lead nowhere.`)),
      afterHttps(now)];
  }
  return [title, el("p", { class: "lead" }, CARDS.https.what()), ended("https", "unhttps"), facts("https"), twoWays("#https-go", "#https-guide", "./install.sh --https")];
}

const newKey = (now) => (kept.on ? el("a", { class: "back", href: "#https-go", onclick: () => Object.assign(draft, { provider: now.provider, name: now.domain, secrets: {} }) }, t("Changer la clé", "Change the key")) : command(inProject("./install.sh --https")));
const afterHttps = (now) => el("section", { class: "part folds" },
  fold("key-https", t("Changer la clé du fournisseur", "Change the key of the provider"), el("p", {}, t("À faire avant qu'elle se termine, ou si tu l'as supprimée chez lui.", "To do before it ends, or if you deleted it there.")), newKey(now)),
  undoHttps());
const undoHttps = () => fold("undo-https", t("Retirer le nom et le HTTPS", "Remove the name and HTTPS"),
  !kept.on ? command(inProject("./install.sh --no-https")) : el("button", { type: "button", class: "small", onclick: () => confirm({ title: t("Retirer le nom et le HTTPS ?", "Remove the name and HTTPS?"), password: true, go: t("Retirer", "Remove"), body: { what: "job", action: "unhttps" },
    text: t("Traefik, le certificat et le jeton sont effacés de cet ordinateur. Les adresses habituelles restent.", "Traefik, the certificate and the token are deleted from this computer. The usual addresses stay.") }) }, t("Retirer", "Remove")));

/* ---- Guide me: one step at a time, checked for real ---- */

const steps = {}; // which step of each card is on screen

function lesson(card) {
  const all = LESSONS_MORE[card], { done = [], busy = "", problems = [] } = more().guide?.[card] || {};
  steps[card] ??= Math.min(all.filter((one) => done.includes(one.id)).length, all.length - 1);
  const at = steps[card], now = all[at], last = at === all.length - 1, passed = done.includes(now.id) || !kept.on; // nobody to check
  const seen = more().guide?.[card]?.seen?.[now.id];
  const go = (by) => { steps[card] += by; draw(); };
  const values = { "user>@<ip": sshPlace(), ip: info.lan_ip, project: more().project };
  const filled = (text) => text.replace(/<(user>@<ip|ip|project)>/g, (_, key) => values[key]);
  return [
    crumb(`#${card}`, CARDS[card].name()),
    el("p", { class: "progress" }, el("span", { class: "marks", "aria-hidden": "true" }, all.map((one, i) => el("i", { class: i <= at ? "past" : "" }))), t(`Étape ${at + 1} sur ${all.length}`, `Step ${at + 1} of ${all.length}`)),
    el("h1", {}, now[lang].title),
    el("p", { class: "lead" }, tell(now[lang].why)),
    el("ol", { class: "todo" }, now[lang].todo.map((item) => el("li", {}, [item].flat().map((part) => (part.startsWith("$ ") ? command(filled(part.slice(2))) : el("p", {}, rich(part))))))),
    passed && kept.on && !busy && el("p", { class: "passed" }, mark("done"), now.id === "read" ? t("Lu", "Read") : card === "protect" && now.id === "key" ? t("Noté", "Noted") : t("Fait et vérifié", "Done and checked")),
    passed && !busy && seen && el("p", { class: "hint" }, both(seen)),
    !busy && problems.length > 0 && el("div", { class: "problem", role: "alert" }, el("b", {}, t("Pas encore", "Not yet")), problems.map((one) => el("p", {}, both(one)))),
    el("div", { class: "actions" },
      passed ? last ? el("a", { class: "go", href: `#${card}` }, t("Terminer", "Finish")) : el("button", { class: "go", type: "button", id: "next-step", onclick: () => go(1) }, t("Étape suivante", "Next step"))
        : el("button", { class: "go", type: "button", id: "check-step", "aria-disabled": busy ? "true" : null, onclick: () => busy || request({ what: "lesson", card, step: now.id }) }, busy ? t("Un instant…", "One moment…") : now.id === "read" ? t("C'est lu", "I have read it") : t("Vérifier", "Check"))),
    fold(`more-${card}-${now.id}`, t("En savoir plus", "Learn more"), el("p", {}, rich(now[lang].more)), el("p", {}, outside(now.link, t("Documentation officielle", "Official documentation")))),
    at > 0 && el("p", { class: "plain-actions" }, el("button", { class: "link", type: "button", onclick: () => go(-1) }, t("Étape précédente", "Previous step"))),
  ];
}

/* ---- The page ---- */

const ACTIONS = ["checkup", "monitoring", "unmonitoring", "https", "unhttps", "names"];

function advanced({ card, part }) {
  const job = kept.job;
  if (job?.state === "running" && job.steps.length > 0 && (!card || ACTIONS.includes(job.action))) return [el("h1", {}, t("Je m'en occupe", "Working on it")), progress(job)];
  if (!card) return cards();
  if (part === "guide") return lesson(card);
  return [!kept.awake && kept.on && asleep(), refused(), { checkup, protect, monitoring, https }[card](part)];
}
