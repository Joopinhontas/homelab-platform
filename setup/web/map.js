"use strict";

/* The map: the owl of Joopin's Lab in the middle, the apps around it.
   It only shows facts. A node or a link lights up when that step is really
   done (installation) or when that app really answers (dashboard).
   Point at a node to read what the app is for. One Tab stop, then the arrows. */

/* Places in a 600 by 600 square, and the side of the node where its name goes. */
const NODES = Object.fromEntries(Object.entries({
  seerr: [205, 84], jellyfin: [395, 84],
  recyclarr: [62, 158, "start"], unpackerr: [538, 158, "end"],
  radarr: [104, 306], sonarr: [496, 306],
  prowlarr: [158, 462], bazarr: [442, 462],
  qbittorrent: [300, 500],
  flaresolverr: [52, 556, "start"], gluetun: [548, 556, "end"],
  // Extra tools, on the outside. They appear when you add them.
  lire: [62, 44, "start"], kavita: [300, 26], audiobookshelf: [538, 44, "end"],
  portainer: [30, 392, "start"], lidarr: [570, 392, "end"], navidrome: [562, 252, "end"],
}).map(([id, place]) => [id, [ABOUT[id].name, ...place]]));
/* Real connections, and the step of the installation that makes each of them. */
const LINKS = [
  ["radarr", "qbittorrent", "radarr"], ["sonarr", "qbittorrent", "sonarr"],
  ["recyclarr", "radarr", "recyclarr"], ["recyclarr", "sonarr", "recyclarr"],
  ["prowlarr", "radarr", "prowlarr"], ["prowlarr", "sonarr", "prowlarr"], ["prowlarr", "flaresolverr", "prowlarr"],
  ["bazarr", "radarr", "bazarr"], ["bazarr", "sonarr", "bazarr"],
  ["jellyfin", "radarr", "jellyfin"], ["jellyfin", "sonarr", "jellyfin"],
  ["seerr", "jellyfin", "seerr"], ["seerr", "radarr", "seerr"], ["seerr", "sonarr", "seerr"],
  ["unpackerr", "radarr", "up"], ["unpackerr", "sonarr", "up"],
  ["gluetun", "qbittorrent", "up"],
  ["lire", "kavita", "extras"], ["lidarr", "navidrome", "extras"],
];
const calm = matchMedia("(prefers-reduced-motion: reduce)");

