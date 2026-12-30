// Who has the Operator (or Odin), when, and where they were seen with it. The main count comes first, then one box for each question.
import * as economy from "./economy.js";
import { bars, box, face, h, howTo, of, plural, title } from "./dom.js";
import { depthMark, holdMap } from "./map.js";
import { go, here, mapKit, mapName, screen, state, teamName, when, zoneName } from "./state.js";

const WINDOWS = { "0-20s": "First 20 s", "20-40s": "20 to 40 s", "40s+": "After 40 s" };
const DEPTHS = ["deep", "middle", "forward"];
const sum = (list, pick) => list.reduce((n, x) => n + pick(x), 0);
const weapon = () => (state.data.weapon === "odin" ? "Odin" : "Operator");
const an = () => `an ${weapon()}`;

export function render() {
  const { data } = state;
  if (!data.rounds) {
    screen.replaceChildren(h("section", { class: "problem", role: "alert" }, h("h2", {}, "No rounds fit these filters."),
      h("button", { onclick: () => go({ player: "", agent: "", patch: "", five: "" }) }, "Clear filters")));
    return;
  }
  const who = here().player || here().agent ? holder(data) : teamName(), chart = economy.panel(data), board = h("div", { class: "big-board" });
  const picking = document.activeElement?.id === "economy-match", part = document.activeElement?.dataset.part; // what was just pressed is about to be replaced
  const shown = data.windows[Math.max((when() ?? 1) - 1, 0)]; // the first 20 seconds, unless another part was chosen
  screen.replaceChildren(h("div", { class: "page operator" }, 
    data.held ? [places(data, who, shown, board), holders(data)] : nothing(data), !(here().player || here().agent) && loadouts(data), chart, notes(data)));
  economy.draw(chart, data);
  if (data.held) holdMap(board, mapKit(), state.all.starts[data.map], shown, zoneName);
  if (picking) document.getElementById("economy-match").focus({ preventScroll: true });
  if (part) screen.querySelector(`[data-part="${part}"]`)?.focus({ preventScroll: true });
}

/** Who the filters mean. An agent alone can be several players. */
function holder({ options }) {
  const now = here(), player = options.players.find((p) => p.id === now.player)?.name ?? "This player";
  const agent = options.agents.find((a) => a.id === now.agent)?.name ?? "that agent";
  return !now.player ? `A player on ${agent}` : now.agent ? `${player} on ${agent}` : player;
}

/** Said beside the count they are about, wherever that count is shown. */
function doubts(data) {
  const now = here(), [newest] = data.matches;
  return [
    // With rounds filtered out, the newest match left may not be their newest.
    !newest.rounds && !now.patch && !now.five && h("p", { class: "doubt" }, `Newest match: ${of(newest)}`),
    data.held < 10 && h("p", { class: "doubt" }, `Only ${plural(data.held, "round")} to go on. The places are examples, not a pattern.`)];
}

/** One part of the round at a time, on a map large enough to read. */
function places(data, who, w, board) {
  const share = [["seen", "Seen", w.seen], ["unsampled", "Not seen", w.no_sample], ["gone", "Gone", w.gone]];
  return box("Positions", h("p", { class: "sub" }, `${who}: `, h("b", {}, `${data.held}/${data.rounds} rounds`), ` with ${an()} at round start`), doubts(data),
    h("div", { class: "choices", role: "group", "aria-label": "Part of the round" }, data.windows.map((x, i) => h("button", {
      type: "button", "data-part": String(i + 1), "aria-pressed": String(x === w), onclick: () => go({ when: String(i + 1) }, true) }, WINDOWS[x.window]))),
    board,
    h("div", { class: "depths" }, DEPTHS.map((d) => h("div", {}, h("span", { class: "big" }, `${w.depth[d]}/${w.seen}`), h("span", {}, depthMark(d), ` ${title(d)}`)))),
    h("div", { class: "sure" }, h("div", { class: "track", "aria-hidden": "true" }, share.map(([c, , n]) => n > 0 && h("i", { class: c, style: `flex: ${n}` }))),
      h("p", {}, share.map(([c, words, n]) => h("span", {}, h("i", { class: `swatch ${c}` }), `${words} ${n}/${data.held}`)))));
}

function holders(data) {
  const all = new Map();
  for (const x of data.matches.flatMap((m) => m.holders)) all.set(`${x.id} ${x.agent}`, { ...x, rounds: x.rounds + (all.get(`${x.id} ${x.agent}`)?.rounds ?? 0) });
  const list = [...all.values()].sort((a, b) => b.rounds - a.rounds);
  return box("Holders", bars(list.map((x) => ({ label: [face(x.agent), h("b", {}, x.player), ` ${x.agent}`], n: x.rounds, of: data.held }))));
}

/** The first row is every round, so their rate can be read against everyone else's. */
const loadouts = (data) => box("By loadout",
  bars([{ band: "", rounds: data.held, of: data.rounds, others: { rounds: sum(data.bands, (b) => b.others.rounds), of: sum(data.bands, (b) => b.others.of) } }, ...data.bands]
    .map((b) => ({ label: b.band ? `${title(b.band)} loadout` : h("b", {}, "All rounds"), n: b.rounds, of: b.of, more: `Other teams ${of(b.others)}` }))));

/** What the words and marks mean, at the end of the page. */
const notes = (data) => howTo(
  ["Economy:", "bright rounds are the chosen side."],
  ["Average loadout:", "the team's total divided by five."],
  ...(data.held ? [["Each map mark:", "one round, at one place they were seen with it."],
    ["Deep, middle, forward:", `each hold a third of every team's spots on ${mapName()} ${here().side}.`],
    data.both_ends && ["Less clear here:", "attackers can come from both ends of this map."],
    ["Not seen:", "no event showed where the holder was, so an empty zone is not a safe one."],
    ["Gone:", "the holder died, the round ended or the weapon was lost."]] : []));

/** Nobody had one. Say so in counts, rather than draw three empty maps. */
function nothing(data) {
  const rich = data.bands.at(-1), other = here().side === "attack" ? "defense" : "attack", now = here();
  const whose = now.player || now.agent ? holder(data) : teamName();
  return box("None seen", h("ul", { class: "say" },
      h("li", {}, `${whose} started ${data.held}/${data.rounds} ${now.side} rounds with ${an()}, over ${plural(data.matches.length, "match", "matches")}.`),
      rich.of > 0 && h("li", {}, `With a team loadout over 20k: ${of(rich)} rounds.${now.player || now.agent ? "" : ` All other teams${now.patch && ", same patch"}: ${of(rich.others)}.`}`),
      data.other_side.of > 0 && h("li", {}, `On ${other}: ${of(data.other_side)} rounds. `, h("button", { class: "back", onclick: () => go({ side: other }) }, `Show ${other}`))));
}
