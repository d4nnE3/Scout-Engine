// One match on one map: what each team carried every round, and the rounds that started with an Operator (or Odin).
import { bars, box, h, portrait, s, title } from "./dom.js";
import { here, teamName } from "./state.js";

const GUTTER = 214, RIGHT = 4, SIDES = 26, LANE = 62, PLOT = 250, GAP = 44, ROW = 26, AXIS = 32;
const TOP = SIDES + LANE, FLOOR = TOP + PLOT, HEIGHT = FLOOR + GAP + 2 * ROW + AXIS;
const pen = document.createElement("canvas").getContext("2d");
const wide = (words, size = 15) => { pen.font = `700 ${size}px Barlow, sans-serif`; return pen.measureText(words).width; };
const clip = (name) => (name.length > 19 ? `${name.slice(0, 18)}…` : name);
const money = (n) => n.toLocaleString("en-US");
let at = 0; // the round last looked at, so a redraw keeps the keyboard's place

const weapon = (data) => (data.weapon === "odin" ? "Odin" : "Operator");

/** The box with the chart. `draw` fills in the chart once this is on the page and has a width. */
export function panel(data) {
  const { timeline: t } = data;
  return h("section", { class: "panel box economy", "aria-label": "Economy, round by round" },
    h("h2", { class: "box-title" }, "Economy, round by round"), h("p", { class: "sub" }, `Against ${t.opponent.name}, ${t.date}.`),
    h("p", { class: "legend" }, h("span", {}, h("i", { class: "ours" }), teamName()), h("span", {}, h("i", { class: "theirs" }), t.opponent.name)),
    data.instead && h("p", { class: "doubt" }, "The match you chose has no rounds with these filters. This is the newest one that does."),
    h("div", { class: "economy-chart" }),
    h("details", { class: "as-table" }, h("summary", { class: "lively" }, "Show as a table"), table(data)));
}

/** What the chart shows, counted: rounds with the weapon by side, then by buy level on the chosen side. */
export function found(data, who) {
  const { timeline: t } = data, now = here().side, { full, less } = t.brought[now], any = t.rounds.some(marked);
  const sides = [now, now === "attack" ? "defense" : "attack"].map((side) => [t.rounds.filter((r) => r.side === side), side]).filter(([list]) => list.length);
  return box(`${who} with ${an(data)} in this match`, h("p", { class: "sub" }, `Against ${t.opponent.name}, ${t.date}.`), bars([
    ...sides.map(([list, side]) => ({ label: `All ${side} rounds`, n: list.filter(marked).length, of: list.length })),
    ...(any ? [[full, "Full-buy"], [less, "Cheaper"]].filter(([c]) => c.of).map(([c, words]) => ({ label: `${words} ${now} rounds`, n: c.rounds, of: c.of })) : [])]));
}

const marked = (r) => r.holders.some((x) => x.chosen);
const an = (data) => (data.weapon === "odin" ? "an Odin" : "an Operator");
/** Everyone who had it. With a holder or agent chosen, the others are still named, because "nobody" would be wrong. */
const names = (list, all = true) => list.map((x) => `${x.player}, ${x.agent}${x.chosen || all ? "" : " (not the chosen holder)"}`).join("; ") || "nobody";
const winner = (r, t) => (r.won ? teamName() : t.opponent.name);

function table(data) {
  const { timeline: t } = data;
  return h("div", { class: "rounds-scroll", tabindex: 0, role: "region", "aria-label": "Economy table" }, h("table", { class: "plain" },
    h("thead", {}, h("tr", {}, ["Round", `${teamName()} on`, `${teamName()} each`, `${t.opponent.name} each`, `${weapon(data)}: ${teamName()}`, `${weapon(data)}: ${t.opponent.name}`, "Won by"].map((x) => h("th", { scope: "col" }, x)))),
    h("tbody", {}, t.rounds.map((r) => h("tr", {}, h("th", { scope: "row" }, String(r.round)), h("td", {}, title(r.side)),
      h("td", {}, `${money(r.ours.each)}, ${r.ours.level.toLowerCase()}`), h("td", {}, `${money(r.theirs.each)}, ${r.theirs.level.toLowerCase()}`),
      h("td", {}, names(r.holders, false)), h("td", {}, names(r.their_holders)), h("td", {}, `${winner(r, t)}, ${r.how}`))))));
}

