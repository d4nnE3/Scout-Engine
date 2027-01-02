// The frame around every view: tabs, choices, loading and problems.
import { face, h, plural, title } from "./dom.js";
import { choices, get, openLeague } from "./league.js";
import * as motion from "./motion.js";
import * as opponents from "./opponents.js";
import * as agents from "./agents.js";
import * as dashboard from "./dashboard.js";
import * as prep from "./prep.js";
import * as report from "./report.js";
import { CLEAR, FILTERS, NO_TAB, START, VIEWS, go, here, league, onChange, screen, state, team } from "./state.js";
import * as utility from "./utility.js";
import * as operator from "./operator.js";
import * as whatif from "./whatif.js";
import * as signin from "./signin.js";
import * as bring from "./import.js";
import * as roster from "./roster.js";

const $ = (id) => document.getElementById(id);
const PAGES = { dashboard, opponents, prep, us: prep, utility, agents, operator, whatif, report, import: bring, roster };
const MATCHUP = ["team", "map", "side"]; // the choices in the top bar
const HABITS = ["prep", [...MATCHUP, "check"]];
const ASKS = { // what each view asks the app, and which choices change the answer
  prep: HABITS, us: HABITS, report: ["report", MATCHUP], // always checked against the newest, whatever Prep is set to
  dashboard: ["dashboard", MATCHUP],
  utility: ["utility", [...MATCHUP, "ability", ...FILTERS]], operator: ["operator", [...MATCHUP, "weapon", "match", ...FILTERS]],
  agents: ["agents", ["map", "side", "hero"]], import: ["imports", []], roster: ["roster", ["map"]],
  whatif: ["board", [...MATCHUP, "board", "when", "wide"]],
};
const asks = (now) => (now.view !== "opponents" ? ASKS[now.view] : now.match ? ["match", ["match"]] : now.open ? ["opponent", ["team"]] : ["opponents", []]);
let asked = 0;
let shown = ""; // the view on screen

function problem({ problem: kind, title: what, fix, suggest }) {
  screen.replaceChildren(h("section", { class: "problem", role: "alert" },
    h("h2", {}, what ?? "Something went wrong."),
    fix && (suggest ? h("p", {}, fix) : h("pre", {}, fix)),
    suggest && h("button", { onclick: () => go({ ...CLEAR, map: suggest.map, side: suggest.side }) }, `Show ${title(suggest.map)} ${suggest.side}`),
    kind === "not held" && h("button", { onclick: () => go({ view: "opponents", open: "", match: "" }) }, "See every team"),
    kind === "not read" && h("button", { onclick: () => go({ ...CLEAR, ...START, view: here().view, us: "", open: "" }) }, `Back to ${league(START.league)?.name}`),
    kind === "no rounds" && !suggest && h("button", { onclick: () => go({ ...CLEAR, ...START, us: "" }) }, "Back to the start")));
}

const option = (value, text, chosen) => h("option", { value, selected: chosen }, text);

/** The report is about whoever is on screen. The other tabs are about the opponent, and Us is about us. */
function openTab(view) {
  const now = here(), us = view === "us" || (view === "report" && now.us) ? "1" : "";
  // Agents lists every map in the league. The other tabs are about one team, which may not have played the one on screen.
  const maps = state.all?.teams.find((t) => (us ? t.us : t.id === now.team))?.maps, lost = now.view === "agents" && view !== "agents" && maps && !maps.some((m) => m.map === now.map);
  // A match to check against belongs to one team, so it does not cross over.
  return go({ ...(lost && { ...CLEAR, map: maps[0].map }), view, us, tell: "", zone: "", open: "", match: "", ...(us !== now.us && { check: "" }) });
}

