// What the page knows, and the choices in the address. Every view reads from here.
import { h, title } from "./dom.js";

export const screen = document.getElementById("screen");
export const state = { me: null, leagues: null, all: null, data: null };
export const VIEWS = { dashboard: "Dashboard", opponents: "Opponents", prep: "Prep", us: "Us", utility: "Utility", agents: "Agents", operator: "Operator", whatif: "What If?", report: "Report", import: "Import", roster: "Roster" };
export const NO_TAB = ["import", "roster"]; // opened by the buttons beside League
export const START = { view: "dashboard", league: "gc-na-2026", team: "52324", map: "haven", side: "defense" };
/** Choices that belong to one team and map. */
export const CLEAR = { check: "", tell: "", zone: "", when: "", ability: "", player: "", agent: "", patch: "", five: "", match: "", board: "", wide: "", combo: "", plan: "" };
export const FILTERS = ["player", "agent", "patch", "five"];

export const league = (id = here().league) => state.leagues?.find((x) => x.id === id);
/** The team and map to open on: the usual ones, or in a league without them, the opponent with most matches on one map. */
function first() {
  const teams = state.all?.teams ?? [];
  if (!teams.length || teams.some((t) => t.id === START.team)) return { team: START.team, map: START.map };
  const top = teams.filter((t) => !t.us).toSorted((a, b) => b.maps[0].matches - a.maps[0].matches)[0];
  return { team: top.id, map: top.maps[0].map };
}

// The address holds every choice, so a view can be shared or reloaded.
export function here() {
  const start = first();
  const now = { check: "", tell: "", ability: "", zone: "", weapon: "", patch: "", five: "", player: "", agent: "", when: "", us: "", open: "", match: "", board: "", wide: "", risk: "", combo: "", plan: "", hero: "", ...START, ...start, ...Object.fromEntries(new URLSearchParams(location.search)) };
  if (now.view === "print") now.view = "report"; // its old name, in saved addresses
  if (!VIEWS[now.view]) now.view = "dashboard";
  // An address naming our own team is about us. The opponent choice stays an opponent.
  if (state.all?.teams.some((t) => t.us && t.id === now.team)) Object.assign(now, { us: "1", team: start.team, view: ["prep", "opponents", "dashboard"].includes(now.view) && !now.match ? "us" : now.view });
  if (now.view === "us") now.us = "1";
  if (now.us && state.all && !state.all.teams.some((t) => t.us)) Object.assign(now, { us: "", view: now.view === "us" ? "prep" : now.view });
  if (!/^[0-3]$/.test(now.when)) now.when = "";
  if (!/^-?[12]$/.test(now.risk)) now.risk = ""; // the coach's slider on What If. It stays when the team or map changes
  if (!/^[1-3]$/.test(now.plan)) now.plan = ""; // on Agents. `hero` is its agent, which stays when the map, side or league changes, as `agent` the filter does not
  return now;
}

let show;
export const onChange = (run) => { show = run; };
export function go(change, replace = false) {
  const query = new URLSearchParams(Object.entries({ ...here(), ...change }).filter(([, value]) => value));
  query.sort();
  const now = new URLSearchParams(location.search);
  now.sort();
  replace ||= String(now) === String(query); // choosing what is already chosen must not add a step to Back
  history[replace ? "replaceState" : "pushState"](null, "", `?${query}`);
  return show();
}

/** The part of the round chosen under the map, or null for all of it. */
export const when = () => (here().when ? Number(here().when) : null);
export const toggleWhen = (number) => go({ when: when() === number ? "" : String(number) }, true);

/** The team on screen: Cloud9 when the page is about us, otherwise the chosen opponent. */
export const team = () => state.all.teams.find((t) => (here().us ? t.us : t.id === here().team));
export const teamName = () => team()?.name ?? "This team";
export const zoneName = (n) => state.all.names[state.data?.map]?.[n] ?? `Zone ${n}`;
/** The same for one habit, whose name comes from its own casts. */
export const tellPlace = (tell) => tell.place ?? zoneName(tell.zone);
export const wentPlace = (went) => went.place ?? zoneName(went.zone);
export const namedFor = (tell, words) => words.replace(/[Zz]one (\d+)/g, (_, n) => {
  const went = tell.moved.find((m) => String(m.zone) === n);
  return String(tell.zone) === n ? tellPlace(tell) : went ? wentPlace(went) : zoneName(n);
});
/** A habit's two plans on lines of their own. A faded habit has one line instead, which says where it went. */
export const advice = (tell) => (tell.plans ? Object.entries(tell.plans).map(([plan, words]) => h("span", { class: "plan" }, h("b", {}, `${title(plan)}: `), namedFor(tell, words))) : namedFor(tell, tell.counter));
/** All the map drawing needs to know about one map. */
export const mapKit = () => { const map = state.data.map, { shapes, places } = state.all; return { map, picture: state.all.pictures[map], shape: shapes[map], places: places[map] }; };
export const mapName = () => title(state.data.map);
