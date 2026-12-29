"use strict";

/* The words of the trade, explained in one line, with the same text everywhere.
   Written {?container|conteneurs} in a text: a click opens the explanation. */

const WORDS = {
  container: {
    fr: ["Conteneur", "Une application dans sa boîte, avec tout ce qu'il lui faut. Elle ne dérange ni l'ordinateur ni les autres."],
    en: ["Container", "An app in its own box, with everything it needs. It disturbs neither the computer nor the others."],
  },
  image: {
    fr: ["Image", "Le modèle d'un conteneur, à télécharger. Mettre à jour, c'est prendre une image plus récente."],
    en: ["Image", "The template of a container, to download. Updating means taking a newer image."],
  },
  volume: {
    fr: ["Volume", "Un dossier de l'ordinateur prêté à un conteneur. Ce qui est dedans reste quand le conteneur est remplacé."],
    en: ["Volume", "A folder of the computer lent to a container. What is inside stays when the container is replaced."],
  },
  compose: {
    fr: ["Docker Compose", "L'outil qui lit la liste des conteneurs dans un fichier et les démarre tous ensemble."],
    en: ["Docker Compose", "The tool that reads the list of containers in a file and starts them all together."],
  },
  port: {
    fr: ["Port", "Le numéro de porte d'une application sur l'ordinateur. Il suit les deux points dans l'adresse."],
    en: ["Port", "The door number of an app on the computer. It follows the colon in the address."],
  },
  api: {
    fr: ["API", "La porte réservée aux programmes. Les applications se parlent par là, avec une clé."],
    en: ["API", "The door kept for programs. The apps talk to each other through it, with a key."],
  },
  hardlink: {
    fr: ["Hardlink", "Un seul fichier avec deux noms. Le film est dans ta bibliothèque et reste partagé, sans prendre deux fois la place."],
    en: ["Hardlink", "One file with two names. The movie is in your library and still shared, without taking twice the space."],
  },
  vpn: {
    fr: ["VPN", "Un tunnel qui cache ton adresse Internet. Les autres voient celle du VPN."],
    en: ["VPN", "A tunnel that hides your internet address. Others see the one of the VPN."],
  },
  source: {
    fr: ["Source", "Un site où chercher, aussi appelé indexeur. Sans source, aucune recherche ne trouve rien."],
    en: ["Source", "A site to search, also called an indexer. Without a source, no search finds anything."],
  },
};

/* A word that explains itself under the paragraph where it is. */
function word(id, text) {
  const button = el("button", {
    type: "button", class: "word", "aria-expanded": "false",
    onclick: () => {
      const open = button.getAttribute("aria-expanded") === "true";
      const home = button.closest("p, li, dd, h2") || button.parentNode;
      home.parentNode.querySelectorAll(".meaning").forEach((note) => note.remove());
      document.querySelectorAll(".word").forEach((one) => one.setAttribute("aria-expanded", "false"));
      if (open) return;
      button.setAttribute("aria-expanded", "true");
      const [name, meaning] = WORDS[id][lang];
      const note = el(home.tagName === "LI" ? "p" : home.tagName === "DD" ? "span" : "p", { class: "meaning", role: "note" },
        el("b", {}, `${name}${t(" : ", ": ")}`), meaning);
      if (["LI", "DD"].includes(home.tagName)) home.append(note);
      else home.after(note);
      say(meaning);
    },
  }, text || WORDS[id][lang][0].toLowerCase());
  return button;
}

/* A sentence that may hold such words. */
function tell(text) {
  return text.split(/(\{\?[a-z]+\|[^}]+\})/).filter(Boolean).map((piece) => {
    const found = piece.match(/^\{\?([a-z]+)\|([^}]+)\}$/);
    return found ? word(found[1], found[2]) : piece;
  });
}
