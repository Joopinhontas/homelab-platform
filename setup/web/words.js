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
  ssh: {
    fr: ["SSH", "La porte pour commander un ordinateur à distance, depuis un terminal."],
    en: ["SSH", "The door to control a computer from another one, in a terminal."],
  },
  key: {
    fr: ["Clé SSH", "Un fichier sur ton ordinateur qui remplace le mot de passe. Impossible à deviner."],
    en: ["SSH key", "A file on your computer that replaces the password. Impossible to guess."],
  },
  firewall: {
    fr: ["Pare-feu", "Le portier de l'ordinateur. Il laisse passer ce qui est prévu et refuse le reste."],
    en: ["Firewall", "The doorman of the computer. It lets in what is expected and refuses the rest."],
  },
  dns: {
    fr: ["DNS", "L'annuaire d'Internet. Il donne l'adresse qui correspond à un nom."],
    en: ["DNS", "The phone book of the internet. It gives the address that goes with a name."],
  },
  certificate: {
    fr: ["Certificat", "Ce qui met le cadenas dans le navigateur. Let's Encrypt en fabrique gratuitement."],
    en: ["Certificate", "What puts the padlock in the browser. Let's Encrypt makes them for free."],
  },
  token: {
    fr: ["Jeton", "Un mot de passe réservé à un programme, limité à une seule tâche. Il s'annule sans toucher à ton compte."],
    en: ["Token", "A password kept for a program, limited to one task. It can be cancelled without touching your account."],
  },
  proxy: {
    fr: ["Aiguilleur (reverse proxy)", "Il reçoit toutes les visites et envoie chacune à la bonne application, selon le nom demandé."],
    en: ["Reverse proxy", "It receives every visit and sends each one to the right app, according to the name asked for."],
  },
  ansible: {
    fr: ["Ansible", "Un outil qui règle un ordinateur à partir d'une liste écrite. Relancé, il ne change rien de plus."],
    en: ["Ansible", "A tool that sets up a computer from a written list. Run again, it changes nothing more."],
  },
  terraform: {
    fr: ["Terraform", "Un outil qui construit ce que tu décris dans un fichier, et sait aussi le défaire."],
    en: ["Terraform", "A tool that builds what you describe in a file, and can also take it down."],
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
