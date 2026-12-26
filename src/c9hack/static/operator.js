// Who has the Operator (or Odin), when, and where they were seen with it. The main count comes first, then one box for each question.
import * as economy from "./economy.js";
import { bars, box, face, h, howTo, of, plural, points, title } from "./dom.js";
import { depthMark, holdMap } from "./map.js";
import { go, here, mapKit, mapName, screen, state, teamName, when, zoneName } from "./state.js";

const WINDOWS = { "0-20s": "First 20 s", "20-40s": "20 to 40 s", "40s+": "After 40 s" };
const DEPTHS = ["deep", "middle", "forward"];
const sum = (list, pick) => list.reduce((n, x) => n + pick(x), 0);
const weapon = () => (state.data.weapon === "odin" ? "Odin" : "Operator");
const an = () => `an ${weapon()}`;
const percent = (n, all) => (all ? `${Math.round((100 * n) / all)}%` : "none");

export function render() {
  const { data } = state;
  if (!data.rounds) {
    screen.replaceChildren(h("section", { class: "problem", role: "alert" }, h("h2", {}, "No rounds fit these filters."),
      h("button", { onclick: () => go({ player: "", agent: "", patch: "", five: "" }) }, "Clear filters")));
    return;
  }
  const who = here().player || here().agent ? holder(data) : teamName(), chart = economy.panel(data), board = h("div", { class: "big-board" });
  const picked = document.activeElement?.dataset.match, part = document.activeElement?.dataset.part; // what was just pressed is about to be replaced
  const shown = data.windows[Math.max((when() ?? 1) - 1, 0)]; // the first 20 seconds, unless another part was chosen
  screen.replaceChildren(h("div", { class: "page operator" }, 
    data.held ? [places(data, who, shown, board), holders(data)] : nothing(data), !(here().player || here().agent) && loadouts(data), byMatch(data), chart, economy.found(data, who), notes(data)));
  economy.draw(chart, data);
  if (data.held) holdMap(board, mapKit(), state.all.starts[data.map], shown, zoneName);
  if (picked) screen.querySelector(`[data-match="${picked}"]`)?.focus({ preventScroll: true });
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
  return box("Where they were with it", h("p", { class: "sub" }, `${who} had ${an()} at round start in `, h("b", {}, `${data.held}/${data.rounds} rounds`), ` (${percent(data.held, data.rounds)}). Seen in ${w.seen}/${data.held} of them in this part.`), doubts(data),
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
  return box("Who held it", bars(list.map((x) => ({ label: [face(x.agent), h("b", {}, x.player), ` ${x.agent}`], n: x.rounds, of: data.held }))),
    sum(list, (x) => x.rounds) > data.held && h("p", { class: "muted" }, "Some rounds had two holders."));
}

/** The first row is every round, so their rate can be read against everyone else's. */
const loadouts = (data) => box("When they can afford it", h("p", { class: "sub" }, `Rounds with ${an()}, by what the whole team carried.`),
  bars([{ band: "", rounds: data.held, of: data.rounds, others: { rounds: sum(data.bands, (b) => b.others.rounds), of: sum(data.bands, (b) => b.others.of) } }, ...data.bands]
    .map((b) => ({ label: b.band ? `${title(b.band)} loadout` : h("b", {}, "All rounds"), n: b.rounds, of: b.of, more: `Other teams ${of(b.others)}` }))));

function byMatch(data) {
  const now = here(), none = now.player || now.agent ? `None for ${holder(data).replace(/^A /, "a ")}` : "Nobody";
  return box("Match by match", h("p", { class: "sub" }, "Newest first. Pick a match to see its economy below."), h("table", { class: "plain by-match" },
    h("thead", {}, h("tr", {}, ["Match", "Rounds", "Held by"].map((x) => h("th", { scope: "col" }, x)))),
    h("tbody", {}, data.matches.map((m) => h("tr", { class: m.id === data.timeline.id ? "chosen" : null, onclick: (e) => e.target.closest("button") || go({ match: m.id }) },
      h("th", { scope: "row" }, h("button", { type: "button", class: "row-pick", "data-match": m.id, "aria-pressed": String(m.id === data.timeline.id), title: "Show this match in the economy chart",
        onclick: () => go({ match: m.id }) }, h("b", {}, m.opponent), ` ${m.date}`)), h("td", {}, h("b", {}, `${m.rounds}/${m.of}`)),
      h("td", {}, m.holders.map((x) => `${x.player}, ${x.agent} ${x.rounds}/${m.rounds}`).join("; ") || none))))));
}

/** The longer explanations, at the end of the page. */
function notes(data) {
  return [box("Keep in mind", points(
    data.held > 0 && ["An empty zone is not a safe one.", "Players are only seen when something happens."],
    data.held > 0 && data.both_ends && ["Forward and deep mean less here.", "Attackers can come from both ends of this map."],
    ["Average loadout per player:", "the team's total divided by five. It is the gear they carry, not money in the bank."],
    ["Buy levels", "are our own cut-offs, not the game's. The first round of each half is a pistol round."])),
  howTo(
    ["Economy chart:", "bright rounds are the chosen side, dimmed rounds the other. Pick a match in the table to change it."],
    ...(data.held ? [["Each map mark", "is one round, at one place they were seen with it."],
      ["Brighter zones", "have more marks."],
      ["Deep, middle and forward", `each hold a third of every team's spots on ${mapName()} ${here().side}. An even split is ordinary.`],
      ["Not seen", "means no event showed where the holder was in that part of the round."],
      ["Gone", "means the holder died, the round ended or the weapon was lost."]] : []))];
}

/** Nobody had one. Say what that does and does not tell us, rather than draw three empty maps. */
function nothing(data) {
  const rich = data.bands.at(-1), other = here().side === "attack" ? "defense" : "attack", now = here();
  const whose = now.player || now.agent ? holder(data) : teamName();
  return [box("What we know", h("ul", { class: "say" },
      h("li", {}, `${whose} started ${data.held}/${data.rounds} ${now.side} rounds with ${an()}, over ${plural(data.matches.length, "match", "matches")}.`),
      rich.of > 0 && h("li", {}, `With a team loadout over 20k: ${of(rich)} rounds.${now.player || now.agent ? "" : ` All other teams${now.patch && ", same patch"}: ${of(rich.others)}.`}`),
      data.other_side.of > 0 && h("li", {}, `On ${other}: ${of(data.other_side)} rounds. `, h("button", { class: "back", onclick: () => go({ side: other }) }, `Show ${other}`)))),
    box("What we cannot say", h("ul", { class: "say" },
      h("li", {}, "That they will not bring one next time."),
      h("li", {}, "Where they would hold it. We have no place to show, and that does not make any area safe."),
      h("li", {}, "That nobody picked one up later in a round. This counts round start only.")))];
}
