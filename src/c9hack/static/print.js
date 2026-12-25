// One white page to take into the room: a small map, up to three habits, what to try, and the counts.
import { h, of, plural, points } from "./dom.js";
import { sheetMap } from "./map.js";
import { adviceLabel, coverage, known, later, name, setting } from "./prep.js";
import { here, league as leagueOf, mapName, namedFor, screen, state, team, teamName, tellPlace } from "./state.js";

const lower = (words) => words[0].toLowerCase() + words.slice(1);
const list = (label, tells, count) => tells.length > 0 && h("div", { class: "sheet-less" }, h("p", {}, h("b", {}, label)),
  points(...tells.map((t) => [name(t), `${lower(setting(t))} (${count(t)} ${t.basis})`])));

const cautions = (t) => [t.doubt, !t.dependable && !t.doubt && "Seen in under a third of the newer rounds", t.one_match && "Seen in one earlier match only"].filter(Boolean);

export function render() {
  const { data } = state, { tells } = data;
  const held = tells.filter((t) => t.verdict === "held up"), faded = tells.filter((t) => t.verdict === "faded");
  const untested = tells.filter((t) => !held.includes(t) && !faded.includes(t));
  const plan = held.filter((t) => t.dependable).slice(0, 3);
  const care = held.filter((t) => !t.dependable).slice(0, 3 - plan.length);
  const item = (t) => h("li", {},
    h("span", { class: "sheet-number" }, String(t.number)),
    h("div", {}, h("h3", {}, name(t)), h("p", {}, setting(t)),
      h("p", {}, h("b", {}, of(t.later)), ` ${t.basis} in ${later(t)}. Before that, `, h("b", {}, of(t.earlier)), t.any_map ? ` on all ${team().us ? "our" : "their"} maps.` : "."),
      cautions(t).length > 0 && h("p", { class: "sheet-care" }, `Careful: ${cautions(t).join(". ")}.`),
      h("p", {}, h("b", {}, `${adviceLabel()}: `), namedFor(t, t.counter))));
  const part = (words, some) => some.length > 0 && [h("h2", {}, words), h("ol", {}, some.map(item))];
  const league = state.all.league, side = here().side === "attack" ? "attack" : "defend";
  screen.replaceChildren(
    h("div", { class: "sheet-bar" }, h("button", { onclick: () => print() }, "Print or save as PDF"),
      h("p", { class: "muted" }, "One page, A4 or Letter. It holds match data, so keep it within the team.")),
    h("article", { class: "sheet", "aria-label": "Print sheet" },
      h("header", {}, h("h2", {}, teamName()), h("p", {}, `${mapName()}, when ${team().us ? "we" : "they"} ${side}. ${leagueOf().name}`)),
      h("div", { class: "sheet-map" }, sheetMap(state.all.shapes[data.map], state.all.starts[data.map], [...plan, ...care], tellPlace)),
      h("section", {},
        part(team().us ? "What opponents can expect" : "Plan for", plan),
        part(plan.length ? "Also held up, but take care" : "Held up, but take care", care),
        !held.length && [h("h2", {}, "Nothing to plan around yet"), h("p", {}, why(tells, faded))],
        list("Also held up", held.filter((t) => !plan.includes(t) && !care.includes(t)), (t) => `${of(t.later)}, was ${of(t.earlier)}`),
        list("Less often now", faded, (t) => `${of(t.later)}, was ${of(t.earlier)}`),
        list("Not enough rounds to judge yet", untested, (t) => of(t.earlier))),
      h("footer", {}, data.earlier.rounds ? null : h("p", {}, `We have no earlier match on ${mapName()}.`), coverage(),
        h("p", {}, `${league ? `Across the league, ${league.held_up}/${league.tested} listed habits held up. ` : ""}Treat each as a lead, not a promise. Counters are ours, not from the data.`))));
}

/** No habit found, none we could test, and none that passed are three different things. */
function why(tells, faded) {
  if (!tells.length && !state.data.earlier.rounds) return `We know: ${known()}`;
  if (!tells.length) return "We found no habit that stands out from other teams here.";
  if (!faded.length) return `We found ${plural(tells.length, "habit")}, but have too few rounds to check ${tells.length === 1 ? "it" : "any of them"}.`;
  return faded.length === 1 ? "We could check 1 habit, and it did not hold up." : `We could check ${faded.length} habits, and none held up.`;
}
