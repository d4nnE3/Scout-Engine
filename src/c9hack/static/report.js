// The Coaching Report: what happened, what it could mean, and what to try. Ours is always there; the AI's is asked for with a button.
import { box, h, points, s } from "./dom.js";
import { sheetMap } from "./map.js";
import { coverage, known } from "./prep.js";
import { here, league, mapName, screen, state, team, teamName, tellPlace } from "./state.js";

const SECTIONS = {
  evidence: ["What we saw", "Counted in past rounds."],
  insight: ["What it may mean", "Our reading, not a fact."],
  recommendation: ["What to try", "For practice, then for the match."],
};
const VERDICT = { "held up": ["held", "Held up"], faded: ["faded", "Less often now"] };
const answers = new Map(); // question -> the AI's answer, or "waiting", kept until the page is reloaded
let toStatus = false; // whether the keyboard goes to the AI box's status line after the next redraw

const sum = (counted) => h("mark", { title: `${counted.about}: ${counted.count} ${counted.basis}`.trim() }, counted.count);
const text = (parts) => parts.map((p) => (typeof p === "string" ? p : [sum(p), p.basis && ` ${p.basis}`]));
const chips = (verdicts) => [...new Map(verdicts.map((v) => VERDICT[v] ?? ["unsure", "Not tested yet"])).entries()].map(([tone, words]) => h("span", { class: `verdict ${tone}` }, words));

function item(b, name) {
  return h("li", {},
    h("h3", {}, b.label, " ", chips(b.verdicts)),
    h("p", {}, text(b.parts)),
    (name === "recommendation" || b.parts.every((p) => typeof p === "string")) && h("p", { class: "rests" }, "Rests on ", rests(b.rests_on)));
}

/** Each habit or total once, with its counts after it. */
const rests = (used) => [...Map.groupBy(used, (r) => r.about)].map(([about, counts], i) => [i > 0 && "; ", `${about}: `,
  counts.map((r, n) => [n > 0 && ", ", h("b", {}, r.count), ` ${n > 0 && r.basis === counts[0].basis ? "" : `${r.basis} `}${r.says}`])]);

async function write() {
  const { query } = state.data;
  const redraw = () => { if (state.data?.query === query && here().view === "report") render(); };
  answers.set(query, "waiting");
  toStatus = true;
  redraw();
  let found;
  try {
    const answer = await fetch(query, { method: "POST" });
    found = await answer.json();
    if (!answer.ok) found = { sections: null, why: found.title };
  } catch {
    found = { sections: null, why: "The app did not answer. Is it still running?" };
  }
  answers.set(query, found);
  toStatus = document.activeElement === document.body || document.activeElement?.id === "ai-says";
  redraw();
}

const showOurs = () => { answers.delete(state.data.query); toStatus = true; render(); };
/** A coach's clipboard with a play on it: an X, an O and the way between them. */
const clipboard = () => s("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" },
  s("path", { d: "M9 4.5H6.5A1.5 1.5 0 0 0 5 6v14a1.5 1.5 0 0 0 1.5 1.5h11A1.5 1.5 0 0 0 19 20V6a1.5 1.5 0 0 0-1.5-1.5H15" }), s("rect", { x: 9, y: 2.5, width: 6, height: 4, rx: 1 }),
  s("path", { d: "M8 15.5l3 3M11 15.5l-3 3" }), s("circle", { cx: 14.8, cy: 10.8, r: 1.7 }), s("path", { d: "M9.5 13c0-1.6.8-2.2 2.4-2.2" }));

/** The button that asks the AI for the three sections under it. */
function aiBox(answer) {
  const waiting = answer === "waiting", written = answer?.sections;
  const says = waiting ? "This can take a minute or two. The report below is ours until it is ready."
    : written ? [h("b", {}, "Written by AI."), " The app filled in every count and checked that each point names its evidence."]
    : answer ? [h("b", {}, "No AI report."), ` ${answer.why} The report below is ours.`]
    : "Claude rewrites the three sections below. Only counts are sent, with no team or player names.";
  return h("section", { class: "panel ai-box", "aria-label": "AI Coaching Report" },
    h("header", {}, h("span", { class: "ai-icon" }, clipboard()), h("div", {}, h("h2", {}, "AI Coaching Report"), h("p", {}, "Generate insights for ", h("b", {}, mapName())))),
    h("div", { class: "ai-ask" },
      h("button", { type: "button", id: "ai-write", disabled: waiting, onclick: write }, waiting && h("i", { class: "spinner", "aria-hidden": "true" }),
        waiting ? `Generating report for ${mapName()}…` : answer ? "Generate again" : "Generate report"),
      written && h("button", { type: "button", id: "ai-ours", onclick: showOurs }, "Show ours")),
    h("p", { id: "ai-says", role: "status", tabindex: -1 }, says));
}

