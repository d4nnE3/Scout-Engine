import { chip, h, of, plural, title, tone } from "./dom.js";
import { drawMap, smallMap } from "./map.js";

const $ = (id) => document.getElementById(id);
const screen = $("screen");
const WINDOWS = [
  ["setup", "Before the round"], ["start", "At round start"], ["0-20s", "0 to 20 s"], ["20-40s", "20 to 40 s"], ["40s+", "After 40 s"],
];
const HEAT = ["setup", "0-20s", "20-40s", "40s+"]; // the server's window numbers
const START = { team: "52324", map: "haven", side: "defense", check: "", tell: "" };

let all, data, asked = 0;
let moved = null; // the habit just opened or closed, so keyboard focus can follow it
let focusAfter = null; // the part of the round just pressed, for the same reason
let when = null; // which part of the round the heat shows

// The address holds every choice, so a view can be shared or reloaded.
const here = () => ({ ...START, check: "", ...Object.fromEntries(new URLSearchParams(location.search)) });
function go(change, replace = false) {
  const next = { ...here(), ...change };
  if ("tell" in change && Object.keys(change).length === 1) moved = change.tell || here().tell;
  const query = new URLSearchParams(Object.entries(next).filter(([, value]) => value));
  history[replace ? "replaceState" : "pushState"](null, "", `?${query}`);
  return show();
}

const team = () => all.teams.find((t) => t.id === here().team);
const teamName = () => team()?.name ?? "This team";
const zoneName = (n) => all.names[data?.map]?.[n] ?? `Zone ${n}`;
const adviceLabel = () => (team().us ? "Suggestion an opponent could use" : "Suggestion");
const place = (tell) => (tell.zone ? `from ${zoneName(tell.zone)}` : "on any map");
const name = (tell) => [tell.player && `${tell.player}:`, tell.agent, tell.action].filter(Boolean).join(" ");
const setting = (tell) => `${title(place(tell))}, ${tell.when}${tell.needs ? `, ${tell.needs}` : ""}`;
const warning = ({ doubt, one_match }) => (doubt || one_match) && h("p", { class: "doubt" }, doubt ?? "Seen in one earlier match only");
const claim = (tell) => (tell.zone ? tell.claim.replace(`zone ${tell.zone}`, zoneName(tell.zone)) : tell.claim);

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

function problem({ title: what, fix, suggest }) {
  screen.replaceChildren(h("section", { class: "problem", role: "alert" },
    h("h2", {}, what ?? "Something went wrong."),
    fix && (suggest ? h("p", {}, fix) : h("pre", {}, fix)),
    suggest && h("button", { onclick: () => go({ ...suggest, check: "", tell: "" }) }, `Show ${title(suggest.map)} ${suggest.side}`)));
}

function fillChoices() {
  const now = here();
  const option = (value, text, chosen) => h("option", { value, selected: chosen }, text);
  const teams = (us) => all.teams.filter((t) => t.us === us).map((t) => option(t.id, t.name, t.id === now.team));
  $("team").replaceChildren(h("optgroup", { label: "Opponents" }, teams(false)), h("optgroup", { label: "Us" }, teams(true)));
  const maps = team()?.maps ?? [];
  const known = maps.some((m) => m.map === now.map);
  $("map").replaceChildren(
    !known && option(now.map, `${title(now.map)}, no matches`, true),
    ...maps.map((m) => option(m.map, `${title(m.map)}, ${plural(m.matches, "match", "matches")}`, m.map === now.map)));
  for (const radio of document.getElementsByName("side")) radio.checked = radio.value === now.side;
  document.body.classList.toggle("us", team()?.us ?? false);
}

function fillChecks() {
  const now = here();
  $("check").replaceChildren(
    h("option", { value: "", selected: !now.check }, !now.check && data.checked.matches > 1 ? `Newest ${data.checked.matches} matches` : "Newest match"),
    ...data.matches.toReversed().map((m) =>
      h("option", { value: m.id, selected: m.id === now.check }, `${m.date} vs ${m.opponent}`)));
}

async function show() {
  const now = here(), mine = ++asked;
  try {
    if (!all) {
      all = await get("/api/choices");
      document.title = all.app;
      $("app-name").textContent = all.app;
    }
    fillChoices();
    const query = new URLSearchParams({ team: now.team, map: now.map, side: now.side, check: now.check });
    if (data?.query !== `${query}`) {
      screen.setAttribute("aria-busy", "true");
      const found = await get(`/api/prep?${query}`);
      if (mine !== asked) return; // a newer choice was made while this one loaded
      data = { ...found, query: `${query}` };
      when = null;
    }
    fillChecks();
    render();
  } catch (error) {
    if (mine !== asked) return;
    if (error instanceof Error) console.error(error);
    data = null;
    problem(error);
  } finally {
    if (mine === asked) screen.setAttribute("aria-busy", "false");
  }
}

