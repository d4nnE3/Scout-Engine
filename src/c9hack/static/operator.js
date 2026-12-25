// Who has the Operator (or Odin), when, and where they were seen with it. Three parts of the round, side by side.
import * as economy from "./economy.js";
import { face, h, howTo, of, plural, points, title } from "./dom.js";
import { depthMark, holdMap } from "./map.js";
import { go, here, mapKit, mapName, screen, state, teamName, zoneName } from "./state.js";

const WINDOWS = { "0-20s": "First 20 s", "20-40s": "20 to 40 s", "40s+": "After 40 s" };
const DEPTHS = ["deep", "middle", "forward"];
const sum = (list, pick) => list.reduce((n, x) => n + pick(x), 0);
const weapon = () => (state.data.weapon === "odin" ? "Odin" : "Operator");
const an = () => `an ${weapon()}`;
const cell = (n, all) => h("td", {}, h("b", {}, `${n}/${all}`));

export function render() {
  const { data } = state;
  if (!data.rounds) {
    screen.replaceChildren(h("section", { class: "problem", role: "alert" }, h("h2", {}, "No rounds fit these filters."),
      h("button", { onclick: () => go({ player: "", agent: "", patch: "", five: "" }) }, "Clear filters")));
    return;
  }
  const boards = data.windows.map(() => h("div", { class: "hold-board" }));
  const chart = economy.panel(data, here().player || here().agent ? holder(data) : teamName());
  const picked = document.activeElement?.dataset.match; // the row just pressed is about to be replaced
  screen.replaceChildren(h("div", { class: "operator" }, strip(data), chart,
    data.held ? [h("div", { class: "holds" }, data.windows.map((w, i) => part(w, boards[i], data))), notes(data)] : nothing(data)));
  economy.draw(chart, data);
  const list = screen.querySelector(".by-match"), row = list.querySelector("tr.chosen"); // a long list scrolls inside its own box
  if (row.offsetTop + row.offsetHeight > list.clientHeight) list.scrollTop = row.offsetTop - list.clientHeight / 2;
  if (picked) screen.querySelector(`[data-match="${picked}"]`)?.focus({ preventScroll: true });
  if (data.held) boards.forEach((board, i) => holdMap(board, mapKit(), state.all.starts[data.map], data.windows[i], zoneName));
}

/** Who the filters mean. An agent alone can be several players. */
function holder({ options }) {
  const now = here(), player = options.players.find((p) => p.id === now.player)?.name ?? "This player";
  const agent = options.agents.find((a) => a.id === now.agent)?.name ?? "that agent";
  return !now.player ? `A player on ${agent}` : now.agent ? `${player} on ${agent}` : player;
}

/** How often, when they can afford it, who, and match by match. */
function strip(data) {
  const holders = new Map();
  for (const x of data.matches.flatMap((m) => m.holders)) {
    const key = `${x.id} ${x.agent}`;
    holders.set(key, { ...x, rounds: x.rounds + (holders.get(key)?.rounds ?? 0) });
  }
  const list = [...holders.values()].sort((a, b) => b.rounds - a.rounds);
  const others = { rounds: sum(data.bands, (b) => b.others.rounds), of: sum(data.bands, (b) => b.others.of) };
  const [newest] = data.matches, now = here(), one = now.player || now.agent;
  const who = one ? `${holder(data)} had` : "Had";
  return h("div", { class: "strip" },
    h("section", {}, h("h2", {}, `${who} ${an()} at round start`),
      h("p", {}, h("span", { class: "big" }, `${data.held}/${data.rounds}`), " rounds"),
      !one && h("p", { class: "muted" }, `All other teams here${now.patch && ", same patch"}: ${of(others)} rounds`),
      // With rounds filtered out, the newest match left may not be their newest.
      data.held > 0 && !newest.rounds && !now.patch && !now.five && h("p", { class: "doubt" }, `Newest match: ${of(newest)}`),
      data.held > 0 && data.held < 10 && h("p", { class: "doubt" }, `Only ${plural(data.held, "round")} to go on. The places are examples, not a pattern.`)),
    h("section", {}, h("table", {},
      h("thead", {}, h("tr", {}, ["Team loadout", "Rounds", !one && "Other teams"].filter(Boolean).map((x) => h("th", { scope: "col" }, x)))),
      h("tbody", {}, data.bands.map((b) => h("tr", {}, h("th", { scope: "row" }, title(b.band)), cell(b.rounds, b.of), !one && h("td", {}, of(b.others)))))),
      h("p", { class: "muted" }, "Loadout is the gear they carry, not money in the bank.")),
    h("section", {}, list.length
      ? [h("table", {}, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Who held it"), h("th", { scope: "col" }, "Rounds"))),
        h("tbody", {}, list.map((x) => h("tr", {}, h("th", { scope: "row" }, face(x.agent), h("b", {}, x.player), ` ${x.agent}`), cell(x.rounds, data.held))))),
        sum(list, (x) => x.rounds) > data.held && h("p", { class: "muted" }, "Some rounds had two holders.")]
      : [h("h2", {}, "Who held it"), h("p", {}, one ? `${holder(data)} did not, in ${plural(data.rounds, "round")}.` : `Nobody, in ${plural(data.rounds, "round")}.`)]),
    h("section", { class: "by-match", tabindex: 0, "aria-label": "By match, newest first" }, h("table", {},
      h("thead", {}, h("tr", {}, ["By match, newest first", "Rounds", "Held by"].map((x) => h("th", { scope: "col" }, x)))),
      h("tbody", {}, data.matches.map((m) => h("tr", { class: m.id === data.timeline.id ? "chosen" : null, onclick: (e) => e.target.closest("button") || go({ match: m.id }) },
        h("th", { scope: "row" }, h("button", { type: "button", class: "row-pick", "data-match": m.id, "aria-pressed": String(m.id === data.timeline.id), title: "Show this match in the economy chart",
          onclick: () => go({ match: m.id }) }, `${m.date} vs ${m.opponent}`)), cell(m.rounds, m.of),
        h("td", {}, m.holders.map((x) => `${x.player}, ${x.agent} ${x.rounds}/${m.rounds}`).join("; ") || (one ? `None for ${holder(data).replace(/^A /, "a ")}` : "Nobody"))))))));
}

