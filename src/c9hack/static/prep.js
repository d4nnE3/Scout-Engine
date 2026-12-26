// One opponent (or Cloud9): its habits, one habit in detail, and every round behind it.
import { box, chip, face, h, howTo, look, of, plural, points, rail, title, tone } from "./dom.js";
import { heatBox } from "./heat.js";
import { drawMap, smallMap } from "./map.js";
import { go, here, mapKit, namedFor, screen, state, team, teamName, tellPlace, toggleWhen, wentPlace, when, zoneName } from "./state.js";
import { boardOf } from "./whatif.js";

const WINDOWS = [
  ["setup", "Before the round"], ["start", "At round start"], ["0-20s", "0 to 20 s"], ["20-40s", "20 to 40 s"], ["40s+", "After 40 s"],
];
const HEAT = ["setup", "0-20s", "20-40s", "40s+"]; // the server's window numbers
let moved = null; // the habit just opened or closed, so keyboard focus can follow it
let focusAfter = null; // the part of the round just pressed, for the same reason

const openTell = (number) => { moved = number || here().tell; return go({ tell: String(number || "") }); };
export const adviceLabel = () => (team().us ? "Counter an opponent could use" : "Counter");
export const place = (tell) => (tell.zone ? `from ${tellPlace(tell)}` : "on any map");
export const name = (tell) => [tell.player && `${tell.player}:`, tell.agent, tell.action].filter(Boolean).join(" ");
export const setting = (tell) => `${title(place(tell))}, ${tell.when}${tell.needs ? `, ${tell.needs}` : ""}`;
const warning = ({ doubt, one_match }) => (doubt || one_match) && h("p", { class: "doubt" }, doubt ?? "Seen in one earlier match only");
const claim = (tell) => namedFor(tell, tell.claim);

function light(numbers) {
  for (const node of screen.querySelectorAll("[data-n]")) {
    node.classList.toggle("lit", node.dataset.n.split(" ").some((n) => numbers.includes(Number(n))));
  }
}
const lights = (tell) => ({
  "data-n": tell.number, onmouseenter: () => light([tell.number]), onmouseleave: () => light([]),
  onfocus: () => light([tell.number]), onblur: () => light([]),
});

export function render() {
  const open = state.data.tells.find((t) => String(t.number) === here().tell);
  const board = h("div", { class: "board" });
  const map = box(open ? "On the map" : `Where ${team().us ? "we" : "they"} cast from`, h("p", { class: "sub" }, open ? "This habit, up close." : "Shading is all the utility. The numbers are the habits."), board, timeline(open));
  screen.replaceChildren(h("div", { class: "page prep" }, open ? [h("div", { class: "beside" }, map, one(open)), more(open), rounds(open)] : [...overview(map), kills(), box("Where this comes from", coverage(), caution()), state.data.tells.length > 0 && reading()]));
  paint(board, open);
  // Moving to another habit replaces the page, so put the keyboard back where it was and the reader at the top.
  if (moved && open) { screen.querySelector(".one h2")?.focus({ preventScroll: true }); scrollTo(0, 0); }
  else if (moved) screen.querySelector(`button[data-n="${moved}"]`)?.focus();
  if (focusAfter) screen.querySelector(`[data-when="${focusAfter}"]`)?.focus({ preventScroll: true });
  moved = focusAfter = null;
}

const kills = () => heatBox({ apart: true, heat: state.data.heat, who: teamName(), scope: `${title(state.data.map)} ${here().side}, every match we have`,
  more: !team().us && h("button", { type: "button", class: "clear", id: "all-kills", onclick: () => go({ view: "opponents", open: "1", tab: "heat", half: here().side, tell: "", match: "" }) }, "See every kill") });

function paint(board, open) {
  const drawn = drawMap({
    board, ...mapKit(), starts: state.all.starts[state.data.map], data: state.data, open, when: when(), zoneName, tellPlace, wentPlace, onLight: light,
    onOpen: (number) => openTell(number),
  });
  const seen = open?.group === "weapon" ? "Seen at" : "Cast from";
  const early = open?.spots.filter((p) => !p[2]).length, late = open?.spots.filter((p) => p[2]).length;
  board.append(h("div", { class: "key" },
    drawn.casts > 0 && h("span", {}, h("i", { class: "heat-key low" }), h("i", { class: "heat-key" }),
      `Brightest: utility cast within 4.5 m in ${drawn.most}/${state.data.earlier.rounds} rounds`),
    early > 0 && h("span", {}, h("i"), `${seen}, earlier (${early})${drawn.stacked ? ", bigger means more" : ""}`),
    late > 0 && h("span", {}, h("i", { class: "later" }), `${seen}, newer (${late})`)));
  const nowhere = open ? !open.zone && !open.spots.length : state.data.tells.every((t) => !t.zone);
  if (nowhere) {
    board.querySelector(".key").append(h("span", { class: "no-place" }, open
      ? open.group === "weapon" ? "This habit is about who holds the weapon, so it has no place on the map."
        : `Not cast on ${title(state.data.map)} in our rounds. The rounds below show other maps.`
      : state.data.tells.length ? "None of these habits is tied to one place." : `No habits to show on ${title(state.data.map)}.`));
  }
}