function light(numbers) {
  for (const node of screen.querySelectorAll("[data-n]")) {
    node.classList.toggle("lit", node.dataset.n.split(" ").some((n) => numbers.includes(Number(n))));
  }
}
const lights = (tell) => ({
  "data-n": tell.number, onmouseenter: () => light([tell.number]), onmouseleave: () => light([]),
  onfocus: () => light([tell.number]), onblur: () => light([]),
});

function render() {
  const open = data.tells.find((t) => String(t.number) === here().tell);
  const board = h("div", { class: "board" });
  const left = h("div", { class: "left" }, board, timeline(open));
  const panel = open ? onePanel(open) : overview();
  screen.replaceChildren(h("div", { class: "stage" }, left, panel), ...(open ? [rounds(open)] : []));
  paint(board, open);
  // Moving to another habit replaces the panel, so put the keyboard back where it was.
  if (moved) (open ? screen.querySelector(".one h2") : screen.querySelector(`button[data-n="${moved}"]`))?.focus({ preventScroll: true });
  if (focusAfter) screen.querySelector(`[data-when="${focusAfter}"]`)?.focus({ preventScroll: true });
  moved = focusAfter = null;
}

function paint(board, open) {
  const shape = all.shapes[data.map];
  const drawn = drawMap({
    board, shape, starts: all.starts[data.map], data, open, when, zoneName, onLight: light,
    onOpen: (number) => go({ tell: String(number) }),
  });
  const seen = open?.group === "weapon" ? "Seen at" : "Cast from";
  const early = open?.spots.filter((p) => !p[2]).length, late = open?.spots.filter((p) => p[2]).length;
  board.append(h("div", { class: "key" },
    drawn.casts > 0 && h("span", {}, h("i", { class: "heat-key low" }), h("i", { class: "heat-key" }),
      `All utility, cast from here in up to ${drawn.most}/${data.earlier.rounds} rounds`),
    early > 0 && h("span", {}, h("i"), `${seen}, earlier (${early})${drawn.stacked ? ", bigger means more" : ""}`),
    late > 0 && h("span", {}, h("i", { class: "later" }), `${seen}, newer (${late})`)));
  const nowhere = open ? !open.zone && !open.spots.length : data.tells.every((t) => !t.zone);
  if (nowhere) {
    board.querySelector(".key").append(h("span", { class: "no-place" }, open
      ? open.group === "weapon" ? "This habit is about who holds the weapon, so it has no place on the map."
        : `Not cast on ${title(data.map)} in our rounds. The rounds below show other maps.`
      : data.tells.length ? "None of these habits is tied to one place." : `No habits to show on ${title(data.map)}.`));
  }
}

function timeline(open) {
  return h("div", { class: "when", role: "group", "aria-label": "When in the round. Choose one to filter the heat." },
    WINDOWS.map(([id, label]) => {
      const number = HEAT.indexOf(id), here = data.tells.filter((t) => t.window === id);
      if (number < 0 && !here.length) return null;
      const casts = data.casts.filter((c) => c[2] === number).length;
      return h("button", {
        "data-when": id, class: here.length > 2 ? "wide" : null, "aria-pressed": number >= 0 ? String(when === number) : null, disabled: number < 0,
        onclick: () => { when = when === number ? null : number; focusAfter = id; render(); },
      }, h("b", {}, label), here.filter((t) => !open || t === open).map((t) => h("span", lights(t), chip(t))),
        h("small", {}, number < 0 ? "Weapons held" : data.casts.length > 0 && `${casts}/${data.casts.length} casts`));
    }));
}

const seenIn = ({ earlier }) => `${earlier.matches}/${plural(earlier.of_matches, "match", "matches")}`;
const result = (tell) => h("span", { class: `verdict ${tone(tell.verdict)}` }, tell.later.of ? title(tell.verdict) : "No newer rounds");
const later = (tell) => (tell.later.matches === 1 ? `the ${tell.later.from} match` : `${tell.later.matches} matches since ${tell.later.from}`);

