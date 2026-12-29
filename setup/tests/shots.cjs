/* Takes the pictures of the guides again, on an installation made for tests.
 *
 * NEVER on your own server: it adds two demo titles, and changes the language
 * of the apps. Only works in the public domain are shown (movies of 1902 and
 * 1922, a file made of zeros), no source is added, no key is on a picture.
 *
 *   ARR_HOST=172.17.0.9 ARR_USERNAME=alex ARR_PASSWORD=... \
 *   NODE_PATH=/path/to/node_modules node setup/tests/shots.cjs [picture ...]
 *
 * Needs playwright-core and a Chromium (CHROME=/path/to/chrome). Writes
 * setup/web/shot-*.webp and setup/web/shots.js.
 */
const fs = require("fs"), path = require("path"), crypto = require("crypto");
const { chromium } = require("playwright-core");

const HOST = process.env.ARR_HOST || "127.0.0.1", USER = process.env.ARR_USERNAME, PASSWORD = process.env.ARR_PASSWORD;
const WEB = path.join(__dirname, "..", "web"), ONLY = process.argv.slice(2);
const at = { radarr: 7878, prowlarr: 9696, qbittorrent: 8080, bazarr: 6767, jellyfin: 8096, seerr: 5055 };
const url = (app, rest = "") => `http://${HOST}:${at[app]}${rest}`;
const wait = (ms) => new Promise((go) => setTimeout(go, ms));

/* Each picture: the app, the page, what to do there, and what to frame.
   `above` keeps only that many pixels over the first frame, to leave a poster
   out. `marks` gives, in order, what the numbers 1, 2, 3 of the caption show. */
