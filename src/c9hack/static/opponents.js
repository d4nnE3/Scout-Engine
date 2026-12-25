// Three levels: every team, one team, one match. The address says which: `open` for a team, `match` for a match.
import { face, h, meter, plural, points, tile, title } from "./dom.js";
import { HEAT, heatMap, kd } from "./kills.js";
import { CLEAR, go, here, screen, state } from "./state.js";

let search = ""; // kept while the page redraws, for example when the window changes size
let landed = ""; // the level last drawn, so the keyboard moves to the new heading only when the level changes

export const openTeam = (team) => go({ ...HEAT, view: "opponents", open: "1", team, match: "", us: "" });
/** A match is always reached through the other team, so "back" has somewhere to go. */
export const openMatch = (match, team) => go({ ...HEAT, view: "opponents", open: "1", team, match: match.id, us: "", map: match.maps[0].map });

const score = (m) => `${m.maps_won}-${m.maps_lost}`;
/** Always from one team's side, and always with that team's name in front, so a score can never be read backwards. */
export const outcome = (m) => (m.won == null ? "Drew" : m.won ? "Won" : "Lost");
export const result = (m) => h("span", { class: `outcome ${m.won == null ? "even" : m.won ? "won" : "lost"}` }, `${outcome(m)} ${score(m)}`);
export const mapScores = (m) => h("span", { class: "map-scores" }, m.maps.map((g) => h("span", { class: g.won ? "won" : null }, `${title(g.map)} `, h("b", {}, `${g.score}-${g.against}`))));
const ourName = (met) => (met.length ? met[0].opponent.name : "Cloud9");
/** The same meeting from our side: what a coach means by "how did we do against them". */
const flip = (m) => ({ maps_won: m.maps_lost, maps_lost: m.maps_won, won: m.won == null ? null : !m.won });

export function render() {
  const now = here(), level = now.match ? `match ${now.match}` : now.open ? `team ${now.team}` : "all";
  const page = now.match ? oneMatch(state.data) : now.open ? oneTeam(state.data) : allTeams(state.data);
  const was = document.activeElement?.id;
  screen.replaceChildren(h("div", { class: "page" }, page));
  if (was && screen.querySelector(`[id="${was}"]`)) document.getElementById(was).focus({ preventScroll: true }); // every choice redraws the page
  if (landed && landed !== level) screen.querySelector("h2")?.focus({ preventScroll: true });
  if (landed !== level) scrollTo(0, 0);
  landed = level;
}
export const leave = () => { landed = ""; };

const heading = (words, ...more) => h("div", { class: "page-head" }, h("h2", { tabindex: -1 }, words), ...more);
const number = (label, value, ...more) => h("section", { class: "stat" }, h("h3", {}, label), h("p", { class: "big" }, value), ...more.filter(Boolean).map((m) => h("p", { class: "muted" }, m)));

/* 1. All teams */

function allTeams({ teams, covers }) {
  const grid = h("div", {});
  const fill = () => {
    const wanted = search.trim().toLowerCase();
    const found = teams.filter((t) => [t.name, ...t.was].some((n) => n.toLowerCase().includes(wanted)));
    const group = (words, list) => list.length > 0 && [h("h3", { class: "group" }, `${words} (${list.length})`), h("div", { class: "cards" }, list.map(card))];
    grid.replaceChildren(...[group("Teams Cloud9 has met", found.filter((t) => t.met.length)), group(teams.some((t) => t.met.length) ? "Other teams" : "Teams", found.filter((t) => !t.met.length)),
      !found.length && h("p", { class: "none", role: "status" }, `No team called "${search.trim()}" in our matches.`)].flat(2).filter(Boolean));
  };
  fill();
  return [heading("Opponents",
    h("label", { class: "search" }, h("span", {}, "Find a team"), h("input", { type: "search", id: "find-team", value: search, autocomplete: "off", oninput: (e) => { search = e.target.value; fill(); } })),
    h("p", { class: "muted" }, `${plural(teams.length, "team")}. ${plural(covers.matches, "match", "matches")} from ${covers.events}, ${covers.from} to ${covers.to}.`)), grid];
}