function part(w, board, data) {
  const share = [["seen", "Seen", w.seen], ["unsampled", "Not seen", w.no_sample], ["gone", "Gone", w.gone]];
  return h("section", { class: "hold" }, h("h2", {}, WINDOWS[w.window], h("span", {}, `seen in ${w.seen}/${data.held}`)), board,
    h("div", { class: "depths" }, DEPTHS.map((d) => h("div", {}, h("span", { class: "big" }, `${w.depth[d]}/${w.seen}`), h("span", {}, depthMark(d), ` ${title(d)}`)))),
    h("div", { class: "sure" }, h("div", { class: "track", "aria-hidden": "true" }, share.map(([c, , n]) => n > 0 && h("i", { class: c, style: `flex: ${n}` }))),
      h("p", {}, share.map(([c, words, n]) => h("span", {}, h("i", { class: `swatch ${c}` }), `${words} ${n}/${data.held}`)))));
}

function notes(data) {
  return h("section", { class: "hold-notes", "aria-label": "Notes" },
    h("div", {}, h("h2", { class: "group" }, "Keep in mind"), points(
      ["An empty zone is not a safe one.", "Players are only seen when something happens."],
      data.both_ends && ["Forward and deep mean less here.", "Attackers can come from both ends of this map."])),
    howTo(
      ["Economy chart:", "bright rounds are the chosen side, dimmed rounds the other. Pick a match in the table to change it."],
      ["Each map mark", "is one round, at one place they were seen with it."],
      ["Brighter zones", "have more marks."],
      ["Deep, middle and forward", `each hold a third of every team's spots on ${mapName()} ${here().side}. An even split is ordinary.`],
      ["Not seen", "means no event showed where the holder was in that part of the round."],
      ["Gone", "means the holder died, the round ended or the weapon was lost."]));
}

/** Nobody had one. Say what that does and does not tell us, rather than draw three empty maps. */
function nothing(data) {
  const rich = data.bands.at(-1), other = here().side === "attack" ? "defense" : "attack", now = here();
  const whose = now.player || now.agent ? holder(data) : teamName();
  return h("div", { class: "nobody" },
    h("section", {}, h("h2", {}, "What we know"), h("ul", {},
      h("li", {}, `${whose} started ${data.held}/${data.rounds} ${now.side} rounds with ${an()}, over ${plural(data.matches.length, "match", "matches")}.`),
      rich.of > 0 && h("li", {}, `With a team loadout over 20k: ${of(rich)} rounds.${now.player || now.agent ? "" : ` All other teams${now.patch && ", same patch"}: ${of(rich.others)}.`}`),
      data.other_side.of > 0 && h("li", {}, `On ${other}: ${of(data.other_side)} rounds. `, h("button", { class: "back", onclick: () => go({ side: other }) }, `Show ${other}`)))),
    h("section", {}, h("h2", {}, "What we cannot say"), h("ul", {},
      h("li", {}, "That they will not bring one next time."),
      h("li", {}, "Where they would hold it. We have no place to show, and that does not make any area safe."),
      h("li", {}, "That nobody picked one up later in a round. This counts round start only."))));
}