const PICTURES = [
  { id: "prowlarr-add", app: "prowlarr", page: "/", marks: (p, l) => [p.locator("button, a").filter({ hasText: l === "fr" ? /^Ajouter un indexeur$/ : /^Add Indexer$/ }).first()],
    fr: "Prowlarr, page Indexeurs : le bouton « Ajouter un indexeur » est en haut à gauche.", en: "Prowlarr, Indexers page: the \"Add Indexer\" button is at the top left.",
    legend: { fr: ["Ajouter un indexeur"], en: ["Add Indexer"] } },
  { id: "prowlarr-apps", app: "prowlarr", page: "/settings/applications", marks: (p) => [p.locator('[class*="addApplication"]').first()],
    fr: "Prowlarr, Paramètres, Applications : une grande carte avec un signe plus.", en: "Prowlarr, Settings, Apps: a large card with a plus sign.",
    legend: { fr: ["La carte + ajoute une application"], en: ["The + card adds an app"] } },
  { id: "radarr-root", app: "radarr", page: "/settings/mediamanagement", bottom: true,
    marks: (p, l) => [p.locator("button").filter({ hasText: l === "fr" ? /Ajouter un dossier racine/ : /Add Root Folder/ }).first()],
    fr: "Radarr, bas de la page Gestion des médias : la liste des dossiers racine et son bouton d'ajout.", en: "Radarr, bottom of the Media Management page: the list of root folders and its button.",
    legend: { fr: ["Ajouter un dossier racine"], en: ["Add Root Folder"] } },
  { id: "radarr-client", app: "radarr", page: "/settings/downloadclients", marks: (p) => [p.locator('[class*="addDownloadClient"]').first()],
    fr: "Radarr, page des clients de téléchargement : une grande carte avec un signe plus.", en: "Radarr, Download Clients page: a large card with a plus sign.",
    legend: { fr: ["La carte + ajoute un client"], en: ["The + card adds a client"] } },
  { id: "radarr-import", app: "radarr", page: "/add/import", size: [1180, 520],
    go: async (p) => { await p.locator('a[href*="/add/import/"]').first().click(); await p.waitForSelector('[class*="ImportMovieFooter"], [class*="importButton"]', { timeout: 60000 }); await wait(9000); },
    marks: (p, l) => [p.locator('[class*="ImportMovieFooter-inputContainer"]').first(), p.locator('button[class*="importButton"]').first()],
    fr: "Radarr, import de la bibliothèque : en bas, le choix « Surveiller » puis le bouton d'import.", en: "Radarr, Library Import: at the bottom, the Monitor choice, then the import button.",
    legend: { fr: ["Surveiller : choisis « Aucun »", "Importer"], en: ["Monitor: pick \"None\"", "Import"] } },
  { id: "radarr-delete", app: "radarr", page: "/movie/653", // Nosferatu, 1922
    go: async (p, l) => { await p.locator('[class*="PageToolbarButton"]').filter({ hasText: l === "fr" ? /^Supprimer$/ : /^Delete$/ }).first().click(); await wait(900); },
    marks: (p) => [p.locator('[class*="odal"] input[name="deleteFiles"]').locator("xpath=ancestor::label[1]"), p.locator('[class*="odal"] button[class*="Button-danger"]').last()],
    fr: "Radarr, fenêtre de suppression d'un film : la case des fichiers, puis le bouton Supprimer.", en: "Radarr, the window that deletes a movie: the files box, then the Delete button.",
    legend: { fr: ["Coche la suppression des fichiers", "Supprimer"], en: ["Tick the deletion of the files", "Delete"] } },
  { id: "qbit-category", app: "qbittorrent", page: "/",
    go: async (p) => { await p.locator("#categoryFilterList li").first().click({ button: "right" }); await wait(500); },
    marks: (p) => [p.locator('#categoriesFilterMenu a[href="#createCategory"]')],
    fr: "qBittorrent, colonne de gauche : le menu du clic droit sur les catégories.", en: "qBittorrent, left column: the right-click menu of the categories.",
    legend: { fr: ["Ajouter une catégorie"], en: ["Add category"] } },
  { id: "qbit-delete", app: "qbittorrent", page: "/",
    go: async (p) => { await p.locator("#torrentsTableDiv tbody tr").first().click(); await p.locator("#deleteButton").click(); await wait(1500); },
    marks: (p, l) => [p.locator("#deleteFromDiskCB"), p.locator("button, input[type=button]").filter({ hasText: l === "fr" ? /^Retirer le/ : /^Remove/ }).last()],
    fr: "qBittorrent, fenêtre de suppression : la case qui efface aussi les fichiers, puis le bouton de confirmation.", en: "qBittorrent, removal window: the box that also deletes the files, then the confirmation button.",
    legend: { fr: ["Coche pour effacer aussi les fichiers", "Confirme"], en: ["Tick to delete the files too", "Confirm"] } },
  { id: "bazarr-providers", app: "bazarr", page: "/settings/providers", one: "en", hide: "main button:not(:has(svg)):not([role=tab]) *",
    marks: (p) => [p.locator("main button").filter({ has: p.locator('svg[data-icon="plus"]') }).first(), p.locator("button").filter({ hasText: /^Save/ }).first()],
    fr: "Bazarr, Settings, Providers : la carte avec un signe plus, et le bouton Save en haut.", en: "Bazarr, Settings, Providers: the card with a plus sign, and the Save button at the top.",
    legend: { fr: ["La carte + ajoute une source de sous-titres", "Save enregistre"], en: ["The + card adds a source of subtitles", "Save"] } },
  { id: "bazarr-profile", app: "bazarr", page: "/settings/languages/profiles", one: "en",
    marks: (p) => [p.locator("button").filter({ hasText: /^Create profile$/ }).first()],
    fr: "Bazarr, Settings, Languages, onglet Profiles : le bouton Create profile, en haut à droite.", en: "Bazarr, Settings, Languages, Profiles tab: the Create profile button, at the top right.",
    legend: { fr: ["Create profile crée un profil"], en: ["Create profile"] } },
  { id: "jellyfin-user", app: "jellyfin", page: "/web/#/dashboard/users", marks: (p) => [p.locator("#btnAddUser")],
    fr: "Jellyfin, Tableau de bord, Utilisateurs : le bouton qui ajoute un compte.", en: "Jellyfin, Dashboard, Users: the button that adds an account.",
    legend: { fr: ["Ajouter un utilisateur"], en: ["Add a user"] } },
  { id: "jellyfin-key", app: "jellyfin", page: "/web/#/dashboard/keys", hide: "tbody", marks: (p, l) => [p.locator("button").filter({ hasText: l === "fr" ? /Nouvelle clé API/ : /New API Key/ }).first()],
    fr: "Jellyfin, Tableau de bord, Clés API : le bouton Nouvelle clé API.", en: "Jellyfin, Dashboard, API Keys: the New API Key button.",
    legend: { fr: ["Nouvelle clé API"], en: ["New API Key"] } },
  { id: "jellyfin-forgot", app: "jellyfin", page: "/web/#/login", out: true, marks: (p) => [p.locator(".btnForgotPassword").first()],
    fr: "Jellyfin, page de connexion : le bouton Mot de passe oublié.", en: "Jellyfin, login page: the Forgot Password button.",
    legend: { fr: ["Mot de passe oublié"], en: ["Forgot Password"] } },
  { id: "seerr-request", app: "seerr", page: "/movie/775", above: 68, // A Trip to the Moon, 1902
    marks: (p, l) => [p.locator("button").filter({ hasText: l === "fr" ? /^Demander/ : /^Request/ }).first()],
    fr: "Seerr, page d'un film : le bouton Demander à droite du titre.", en: "Seerr, page of a movie: the Request button, right of the title.",
    legend: { fr: ["Demander"], en: ["Request"] } },
  { id: "seerr-import", app: "seerr", page: "/users", marks: (p, l) => [p.locator("button").filter({ hasText: l === "fr" ? /Importer/ : /Import/ }).first()],
    fr: "Seerr, page Utilisateurs : le bouton qui importe les utilisateurs de Jellyfin.", en: "Seerr, Users page: the button that imports the users of Jellyfin.",
    legend: { fr: ["Importer les utilisateurs Jellyfin"], en: ["Import Jellyfin Users"] } },
];

