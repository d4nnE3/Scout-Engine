// The Coaching Report: what happened, what it could mean, and what to try. Ours is always there; the AI's is asked for.
import { h, points } from "./dom.js";
import { sheetMap } from "./map.js";
import { coverage, known } from "./prep.js";
import { here, league, mapName, screen, state, team, teamName, tellPlace } from "./state.js";

const SECTIONS = {
  evidence: ["Evidence", "What happened, as counted."],
  insight: ["Insight", "What it could mean. A reading, not a fact."],
  recommendation: ["Recommendation", "What to practise or try."],
};
const VERDICT = { "held up": ["held", "Held up"], faded: ["faded", "Less often now"] };
const answers = new Map(); // question -> the AI's answer, or "waiting", kept until the page is reloaded
let focusAfter = null;

const sum = (counted) => h("mark", { title: `${counted.about}: ${counted.count} ${counted.basis}`.trim() }, counted.count);
export const text = (parts) => parts.map((p) => (typeof p === "string" ? p : [sum(p), p.basis && ` ${p.basis}`]));
export const chips = (verdicts) => [...new Map(verdicts.map((v) => VERDICT[v] ?? ["unsure", "Not tested yet"])).entries()].map(([tone, words]) => h("span", { class: `verdict ${tone}` }, words));

function item(b, name) {
  return h("li", {},
    h("h3", {}, b.label, " ", chips(b.verdicts)),
    h("p", {}, text(b.parts)),
    (name === "recommendation" || b.parts.every((p) => typeof p === "string")) && h("p", { class: "rests" }, "Rests on ", rests(b.rests_on)));
}

/** Each habit or total once, with its counts after it. */
export const rests = (used) => [...Map.groupBy(used, (r) => r.about)].map(([about, counts], i) => [i > 0 && "; ", `${about}: `,
  counts.map((r, n) => [n > 0 && ", ", h("b", {}, r.count), ` ${n > 0 && r.basis === counts[0].basis ? "" : `${r.basis} `}${r.says}`])]);

async function write() {
  const { query } = state.data;
  answers.set(query, "waiting");
  focusAfter = "report-says";
  render();
  let found;
  try {
    const answer = await fetch(query, { method: "POST" });
    found = await answer.json();
    if (!answer.ok) found = { sections: null, why: found.title };
  } catch {
    found = { sections: null, why: "The app did not answer. Is it still running?" };
  }
  answers.set(query, found);
  if (state.data?.query === query && here().view === "report") {
    if (document.activeElement === document.body || document.activeElement?.id === "report-says") focusAfter = "report-says";
    render();
  }
}

/** Everything that leaves this computer, word for word. */
export function sending(sent, words) {
  return h("details", { class: "sent" }, h("summary", { class: "lively" }, words),
    points(["Not in it:", "team names, player names, dates, coordinates or single rounds."], ["Goes to:", `Anthropic, for the model ${state.data.ai.model}.`]),
    sent.messages.map((m, i) => [h("h4", {}, sent.messages.length > 1 ? `Evidence, try ${i + 1}` : "Evidence"), h("pre", { tabindex: 0 }, m)]),
    h("h4", {}, "Instructions"), h("pre", { tabindex: 0 }, sent.instructions), h("h4", {}, "Settings"), h("pre", { tabindex: 0 }, sent.settings));
}

function byWhom(answer) {
  const { ai } = state.data, waiting = answer === "waiting", written = answer?.sections;
  const says = waiting ? ["Writing.", "This can take a minute. The report below is ours, and you can keep using the app."]
    : written ? ["Written by AI from the counts shown.", "The app filled in every count and checked that each point names its evidence."]
    : answer ? ["No AI report.", `${answer.why} The report below is ours, written without AI.`]
    : ["Written by the app, without AI.", ai.on ? "It uses our counts and our own counters." : "To add an AI version, set ANTHROPIC_API_KEY before starting the app."];
  return h("div", { class: "report-by" },
    h("p", { id: "report-says", tabindex: -1, role: "status", class: written ? "ai" : null }, h("b", {}, says[0]), " ", h("span", {}, says[1])),
    h("div", { class: "report-buttons" },
      ai.on && h("button", { id: "report-ai", type: "button", disabled: waiting, onclick: write }, waiting ? "Writing…" : answer ? "Write with AI again" : "Write with AI"),
      written && h("button", { type: "button", onclick: () => { answers.delete(state.data.query); focusAfter = "report-says"; render(); } }, "Show ours"),
      h("button", { type: "button", onclick: () => print() }, "Print or save as PDF")),
    answer?.sent ? sending(answer.sent, "See exactly what was sent") : ai.on && !waiting && sending(ai.sends, "See exactly what would be sent"));
}

export function render() {
  const { data } = state, answer = answers.get(data.query), sections = answer?.sections ?? data.sections, us = team().us;
  const side = here().side === "attack" ? "attack" : "defend", all = state.all.league;
  const used = new Set(sections.flatMap((s) => s.bullets.flatMap((b) => b.habits))), placed = data.habits.filter((t) => used.has(t.number) && t.zone);
  screen.replaceChildren(h("article", { class: "report", "aria-label": "Coaching report" },
    h("header", {}, h("h2", {}, us ? `How others could read ${teamName()}` : teamName()), h("p", {}, `${mapName()}, when ${us ? "we" : "they"} ${side}. ${league().name}`)),
    byWhom(answer),
    data.earlier.rounds === 0 && h("div", { class: "know" }, points(["Thin data.", `We have no earlier match on ${mapName()}. We know ${known()}`])),
    h("div", { class: "report-body" },
      h("div", {}, sections.map(({ name, bullets }) => h("section", { class: `report-part ${name}` },
        h("h2", {}, SECTIONS[name][0], " ", h("small", {}, SECTIONS[name][1])), h("ul", {}, bullets.map((b) => item(b, name)))))),
      h("aside", {},
        placed.length > 0 && h("figure", {}, sheetMap(state.all.shapes[data.map], state.all.starts[data.map], placed),
          h("figcaption", {}, "Where these habits were cast from or seen:"),
          h("ol", { class: "report-key" }, placed.map((t) => h("li", {}, h("span", { class: "sheet-number" }, String(t.number)), `${t.name}, ${tellPlace(t)}`)))),
        coverage(),
        h("p", { class: "muted" }, `${all ? `Across the league, ${all.held_up}/${all.tested} listed habits held up. ` : ""}Treat each as a lead, not a promise.${answer?.sections ? "" : " Counters are ours, not from the data."} This page holds match data, so keep it within the team.`)))));
  if (focusAfter) document.getElementById(focusAfter)?.focus({ preventScroll: true });
  focusAfter = null;
}
