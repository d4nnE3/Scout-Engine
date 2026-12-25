// The Coaching Report: what happened, what it could mean, and what to try. The AI notes are general, so they stand apart from it.
import { AI_NOTE, aiNotes, h, points } from "./dom.js";
import { sheetMap } from "./map.js";
import { coverage, known } from "./prep.js";
import { here, league, mapName, screen, state, team, teamName, tellPlace } from "./state.js";

const SECTIONS = {
  evidence: ["Evidence", "What happened, as counted."],
  insight: ["Insight", "What it could mean. A reading, not a fact."],
  recommendation: ["Recommendation", "What to practise or try."],
};
const VERDICT = { "held up": ["held", "Held up"], faded: ["faded", "Less often now"] };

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

export function render() {
  const { data } = state, { sections, notes } = data, us = team().us;
  const side = here().side === "attack" ? "attack" : "defend", all = state.all.league;
  const used = new Set(sections.flatMap((s) => s.bullets.flatMap((b) => b.habits))), placed = data.habits.filter((t) => used.has(t.number) && t.zone);
  screen.replaceChildren(h("article", { class: "report", "aria-label": "Coaching report" },
    h("header", {}, h("h2", {}, us ? `How others could read ${teamName()}` : teamName()), h("p", {}, `${mapName()}, when ${us ? "we" : "they"} ${side}. ${league().name}`)),
    h("div", { class: "report-by" },
      h("p", {}, h("b", {}, "Written by the app from its own counts."), notes.length > 0 && h("span", {}, " The AI notes at the end are general advice.")),
      h("div", { class: "report-buttons" }, h("button", { type: "button", onclick: () => print() }, "Print or save as PDF"))),
    data.earlier.rounds === 0 && h("div", { class: "know" }, points(["Thin data.", `We have no earlier match on ${mapName()}. We know ${known()}`])),
    h("div", { class: "report-body" },
      h("div", {}, sections.map(({ name, bullets }) => h("section", { class: `report-part ${name}` },
        h("h2", {}, SECTIONS[name][0], " ", h("small", {}, SECTIONS[name][1])), h("ul", {}, bullets.map((b) => item(b, name))))),
        notes.length > 0 && h("section", { class: "report-part ai-notes" },
          h("h2", {}, "AI notes", " ", h("small", {}, `${us ? "As an opponent would read it. " : ""}${AI_NOTE}`)),
          h("ul", {}, aiNotes(notes)))),
      h("aside", {},
        placed.length > 0 && h("figure", {}, sheetMap(state.all.shapes[data.map], state.all.starts[data.map], placed),
          h("figcaption", {}, "Where these habits were cast from or seen:"),
          h("ol", { class: "report-key" }, placed.map((t) => h("li", {}, h("span", { class: "sheet-number" }, String(t.number)), `${t.name}, ${tellPlace(t)}`)))),
        coverage(),
        h("p", { class: "muted" }, `${all ? `Across the league, ${all.held_up}/${all.tested} listed habits held up. ` : ""}Treat each as a lead, not a promise. Counters are ours, not from the data. This page holds match data, so keep it within the team.`)))));
}