/* A torrent of one file made of zeros, with no address in it. */
function torrent(name) {
  const size = 32768, piece = crypto.createHash("sha1").update(Buffer.alloc(size)).digest();
  const text = (s) => Buffer.from(`${Buffer.byteLength(s)}:${s}`);
  return Buffer.concat([Buffer.from("d4:infod"), text("length"), Buffer.from(`i${size}e`), text("name"), text(name), text("piece length"), Buffer.from(`i${size}e`),
    text("pieces"), Buffer.from("20:"), piece, text("private"), Buffer.from("i1e"), Buffer.from("ee")]);
}

const signIn = {
  async arr(context, app) { await context.request.post(url(app, "/login"), { form: { username: USER, password: PASSWORD, rememberMe: "true" } }); },
  async qbittorrent(context) { await context.request.post(url("qbittorrent", "/api/v2/auth/login"), { form: { username: USER, password: PASSWORD } }); },
  async bazarr(context) { await context.request.post(url("bazarr", "/api/system/account?action=login"), { form: { username: USER, password: PASSWORD } }); },
  async seerr(context) { await context.request.post(url("seerr", "/api/v1/auth/jellyfin"), { data: { username: USER, password: PASSWORD } }); },
  async jellyfin(context, lang) {
    // First the name that the installer gives: the browser keeps the one it sees when it signs in.
    const app = 'MediaBrowser Client="shots", Device="shots", DeviceId="shots", Version="1"', place = url("jellyfin", "/System/Configuration");
    const { AccessToken } = await (await context.request.post(url("jellyfin", "/Users/AuthenticateByName"), { headers: { Authorization: app }, data: { Username: USER, Pw: PASSWORD } })).json();
    const headers = { Authorization: `${app}, Token="${AccessToken}"` }, now = await (await context.request.get(place, { headers })).json();
    await context.request.post(place, { headers, data: { ...now, ServerName: lang === "fr" ? "Médiathèque" : "Media library" } });
    const page = await context.newPage();
    await page.goto(url("jellyfin", "/web/#/login"));
    await page.fill("#txtManualName", USER, { timeout: 60000 });
    await page.fill("#txtManualPassword", PASSWORD);
    await page.locator(".manualLoginForm .button-submit, .manualLoginForm [type=submit]").first().click();
    await page.waitForFunction(() => !location.hash.includes("login"), null, { timeout: 30000 });
    await wait(1500);
    await page.close();
  },
};