function card(team) {
  const { record: r, met } = team;
  return h("button", { class: "card team-card", type: "button", onclick: () => openTeam(team.id) },
    tile(team.initials), h("div", {}, h("h4", {}, team.name), team.was.length > 0 && h("p", { class: "muted" }, `Was ${team.was.join(", ")}`)),
    h("dl", {},
      met.length > 0 && h("div", {}, h("dt", {}, `${ourName(met)} vs them`), h("dd", {}, met.length === 1 ? result(flip(met[0])) : meetings(met))),
      h("div", {}, h("dt", {}, "Matches won"), h("dd", {}, h("b", {}, `${r.won}/${r.played}`))),
      h("div", {}, h("dt", {}, "Maps won"), h("dd", {}, h("b", {}, `${r.maps_won}/${r.maps}`)))));
}
const meetings = (met) => h("b", {}, `Won ${met.filter((m) => m.won === false).length}/${met.length}`);

/* 2. One team */

/** Two parts of one page. The first is shown unless the address asks for the other. */
const tabs = (all) => h("div", { class: "page-tabs", role: "group", "aria-label": "Part of the page" }, Object.entries(all).map(([id, words]) => h("button", {
  type: "button", id: `tab-${id || "first"}`, "aria-pressed": String((all[here().tab] ? here().tab : "") === id), onclick: () => go({ tab: id }, true) }, words)));

const crumbs = (...steps) => h("nav", { class: "crumbs", "aria-label": "Back" }, steps.map(([words, act]) => h("button", { class: "back", type: "button", onclick: act }, `← ${words}`)));

/** Opens another view about this team, on a map it has played. */
function look(view, team) {
  const maps = state.all.teams.find((t) => t.id === team)?.maps ?? [], map = maps.some((m) => m.map === here().map) ? here().map : maps[0]?.map;
  return go({ ...CLEAR, view, team, us: "", open: "", ...(map && { map }) });
}

function oneTeam(team) {
  const { record: r, met, covers } = team;
  return [crumbs(["All opponents", () => go({ open: "", match: "" })]),
    heading(team.name, tile(team.initials, "first"),
      h("p", { class: "muted" }, team.was.length > 0 && `Was ${team.was.join(", ")}. `, `${covers.events}, ${covers.from} to ${covers.to}.`),
      h("div", { class: "actions" }, [["prep", "Open Prep"], ["utility", "Open Utility"], ["operator", "Open Operator"]]
        .map(([view, words]) => h("button", { type: "button", class: view === "prep" ? "main" : null, onclick: () => look(view, team.id) }, words)))),
    h("div", { class: "stats" },
      number("Matches won", `${r.won}/${r.played}`), number("Maps won", `${r.maps_won}/${r.maps}`),
      number("Attack rounds won", `${team.sides.attack.rounds}/${team.sides.attack.of}`), number("Defense rounds won", `${team.sides.defense.rounds}/${team.sides.defense.of}`),
      met.length === 1 ? number(`${ourName(met)} vs them`, `${outcome(flip(met[0]))} ${score(flip(met[0]))}`, met[0].date)
        : met.length ? number(`${ourName(met)} vs them`, `${met.filter((m) => m.won === false).length}/${met.length}`, "matches won by us") : state.all.teams.some((t) => t.us) && number("Against Cloud9", "Not met", "in the matches we have")),
    tabs({ "": "Matches", heat: "Heat map" }),
    here().tab === "heat" ? heatMap({ heat: team.heat, team, maps: team.maps }) : h("div", { class: "team-body" },
      h("section", { class: "panel" }, h("h3", { class: "group" }, "Matches, newest first"), h("div", { class: "history" }, team.matches.map((m) => played(m, team))),
        team.left_out.length > 0 && h("div", { class: "left-out" }, h("h3", { class: "group" }, "Not counted"),
          points(...team.left_out.map((m) => [`${m.title}, ${m.date}:`, `${m.why}.`])))),
      h("section", { class: "panel" }, h("h3", { class: "group" }, "Maps, most played first"),
        h("table", { class: "plain" }, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Map"), h("th", { scope: "col" }, "Maps won"), h("td", {}))),
          h("tbody", {}, team.maps.map((m) => h("tr", {}, h("th", { scope: "row" }, title(m.map)), h("td", {}, h("b", {}, `${m.won}/${m.played}`)), h("td", { class: "squares-cell" }, meter(m.won, m.played))))))))];
}

const played = (m, team) => h("button", { class: "card history-card", type: "button", onclick: () => openMatch(m, team.id) },
  tile(m.opponent.initials, m.opponent.us ? "us" : ""), h("div", {}, h("h4", {}, `vs ${m.opponent.name}`), h("p", { class: "muted" }, `${m.date}. ${m.event}, ${m.stage}`)),
  result(m), mapScores(m));