export function draw(section, data) {
  const { timeline: t } = data, box = section.querySelector(".economy-chart"), width = box.clientWidth, side = here().side;
  const step = (width - GUTTER - RIGHT) / t.rounds.length, left = (i) => GUTTER + i * step, x = (i) => left(i) + step / 2;
  const most = Math.max(5000, ...t.rounds.flatMap((r) => [r.ours.each, r.theirs.each])) * 1.04, y = (n) => FLOOR - (n / most) * PLOT;
  const line = (key) => s("path", { class: `line ${key}`, d: t.rounds.map((r, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(r[key].each).toFixed(1)}`).join("") });
  const dots = t.rounds.flatMap((r, i) => [
    s("rect", { class: "point theirs", x: x(i) - 3.5, y: y(r.theirs.each) - 3.5, width: 7, height: 7 }),
    s("circle", { class: "point ours", cx: x(i), cy: y(r.ours.each), r: 4.5 })]);
  // A stretch is a run of rounds on the same side. In overtime the sides switch every round.
  const stretches = [];
  t.rounds.forEach((r, i) => { if (stretches.at(-1)?.side === r.side) stretches.at(-1).n += 1; else stretches.push({ side: r.side, from: i, n: 1 }); });
  const overtime = t.rounds.findIndex((r) => r.round > 24);
  const label = (px, py, words, extra = {}) => s("text", { x: px, y: py, ...extra }, words);
  const size = Math.min(28, step - 3), edge = GUTTER - 14, middle = edge / 2; // the column of names, and its center
  const head = (py, words) => [s("line", { class: "rule", x1: 0, x2: edge, y1: py - 17, y2: py - 17 }), label(middle, py, words, { class: "head" })];
  const name = (py, words, ours) => {
    const from = middle - (wide(clip(words)) + 20) / 2; // the mark and the name are centered together
    return [ours ? s("circle", { class: "point ours", cx: from + 6, cy: py - 5, r: 5 }) : s("rect", { class: "point theirs", x: from + 1, y: py - 10, width: 10, height: 10 }), label(from + 20, py, clip(words), { class: "name" })];
  };
  // Each level's words sit on its line: the line runs through the middle of the letters.
  const level = (at, words, least) => [label(0, at + 5, words, { class: "name" }), label(edge, at + 5, `${money(least)}+`, { class: "end" })];
  /** The longest wording that fits, centered over its rounds. */
  const over = (from, rounds, ...wordings) => {
    const fits = wordings.find((w) => wide(w, 14) + 12 <= rounds * step);
    return fits && label(left(from) + (rounds * step) / 2, 16, fits, { class: "stretch" });
  };
  const holder = (r, i) => s("g", { class: "had" },
    s("line", { x1: x(i), x2: x(i), y1: TOP - 4, y2: y(r.ours.each) - 6 }),
    r.holders.filter((who) => who.chosen).map((who, k) => [
      s("rect", { x: x(i) - size / 2 + k * 7 - 1, y: SIDES + 15 - 1, width: size + 2, height: size + 2, rx: 3 }),
      s("image", { href: portrait(who.agent), x: x(i) - size / 2 + k * 7, y: SIDES + 15, width: size, height: size })]));
  const rows = [[teamName(), true], [t.opponent.name, false]];
  const svg = s("svg", { viewBox: `0 0 ${width} ${HEIGHT}`, width, height: HEIGHT, role: "group", "aria-label": "Economy chart. Left and right arrow keys move between rounds." },
    stretches.map((p) => p.side === side && s("rect", { class: "chosen-side", x: left(p.from), y: 0, width: p.n * step, height: HEIGHT })),
    t.levels.map(({ least, name: words }) => [s("line", { class: "level", x1: GUTTER, x2: width - RIGHT, y1: y(least), y2: y(least) }), level(y(least), words, least)]),
    head(TOP + 14, "Average loadout"), level(FLOOR, "Save", 0), s("line", { class: "floor-line", x1: GUTTER, x2: width - RIGHT, y1: FLOOR, y2: FLOOR }),
    t.rounds.map((r, i) => marked(r) && holder(r, i)),
    label(middle, SIDES + 24, `Had ${an(data)}`, { class: "head" }), name(SIDES + 44, teamName(), true), head(FLOOR + GAP - 10, "Round won by"),
    line("theirs"), line("ours"), dots,
    rows.map(([who, ours], k) => [name(FLOOR + GAP + k * ROW + 16, who, ours),
      t.rounds.map((r, i) => r.won === ours && s("rect", { class: `win ${ours ? "ours" : "theirs"}`, x: left(i) + 2, y: FLOOR + GAP + k * ROW + 3, width: step - 4, height: ROW - 9, rx: 3 }))]),
    label(middle, HEIGHT - 8, "Round", { class: "head" }), t.rounds.map((r, i) => label(x(i), HEIGHT - 8, String(r.round), { class: "mid" })),
    // Rounds on the other side stay readable but step back.
    stretches.map((p) => p.side !== side && s("rect", { class: "veil", x: left(p.from), y: 0, width: p.n * step, height: HEIGHT })),
    stretches.map((p, k) => [k > 0 && s("line", { class: "switch", x1: left(p.from), x2: left(p.from), y1: overtime > 0 && p.from > overtime ? SIDES : 0, y2: HEIGHT - AXIS }), // under the overtime title, not through it
      (overtime < 0 || p.from < overtime) && over(p.from, Math.min(p.n, (overtime < 0 ? t.rounds.length : overtime) - p.from), ...(k === 1 ? [`${teamName()} on ${p.side} (sides switched)`] : []), `${teamName()} on ${p.side}`, p.side === "attack" ? "Attack" : "Defense")]),
    overtime > 0 && over(overtime, t.rounds.length - overtime, "Overtime, sides switch every round", "Overtime", "OT"));
  const tip = h("div", { class: "tip", role: "status", hidden: true });
  const hits = t.rounds.map((r, i) => s("rect", { class: "hit", x: left(i), y: 0, width: step, height: HEIGHT, role: "img", tabindex: i === Math.min(at, t.rounds.length - 1) ? 0 : -1,
    "aria-label": words(data, r).flat().join(" "), onmouseenter: () => show(i), onfocus: () => show(i), onblur: hide, onmouseleave: hide,
    onkeydown: (e) => {
      const to = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: hits.length - 1 }[e.key];
      if (!hits[to]) return;
      e.preventDefault(); e.stopPropagation();
      hits[i].setAttribute("tabindex", -1); hits[to].setAttribute("tabindex", 0); hits[to].focus();
    } }));
  function show(i) {
    at = i;
    const [head, ...rest] = words(data, t.rounds[i]);
    tip.replaceChildren(h("b", {}, head.join(" ")), ...rest.map(([key, ...more]) => h("p", {}, h("span", {}, key), " ", ...more)));
    tip.hidden = false;
    const beside = x(i) + step / 2 + 8;
    tip.style.left = `${beside + tip.offsetWidth > width ? x(i) - step / 2 - 8 - tip.offsetWidth : beside}px`;
  }
  function hide() { tip.hidden = true; }
  svg.append(...hits);
  box.replaceChildren(svg, tip);
}

/** Everything about one round, for the pointer, the keyboard and a screen reader alike. */
function words(data, r) {
  const { timeline: t } = data, gear = (g) => `${money(g.each)} each, ${g.level.toLowerCase()} (team ${money(g.total)})`;
  return [[`Round ${r.round}, ${teamName()} on ${r.side}`], [`${teamName()}:`, gear(r.ours)], [`${t.opponent.name}:`, gear(r.theirs)],
    [`${teamName()} ${weapon(data)}:`, names(r.holders, false)], [`${t.opponent.name} ${weapon(data)}:`, names(r.their_holders)], ["Won by:", `${winner(r, t)}, ${r.how}`]];
}