function timeline(open) {
  return h("div", { class: "when", role: "group", "aria-label": "When in the round. Choose one to filter the heat." },
    WINDOWS.map(([id, label]) => {
      const number = HEAT.indexOf(id), mine = state.data.tells.filter((t) => t.window === id);
      if (number < 0 && !mine.length) return null;
      const casts = state.data.casts.filter((c) => c[2] === number).length;
      return h("button", {
        "data-when": id, class: mine.length > 2 ? "wide" : null, "aria-pressed": number >= 0 ? String(when() === number) : null, disabled: number < 0,
        onclick: () => { focusAfter = id; toggleWhen(number); },
      }, h("b", {}, label), h("small", {}, number < 0 ? "Weapons held" : state.data.casts.length > 0 && `${casts}/${state.data.casts.length} casts`),
        rail(number, mine.filter((t) => !open || t === open).map((t) => h("span", lights(t), chip(t)))));
    }));
}

const seenIn = ({ earlier }) => `${earlier.matches}/${plural(earlier.of_matches, "match", "matches")}`;
const result = (tell) => h("span", { class: `verdict ${tone(tell.verdict)}` }, tell.later.of ? title(tell.verdict) : "No newer rounds");
export const later = (tell) => (tell.later.matches === 1 ? `the ${tell.later.from} match` : `${tell.later.matches} matches since ${tell.later.from}`);

/** The map with every habit beside it, the one to plan for first at the top, so the numbers on the map can be read without scrolling. */
function overview(map) {
  const { tells, earlier } = state.data, first = tells.find((t) => t.first), rest = tells.filter((t) => t !== first), us = team().us;
  const group = (words, some) => some.length > 0 && [h("h3", { class: "group" }, words), ...some.map(row)];
  const by = (...verdicts) => rest.filter((t) => verdicts.includes(t.verdict));
  return [
    earlier.rounds === 0 ? thin() : !tells.length && box("No habit stands out here", h("p", {}, nothing())),
    !tells.length ? map : h("div", { class: "beside" }, map, box(us ? "How predictable are we?" : "Their habits",
      !first && h("p", { class: "sub" }, "None is sure enough to plan for first."),
      first && group(us ? "Most reliable" : "Plan for this first", [first]), group("Held up", by("held up")), group("Less often now", by("faded")), group("Do not count on yet", by("not tested yet", "thin evidence"))))];
}

/** What we can say about a team with no earlier match on this map. */
export function known() {
  const map = title(state.data.map), pooled = state.data.any_map;
  if (!(state.data.tells ?? state.data.habits).length) {
    return pooled.matches_elsewhere
      ? `only that we found no habit that stands out in ${plural(pooled.matches_elsewhere, "earlier match", "earlier matches")} on other maps.`
      : `nothing yet. We have no earlier match from ${teamName()} on another map.`;
  }
  return pooled.rounds_here ? `what ${teamName()} does across all maps, ${map} included (${plural(pooled.rounds_here, "round")}). Those habits are below.`
    : `what ${teamName()} does on other maps. Those habits are below.`;
}

function thin() {
  return h("div", { class: "know" }, h("h3", { class: "group" }, "Thin data"), points(
      ["We know", known()],
      ["We do not know", `where they set up on ${title(state.data.map)}.`],
      ["Why:", `we have no match here from before ${state.data.checked.from}.`]));
}

const FEW_ROUNDS = 30;
const nothing = () => `We found no habit that stands out in ${plural(state.data.earlier.rounds, "earlier round")} here.`
  + (state.data.earlier.rounds < FEW_ROUNDS ? " With so few rounds, there may be some we cannot see yet." : "");

export function coverage() {
  const { earlier, checked } = state.data;
  return points(
    earlier.rounds > 0 && ["Found in", `${plural(earlier.matches, "earlier match", "earlier matches")} on ${title(state.data.map)} (${plural(earlier.rounds, "round")}).`],
    earlier.rounds > 0 && ["Checked in", `${plural(checked.matches, "newer match", "newer matches")} (${plural(checked.rounds, "round")}, from ${checked.from}).`],
    (state.data.tells ?? state.data.habits).some((t) => t.any_map) && ["On any map", "means it counts their matches on every map."]);
}

function caution() {
  const league = state.all.league;
  return state.data.tells.length > 0 && h("p", { class: "caution" }, h("b", {}, "A lead, not a promise."), league && ` Across the league, ${league.held_up}/${league.tested} listed habits held up.`);
}