function overview() {
  const first = data.tells.find((t) => t.first);
  const rest = data.tells.filter((t) => t !== first);
  const group = (words, tells) => tells.length > 0 && [h("h2", { class: "group" }, words), ...tells.map(row)];
  const by = (...verdicts) => rest.filter((t) => verdicts.includes(t.verdict));
  return h("section", { class: "side list", "aria-label": "Habits" }, h("div", { class: "scroll", tabindex: -1 },
    data.earlier.rounds === 0 && thin(),
    first && [h("h2", { class: "group" }, team().us ? "Most reliable unusual habit" : "Plan for first"), top(first)],
    group(first ? "Also held up" : "Held up", by("held up")),
    group("Less often now", by("faded")),
    group("Do not count on yet", by("not tested yet", "thin evidence")),
    !data.tells.length && data.earlier.rounds > 0 && h("p", {}, nothing()),
    h("div", { class: "foot" }, coverage())), data.tells.length > 0 && caution());
}

function thin() {
  const map = title(data.map), pooled = data.any_map;
  const known = !data.tells.length
    ? pooled.matches_elsewhere
      ? `only that we found no habit that stands out in ${plural(pooled.matches_elsewhere, "earlier match", "earlier matches")} on other maps.`
      : `nothing yet. We have no earlier match from ${teamName()} on another map.`
    : pooled.rounds_here ? `what ${teamName()} does across all maps, ${map} included (${plural(pooled.rounds_here, "round")}). Those habits are below.`
      : `what ${teamName()} does on other maps. Those habits are below.`;
  return h("div", { class: "know" },
    h("p", {}, h("b", {}, "We know: "), known),
    h("p", {}, h("b", {}, "We do not know: "), `where they set up on ${map}. To find that we need a match here from before ${data.checked.from}, and we have none.`));
}

const FEW_ROUNDS = 30;
const nothing = () => `We found no habit that stands out in ${plural(data.earlier.rounds, "earlier round")} here.`
  + (data.earlier.rounds < FEW_ROUNDS ? " With so few rounds, there may be some we cannot see yet." : "");

function coverage() {
  const { earlier, checked } = data;
  return [
    earlier.rounds > 0 && h("p", {}, `${title(data.map)} habits come from ${plural(earlier.matches, "earlier match", "earlier matches")} (${plural(earlier.rounds, "round")}), `
      + `checked in ${plural(checked.matches, "newer match", "newer matches")} (${plural(checked.rounds, "round")}, from ${checked.from}).`),
    data.tells.some((t) => t.any_map) && h("p", {}, 'Habits marked "on any map" count their matches on every map.'),
  ];
}

// Always in view, because it is the most important thing to know about the list.
function caution() {
  const league = all.league;
  return h("footer", { class: "caution" }, h("p", {}, "Held up: kept at least 7/10 of its earlier rate, and beat other teams."),
    league && h("p", {}, `Across the league, ${league.held_up}/${league.tested} did. Treat each as a lead, not a promise.`));
}

function counts(tell) {
  return h("div", { class: "counts" },
    h("div", {}, h("span", { class: "big" }, of(tell.later)), h("p", { class: `verdict ${tone(tell.verdict)}` }, title(tell.verdict)), h("p", {}, `${tell.basis}, in ${later(tell)}`)),
    h("div", {}, h("span", { class: "big" }, of(tell.earlier)), h("p", { class: "label" }, "Earlier"), h("p", {}, `${tell.basis}, seen in ${seenIn(tell)}`)));
}

function top(tell) {
  return h("button", { class: "tell first", ...lights(tell), onclick: () => go({ tell: String(tell.number) }) },
    chip(tell), h("div", {}, h("h3", {}, name(tell)), h("p", {}, setting(tell)), warning(tell)), h("span"),
    counts(tell),
    h("div", { class: "advice" }, h("span", { class: "label" }, adviceLabel()), h("br"), tell.counter));
}

function row(tell) {
  return h("button", { class: "tell", ...lights(tell), onclick: () => go({ tell: String(tell.number) }) },
    chip(tell),
    h("div", {}, h("h3", {}, name(tell)), h("p", {}, setting(tell)), warning(tell)),
    h("div", { class: "result" },
      h("p", {}, result(tell), tell.later.of > 0 && h("span", { class: "big" }, of(tell.later))),
      h("p", {}, `was ${of(tell.earlier)}`), h("p", {}, tell.basis)));
}