/* The language of an app, when it is a setting of the server. */
async function speak(context, app, lang) {
  if (["radarr", "prowlarr"].includes(app)) {
    const setup = await (await context.request.get(url(app, "/initialize.json"))).json();
    const headers = { "X-Api-Key": setup.apiKey }, place = url(app, `${setup.apiRoot}/config/ui`);
    const now = await (await context.request.get(place, { headers })).json();
    const list = await (await context.request.get(url(app, `${setup.apiRoot}/localization/language`), { headers }).catch(() => null))?.json().catch(() => null);
    if (app === "radarr") now.uiLanguage = lang === "fr" ? 2 : 1;
    else now.uiLanguage = Array.isArray(list) ? list.find((one) => one.identifier === lang)?.identifier || lang : lang;
    now.theme = "dark";
    await context.request.put(place, { headers, data: now });
    return headers["X-Api-Key"];
  }
  if (app === "qbittorrent") await context.request.post(url(app, "/api/v2/app/setPreferences"), { form: { json: JSON.stringify({ locale: lang }) } });
  if (app === "seerr") {
    const me = await (await context.request.get(url(app, "/api/v1/auth/me"))).json();
    const place = url(app, `/api/v1/user/${me.id}/settings/main`), now = await (await context.request.get(place)).json();
    await context.request.post(place, { data: { ...now, locale: lang } });
  }
  return null;
}

async function bazarr(context) { // its key is only known by its own page
  const page = await context.newPage();
  await page.goto(url("bazarr", "/"));
  const said = await page.evaluate(async () => (await fetch("/api/system/status", { headers: { "X-API-KEY": window.Bazarr.apiKey } })).json());
  await page.close();
  return said.data.bazarr_version;
}

async function versions(context, key) {
  const json = async (address, headers) => (await context.request.get(address, { headers })).json();
  return {
    radarr: (await json(url("radarr", "/api/v3/system/status"), { "X-Api-Key": key.radarr })).version,
    prowlarr: (await json(url("prowlarr", "/api/v1/system/status"), { "X-Api-Key": key.prowlarr })).version,
    qbittorrent: (await (await context.request.get(url("qbittorrent", "/api/v2/app/version"))).text()).replace(/^v/, ""),
    bazarr: await bazarr(context),
    jellyfin: (await json(url("jellyfin", "/System/Info/Public"))).Version,
    seerr: (await json(url("seerr", "/api/v1/status"))).version,
  };
}

/* Numbered frames, drawn on the page itself. */
async function frame(page, boxes) {
  await page.evaluate((list) => {
    for (const [index, box] of list.entries()) {
      const edge = document.createElement("div"), dot = document.createElement("div");
      edge.style.cssText = `position:fixed;z-index:2147483646;left:${box.x - 6}px;top:${box.y - 6}px;width:${box.width + 12}px;height:${box.height + 12}px;box-sizing:border-box;border:3px solid #ff4f00;border-radius:8px;box-shadow:0 0 0 2px #0b0b0c,inset 0 0 0 2px #0b0b0c;pointer-events:none`;
      dot.textContent = index + 1;
      dot.style.cssText = `position:fixed;z-index:2147483647;left:${Math.max(4, box.x - 28)}px;top:${Math.max(4, box.y - 28)}px;width:28px;height:28px;border-radius:50%;background:#ff4f00;color:#0b0b0c;font:700 17px/28px system-ui,sans-serif;text-align:center;box-shadow:0 0 0 2px #0b0b0c;pointer-events:none`;
      document.body.append(edge, dot);
    }
  }, boxes);
}

