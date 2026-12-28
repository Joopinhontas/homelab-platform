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
