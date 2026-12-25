// One match on one map: what each team carried every round, and the rounds that started with an Operator (or Odin).
import { h, of, points, portrait, s, title } from "./dom.js";
import { here, teamName } from "./state.js";

const GUTTER = 176, RIGHT = 10, SIDES = 18, LANE = 34, PLOT = 150, ROW = 17, AXIS = 18;
const TOP = SIDES + LANE, FLOOR = TOP + PLOT, HEIGHT = FLOOR + 10 + 2 * ROW + AXIS;
const clip = (name) => (name.length > 19 ? `${name.slice(0, 18)}…` : name);
const money = (n) => n.toLocaleString("en-US");
let at = 0; // the round last looked at, so a redraw keeps the keyboard's place

const weapon = (data) => (data.weapon === "odin" ? "Odin" : "Operator");

/** The parts around the chart. `draw` fills in the chart once this is on the page and has a width. */
export function panel(data, who) {
  const { timeline: t } = data, sides = [here().side, here().side === "attack" ? "defense" : "attack"];
  const held = (side) => { const all = t.rounds.filter((r) => r.side === side); return `${all.filter(marked).length}/${all.length} ${side} rounds`; };
  const none = !t.rounds.some(marked), { full, less } = t.brought[here().side];
  return h("section", { class: "economy", "aria-label": "Economy, round by round" },
    h("div", { class: "economy-head" },
      h("h2", {}, `Economy vs ${t.opponent.name}, ${t.date}`),
      h("p", { class: "legend" }, h("span", {}, h("i", { class: "ours" }), teamName()), h("span", {}, h("i", { class: "theirs" }), t.opponent.name)),
      h("p", {}, none ? `${who} had no ${weapon(data)} at the start of any round here: ` : `${who} had ${an(data)} at round start: `, h("b", {}, sides.map(held).join(", ")), ".")),
    data.instead && h("p", { class: "doubt" }, "The match you chose has no rounds with these filters. This is the newest one that does."),
    !none && h("p", { class: "economy-find" }, `On ${here().side}, ${who.replace(/^A /, "a ")} had ${an(data)} in `, h("b", {}, of(full)), " full-buy rounds", less.of > 0 && [" and ", h("b", {}, of(less)), " cheaper ones"], "."),
    h("div", { class: "economy-chart" }),
    h("div", { class: "economy-foot" },
      points(["Average loadout per player:", "the team's total divided by five. It is the gear they carry, not money in the bank."],
        ["Buy levels", "are our own cut-offs, not the game's. The first round of each half is a pistol round."]),
      h("details", { class: "as-table" }, h("summary", { class: "lively" }, "Show as a table"), table(data))));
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
  const size = Math.min(26, step - 3);
  const holder = (r, i) => s("g", { class: "had" },
    s("line", { x1: x(i), x2: x(i), y1: TOP - 4, y2: y(r.ours.each) - 6 }),
    r.holders.filter((who) => who.chosen).map((who, k) => [
      s("rect", { x: x(i) - size / 2 + k * 7 - 1, y: SIDES + 3 - 1, width: size + 2, height: size + 2, rx: 3 }),
      s("image", { href: portrait(who.agent), x: x(i) - size / 2 + k * 7, y: SIDES + 3, width: size, height: size })]));
  const rows = [[teamName(), true], [t.opponent.name, false]];
  const svg = s("svg", { viewBox: `0 0 ${width} ${HEIGHT}`, width, height: HEIGHT, role: "group", "aria-label": "Economy chart. Left and right arrow keys move between rounds." },
    stretches.map((p) => p.side === side && s("rect", { class: "chosen-side", x: left(p.from), y: 0, width: p.n * step, height: HEIGHT })),
    t.levels.map(({ least, name }) => [s("line", { class: "level", x1: GUTTER, x2: width - RIGHT, y1: y(least), y2: y(least) }),
      label(GUTTER - 8, y(least) + 4, `${name} ${money(least)}+`, { class: "end" })]),
    label(GUTTER - 8, FLOOR - 2, "Save", { class: "end" }), s("line", { class: "floor-line", x1: GUTTER, x2: width - RIGHT, y1: FLOOR, y2: FLOOR }),
    t.rounds.map((r, i) => marked(r) && holder(r, i)),
    label(GUTTER - 8, SIDES + 13, clip(teamName()), { class: "end" }), label(GUTTER - 8, SIDES + 28, `had ${an(data)}`, { class: "end" }),
    line("theirs"), line("ours"), dots,
    rows.map(([name, ours], k) => [label(GUTTER - 8, FLOOR + 10 + k * ROW + 12, `${clip(name)} won`, { class: "end" }),
      t.rounds.map((r, i) => r.won === ours && s("rect", { class: `win ${ours ? "ours" : "theirs"}`, x: left(i) + 2, y: FLOOR + 10 + k * ROW + 2, width: step - 4, height: ROW - 5, rx: 2 }))]),
    label(GUTTER - 8, HEIGHT - 5, "Round", { class: "end" }), t.rounds.map((r, i) => label(x(i), HEIGHT - 5, String(r.round), { class: "mid" })),
    // Rounds on the other side stay readable but step back.
    stretches.map((p) => p.side !== side && s("rect", { class: "veil", x: left(p.from), y: 0, width: p.n * step, height: HEIGHT })),
    stretches.map((p, k) => [k > 0 && s("line", { class: "switch", x1: left(p.from), x2: left(p.from), y1: 0, y2: HEIGHT - AXIS }),
      p.n * step > 120 && (overtime < 0 || p.from < overtime) && label(left(p.from) + 6, 13, `${teamName()} on ${p.side}${k === 1 ? " (sides switched)" : ""}`, { class: "stretch" })]),
    overtime > 0 && step * (t.rounds.length - overtime) > 50 && label(left(overtime) + 6, 13, step * (t.rounds.length - overtime) > 250 ? "Overtime, sides switch every round" : "Overtime", { class: "stretch" }));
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
