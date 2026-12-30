// Who has the Operator (or Odin), when, and where they were seen with it. The main count comes first, then one box for each question.
import * as economy from "./economy.js";
import { bars, box, face, h, howTo, of, plural, title } from "./dom.js";
import { holdMap } from "./map.js";
import { go, here, mapKit, screen, state, teamName, when, zoneName } from "./state.js";

const WINDOWS = { "0-20s": "First 20 s", "20-40s": "20 to 40 s", "40s+": "After 40 s" };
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
  const pressed = document.activeElement?.dataset.holder, one = Boolean(here().player || here().agent);
  const shown = data.windows[Math.max((when() ?? 1) - 1, 0)]; // the first 20 seconds, unless another part was chosen
  const main = data.held ? places(data, who, shown, board) : nothing(data), list = holders(data);
  screen.replaceChildren(h("div", { class: "page operator" }, list ? h("div", { class: "beside" }, main, list) : main, !one && loadouts(data), chart, notes(data)));
  economy.draw(chart, data);
  if (data.held) holdMap(board, mapKit(), state.all.starts[data.map], shown, zoneName, one);
  if (picking) document.getElementById("economy-match").focus({ preventScroll: true });
  if (pressed) screen.querySelector(`[data-holder="${pressed}"]`)?.focus({ preventScroll: true });
  if (part) screen.querySelector(`[data-part="${part}"]`)?.focus({ preventScroll: true });
}

/** Who the filters mean. An agent alone can be several players. */
function holder({ options }) {
  const now = here(), player = options.players.find((p) => p.id === now.player)?.name ?? "This player";
  const agent = options.agents.find((a) => a.id === now.agent)?.name ?? "that agent";
  return !now.player ? `A player on ${agent}` : now.agent ? `${player} on ${agent}` : player;
}

/** Said beside the count they are about, wherever that count is shown. */
function doubts(data, w) {
  const now = here(), [newest] = data.matches, few = Math.min(data.held, w.seen);
  return [
    // With rounds filtered out, the newest match left may not be their newest.
    !newest.rounds && !now.patch && !now.five && h("p", { class: "doubt" }, `Newest match: ${of(newest)}`),
    few < 10 && h("p", { class: "doubt" }, few === 0 ? "Not seen in this part of the round." : `Only ${plural(few, "round")} to go on. The places are examples, not a pattern.`)];
}

/** One part of the round at a time, on a map large enough to read. */
function places(data, who, w, board) {
  return box("Positions", h("p", { class: "sub" }, `${who}: `, h("b", {}, `${data.held}/${data.rounds} rounds`), ` with ${an()} at round start`), doubts(data, w),
    h("div", { class: "choices", role: "group", "aria-label": "Part of the round" }, data.windows.map((x, i) => h("button", {
      type: "button", "data-part": String(i + 1), "aria-pressed": String(x === w), onclick: () => go({ when: String(i + 1) }, true) }, WINDOWS[x.window]))),
    board, Boolean(here().player || here().agent) && aims(w));
}

/** What the cones rest on. Only a kill shows which way someone faced. */
function aims({ shots }) {
  return h("p", { class: "sub aims" }, shots.length ? ["Cones: where they faced for ", h("b", {}, plural(shots.length, `${weapon()} kill`)), "."] : `No ${weapon()} kills in this part, so no cones.`);
}

/** Press a face to see that player alone on the map, and again for everyone. */
function holders({ holders: { list, of: all, matches } }) {
  const now = here(), on = (x) => Boolean(now.player || now.agent) && ["", x.id].includes(now.player) && ["", x.agent_id].includes(now.agent);
  const face_of = (x) => h("button", { type: "button", class: "holder", "data-holder": `${x.id} ${x.agent_id}`, "aria-pressed": String(on(x)), title: `Show ${x.player} on the map`,
    onclick: () => go(on(x) ? { player: "", agent: "" } : { player: x.id, agent: x.agent_id }, true) }, face(x.agent), h("span", {}, h("b", {}, x.player), ` ${x.agent}`));
  return list.length > 0 && box("Holders", bars(list.map((x) => ({ label: face_of(x), n: x.rounds, of: all, more: `In ${x.matches}/${matches} matches` }))));
}

/** The first row is every round, so their rate can be read against everyone else's. */
const loadouts = (data) => box("By loadout",
  bars([{ band: "", rounds: data.held, of: data.rounds, others: { rounds: sum(data.bands, (b) => b.others.rounds), of: sum(data.bands, (b) => b.others.of) } }, ...data.bands]
    .map((b) => ({ label: b.band ? `${title(b.band)} loadout` : h("b", {}, "All rounds"), n: b.rounds, of: b.of, more: `Other teams ${of(b.others)}` }))));

/** What the words and marks mean, at the end of the page. */
const notes = (data) => howTo(
  ["Economy:", "bright rounds are the chosen side."],
  ["Average loadout:", "the team's total divided by five."],
  ...(data.held ? [["On the map:", "a count is out of the rounds they were seen with it in that part of the round. Each round counts once, at one place."],
    ["Cones:", "press a holder to see them. Each cone is one kill, and points from the holder to the player they killed. The data does not say where they looked in other rounds."],
    ["In matches:", "of the matches where someone started a round with it. Two players in many matches means it moves between them."],
    ["Empty zones:", "not proven safe. In some rounds no event showed where the holder was."]] : []));

/** Nobody had one. Say so in counts, rather than draw three empty maps. */
function nothing(data) {
  const rich = data.bands.at(-1), other = here().side === "attack" ? "defense" : "attack", now = here();
  const whose = now.player || now.agent ? holder(data) : teamName();
  return box("None seen", h("ul", { class: "say" },
      h("li", {}, `${whose} started ${data.held}/${data.rounds} ${now.side} rounds with ${an()}, over ${plural(data.matches.length, "match", "matches")}.`),
      rich.of > 0 && h("li", {}, `With a team loadout over 20k: ${of(rich)} rounds.${now.player || now.agent ? "" : ` All other teams${now.patch && ", same patch"}: ${of(rich.others)}.`}`),
      data.other_side.of > 0 && h("li", {}, `On ${other}: ${of(data.other_side)} rounds. `, h("button", { class: "back", onclick: () => go({ side: other }) }, `Show ${other}`))));
}