function onePanel(tell) {
  const step = (by) => data.tells[(data.tells.indexOf(tell) + by + data.tells.length) % data.tells.length].number;
  const boxes = (part) => h("div", { class: "boxes", "aria-hidden": "true" },
    tell.evidence.filter((r) => r.part === part).map((r) => h("i", { class: r.did ? "did" : null })));
  const half = (label, count, part, words, verdict) => h("div", { class: "half" },
    h("p", { class: "label" }, label), h("span", { class: "big" }, of(count)),
    h("p", { class: "muted" }, words), verdict, boxes(part));
  const [patches, ...care] = tell.notes;
  return h("section", { class: "side one", "aria-label": `Habit ${tell.number}` },
    h("nav", { class: "steps", "aria-label": "Habits" },
      h("button", { class: "back", onclick: () => go({ tell: "" }) }, "All habits"),
      h("button", { onclick: () => go({ tell: String(step(-1)) }), "aria-label": "Previous habit" }, "←"),
      data.tells.map((t) => h("button", {
        class: "step", "aria-current": t === tell ? "true" : null, "aria-label": `Habit ${t.number}, ${name(t)}`,
        onclick: () => go({ tell: String(t.number) }),
      }, chip(t))),
      h("button", { onclick: () => go({ tell: String(step(1)) }), "aria-label": "Next habit" }, "→")),
    h("h2", { tabindex: -1 }, claim(tell)),
    h("div", { class: "halves" },
      half("Earlier", tell.earlier, "earlier", `${tell.basis}, seen in ${seenIn(tell)}`),
      half(`In ${later(tell)}`, tell.later, "later", tell.basis, result(tell))),
    tell.same_spot && h("p", {}, "Newer rounds within 2 m of an earlier spot: ", h("b", {}, of(tell.same_spot)), "."),
    h("p", {}, "Other teams do this in ", h("b", {}, of(tell.others)), ` ${tell.basis.replace(/ on /, " with ")}.`),
    h("div", { class: "advice-box" },
      h("p", { class: "label" }, adviceLabel()), h("p", {}, tell.counter),
      h("p", { class: "muted" }, `${teamName()} did this and still lost the round ${tell.lost.rounds}/${tell.lost.of} times. That does not show why they lost.`)),
    h("ul", { class: "notes" }, care.map((n) => h("li", { class: "care" }, title(n))), h("li", {}, title(patches))),
    h("p", { class: "foot" }, "Scroll down for every round. Arrow keys change habit."));
}

function rounds(tell) {
  const matches = [...Map.groupBy(tell.evidence, (r) => `${r.match} ${r.map}`).values()].reverse();
  const tile = (r) => h("div", { class: r.did ? "tile" : "tile not" },
    smallMap(all.shapes[r.map], r.spots),
    h("p", {}, h("b", {}, `Round ${r.round}`), h("span", {}, r.won ? "Won" : "Lost")),
    h("p", { class: "muted" }, r.did ? "Did it" : "Did not"));
  return h("section", { class: "rounds" },
    h("h2", {}, "Every round behind the count"),
    h("p", { class: "muted" }, `${teamName()}'s rounds where it could have happened, newest match first. Dots show where it was ${tell.group === "weapon" ? "seen" : "cast from"}.`),
    matches.map((list, i) => {
      const { date, opponent, map, part } = list[0], did = list.filter((r) => r.did).length;
      const more = h("details", { class: "match", open: i < 1 },
        h("summary", {}, h("b", {}, `${did}/${list.length} rounds`), `${date} vs ${opponent}, ${title(map)}`,
          h("span", { class: "muted" }, part === "later" ? "used to check" : "used to find it")));
      const draw = () => more.open && !more.querySelector(".tiles") && more.append(h("div", { class: "tiles" }, list.map(tile)));
      more.addEventListener("toggle", draw);
      draw();
      return more;
    }));
}

$("team").addEventListener("change", (e) => {
  const maps = all.teams.find((t) => t.id === e.target.value).maps;
  const map = maps.some((m) => m.map === here().map) ? here().map : maps[0].map;
  go({ team: e.target.value, map, check: "", tell: "" });
});
$("map").addEventListener("change", (e) => go({ map: e.target.value, check: "", tell: "" }));
$("check").addEventListener("change", (e) => go({ check: e.target.value, tell: "" }));
for (const radio of document.getElementsByName("side")) {
  radio.addEventListener("change", () => go({ side: radio.value, check: "", tell: "" }));
}
$("choice").addEventListener("submit", (e) => e.preventDefault());
addEventListener("popstate", show);
addEventListener("keydown", (e) => {
  const open = data?.tells.findIndex((t) => String(t.number) === here().tell);
  if (!data || open < 0 || e.altKey || e.ctrlKey || e.metaKey || e.target.closest?.("select, input")) return;
  if (e.key === "Escape") go({ tell: "" });
  const by = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
  if (by) go({ tell: String(data.tells[(open + by + data.tells.length) % data.tells.length].number) });
});
let waiting;
addEventListener("resize", () => {
  clearTimeout(waiting);
  waiting = setTimeout(() => data && render(), 120);
});
show();
