// Small helpers for building the page. Text always goes in as text, so a team name can never become markup.

export function h(tag, attributes = {}, ...children) {
  return fill(document.createElement(tag), attributes, children);
}

export function s(tag, attributes = {}, ...children) {
  return fill(document.createElementNS("http://www.w3.org/2000/svg", tag), attributes, children);
}

function fill(node, attributes, children) {
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (value === true) node.setAttribute(name, "");
    else if (value !== false && value != null) node.setAttribute(name, value);
  }
  node.append(...children.flat(Infinity).filter((child) => child != null && child !== false));
  return node;
}

export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export const of = (count) => `${count.rounds}/${count.of}`;
export const title = (word) => word[0].toUpperCase() + word.slice(1);

/** Riot's portrait of an agent. Decoration: the agent's name is always written beside it. */
export const portrait = (agent) => `riot/agents/${agent.toLowerCase().replace(/[^a-z]/g, "")}.png`;
export const face = (agent) => agent && h("img", { class: "face", src: portrait(agent), alt: "", onerror: (e) => e.target.remove() });

/** A team's plain tile. We never show team logos. */
export const tile = (initials, kind = "") => h("span", { class: `team-tile ${kind}`, "aria-hidden": "true" }, initials);

/** One square for each, filled when won, so a small count looks small. The count itself is always written beside it. */
export const meter = (won, all) => h("span", { class: "squares", "aria-hidden": "true" }, Array.from({ length: all }, (_, i) => h("i", { class: i < won ? "won" : null })));

// Each verdict has a word and a colour. "Unsure" covers both kinds of not knowing.
export const tone = (verdict) => ({ "held up": "held", faded: "faded" })[verdict] ?? "unsure";
/** The habit to plan for first stands out in amber. The rest go by their verdict. */
export const look = (tell) => (tell.first ? "first" : tone(tell.verdict));
export const chip = (tell) => h("span", { class: `chip ${look(tell)}` }, String(tell.number));

/** One stretch of the round clock. Habits sit on the stretch they belong to, not at an exact second. */
const CLOCK = { 1: "1:40", 2: "1:20", 3: "1:00" };
export const rail = (part, ...marks) => h("span", { class: "rail" }, CLOCK[part] && h("i", { class: "clock" }, CLOCK[part]), h("span", { class: "marks" }, marks), part === 3 && h("i", { class: "clock" }, "0:00"));

/** One box of the page, with its heading. Boxes run down the page one under another, and each is about one thing. */
export const box = (words, ...rest) => h("section", { class: "panel box" }, h("h2", { class: "box-title" }, words), rest);
/** Counts as bars, each out of its own total, which is always written beside it. */
export const bars = (rows, kind = "") => h("ul", { class: `bars ${kind}` }, rows.map(({ label, n, of: all, more }) => h("li", {}, h("span", { class: "bars-label" }, label),
  h("span", { class: "bars-line", "aria-hidden": "true" }, h("i", { style: `width:${all ? (100 * n) / all : 0}%` })), h("b", {}, `${n}/${all}`), more && h("small", {}, more))));

/** One idea a line: the key words in bold, then the rest. */
export const points = (...lines) => h("ul", { class: "points" }, lines.filter(Boolean).map(([key, ...rest]) => h("li", {}, h("b", {}, key), " ", ...rest)));

/** How to read a view: a box of its own at the end of the page, closed until asked for. It stays open while the choices change, because every choice redraws the page. */
let reading = false;
export const howTo = (...lines) => h("details", { class: "panel how-to", open: reading, ontoggle: (e) => { reading = e.target.open; } },
  h("summary", { class: "lively" }, "How to read this"), points(...lines));