function fillChoices() {
  const now = here(), us = now.us === "1", focused = document.activeElement?.closest("#tabs button")?.dataset.view;
  const teams = state.all?.teams ?? [];
  $("league-label").hidden = false;
  $("league").replaceChildren(...state.leagues.map((x) => option(x.id, x.read ? x.name : `${x.name} (not read yet)`, x.id === now.league)));
  const about = league(now.league), notes = about && [about.low_rate && "Positions recorded once a second: less precise."].filter(Boolean);
  $("league-note").hidden = !notes?.length || !state.all;
  $("league-note").textContent = notes ? notes.join(" ") : "";
  $("tabs").replaceChildren(...Object.entries(VIEWS).filter(([id]) => !NO_TAB.includes(id) && (id !== "us" || !state.all || teams.some((t) => t.us))).map(([id, words]) => h("button", {
    type: "button", "data-view": id, "aria-current": id === now.view ? "page" : null, onclick: () => openTab(id),
  }, words)));
  if (focused) $("tabs").querySelector(`[data-view="${focused}"]`).focus(); // the tabs were rebuilt under the keyboard
  const everyone = now.view === "agents"; // about every team in the league, so no opponent, and every map in it
  $("team-label").hidden = us || everyone;
  $("team").replaceChildren(...teams.filter((t) => !t.us).map((t) => option(t.id, t.name, t.id === now.team)));
  const maps = (everyone ? Object.keys(state.all?.shapes ?? {}).map((map) => ({ map })) : state.all && team()?.maps) ?? [];
  const all = maps.some((m) => m.map === now.map) ? maps : [{ map: now.map, matches: 0 }, ...maps];
  $("map").replaceChildren(...all.toSorted((a, b) => a.map.localeCompare(b.map))
    .map((m) => option(m.map, everyone ? title(m.map) : `${title(m.map)} (${plural(m.matches, "match", "matches")})`, m.map === now.map)));
  for (const radio of document.getElementsByName("side")) radio.checked = radio.value === now.side;
  document.body.classList.toggle("us", us);
  document.body.dataset.view = now.view;
  for (const id of NO_TAB) {
    $(id).hidden = !state.all;
    $(id).setAttribute("aria-current", now.view === id ? "page" : "false");
  }
  $("choice").hidden = !state.all || ["opponents", ...NO_TAB].includes(now.view); // not about one map and side
  if (now.view !== "opponents") opponents.leave();
}

/** A row of agents to choose from. Pressing one runs `act` with its ID. */
const faces = (agents, chosen, act) => agents.map((a) => h("button", {
  type: "button", id: `agent-${a.id.replace(/[^a-z]/g, "")}`, "aria-pressed": String(a.id === chosen), title: `${a.name}, ${plural(a.rounds, "round")}`,
  "aria-label": `${a.name}, ${plural(a.rounds, "round")}`, onclick: () => act(a.id),
}, face(a.name)));

function fillMore() {
  const now = here(), { data } = state, more = [];
  const pick = (id, words, options) => h("label", {}, h("span", {}, words), " ",
    h("select", { id, onchange: (e) => go({ [id]: e.target.value, tell: "", zone: "", ...(["player", "agent"].includes(id) && { ability: "" }) }) }, options));
  if (data.matches && data.tells) {
    more.push(pick("check", "Check against", [
      option("", now.check ? "Newest (default)" : data.checked.matches > 1 ? `Newest ${data.checked.matches} matches` : "Newest match", !now.check),
      ...data.matches.toReversed().map((m) => option(m.id, `${m.date} vs ${m.opponent}`, m.id === now.check))]));
  }
  if (data.wide?.can) {
    more.push(h("label", { class: "check", title: "Adds last season to the whole league's rounds, never to this opponent's own. It has its own test, so what the board can predict changes." },
      h("input", { type: "checkbox", id: "wide", checked: now.wide === "1", onchange: (e) => go({ wide: e.target.checked ? "1" : "" }, true) }), `Add ${data.wide.name}`));
  }
  if (data.options) {
    const { players, agents, patches, five } = data.options;
    const list = (id, words, any, rows, text) => pick(id, words, [option("", any, !now[id]),
      now[id] && !rows.some((r) => r.id === now[id]) && option(now[id], "Not on this map", true),
      ...rows.map((r) => option(r.id, `${text(r)}, ${plural(r.rounds, "round")}`, r.id === now[id]))].filter(Boolean));
    if (now.view === "operator") more.push(pick("weapon", "Weapon", [option("", "Operator", !now.weapon), option("odin", "Odin", now.weapon === "odin")]));
    more.push(
      list("player", now.view === "operator" ? "Holder" : "Player", "Any player", players, (p) => p.name),
      list("patch", "Patch", "Any patch", patches, (p) => p.id),
      h("label", { class: "check", title: five.agents.join(", ") },
        h("input", { type: "checkbox", id: "five", checked: now.five === "1", onchange: (e) => go({ five: e.target.checked ? "1" : "", tell: "", zone: "" }) }),
        `Usual five agents (${five.games}/${five.of} maps)`),
      h("div", { class: "agents", role: "group", "aria-label": "Agent" }, faces(agents, now.agent, (id) => go({ agent: id === now.agent ? "" : id, tell: "", zone: "", ability: "" })), now.agent && !agents.some((a) => a.id === now.agent) && h("span", {}, "Chosen agent not on this map")));
    if (FILTERS.some((f) => now[f])) more.push(h("button", { type: "button", class: "clear", onclick: () => go({ player: "", agent: "", patch: "", five: "" }) }, "Clear filters"));
  }
  if (now.view === "agents") more.push(h("div", { class: "agents", role: "group", "aria-label": "Agent" }, faces(data.agents, data.hero.id, (id) => go({ hero: id, plan: "", when: "" }))));
  const was = document.activeElement?.id;
  $("more").replaceChildren(...more);
  if (was && $("more").querySelector(`#${was}`)) $(was).focus(); // the list was rebuilt under the keyboard
}

