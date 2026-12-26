// The heat map: where one team got its kills and where it died. Used on the match page and on the team page.
// A kill sits where the killer stood and a death where the victim stood, so the two can never be read as one thing.
import { h, plural, points, s, title } from "./dom.js";
import { at, ground, placeLabels, trim, viewBox, wholeMap } from "./map.js";
import { go, here, state } from "./state.js";

/** The choices that belong to a heat map. They are cleared when another match or team is opened. */
export const HEAT = { of: "", who: "", half: "", rounds: "", tab: "", show: "" };
export const SHOW = { kills: "Kills", deaths: "Deaths", first: "First kills", all: "All" };
const NEAR = 450; // 4.5 m: a square is shaded by how many events happened this close to it
const CELL = 150;
const fits = { kills: (e) => e.kind === "kill", deaths: (e) => e.kind === "death", first: (e) => e.kind === "kill" && e.first, all: () => true };
const spotOf = (e) => (e.kind === "kill" ? e.from : e.to);
const showing = () => (SHOW[here().show] ? here().show : "kills");
export const kd = (score) => (score.kd == null ? "No deaths" : score.kd.toFixed(2));
const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

const MARKS = { // a shape for each kind, so nothing rests on color
  kill: (x, y, r) => s("circle", { cx: x, cy: y, r }),
  first: (x, y, r) => s("path", { d: `M${x} ${y - 1.7 * r}L${x + 1.7 * r} ${y}L${x} ${y + 1.7 * r}L${x - 1.7 * r} ${y}Z` }),
  death: (x, y, r) => s("path", { d: `M${x - r} ${y - r}L${x + r} ${y + r}M${x + r} ${y - r}L${x - r} ${y + r}` }),
};
const kindOf = (e) => (e.kind === "death" ? "death" : e.first ? "first" : "kill");
const sample = (kind) => s("svg", { class: `kill-mark ${kind}`, viewBox: "0 0 16 16", "aria-hidden": "true" }, MARKS[kind](8, 8, 4));

const choose = (id, words, value, options) => h("label", {}, h("span", {}, words), h("select", { id: `heat-${id}`, onchange: (e) => go({ [id]: e.target.value }, true) },
  options.map(([v, text]) => h("option", { value: v, selected: v === value }, text))));
const buttons = (id, words, value, options) => h("div", { class: "choices", role: "group", "aria-label": words }, options.map(([v, text]) => h("button", {
  type: "button", id: `heat-${id}-${v}`, "aria-pressed": String(v === value), onclick: () => go({ [id]: v, ...(id === "of" && { who: "" }) }, true) }, text)));

/** `teams` on a match page, `maps` on a team page: the choice each of them adds. */
export function heatMap({ heat, team, teams, maps }) {
  const now = here(), show = showing(), kit = { map: heat.map, picture: state.all.pictures[heat.map], shape: state.all.shapes[heat.map], places: state.all.places[heat.map] ?? [] };
  const events = heat.events.filter(fits[show]), placed = events.filter(spotOf), t = heat.total;
  const player = heat.players.find((p) => p.id === now.who), whose = now.who ? player?.name ?? "this player" : team.name;
  const board = h("div", { class: "kill-board", tabindex: 0, id: "heat-board", role: "group", "aria-label": "Heat map. Use the arrow keys to go through its marks." });
  const scope = [heat.side ? `${title(heat.side)} rounds` : "Both sides", { won: "rounds won", lost: "rounds lost", pistol: "pistol rounds" }[heat.which] ?? (heat.which && `round ${heat.which}`)].filter(Boolean).join(", ");
  requestAnimationFrame(() => board.isConnected && draw(board, kit, placed, show));
  return h("section", { class: "panel kill-panel" },
    h("div", { class: "kill-bar" },
      buttons("show", "What to show", show, Object.entries(SHOW)),
      teams && buttons("of", "Team", heat.team, teams.map((x) => [x.id, x.name])),
      maps && choose("map", "Map", heat.map, maps.map((m) => [m.map, `${title(m.map)} (${plural(m.played, "map")})`])),
      choose("who", "Player", now.who, [["", "All players"], now.who && !player && [now.who, "Not on this map"], ...heat.players.map((p) => [p.id, p.name])].filter(Boolean)),
      choose("half", "Side", heat.side, [["", "Both sides"], ["attack", "Attack"], ["defense", "Defense"]]),
      choose("rounds", "Rounds", heat.which, [["", "All rounds"], ["won", "Won"], ["lost", "Lost"], ["pistol", "Pistol"], ...heat.numbers.map((n) => [String(n), `Round ${n}`])])),
    h("div", { class: "kill-body" },
      h("div", {},
        h("h3", { class: "kill-says" }, says(show, whose), h("small", {}, `${title(heat.map)}. ${scope}: ${plural(heat.rounds, "round")}${heat.maps > 1 ? ` in ${heat.maps} matches` : ""}.`)),
        board,
        !heat.rounds ? h("p", { class: "kill-none", role: "status" }, "No rounds for this choice.") : h("dl", { class: "kill-totals" }, [["Kills", String(t.kills)], ["Deaths", String(t.deaths)], ["First kills", [String(t.first), h("small", {}, `/${plural(heat.rounds, "round")}`)]], ["K/D", kd(t)]].map(([name, n]) => h("div", {}, h("dt", {}, name), h("dd", {}, n))))),
      h("div", { class: "kill-side" }, key(show, placed.length, events.length), where(heat, show),
        heat.rounds > 0 && heat.rounds < 30 && h("p", { class: "doubt" }, `Only ${plural(heat.rounds, "round")}. These are examples, not a pattern.`),
        points(["An empty area is not a safe one.", `It only means ${whose} ${nothing(show)} there in these rounds.`]))),
    list(events));
}

