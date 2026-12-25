// The first page: how Cloud9 is doing. Every match is a card, oldest on the left.
import { h, meter, plural, tile, title } from "./dom.js";
import { openLeague } from "./league.js";
import { openMatch, openTeam, outcome } from "./opponents.js";
import { CLEAR, go, here, screen, state } from "./state.js";

const THIN = 2; // a map played this often or less says very little, so it is drawn faintly
const percent = (n, of) => `${n}/${of} (${Math.round((100 * n) / of)}%)`;
const short = (date) => date.replace(/, \d{4}$/, "");

export function render() {
  const { data } = state;
  if (!data.team) {
    screen.replaceChildren(h("div", { class: "page" }, h("section", { class: "problem" }, h("h2", {}, "No Cloud9 matches here yet."),
      h("p", {}, "The matches we have read do not include a Cloud9 team."), h("button", { onclick: () => go({ view: "opponents" }) }, "See every team"))));
    return;
  }
  const { record: r, covers } = data, lostMaps = r.maps - r.maps_won;
  screen.replaceChildren(h("div", { class: "page" },
    whichTeam(),
    h("div", { class: "page-head" }, h("h2", {}, data.team.name), h("p", { class: "muted" }, `${covers.events}, ${covers.from} to ${covers.to}`),
      h("p", { class: "until" }, `Match data up to ${data.data_until}`)),
    h("div", { class: "stats" },
      stat("Matches played", r.played, plural(r.maps, "map")), stat("Matches won", `${r.won}/${r.played}`, `${r.maps_won}/${r.maps} maps won`),
      stat("Matches lost", `${r.lost}/${r.played}`, `${lostMaps}/${r.maps} maps lost`), stat("Win rate", percent(r.won, r.played), "of matches")),
    h("section", { class: "panel" }, h("h3", { class: "group" }, "Match by match"),
      h("p", { class: "muted", id: "season-says" }, "Oldest on the left. Wins sit high, losses sit low."), h("div", { class: "season" }, data.matches.toReversed().map(match))),
    (data.since.length > 0 || data.covered > 0) && since(data),
    h("div", { class: "home-body" },
      h("section", { class: "panel" }, h("h3", { class: "group" }, "Maps, most played first"), maps(data.maps)),
      h("div", { class: "home-middle" }, h("section", { class: "panel" }, h("h3", { class: "group" }, "Rounds won by side"), sides(data.sides)),
        h("section", { class: "panel" }, h("h3", { class: "group" }, "Upcoming events"), events(data.events, data.past_events))),
      h("section", { class: "panel" }, h("h3", { class: "group" }, "Toughest opponents"), tough(data.tough)))));
  const strip = screen.querySelector(".season"); // a long season is wider than the page, so open it at the newest matches
  if (strip.scrollWidth > strip.clientWidth) {
    strip.scrollLeft = strip.scrollWidth;
    document.getElementById("season-says").append(" Scroll left for older matches.");
  }
}

/** Cloud9 has two teams. They are never added together, so this page shows one at a time. */
const whichTeam = () => h("div", { class: "choices home-team", role: "group", "aria-label": "Cloud9 team" }, state.leagues.filter((x) => x.home).map((x) => h("button", {
  type: "button", id: `home-${x.id}`, "aria-pressed": String(x.id === here().league), onclick: async () => { await openLeague(x.id, { view: "dashboard" }); document.getElementById(`home-${x.id}`)?.focus(); },
}, h("b", {}, x.home), `, ${x.name}`)));

/** Results a person typed in, for matches we have no rounds for. Kept apart, so they never look like part of the totals. */
const since = (data) => h("section", { class: "panel since" }, h("h3", { class: "group" }, "Since the match data ends"),
  h("p", { class: "muted" }, "Added by hand. Not part of any total, habit or chance."),
  data.covered > 0 && h("p", { class: "muted" }, `${plural(data.covered, "score")} in results.toml left out, dated on or before ${data.data_until}, when the match data ends.`),
  h("ul", { class: "coming" }, data.since.map((m) => h("li", {}, h("b", {}, m.date),
    h("div", {}, h("p", {}, h("b", {}, `${m.maps_won === m.maps_lost ? "Drew" : m.maps_won > m.maps_lost ? "Won" : "Lost"} ${m.maps_won}-${m.maps_lost}`), ` vs ${m.opponent}. ${m.event}`),
      h("p", { class: "muted" }, `${m.maps.map((g) => `${title(g.map)} ${g.score}-${g.against}`).join(", ")}. `, h("a", { href: m.source, target: "_blank", rel: "noreferrer" }, "Source"))),
    h("span", { class: "tag" }, "Score only")))));