function focusTop() {
  const top = screen.querySelector("h2");
  top?.setAttribute("tabindex", -1);
  top?.focus({ preventScroll: true });
}

async function show() {
  const mine = ++asked;
  try {
    state.me ??= await get("/session");
    if (mine !== asked) return;
    if (!state.me.signed_in) return signin.render(enter);
    document.body.classList.remove("signed-out");
    $("sign-out").title = state.me.name ? `Signed in as ${state.me.name}` : "You are in the demo";
    state.leagues ??= (await get("/api/leagues")).leagues;
    if (state.all?.league_id !== here().league) {
      state.all = null;
      fillChoices();
      const found = await choices(here().league);
      if (mine !== asked) return;
      state.all = found;
      document.title = state.all.app;
      $("app-name").textContent = state.all.app;
    }
    const now = here(), [question, also] = asks(now);
    fillChoices();
    const query = `/api/${question}?${new URLSearchParams(also.map((k) => [k, k === "team" ? team()?.id ?? now.team : now[k]]).concat([["league", now.league]]))}`;
    if (state.data?.query !== query) {
      screen.setAttribute("aria-busy", "true");
      const found = await get(query);
      if (mine !== asked) return; // a newer choice was made while this one loaded
      state.data = { ...found, query };
    }
    fillMore();
    PAGES[now.view].render();
    // A button that opens another view disappears with the old one, so put the keyboard at the top of the new one.
    if (shown && shown !== now.view && document.activeElement === document.body) {
      focusTop();
      scrollTo(0, 0);
    }
    shown = now.view;
  } catch (error) {
    if (mine !== asked) return;
    if (error instanceof Error) console.error(error);
    state.data = null;
    $("more").replaceChildren();
    if (error.problem === "signed out" && state.me) return enter(); // the app was restarted, and its sessions ended
    problem(error);
  } finally {
    if (mine === asked) screen.setAttribute("aria-busy", "false");
  }
}
onChange(show);

/** Ask again who is signed in, then show the view in the address, or the sign-in page. */
async function enter() {
  Object.assign(state, { me: null, leagues: null, all: null, data: null });
  screen.replaceChildren(h("p", { class: "loading", role: "status" }, "Loading matches…"));
  await show();
  if (document.activeElement === document.body) focusTop(); // the button that was pressed is gone
}
$("sign-out").addEventListener("click", signin.leave);
for (const id of NO_TAB) $(id).addEventListener("click", () => openTab(id));

$("team").addEventListener("change", (e) => {
  const maps = state.all.teams.find((t) => t.id === e.target.value).maps;
  const map = maps.some((m) => m.map === here().map) ? here().map : maps[0].map;
  go({ ...CLEAR, team: e.target.value, map });
});
$("league").addEventListener("change", (e) => openLeague(e.target.value));
$("map").addEventListener("change", (e) => go({ ...CLEAR, map: e.target.value }));
for (const radio of document.getElementsByName("side")) {
  radio.addEventListener("change", () => go({ ...CLEAR, match: here().match, side: radio.value })); // a match has both sides
}
$("choice").addEventListener("submit", (e) => e.preventDefault());
addEventListener("popstate", show);
addEventListener("keydown", (e) => {
  if (!ready() || e.altKey || e.ctrlKey || e.metaKey || e.target.closest?.("select, input")) return;
  PAGES[here().view].keys?.(e);
});
// While an answer loads, the address already names the next view but the data is still the last one's.
const ready = () => state.data && screen.getAttribute("aria-busy") === "false";
let waiting;
const redraw = () => {
  clearTimeout(waiting);
  waiting = setTimeout(() => {
    if (!ready()) return;
    const onTop = document.activeElement.matches("#screen h2");
    PAGES[here().view].render();
    if (onTop && document.activeElement === document.body) focusTop();
  }, 120);
};
addEventListener("resize", redraw);
// The top bar can wrap, so the map takes whatever height is left.
new ResizeObserver(([bar]) => {
  document.documentElement.style.setProperty("--top", `${Math.ceil(bar.borderBoxSize[0].blockSize)}px`);
  redraw();
}).observe(document.querySelector("header"));
motion.start();
show();
