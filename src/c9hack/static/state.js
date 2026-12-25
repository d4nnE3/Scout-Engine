// What the page knows, and the choices in the address. Every view reads from here.
import { title } from "./dom.js";

export const screen = document.getElementById("screen");
export const state = { all: null, data: null };
export const VIEWS = { dashboard: "Dashboard", opponents: "Opponents", prep: "Prep", utility: "Utility", operator: "Operator", us: "Us", print: "Print sheet" };
export const START = { view: "dashboard", team: "52324", map: "haven", side: "defense" };
/** Choices that belong to one team and map. */
export const CLEAR = { check: "", tell: "", zone: "", when: "", ability: "", player: "", agent: "", patch: "", five: "", match: "" };
export const FILTERS = ["player", "agent", "patch", "five"];

// The address holds every choice, so a view can be shared or reloaded.
export function here() {
  const now = { check: "", tell: "", ability: "", zone: "", weapon: "", patch: "", five: "", player: "", agent: "", when: "", us: "", open: "", match: "",
    ...START, ...Object.fromEntries(new URLSearchParams(location.search)) };
  if (!VIEWS[now.view]) now.view = "dashboard";
  // An address naming our own team is about us. The opponent choice stays an opponent.
  if (state.all?.teams.some((t) => t.us && t.id === now.team)) Object.assign(now, { us: "1", team: START.team, view: ["prep", "opponents"].includes(now.view) && !now.match ? "us" : now.view });
  if (now.view === "us") now.us = "1";
  if (!/^[0-3]$/.test(now.when)) now.when = "";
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
/** All the map drawing needs to know about one map. */
export const mapKit = () => { const map = state.data.map, { shapes, places } = state.all; return { map, picture: state.all.pictures[map], shape: shapes[map], places: places[map] }; };
export const mapName = () => title(state.data.map);