const nothing = (show) => ({ kills: "got no kill from", deaths: "did not die", first: "got no first kill from", all: "got no kill from there and did not die" })[show];
const says = (show, whose) => ({ kills: `Where ${whose} stood for each kill`, deaths: `Where ${whose} died`, first: `Where ${whose} stood for the first kill of a round`, all: `Kills and deaths of ${whose}` })[show];

function key(show, placed, all) {
  const rows = [["kill", "Kill, where the killer stood", ["kills", "all"]], ["first", "First kill of the round, where the killer stood", ["kills", "first", "all"]], ["death", "Death, where the victim stood", ["deaths", "all"]]];
  return h("div", { class: "kill-key" }, h("h4", {}, "Key"), rows.filter(([,, on]) => on.includes(show)).map(([kind, words]) => h("p", {}, sample(kind), words)),
    h("p", { class: "shade-key" }, h("i", { class: `shade ${show}`, "aria-hidden": "true" }), h("span", {})),
    placed < all && h("p", { class: "muted" }, `${plural(all - placed, "event")} of ${all} had no usable position.`));
}

/** The same thing in words: the named places with the most, each out of all that are shown. */
function where(heat, show) {
  const group = (name, rows) => {
    const of = rows.reduce((sum, r) => sum + r.n, 0);
    return of > 0 && h("div", {}, h("h4", {}, name), h("ol", { class: "kill-places" }, rows.slice(0, show === "all" ? 4 : 7).map((r) => h("li", {}, h("span", {}, r.place), h("b", {}, `${r.n}/${of}`)))));
  };
  const all = show === "all" ? ["kills", "deaths"] : [show];
  return all.map((name) => group({ kills: "Most kills from", deaths: "Most deaths at", first: "Most first kills from" }[name], heat.places[name] ?? []));
}

const sentence = (e) => `${e.killer.name} (${e.killer.agent}) killed ${e.victim.name} (${e.victim.agent})`;
const extra = (e) => [`Round ${e.round}, ${clock(e.seconds)} in.`, e.weapon ? `${e.weapon}.` : "Weapon not named.", e.first && "First kill of the round.", state.data.matches && `${e.date} vs ${e.against}.`].filter(Boolean).join(" ");

/** Every mark as a row, built only when opened because a team can have hundreds. */
function list(events) {
  const box = h("div", { class: "rounds-scroll" });
  const fill = (e) => e.target.open && !box.childElementCount && box.append(h("table", { class: "plain" },
    h("thead", {}, h("tr", {}, ["Round", "Time in", "Killer", "Victim", "Weapon", "First kill", state.data.matches && "Match"].filter(Boolean).map((x) => h("th", { scope: "col" }, x)))),
    h("tbody", {}, events.map((e) => h("tr", {}, h("th", { scope: "row" }, String(e.round)), h("td", {}, clock(e.seconds)), h("td", {}, `${e.killer.name}, ${e.killer.agent}`), h("td", {}, `${e.victim.name}, ${e.victim.agent}`),
      h("td", {}, e.weapon ?? "Not named"), h("td", {}, e.first ? "Yes" : "No"), state.data.matches && h("td", {}, `${e.date} vs ${e.against}`))))));
  return events.length > 0 && h("details", { class: "as-table", ontoggle: fill }, h("summary", {}, `Show all ${events.length} as a table`), box);
}

