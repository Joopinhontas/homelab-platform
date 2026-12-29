"use strict";

/* Shared by the installation page and the dashboard.
   Everything is built with textContent: nothing typed is ever read as HTML. */

const $ = (id) => document.getElementById(id);
let lang = (navigator.language || "en").startsWith("fr") ? "fr" : "en";
const t = (fr, en) => (lang === "fr" ? spaced(fr) : en);
/* French typography: no line break before ? : » or after «. */
const spaced = (text) => text.replace(/ ([?!:;»])/g, "\u00a0$1").replace(/« /g, "«\u00a0");

function el(tag, attributes = {}, ...children) {
  const svg = ["svg", "path", "circle", "g"].includes(tag);
  const node = svg
    ? document.createElementNS("http://www.w3.org/2000/svg", tag)
    : document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (value === true) node.setAttribute(name, "");
    else if (value !== false && value != null) node.setAttribute(name, value);
  }
  node.append(...children.flat(Infinity).filter((child) => child != null && child !== false));
  return node;
}

const marks = {
  waiting: () => el("circle", { cx: 10, cy: 10, r: 7, fill: "none", stroke: "currentColor", "stroke-width": 1.5 }),
  running: () => el("path", { d: "M10 3a7 7 0 1 1-7 7", fill: "none", stroke: "currentColor", "stroke-width": 3, "stroke-linecap": "round" }),
  done: () => el("path", { d: "M3 10.5l5 5L17 5", fill: "none", stroke: "currentColor", "stroke-width": 3, "stroke-linecap": "round", "stroke-linejoin": "round" }),
  failed: () => el("path", { d: "M4 4l12 12M16 4L4 16", fill: "none", stroke: "currentColor", "stroke-width": 3, "stroke-linecap": "round" }),
};
const mark = (name) => el("svg", { class: "mark", viewBox: "0 0 20 20", "aria-hidden": "true" }, marks[name]());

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

const opened = new Set(); // details that stay open when the page is drawn again
const fold = (id, title, ...content) => el("details", {
  id, open: opened.has(id), ontoggle: (event) => opened[event.target.open ? "add" : "delete"](id),
}, el("summary", {}, title), content);

const command = (text) => el("div", { class: "command" }, el("code", {}, text), copyButton(text, text));

/* A picture of an app, with numbered frames. The numbers are explained in
   words below it, and a click shows it larger. */
function picture(id) {
  const one = typeof SHOTS === "object" && SHOTS[id];
  if (!one) return null;
  const { file, width, height, alt, legend } = one[lang];
  const image = (more) => el("img", { src: file, width, height, alt: t(alt, alt), ...more });
  const larger = () => {
    const box = el("dialog", { class: "larger", "aria-label": alt, onclose: () => box.remove(), onclick: (event) => event.target === box && box.close() },
      el("div", { class: "wide", tabindex: "0", role: "group", "aria-label": alt }, image({ alt: "" })), el("div", { class: "actions" }, el("button", { class: "go", type: "button", onclick: () => box.close() }, t("Fermer", "Close"))));
    document.body.append(box);
    box.showModal();
    const wide = box.firstChild; // on a phone, it scrolls sideways: start in the middle
    wide.scrollLeft = (wide.scrollWidth - wide.clientWidth) / 2;
  };
  return el("figure", { class: "shot" },
    el("button", { type: "button", "aria-label": `${t("Agrandir :", "Enlarge:")} ${alt}`, onclick: larger }, image()),
    el("figcaption", {},
      el("ol", {}, legend.map((line) => el("li", {}, line))),
      el("small", {}, one.app)));
}