const stat = (label, value, more) => h("section", { class: "stat" }, h("h3", {}, label), h("p", { class: "big" }, String(value)), h("p", { class: "muted" }, more));
const mapList = (m) => h("span", { class: "scores" }, m.maps.map((g) => h("span", { class: g.won ? "won" : null }, title(g.map), h("b", {}, `${g.score}-${g.against}`))));
const kind = (m) => (m.won == null ? "even" : m.won ? "won" : "lost");

function match(m) {
  return h("button", { type: "button", class: `card season-card ${kind(m)}`, onclick: () => openMatch(m, m.opponent.id) },
    h("span", { class: "muted" }, `${short(m.date)}, ${m.stage}`), tile(m.opponent.initials), h("h4", {}, m.opponent.name),
    h("span", { class: "big" }, `${m.maps_won}-${m.maps_lost}`), h("span", { class: "tag" }, outcome(m)), mapList(m));
}

function maps(list) {
  const thin = list.some((m) => m.played <= THIN);
  return [h("ul", { class: "map-rows" }, list.map((m) => h("li", { class: m.played <= THIN ? "thin" : null },
    h("b", {}, title(m.map)), meter(m.won, m.played), h("span", {}, `${m.won}/${m.played} won`)))),
  h("p", { class: "muted" }, "One box is one map played. Filled means won.", thin && ` Faint rows have only 1 or ${THIN} maps, too few to judge.`)];
}

/** Both bars run from no rounds to every round on that side, so they can be compared. */
const sides = (found) => ["attack", "defense"].map((side) => h("div", { class: "side-row" }, h("b", {}, title(side)),
  h("span", {}, `${percent(found[side].rounds, found[side].of)} rounds`),
  h("span", { class: "bar", "aria-hidden": "true" }, h("i", { style: `width:${(100 * found[side].rounds) / found[side].of}%` }))));

function events(list, past) {
  if (!list.length) return [h("p", {}, past ? `No upcoming events. ${plural(past, "event")} in the file ${past === 1 ? "is" : "are"} in the past.` : "No events added yet."), h("p", { class: "muted" }, "Add one in src/c9hack/library/events.toml, then reload this page.")];
  return h("ul", { class: "coming" }, list.map((e) => h("li", {}, h("b", {}, e.date), h("div", {}, h("p", {}, e.event, e.opponent && ` vs ${e.opponent}`),
    h("p", { class: "muted" }, h("a", { href: e.source, target: "_blank", rel: "noreferrer" }, "Source"))),
  e.team && !state.all.teams.find((t) => t.id === e.team)?.us && h("button", { type: "button", class: "back", onclick: () => prepare(e.team) }, "Prep"))));
}

function prepare(team) {
  return go({ ...CLEAR, view: "prep", team, us: "", map: state.all.teams.find((t) => t.id === team).maps[0].map });
}

function tough(list) {
  if (!list.length) return h("p", {}, "Nobody has beaten them in the matches we have.");
  return [h("p", { class: "muted" }, "Heaviest loss first: by matches, then maps, then rounds."),
    h("ul", { class: "tough" }, list.map(({ opponent, lost, of, matches }) => {
      const m = matches.find((x) => x.won === false);
      return h("li", {}, tile(opponent.initials), h("div", {},
        h("p", {}, h("b", {}, opponent.name), " ", h("span", { class: "outcome lost" }, of > 1 ? `Lost ${lost}/${of} matches` : `Lost ${m.maps_won}-${m.maps_lost}`)),
        h("p", { class: "muted" }, `${short(m.date)}: ${m.maps.map((g) => `${title(g.map)} ${g.score}-${g.against}`).join(", ")}`)),
      h("button", { type: "button", class: "back", "aria-label": `${of > 1 ? "Open team" : "Open match"}, ${opponent.name}`, onclick: () => (of > 1 ? openTeam(opponent.id) : openMatch(m, opponent.id)) }, of > 1 ? "Open team" : "Open match"));
    }))];
}