/* 3. One match */

function oneMatch(data) {
  const now = here(), game = data.games.find((g) => g.map === now.map) ?? data.games[0];
  // The team this page came from reads first. A mistyped address falls back to whichever is not ours.
  const first = data.teams.find((t) => t.id === now.team) ?? data.teams.find((t) => !t.us), second = data.teams.find((t) => t !== first);
  const pair = [first, second];
  const wins = (team) => game.teams[team.id], { self, team: other } = game.not_counted, left = self + other;
  return [crumbs(["All opponents", () => go({ open: "", match: "" })], [first.name, () => openTeam(first.id)]),
    heading(`${first.name} ${first.maps_won}-${second.maps_won} ${second.name}`, h("p", { class: "muted" }, `${data.date}. ${data.event}, ${data.stage}.`)),
    h("div", { class: "map-tabs", role: "group", "aria-label": "Map" }, data.games.map((g) => h("button", {
      type: "button", id: `game-${g.map}`, "aria-pressed": String(g === game), onclick: () => go({ map: g.map, rounds: /^\d+$/.test(now.rounds) ? "" : now.rounds }, true),
    }, h("b", {}, title(g.map)), h("span", {}, ` ${g.teams[first.id].score}-${g.teams[second.id].score}`)))),
    h("div", { class: "match-body" }, pair.map((team) => {
      const side = wins(team);
      return h("section", { class: "panel" }, h("div", { class: "team-line" }, tile(team.initials, team === first ? "side-a" : "side-b"), h("h3", {}, team.name),
        h("p", {}, h("span", { class: "big" }, `${side.score}/${game.rounds.length}`), " rounds won")),
      h("table", { class: "plain" }, h("tbody", {}, ["attack", "defense"].map((s) => h("tr", {}, h("th", { scope: "row" }, `Won on ${s}`), h("td", {}, h("b", {}, `${side[s].rounds}/${side[s].of}`), " rounds"))))),
      scoreboard(side.players),
      h("button", { type: "button", class: "back", onclick: () => economy(team, game, data) }, "See economy"));
    })),
    left > 0 && h("p", { class: "muted" }, `Not counted on this map: ${[self && plural(self, "self kill"), other && plural(other, "team kill")].filter(Boolean).join(" and ")}.`),
    tabs({ "": "Heat map", rounds: "Rounds" }),
    now.tab === "rounds" ? h("section", { class: "panel" }, h("h3", { class: "group" }, "Rounds"), rounds(game, pair))
      : heatMap({ heat: data.heat, team: pair.find((t) => t.id === data.heat.team), teams: pair })];
}

const scoreboard = (players) => h("table", { class: "plain players" },
  h("thead", {}, h("tr", {}, ["Player", "Kills", "Deaths", "K/D", "First kills"].map((x) => h("th", { scope: "col" }, x)))),
  h("tbody", {}, players.map((p) => h("tr", {}, h("th", { scope: "row" }, h("div", {}, face(p.agent), h("span", {}, h("b", {}, p.name), h("small", {}, p.agent)))),
    h("td", {}, String(p.kills)), h("td", {}, String(p.deaths)), h("td", {}, h("b", {}, kd(p))), h("td", {}, String(p.first))))));

/** The Operator view holds the economy timeline. It opens on this match and map, for either team. */
const economy = (team, game, data) => go({ ...CLEAR, view: "operator", us: team.us ? "1" : "", team: team.us ? here().team : team.id, map: game.map, match: data.id, open: "", weapon: "" });

function rounds(game, pair) {
  const running = Object.fromEntries(pair.map((t) => [t.id, 0]));
  const row = (r) => {
    running[r.winner] += 1;
    const winner = pair.find((t) => t.id === r.winner), attack = pair.find((t) => t.id === r.attack);
    return h("tr", {}, h("th", { scope: "row" }, String(r.round)),
      h("td", {}, attack.name), h("td", { class: winner === pair[0] ? "side-a" : "side-b" }, h("b", {}, winner.name)), h("td", {}, title(r.how)),
      h("td", {}, r.planted ? "Planted" : "No plant"), h("td", {}, h("b", {}, pair.map((t) => running[t.id]).join("-"))));
  };
  return h("table", { class: "plain rounds-table" },
    h("thead", {}, h("tr", {}, ["Round", "Attacking", "Won by", "How", "Spike", "Score after"].map((x) => h("th", { scope: "col" }, x)))),
    h("tbody", {}, game.rounds.map(row)));
}