/** Everything that leaves this computer, word for word. It stays open while the page is redrawn. */
let reading = false;
function sending(answer) {
  const { ai } = state.data, sent = answer?.sent, { messages, instructions, settings } = sent ?? ai.sends;
  return h("details", { class: "panel how-to sent", open: reading, ontoggle: (e) => { reading = e.target.open; } }, h("summary", { class: "lively" }, sent ? "What was sent to the AI" : "What the AI button sends"),
    points(["Not in it:", "team names, player names, dates, positions or single rounds."], ["Goes to:", `Anthropic, for the model ${ai.model}. Each press is billed to your account there.`]),
    messages.map((m, i) => [h("h3", {}, messages.length > 1 ? `Evidence, try ${i + 1}` : "Evidence"), h("pre", { tabindex: 0 }, m)]),
    h("h3", {}, "Instructions"), h("pre", { tabindex: 0 }, instructions), h("h3", {}, "Settings"), h("pre", { tabindex: 0 }, settings));
}

export function render() {
  const { data } = state, answer = answers.get(data.query), byAI = Boolean(answer?.sections), sections = answer?.sections ?? data.sections, us = team().us;
  const side = here().side === "attack" ? "attack" : "defend", all = state.all.league;
  const used = new Set(sections.flatMap((s) => s.bullets.flatMap((b) => b.habits))), placed = data.habits.filter((t) => used.has(t.number) && t.zone);
  screen.replaceChildren(h("article", { class: "report", "aria-label": "Coaching report" },
    h("header", { class: "hero" }, h("p", { class: "eyebrow" }, "Coaching report"), h("h2", {}, us ? `How others could read ${teamName()}` : teamName()), h("p", {}, `${mapName()}, when ${us ? "we" : "they"} ${side}. ${league().name}`),
      h("button", { type: "button", class: "clear", id: "print", onclick: () => print() }, "Print or save as PDF")),
    data.earlier.rounds === 0 && h("div", { class: "know" }, points(["Thin data.", `We have no earlier match on ${mapName()}. We know ${known()}`])),
    aiBox(answer),
    h("div", { class: placed.length ? "report-body" : null },
      h("div", {}, sections.map(({ name, bullets }) => h("section", { class: `report-part ${name}` },
        h("h2", {}, SECTIONS[name][0], " ", h("small", {}, byAI && name === "insight" ? "The AI's reading, not a fact." : SECTIONS[name][1])), h("ul", {}, bullets.map((b) => item(b, name)))))),
      placed.length > 0 && h("figure", {}, h("h2", { class: "box-title" }, "On the map"), sheetMap(state.all.shapes[data.map], state.all.starts[data.map], placed),
        h("figcaption", {}, "Where these habits were cast from or seen:"),
        h("ol", { class: "report-key" }, placed.map((t) => h("li", {}, h("span", { class: "sheet-number" }, String(t.number)), `${t.name}, ${tellPlace(t)}`))))),
    h("div", { class: "report-end" },
      data.earlier.rounds > 0 && box("Where this comes from", coverage()),
      box("Before you use it", points(
        byAI ? ["Written by AI", "from the app's counts. Its reading can be wrong."] : ["Written by the app", "from its own counts."],
        ["A lead, not a promise.", all && `Across the league, ${all.held_up}/${all.tested} listed habits held up.`],
        ["Counters are", byAI ? "ideas, not from the data." : "ours, not from the data."],
        ["Keep it within the team.", "This page holds match data."]))),
    sending(answer)));
  if (toStatus) document.getElementById("ai-says").focus({ preventScroll: true });
  toStatus = false;
}