function around(boxes, width, height, above) {
  const left = Math.min(...boxes.map((b) => b.x)), top = Math.min(...boxes.map((b) => b.y));
  const right = Math.max(...boxes.map((b) => b.x + b.width)), bottom = Math.max(...boxes.map((b) => b.y + b.height));
  const w = Math.min(width, Math.max(680, right - left + 160)), h = Math.min(height, Math.max(300, bottom - top + 130));
  const x = Math.min(Math.max(0, (left + right - w) / 2), width - w), y = Math.min(Math.max(0, above ? top - above : (top + bottom - h) / 2), height - h);
  return { x: Math.round(x), y: Math.round(y), width: Math.round(w), height: Math.round(h) };
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME });
  const file = path.join(WEB, "shots.js");
  const known = fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, "utf8").replace(/^[^{]*/, "").replace(/;\s*$/, "")) : {};
  const problems = [];
  for (const lang of ["fr", "en"]) {
    const context = await browser.newContext({ viewport: { width: 1180, height: 720 }, deviceScaleFactor: 1.5, locale: lang === "fr" ? "fr-FR" : "en-US", colorScheme: "dark" });
    await signIn.arr(context, "radarr");
    await signIn.arr(context, "prowlarr");
    for (const app of ["qbittorrent", "bazarr", "seerr", "jellyfin"]) await signIn[app](context, lang);
    const key = {};
    for (const app of Object.keys(at)) key[app] = await speak(context, app, lang);
    const version = await versions(context, key);
    // One movie in Radarr and one download, both in the public domain.
    const headers = { "X-Api-Key": key.radarr }, api = url("radarr", "/api/v3");
    if (!(await (await context.request.get(`${api}/movie?tmdbId=653`, { headers })).json()).length) {
      const [movie] = await (await context.request.get(`${api}/movie/lookup?term=tmdb:653`, { headers })).json();
      const [root] = await (await context.request.get(`${api}/rootfolder`, { headers })).json();
      const [profile] = await (await context.request.get(`${api}/qualityprofile`, { headers })).json();
      await context.request.post(`${api}/movie`, { headers, data: { ...movie, monitored: false, rootFolderPath: root.path, qualityProfileId: profile.id, addOptions: { searchForMovie: false } } });
    }
    await context.request.post(url("qbittorrent", "/api/v2/torrents/add"), { multipart: { stopped: "true", torrents: { name: "a.torrent", mimeType: "application/x-bittorrent", buffer: torrent("Nosferatu (1922).mkv") } } });

    const guest = await browser.newContext({ viewport: { width: 1180, height: 720 }, deviceScaleFactor: 1.5, locale: lang === "fr" ? "fr-FR" : "en-US", colorScheme: "dark" });
    for (const one of PICTURES) {
      if ((ONLY.length && !ONLY.includes(one.id)) || (one.one && one.one !== lang)) continue;
      const page = await (one.out ? guest : context).newPage();
      const [width, height] = one.size || [1180, 720];
      try {
        await page.setViewportSize({ width, height });
        await page.goto(url(one.app, one.page), { waitUntil: "load" });
        await page.waitForLoadState("networkidle", { timeout: 20000 }).catch(() => {});
        await wait(2500);
        if (one.go) await one.go(page, lang);
        const marks = one.marks(page, lang);
        await marks[0].waitFor({ timeout: 15000 });
        if (one.bottom) await marks[0].scrollIntoViewIfNeeded();
        if (one.hide) await page.addStyleTag({ content: `${one.hide} { visibility: hidden !important; }` });
        await wait(400);
        const boxes = [];
        for (const mark of marks) boxes.push(await mark.boundingBox());
        if (boxes.some((box) => !box)) throw new Error("something to frame is hidden");
        await frame(page, boxes);
        const clip = around(boxes, width, height, one.above);
        const devtools = await page.context().newCDPSession(page);
        const { data } = await devtools.send("Page.captureScreenshot", { format: "webp", quality: 72, clip: { ...clip, scale: 1.5 } });
        const name = `shot-${one.id}${one.one ? "" : `-${lang}`}.webp`;
        fs.writeFileSync(path.join(WEB, name), Buffer.from(data, "base64"));
        const entry = known[one.id] ||= {};
        const app = { radarr: "Radarr", prowlarr: "Prowlarr", qbittorrent: "qBittorrent", bazarr: "Bazarr", jellyfin: "Jellyfin", seerr: "Seerr" }[one.app];
        entry.app = `${app} ${version[one.app]}`;
        for (const l of one.one ? ["fr", "en"] : [lang]) entry[l] = { file: name, width: Math.round(clip.width * 1.5), height: Math.round(clip.height * 1.5), alt: one[l], legend: one.legend[l] };
        console.log("ok ", name, Math.round(data.length * 0.75 / 1024), "KB", entry.app);
      } catch (error) {
        problems.push(`${one.id} ${lang}`);
        console.log("KO ", one.id, lang, String(error.message).split("\n")[0]);
        await page.screenshot({ path: `/tmp/shot-${one.id}-${lang}.png` }).catch(() => {});
      }
      await page.close();
    }
    await guest.close();
    await context.close();
  }
  fs.writeFileSync(file, `"use strict";\n\n/* Pictures of the guides. Written by setup/tests/shots.cjs. */\nconst SHOTS = ${JSON.stringify(known, null, 1)};\n`);
  await browser.close();
  process.exit(problems.length ? 1 : 0);
})();
