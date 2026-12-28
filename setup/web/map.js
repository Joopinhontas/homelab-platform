"use strict";

/* The map: the owl of Joopin's Lab in the middle, the apps around it.
   It only shows facts. A node or a link lights up when that step is really
   done (installation) or when that app really answers (dashboard).
   Hidden from screen readers: the page always has the same facts as a list. */

/* Places in a 600 by 600 square, and the side of the node where its name goes. */
const NODES = {
  seerr: ["Seerr", 205, 84], jellyfin: ["Jellyfin", 395, 84],
  recyclarr: ["Recyclarr", 62, 158, "start"], unpackerr: ["Unpackerr", 538, 158, "end"],
  radarr: ["Radarr", 104, 306], sonarr: ["Sonarr", 496, 306],
  prowlarr: ["Prowlarr", 158, 462], bazarr: ["Bazarr", 442, 462],
  qbittorrent: ["qBittorrent", 300, 500],
  flaresolverr: ["FlareSolverr", 52, 556, "start"], gluetun: ["VPN", 548, 556, "end"],
  // Extra tools, on the outside. They appear when you add them.
  lire: ["Lire", 62, 44, "start"], kavita: ["Kavita", 300, 26], audiobookshelf: ["Audiobookshelf", 538, 44, "end"],
  portainer: ["Portainer", 30, 392, "start"], lidarr: ["Lidarr", 570, 392, "end"], navidrome: ["Navidrome", 562, 252, "end"],
};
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
      node.style.left = `${x / 6}%`;
      node.style.top = `${y / 6}%`;
      box.append(node);
      nodes[id] = node;
    }
    hatch(owl).catch(() => {});
    if (typeof createField === "function") field = createField(box.querySelector(".lattice"));
  }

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
      if (watched) {
        const place = nodes[watched].firstChild.getBoundingClientRect();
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
  return {
    /* states: { radarr: "waiting|ready|running|on|failed" }. A missing app is not shown. */
    set(states, isLinked) {
      for (const [id, node] of Object.entries(nodes)) {
        const state = states[id];
        node.hidden = !state;
        if (!state || node.dataset.state === state) continue;
        const before = node.dataset.state;
        node.dataset.state = state;
        const icon = { running: "running", on: "done", failed: "failed" }[state];
        node.firstChild.replaceChildren(...(icon ? [mark(icon)] : []));
        if (before && state === "on") field?.pulse(id);
      }
      for (const link of links) {
        const shown = states[link.a] && states[link.b];
        const lit = Boolean(shown && isLinked(link));
        link.base.classList.toggle("off", !shown);
        link.lit.classList.toggle("on", lit);
      }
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
