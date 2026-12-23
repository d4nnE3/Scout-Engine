// The frame around every view: tabs, choices, loading and problems.
import { face, h, plural, title } from "./dom.js";
import * as prep from "./prep.js";
import * as print from "./print.js";
import { FILTERS, START, VIEWS, go, here, onChange, screen, state, team } from "./state.js";
import * as utility from "./utility.js";
import * as operator from "./operator.js";

const $ = (id) => document.getElementById(id);
const PAGES = { prep, us: prep, utility, operator, print };
const ASKS = { // what each view asks the app, and which choices change the answer
  prep: ["prep", ["check"]], us: ["prep", ["check"]], print: ["prep", ["check"]],
  utility: ["utility", ["ability", ...FILTERS]], operator: ["operator", ["weapon", ...FILTERS]],
};
let asked = 0;

async function get(address) {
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

const CLEAR = { check: "", tell: "", zone: "", when: "", ability: "", player: "", agent: "", patch: "", five: "" };

function problem({ problem: kind, title: what, fix, suggest }) {
  screen.replaceChildren(h("section", { class: "problem", role: "alert" },
    h("h2", {}, what ?? "Something went wrong."),
    fix && (suggest ? h("p", {}, fix) : h("pre", {}, fix)),
    suggest && h("button", { onclick: () => go({ ...CLEAR, map: suggest.map, side: suggest.side }) }, `Show ${title(suggest.map)} ${suggest.side}`),
    kind === "no rounds" && !suggest && h("button", { onclick: () => go({ ...CLEAR, ...START, us: "" }) }, "Back to the start")));
}

const option = (value, text, chosen) => h("option", { value, selected: chosen }, text);

/** The print sheet is for whoever is on screen. The other tabs are about the opponent, and Us is about us. */
function openTab(view) {
  const now = here(), us = view === "us" || (view === "print" && now.us) ? "1" : "";
  // A match to check against belongs to one team, so it does not cross over.
  return go({ view, us, tell: "", zone: "", ...(us !== now.us && { check: "" }) });
}

function fillChoices() {
  const now = here(), us = now.us === "1", focused = document.activeElement?.dataset.view;
  $("tabs").replaceChildren(...Object.entries(VIEWS).map(([id, words]) => h("button", {
    type: "button", "data-view": id, "aria-current": id === now.view ? "page" : null, onclick: () => openTab(id),
  }, words)));
  if (focused) $("tabs").querySelector(`[data-view="${focused}"]`).focus(); // the tabs were rebuilt under the keyboard
  $("team-label").hidden = us;
  $("team").replaceChildren(...state.all.teams.filter((t) => !t.us).map((t) => option(t.id, t.name, t.id === now.team)));
  const maps = team()?.maps ?? [];
  const held = document.activeElement?.dataset.map;
  const all = maps.some((m) => m.map === now.map) ? maps : [{ map: now.map, matches: 0 }, ...maps];
  $("maps").replaceChildren(...all.toSorted((a, b) => a.map.localeCompare(b.map)).map((m) => h("button", {
    type: "button", "data-map": m.map, "aria-pressed": String(m.map === now.map), title: plural(m.matches, "match", "matches"),
    "aria-label": `${title(m.map)}, ${plural(m.matches, "match", "matches")}`, onclick: () => go({ ...CLEAR, map: m.map }),
  }, title(m.map), h("small", {}, String(m.matches)))));
  if (held) $("maps").querySelector(`[data-map="${held}"]`)?.focus();
  for (const radio of document.getElementsByName("side")) radio.checked = radio.value === now.side;
  document.body.classList.toggle("us", us);
  document.body.dataset.view = now.view;
}

function fillMore() {
  const now = here(), { data } = state, more = [];
  const pick = (id, words, options) => h("label", {}, h("span", {}, words), " ",
    h("select", { id, onchange: (e) => go({ [id]: e.target.value, tell: "", zone: "", ...(["player", "agent"].includes(id) && { ability: "" }) }) }, options));
  if (data.matches && data.tells) {
    more.push(pick("check", "Check against", [
      option("", now.check ? "Newest (default)" : data.checked.matches > 1 ? `Newest ${data.checked.matches} matches` : "Newest match", !now.check),
      ...data.matches.toReversed().map((m) => option(m.id, `${m.date} vs ${m.opponent}`, m.id === now.check))]));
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
      h("div", { class: "agents", role: "group", "aria-label": "Agent" }, h("span", {}, "Agent"), agents.map((a) => h("button", {
        type: "button", id: `agent-${a.id.replace(/[^a-z]/g, "")}`, "aria-pressed": String(a.id === now.agent), title: `${a.name}, ${plural(a.rounds, "round")}`,
        "aria-label": `${a.name}, ${plural(a.rounds, "round")}`, onclick: () => go({ agent: a.id === now.agent ? "" : a.id, tell: "", zone: "", ability: "" }),
      }, face(a.name))), now.agent && !agents.some((a) => a.id === now.agent) && h("span", {}, "Chosen agent not on this map")));
    if (FILTERS.some((f) => now[f])) more.push(h("button", { type: "button", class: "clear", onclick: () => go({ player: "", agent: "", patch: "", five: "" }) }, "Clear filters"));
  }
  const was = document.activeElement?.id;
  $("more").replaceChildren(...more);
  if (was && $("more").querySelector(`#${was}`)) $(was).focus(); // the list was rebuilt under the keyboard
}

async function show() {
  const mine = ++asked;
  try {
    if (!state.all) {
      state.all = await get("/api/choices");
      document.title = state.all.app;
      $("app-name").textContent = state.all.app;
    }
    const now = here(), [question, also] = ASKS[now.view];
    fillChoices();
    const query = `/api/${question}?${new URLSearchParams([["team", team()?.id ?? now.team], ["map", now.map], ["side", now.side], ...also.map((k) => [k, now[k]])])}`;
    if (state.data?.query !== query) {
      screen.setAttribute("aria-busy", "true");
      const found = await get(query);
      if (mine !== asked) return; // a newer choice was made while this one loaded
      state.data = { ...found, query };
    }
    fillMore();
    PAGES[now.view].render();
  } catch (error) {
    if (mine !== asked) return;
    if (error instanceof Error) console.error(error);
    state.data = null;
    $("more").replaceChildren();
    problem(error);
  } finally {
    if (mine === asked) screen.setAttribute("aria-busy", "false");
  }
}
onChange(show);

$("team").addEventListener("change", (e) => {
  const maps = state.all.teams.find((t) => t.id === e.target.value).maps;
  const map = maps.some((m) => m.map === here().map) ? here().map : maps[0].map;
  go({ ...CLEAR, team: e.target.value, map });
});
for (const radio of document.getElementsByName("side")) {
  radio.addEventListener("change", () => go({ ...CLEAR, side: radio.value }));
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
  waiting = setTimeout(() => ready() && PAGES[here().view].render(), 120);
};
addEventListener("resize", redraw);
// The top bar can wrap, so the map takes whatever height is left.
new ResizeObserver(([bar]) => {
  document.documentElement.style.setProperty("--top", `${Math.ceil(bar.borderBoxSize[0].blockSize)}px`);
  redraw();
}).observe(document.querySelector("header"));
show();
