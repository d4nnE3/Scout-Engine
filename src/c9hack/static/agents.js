// How teams play one agent on one map and side. Every team in the league counts, and no player is named.
import { box, face, h, howTo, plural, rail, title } from "./dom.js";
import { drawMap, drawPlan } from "./map.js";
import { CLEAR, go, here, mapKit, screen, state, when, zoneName } from "./state.js";
import { ourBoard } from "./whatif.js";

const WINDOWS = ["Before", "0 to 20 s", "20 to 40 s", "After 40 s"];
let focusAfter = null; // what was just pressed, so the keyboard stays there after a redraw
const press = (mark, act) => () => { focusAfter = mark; act(); };

const open = () => state.data.plans[Number(here().plan || 1) - 1] ?? state.data.plans[0];
/** The part of the round on the map: the one chosen, or the first in which the plan has a step. */
const part = (plan) => when() ?? plan.steps[0]?.part ?? 0;

export function render() {
  const { data } = state, plan = open();
  if (!plan) return screen.replaceChildren(h("div", { class: "page agents-page" }, box("Plans", h("p", {}, nothing(data))), notes()));
  const board = h("div", { class: "board" }), now = part(plan), later = plan.later.find((l) => l.part === now);
  screen.replaceChildren(h("div", { class: "page agents-page" }, h("div", { class: "beside" },
    box("Map", h("p", { class: "sub" }, `Plan ${number(plan)}, starting at ${zoneName(plan.zone)}${later ? `. Seen most at ${zoneName(later.zone)}` : ""}`), board, timeline(now)),
    box("Plans", h("p", { class: "with-face" }, face(data.hero.name), h("span", {}, h("b", {}, data.hero.name), `. Won ${data.won}/${data.rounds} rounds here, ${plural(data.teams, "team")}.${ours() && !data.us ? " We have not played this agent here." : ""}`)),
      h("p", { class: "sub" }, "Most used first. Past wins did not last."), data.plans.map(card))), notes()));
  draw(board, plan, now, later);
  if (focusAfter) screen.querySelector(`[data-mark="${focusAfter}"]`)?.focus({ preventScroll: true });
  focusAfter = null;
}

const ours = () => state.all.teams.some((t) => t.us);
const number = (plan) => state.data.plans.indexOf(plan) + 1;
const nothing = ({ hero, agents, rounds, teams }) => (!agents.length ? "No agent has enough rounds here: 20, from 2 teams." : !hero.id ? "This agent has no rounds here. Pick one above."
  : !agents.some((a) => a.id === hero.id) ? `${hero.name} has ${plural(rounds, "round")} here, from ${plural(teams, "team")}. A page needs 20 rounds from 2 teams. Pick another agent above.` : `No starting place here was used in 5 rounds by 2 teams. ${hero.name} has ${plural(rounds, "round")}.`);

/** One part of the round. After the first 20 seconds the agent has moved, so its start is faint and named. */
function draw(board, plan, now, later) {
  const kit = mapKit(), { hero } = state.data, steps = plan.steps.filter((s) => s.part === now), me = { agent: hero.name, number: number(plan) };
  drawMap({ board, ...kit, starts: state.all.starts[state.data.map], when: null, zoneName, data: { casts: [], tells: [], earlier: { rounds: 0 } }, onOpen: () => {}, onLight: () => {} });
  drawPlan(board, {
    casts: plan.casts.filter((c) => c[2] === now).map((c) => ({ spot: c, second: plan.steps[c[4]] !== steps[0] })),
    stands: now < 2 ? [{ ...me, spot: plan.at }] : [later && { ...me, spot: kit.shape.zones[later.zone].at }, { ...me, spot: plan.at, words: "Start" }].filter(Boolean),
    label: `Map of plan ${number(plan)} for ${hero.name}, ${WINDOWS[now].toLowerCase()}. The list beside it has every count.`,
  });
  board.append(h("div", { class: "key" }, steps.map((s, i) => h("span", {}, h("i", { class: `pair-key ${"ab"[i]}` }), `${s.ability}, cast from`)),
    !steps.length && h("span", {}, "No usual ability in this part."), now > 1 && !later && h("span", {}, "No usual place in this part.")));
}

const timeline = (now) => h("div", { class: "when", role: "group", "aria-label": "Part of the round on the map" }, WINDOWS.map((words, n) => h("button", {
  type: "button", "data-mark": `when-${n}`, "aria-pressed": String(n === now), onclick: press(`when-${n}`, () => go({ when: String(n) }, true)),
}, h("b", {}, words), rail(n))));

function card(plan) {
  const n = number(plan), on = plan === open(), { data } = state, now = part(plan);
  const head = h("button", { type: "button", class: "agent-plan", "data-mark": `plan-${n}`, "aria-expanded": String(on), onclick: press(`plan-${n}`, () => go({ plan: String(n), when: "" }, true)) },
    h("span", { class: "chip first" }, String(n)), h("b", {}, zoneName(plan.zone)), h("span", { class: "count" }, `${plan.rounds}/${data.rounds}`),
    h("span", { class: "bar", "aria-hidden": "true" }, h("i", { style: `width:${(100 * plan.rounds) / data.rounds}%` })), h("small", {}, `Rounds that start here, ${plan.teams}/${data.teams} teams`));
  return h("section", { class: on ? "plan-card on" : "plan-card" }, head, on && h("div", { class: "plan-steps" },
    WINDOWS.map((words, i) => {
      const steps = plan.steps.filter((s) => s.part === i), later = plan.later.find((l) => l.part === i);
      return (steps.length || later) && h("div", { class: i === now ? "plan-part now" : "plan-part" }, h("h3", {}, words), h("ul", {},
        steps.map((s) => h("li", {}, h("span", {}, s.ability, s.zone ? h("small", {}, `Most often from ${zoneName(s.zone)}, ${s.from}/${s.rounds}`) : null), h("b", {}, `${s.rounds}/${s.of}`))),
        later && h("li", {}, h("span", {}, `Seen at ${zoneName(later.zone)}`), h("b", {}, `${later.rounds}/${later.of}`))));
    }),
    !plan.steps.length && !plan.later.length && h("p", { class: "muted" }, "Nothing after the start is common enough to show."),
    h("p", { class: "plan-foot" }, h("span", {}, `Won ${plan.won}/${plan.rounds}`), ours() && data.us > 0 && h("span", {}, `Us ${plan.us}/${data.us}`),
      h("button", { type: "button", class: "clear", id: "try-plan", onclick: () => tryIt(plan) }, "Try in What If?"))));
}

/** On What If the side is the opponent's, so ours is the other one. */
const tryIt = (plan) => go({ ...CLEAR, view: "whatif", us: "", side: here().side === "attack" ? "defense" : "attack", board: ourBoard({ agent: state.data.hero.id, zone: plan.zone, at: plan.at }) });

const notes = () => howTo(["Plan:", "a place the agent starts from, used in 5 rounds or more by 2 teams or more. Every team in this league counts, ours too."],
  ["Steps:", "abilities cast in at least 1 in 5 of those rounds that got that far. “Seen at” is out of rounds in which the agent was still alive."],
  ["Order:", "by how often teams use it. In older matches, the starts that had won most went on to win about as often as normal."],
  ["Map:", "marks show where an ability was cast from. We do not know where it landed, or the route the agent took."]);
