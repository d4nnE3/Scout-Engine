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

// Each verdict has a word and a colour. "Unsure" covers both kinds of not knowing.
export const tone = (verdict) => ({ "held up": "held", faded: "faded" })[verdict] ?? "unsure";
/** The habit to plan for first stands out in amber. The rest go by their verdict. */
export const look = (tell) => (tell.first ? "first" : tone(tell.verdict));
export const chip = (tell) => h("span", { class: `chip ${look(tell)}` }, String(tell.number));

/** One stretch of the round clock. Habits sit on the stretch they belong to, not at an exact second. */
const CLOCK = { 1: "1:40", 2: "1:20", 3: "1:00" };
export const rail = (part, ...marks) => h("span", { class: "rail" }, CLOCK[part] && h("i", { class: "clock" }, CLOCK[part]), h("span", { class: "marks" }, marks), part === 3 && h("i", { class: "clock" }, "0:00"));