/** Squares of 1.5 m, each with how many events happened within 4.5 m of its middle. */
export function shade(spots) {
  const cells = new Map(), reach = Math.ceil(NEAR / CELL);
  for (const [x, y] of spots) {
    const cx = Math.floor(x / CELL), cy = Math.floor(y / CELL);
    for (let i = cx - reach; i <= cx + reach; i++) for (let j = cy - reach; j <= cy + reach; j++) {
      if (Math.hypot((i + 0.5) * CELL - x, (j + 0.5) * CELL - y) <= NEAR) cells.set(`${i},${j}`, (cells.get(`${i},${j}`) ?? 0) + 1);
    }
  }
  return [...cells].map(([name, n]) => [...name.split(",").map(Number), n]);
}

function draw(board, { map, picture, shape, places }, events, show) {
  const view = wholeMap(shape, 100), unit = Math.max(view.width / board.clientWidth, view.height / board.clientHeight), px = (n) => n * unit;
  view.left -= (board.clientWidth * unit - view.width) / 2;
  view.top -= (board.clientHeight * unit - view.height) / 2;
  view.width = board.clientWidth * unit;
  view.height = board.clientHeight * unit;
  const cells = shade(events.map(spotOf)), most = Math.max(0, ...cells.map((c) => c[2]));
  // At least 5 for full strength, so two or three events never look like a hot spot.
  const strong = Math.max(most, 5), size = px(events.length > 250 ? 3 : events.length > 90 ? 3.8 : 5);
  const tip = h("div", { class: "tip", role: "status", hidden: true }), line = s("g", { class: "kill-line" });
  const over = (e) => {
    const [x, y] = at(spotOf(e)), other = e.kind === "kill" ? e.to : e.from;
    line.replaceChildren(...(other ? [s("path", { d: `M${x} ${y}L${at(other).join(" ")}`, "stroke-width": px(1.6), "stroke-dasharray": `${px(5)} ${px(4)}` }),
      s("g", { class: e.kind === "kill" ? "death" : "kill", "stroke-width": px(2) }, MARKS[e.kind === "kill" ? "death" : "kill"](...at(other), px(5)))] : []));
    tip.replaceChildren(h("b", {}, sentence(e)), h("p", {}, extra(e)));
    tip.hidden = false;
    const left = (x - view.left) / unit, top = (y - view.top) / unit;
    tip.style.left = `${left + 16 + tip.offsetWidth > board.clientWidth ? left - 16 - tip.offsetWidth : left + 16}px`;
    tip.style.top = `${Math.min(Math.max(top - tip.offsetHeight / 2, 4), board.clientHeight - tip.offsetHeight - 4)}px`;
  };
  const out = () => { tip.hidden = true; line.replaceChildren(); };
  const order = { kill: 0, death: 1, first: 2 };
  const marks = events.toSorted((a, b) => order[kindOf(a)] - order[kindOf(b)]).map((e) => {
    const [x, y] = at(spotOf(e));
    return s("g", { class: kindOf(e), onmouseenter: () => over(e), onmouseleave: out }, s("circle", { class: "hit", cx: x, cy: y, r: Math.max(size, px(8)) }), MARKS[kindOf(e)](x, y, size));
  });
  // One stop for the Tab key, then the arrows go from mark to mark in the order they happened.
  let step = -1;
  board.onkeydown = (e) => {
    const by = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!by || !events.length) return;
    e.preventDefault();
    step = step < 0 ? (by > 0 ? 0 : events.length - 1) : (step + by + events.length) % events.length;
    over(events[step]);
  };
  board.onblur = out;
  const words = `Map with ${plural(events.length, "mark")}. The places with the most are listed beside it, and every one is in the table below.`;
  board.replaceChildren(s("svg", { viewBox: viewBox(view), role: "img", "aria-label": words }, ground(map, picture, shape, px(1.5)),
    s("g", trim(map, picture), s("g", { class: `shades ${show}` }, cells.map(([i, j, n]) => s("rect", { x: j * CELL, y: -(i + 1) * CELL, width: CELL + 2, height: CELL + 2, "fill-opacity": (0.08 + 0.72 * (n / strong)).toFixed(2) })))),
    placeLabels(places, px, [], view, []), s("g", { class: "kill-marks", "stroke-width": px(events.length > 250 ? 1.4 : 2) }, marks), line), tip);
  const note = board.closest(".kill-panel").querySelector(".shade-key span");
  if (note) note.textContent = most ? `Shading counts what is within 4.5 m. Strongest here: ${most}.` : "Nothing to shade.";
}
