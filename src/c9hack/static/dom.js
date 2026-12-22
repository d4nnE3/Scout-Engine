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

// Each verdict has a word and a colour. "Unsure" covers both kinds of not knowing.
export const tone = (verdict) => ({ "held up": "held", faded: "faded" })[verdict] ?? "unsure";
export const chip = (tell) => h("span", { class: `chip ${tone(tell.verdict)}` }, String(tell.number));
