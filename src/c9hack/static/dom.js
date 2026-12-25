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

/** One idea a line: the key words in bold, then the rest. */
export const points = (...lines) => h("ul", { class: "points" }, lines.filter(Boolean).map(([key, ...rest]) => h("li", {}, h("b", {}, key), " ", ...rest)));

/** An AI note is general advice that ships with the app. It always says so, because everything around it was counted. */
export const AI_NOTE = "General advice written ahead of time by Claude, an AI. It does not come from these matches.";
const line = (key, words) => h("p", {}, h("b", {}, `${key}: `), words);
export const aiNote = (first, ...same) => h("div", { class: "ai-lines" },
  [...Map.groupBy([first, ...same], (n) => n.about).values()].map((alike, _, all) => line(all.length > 1 ? alike.map((n) => n.name).join(" and ") : "What it does", alike[0].about)), line("Watch for", first.watch), line("Practise", first.practise));
/** Several notes. Abilities that share the same advice are listed together, so it is said once. */
export const aiNotes = (notes) => [...Map.groupBy(notes, (n) => n.watch).values()].map((same) =>
  h("li", {}, h("h3", {}, same.map((n) => n.name).join(" and ")), aiNote(...same)));

/** How to read a view, closed until asked for. It stays open while the choices change, because every choice redraws the page. */
let reading = false;
export const howTo = (...lines) => h("details", { class: "how-to", open: reading, ontoggle: (e) => { reading = e.target.open; } },
  h("summary", { class: "lively" }, "How to read this"), points(...lines));
