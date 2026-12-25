// Asking the app for answers, and moving from one league and season to another.
import { HEAT } from "./kills.js";
import { CLEAR, go, here, state } from "./state.js";

export async function get(address) {
  let answer;
  try {
    answer = await fetch(address);
  } catch {
    throw { title: "The app is not running.", fix: "Start it again, then reload this page:\n  uv run c9hack app" };
  }
  const body = await answer.json().catch(() => ({ title: "The app gave an answer this page could not read.", fix: "Stop it with Ctrl+C, start it again, then reload this page:\n  uv run c9hack app" }));
  if (!answer.ok) throw body;
  return body;
}

export const choices = (id) => get(`/api/choices?${new URLSearchParams({ league: id })}`);

/** Keep the team and map when the other league has them too. Seven teams played in both North American seasons. */
export async function openLeague(id, more = {}) {
  const was = here();
  let found;
  try { found = await choices(id); } catch { return go({ ...CLEAR, ...HEAT, league: id, open: "", ...more }); } // the page then says how to read it
  const rivals = found.teams.filter((t) => !t.us), kept = rivals.find((t) => t.id === was.team), next = kept ?? rivals.toSorted((a, b) => b.maps[0].matches - a.maps[0].matches)[0];
  state.leagues = null; // one may have been read since
  state.all = found;
  return go({ ...CLEAR, ...HEAT, league: id, team: next.id, map: next.maps.some((m) => m.map === was.map) ? was.map : next.maps[0].map, ...(!kept && { open: "" }), ...more });
}