const network = (() => {
  const box = $("map");
  const nodes = {}, links = [], pupils = [], eyes = [];
  let field = null; // the lattice, when WebGL is there
  let watched = null; // the node the owl looks at, or null for the pointer
  let shown = null, words = {}; // the node that explains itself, and how states are written
  let pointer = null, frame = 0;

  /* An arc that goes around the owl instead of over its face. */
  function arc([, ax, ay], [, bx, by]) {
    const mx = (ax + bx) / 2, my = (ay + by) / 2;
    const near = Math.hypot(mx - 300, my - 300);
    const up = my < 306 ? -1 : 1;
    const [cx, cy] = near < 130 ? [300 + (mx - 300) * 0.4, 300 + up * 250]
      : [mx + (mx - 300) * 0.16, my + (my - 300) * 0.16];
    return `M${ax} ${ay}Q${cx.toFixed(1)} ${cy.toFixed(1)} ${bx} ${by}`;
  }

  function build() {
    const lines = el("svg", { class: "links", viewBox: "0 0 600 600" });
    for (const [a, b, step] of LINKS) {
      const d = arc(NODES[a], NODES[b]);
      const lit = el("path", { d, class: "lit", pathLength: 1 });
      const base = el("path", { d, class: "wire" });
      lines.append(base, lit);
      links.push({ a, b, step, lit, base });
    }
    const owl = el("div", { class: "owl" });
    box.append(el("canvas", { class: "lattice" }), lines, owl);
    for (const [id, [name, x, y, side]] of Object.entries(NODES)) {
      const node = el("a", { class: `node ${side || ""}`, tabindex: "-1" }, el("i", {}), el("span", {}, name));
      explain(id, node);
      node.style.left = `${x / 6}%`;
      node.style.top = `${y / 6}%`;
      box.append(node);
      nodes[id] = node;
    }
    hatch(owl).catch(() => {});
    if (typeof createField === "function") field = createField(box.querySelector(".lattice"));
  }

  /* ---- What an app is for ---- */

  /* The same words are in the label of the node, for screen readers. */
  const bubble = el("div", { class: "about", hidden: true, "aria-hidden": "true" });
  let closing = 0, wasShown = false;

  const stay = () => clearTimeout(closing);
  const leave = () => { stay(); closing = setTimeout(hide, 220); }; // time to reach the bubble

  function show(id) {
    stay();
    shown = id;
    write();
    bubble.hidden = false;
    place();
    for (const link of links) for (const line of [link.base, link.lit]) line.classList.toggle("near", link.a === id || link.b === id);
    for (const [name, node] of Object.entries(nodes)) node.classList.toggle("about-me", name === id);
    soon();
  }

  function hide() {
    stay();
    if (!shown) return;
    shown = null;
    bubble.hidden = true;
    for (const link of links) for (const line of [link.base, link.lit]) line.classList.remove("near");
    for (const node of Object.values(nodes)) node.classList.remove("about-me");
    soon();
  }

  function write() {
    const node = nodes[shown], state = node.dataset.state;
    const icon = { running: "running", on: "done", failed: "failed" }[state] || "waiting";
    bubble.replaceChildren(el("b", {}, ABOUT[shown].name), el("p", {}, t(ABOUT[shown].fr, ABOUT[shown].en)),
      el("p", { class: "state" }, mark(icon), words[state] || ""),
      node.href && matchMedia("(hover: none)").matches ? el("p", { class: "state" }, t("Touche encore pour ouvrir", "Tap again to open")) : "");
  }

  /* Above the node, or below its name when there is no room. Never past an edge. */
  function place() {
    const home = box.getBoundingClientRect(), icon = nodes[shown].firstChild.getBoundingClientRect();
    const name = nodes[shown].lastChild.getBoundingClientRect();
    const { offsetWidth: width, offsetHeight: height } = bubble;
    const above = icon.top - height - 8;
    const top = above >= 8 ? above : name.bottom + 6;
    const left = Math.max(8, Math.min(document.documentElement.clientWidth - width - 8, icon.x + icon.width / 2 - width / 2));
    bubble.style.left = `${left - home.left}px`;
    bubble.style.top = `${top - home.top}px`;
  }

  function explain(id, node) {
    node.addEventListener("pointerenter", (event) => { if (event.pointerType !== "touch") show(id); });
    node.addEventListener("pointerleave", (event) => { if (event.pointerType !== "touch" && !node.matches(":focus-visible")) leave(); });
    node.addEventListener("focus", () => { if (node.matches(":focus-visible")) show(id); });
    node.addEventListener("blur", hide);
    // A finger has no hover: the first tap explains, the second one opens.
    node.addEventListener("pointerdown", () => { wasShown = shown === id; });
    node.addEventListener("click", (event) => {
      if (event.pointerType !== "touch") return;
      if (!wasShown) event.preventDefault();
      show(id);
    });
    node.addEventListener("keydown", (event) => {
      if (event.key === " " || (event.key === "Enter" && !node.href)) { event.preventDefault(); show(id); }
      const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
      if (!way) return;
      event.preventDefault();
      nearest(id, way)?.focus();
    });
  }

  /* The next node in the direction of the arrow. */
  function nearest(id, [right, down]) {
    const [, x, y] = NODES[id];
    let best = null, least = Infinity;
    for (const [name, node] of Object.entries(nodes)) {
      const dx = NODES[name][1] - x, dy = NODES[name][2] - y;
      const ahead = dx * right + dy * down, aside = Math.abs(dx * down) + Math.abs(dy * right);
      if (node.hidden || name === id || ahead <= 0) continue;
      if (ahead + aside * 1.5 < least) [least, best] = [ahead + aside * 1.5, node];
    }
    if (best) rove(best);
    return best;
  }

  /* Tab stops once on the map: on the last node visited, or the first one. */
  function rove(node) {
    for (const one of Object.values(nodes)) one.tabIndex = one === node ? 0 : -1;
  }

  bubble.addEventListener("pointerenter", stay);
  bubble.addEventListener("pointerleave", (event) => { if (event.pointerType !== "touch") leave(); });
  addEventListener("keydown", (event) => { if (event.key === "Escape") hide(); });
  addEventListener("pointerdown", (event) => { if (!event.target.closest?.(".node, .about")) hide(); });
  addEventListener("resize", hide);

  /* The official drawing, untouched: only the pupils and the lids move. */
  async function hatch(owl) {
    const text = await (await fetch("joopinslab.svg")).text();
    const drawing = document.importNode(new DOMParser().parseFromString(text, "image/svg+xml").documentElement, true);
    drawing.querySelector("title")?.remove();
    for (const center of ["92", "164"]) {
      const circles = [...drawing.querySelectorAll(`circle[cx="${center}"]`)];
      const eye = el("g", { class: "eye" });
      circles[0].before(eye);
      eye.append(...circles);
      eyes.push(eye);
      pupils.push(circles.at(-1));
      circles.at(-1).classList.add("pupil");
    }
    owl.append(drawing);
    look();
  }

  function look() {
    frame = 0;
    if (calm.matches) return;
    for (const pupil of pupils) {
      const matrix = pupil.parentNode.getScreenCTM();
      if (!matrix) continue;
      const eye = new DOMPoint(pupil.cx.baseVal.value, pupil.cy.baseVal.value).matrixTransform(matrix);
      let target = pointer;
      if (shown || watched) {
        const place = nodes[shown || watched].firstChild.getBoundingClientRect();
        target = { x: place.x + place.width / 2, y: place.y + place.height / 2 };
      }
      const dx = target ? target.x - eye.x : 0, dy = target ? target.y - eye.y : 0;
      const far = Math.hypot(dx, dy) || 1;
      const reach = Math.min(1, far / 180) * 5; // stays inside the ring of the eye
      pupil.style.transform = `translate(${(dx / far) * reach}px, ${(dy / far) * reach}px)`;
    }
  }
  const soon = () => { frame ||= requestAnimationFrame(look); };

  addEventListener("pointermove", (event) => {
    pointer = { x: event.clientX, y: event.clientY };
    field?.tilt(event.clientX / innerWidth - 0.5, event.clientY / innerHeight - 0.5);
    soon();
  }, { passive: true });
  addEventListener("resize", soon);

  build();
  box.append(bubble);
  return {
    /* states: { radarr: "waiting|ready|running|on|failed" }. A missing app is not shown. */
    set(states, isLinked, written = {}) {
      words = written;
      box.setAttribute("aria-label", t("Carte des applications, flèches pour passer de l'une à l'autre", "Map of the apps, arrow keys to go from one to the next"));
      for (const [id, node] of Object.entries(nodes)) {
        const state = states[id];
        node.hidden = !state;
        if (state) node.setAttribute("aria-label", `${ABOUT[id].name}${words[state] ? `, ${words[state]}` : ""}. ${t(ABOUT[id].fr, ABOUT[id].en)}`);
        if (!state || node.dataset.state === state) continue;
        const before = node.dataset.state;
        node.dataset.state = state;
        const icon = { running: "running", on: "done", failed: "failed" }[state];
        node.firstChild.replaceChildren(...(icon ? [mark(icon)] : []));
        if (before && state === "on") field?.pulse(id);
      }
      for (const link of links) {
        const present = states[link.a] && states[link.b];
        const lit = Boolean(present && isLinked(link));
        link.base.classList.toggle("off", !present);
        link.lit.classList.toggle("on", lit);
      }
      const visible = Object.values(nodes).filter((node) => !node.hidden);
      if (!visible.some((node) => node.tabIndex === 0) && visible.length) rove(visible[0]);
      if (shown && nodes[shown].hidden) hide();
      else if (shown) write();
      field?.power(Object.fromEntries(Object.entries(states).map(([id, state]) => [id, state === "on" ? 1 : state === "running" ? 0.45 : 0])));
      soon();
    },
    /* The apps concerned by the question on screen. */
    point(ids = []) {
      for (const [id, node] of Object.entries(nodes)) node.classList.toggle("pointed", ids.includes(id));
      box.classList.toggle("pointing", ids.length > 0);
      field?.point(ids);
    },
    watch(id) { watched = id; soon(); },
    /* "open", "shut", or "peek" with one eye. */
    lids(way) {
      eyes[0]?.classList.toggle("shut", way !== "open");
      eyes[1]?.classList.toggle("shut", way === "shut");
    },
    blink() {
      if (calm.matches) return;
      for (const eye of eyes) eye.classList.add("blink");
      setTimeout(() => eyes.forEach((eye) => eye.classList.remove("blink")), 150);
    },
    celebrate() { field?.pulse(null); this.blink(); },
    nodes,
  };
})();