const reading = () => howTo(
  ["Big count:", "rounds where they did it, in older matches."],
  ["Repeated later:", "the same count in their newest matches."],
  ["Held up:", "kept at least 7/10 of its earlier rate, and beat other teams."],
  ["Faded:", "we could test it, and it did not hold up."]);

/** Whether it happened again in the newer matches, the thing a coach most needs to know. */
const repeated = (tell) => h("p", { class: "again" }, tell.later.of ? ["Repeated later: ", h("b", {}, of(tell.later)), " "] : "", result(tell));

function row(tell) {
  return h("button", { class: `tell ${look(tell)}`, ...lights(tell), onclick: () => openTell(tell.number) },
    chip(tell), face(tell.agent),
    h("div", {}, h("h3", {}, name(tell)), h("p", {}, setting(tell)), repeated(tell), warning(tell)),
    h("div", { class: "result" }, h("span", { class: "big" }, of(tell.earlier)), h("p", {}, tell.basis)),
    tell.first && h("div", { class: "advice" }, h("b", {}, `${adviceLabel()}: `), namedFor(tell, tell.counter)));
}

/** One habit: what it is, whether it held up, and what to do about it. */
function one(tell) {
  const step = (by) => state.data.tells[(state.data.tells.indexOf(tell) + by + state.data.tells.length) % state.data.tells.length].number;
  const boxes = (part) => h("div", { class: "boxes", "aria-hidden": "true" },
    tell.evidence.filter((r) => r.part === part).map((r) => h("i", { class: r.did ? "did" : null })));
  const half = (label, count, part, words, verdict) => h("div", { class: "half" },
    h("p", { class: "label" }, label), h("span", { class: "big" }, of(count)),
    h("p", { class: "muted" }, words), verdict, boxes(part));
  return h("section", { class: "panel box one", "aria-label": `Habit ${tell.number}` },
    h("nav", { class: "steps", "aria-label": "Habits" },
      h("button", { class: "back", onclick: () => openTell("") }, "All habits"),
      h("button", { onclick: () => openTell(step(-1)), "aria-label": "Previous habit" }, "←"),
      state.data.tells.map((t) => h("button", {
        class: "step", "aria-current": t === tell ? "true" : null, "aria-label": `Habit ${t.number}, ${name(t)}`,
        onclick: () => openTell(t.number),
      }, chip(t))),
      h("button", { onclick: () => openTell(step(1)), "aria-label": "Next habit" }, "→")),
    h("div", { class: "claim" }, face(tell.agent), h("h2", { tabindex: -1 }, claim(tell))),
    h("div", { class: "halves" },
      half("Earlier", tell.earlier, "earlier", `${tell.basis}, seen in ${seenIn(tell)}`),
      half(`In ${later(tell)}`, tell.later, "later", tell.basis, result(tell))),
    h("div", { class: "advice-box" }, h("p", { class: "label" }, adviceLabel()), h("p", { class: "advice" }, namedFor(tell, tell.counter)),
      tell.piece && !team().us && h("button", { type: "button", class: "clear", id: "try-it", onclick: () => go({ view: "whatif", tell: "", zone: "", ability: "", board: boardOf(tell.piece), when: tell.piece.part ? String(tell.piece.part) : "" }) }, "Try this in What If?")));
}

function more(tell) {
  const [patches, ...care] = tell.notes;
  return box("Good to know", points(
    ["Other teams", `do this in ${of(tell.others)} ${tell.basis.replace(/ on /, " with ")}.`],
    tell.same_spot && ["Same spot:", `${of(tell.same_spot)} newer rounds were within 2 m of an earlier one.`],
    ["Still lost:", `${teamName()} did this and lost the round ${of(tell.lost)} times. That does not show why.`]),
  h("ul", { class: "notes" }, care.map((n) => h("li", { class: "care" }, title(n))), h("li", {}, title(patches))));
}

function rounds(tell) {
  const matches = [...Map.groupBy(tell.evidence, (r) => `${r.match} ${r.map}`).values()].reverse();
  const tile = (r) => h("div", { class: r.did ? "tile" : "tile not" },
    smallMap(r.map, state.all.pictures[r.map], state.all.shapes[r.map], r.spots),
    h("p", {}, h("b", {}, `Round ${r.round}`), h("span", {}, r.won ? "Won" : "Lost")),
    h("p", { class: "muted" }, r.did ? "Did it" : "Did not"));
  return box("Every round behind the count",
    points(["Rounds:", `every one where ${teamName()} could have done it, newest match first.`], ["Dots:", `where it was ${tell.group === "weapon" ? "seen" : "cast from"}.`]),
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

export function keys(e) {
  const tells = state.data.tells, open = tells.findIndex((t) => String(t.number) === here().tell);
  if (open < 0) return;
  if (e.key === "Escape") openTell("");
  const by = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
  if (by) openTell(tells[(open + by + tells.length) % tells.length].number);
}
