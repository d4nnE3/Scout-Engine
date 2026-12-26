// The Coaching Report: what happened, what it could mean, and what to try.
import { box, h, points } from "./dom.js";
import { sheetMap } from "./map.js";
import { coverage, known } from "./prep.js";
import { here, league, mapName, screen, state, team, teamName, tellPlace } from "./state.js";

const SECTIONS = {
  evidence: ["What we saw", "Counted in past rounds."],
  insight: ["What it may mean", "Our reading, not a fact."],
  recommendation: ["What to try", "For practice, then for the match."],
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
  const { data } = state, { sections } = data, us = team().us;
  const side = here().side === "attack" ? "attack" : "defend", all = state.all.league;
  const used = new Set(sections.flatMap((s) => s.bullets.flatMap((b) => b.habits))), placed = data.habits.filter((t) => used.has(t.number) && t.zone);
  screen.replaceChildren(h("article", { class: "report", "aria-label": "Coaching report" },
    h("header", { class: "hero" }, h("p", { class: "eyebrow" }, "Coaching report"), h("h2", {}, us ? `How others could read ${teamName()}` : teamName()), h("p", {}, `${mapName()}, when ${us ? "we" : "they"} ${side}. ${league().name}`),
      h("button", { type: "button", class: "clear", id: "print", onclick: () => print() }, "Print or save as PDF")),
    data.earlier.rounds === 0 && h("div", { class: "know" }, points(["Thin data.", `We have no earlier match on ${mapName()}. We know ${known()}`])),
    h("div", { class: placed.length ? "report-body" : null },
      h("div", {}, sections.map(({ name, bullets }) => h("section", { class: `report-part ${name}` },
        h("h2", {}, SECTIONS[name][0], " ", h("small", {}, SECTIONS[name][1])), h("ul", {}, bullets.map((b) => item(b, name)))))),
      placed.length > 0 && h("figure", {}, h("h2", { class: "box-title" }, "On the map"), sheetMap(state.all.shapes[data.map], state.all.starts[data.map], placed),
        h("figcaption", {}, "Where these habits were cast from or seen:"),
        h("ol", { class: "report-key" }, placed.map((t) => h("li", {}, h("span", { class: "sheet-number" }, String(t.number)), `${t.name}, ${tellPlace(t)}`))))),
    h("div", { class: "report-end" },
      data.earlier.rounds > 0 && box("Where this comes from", coverage()),
      box("Before you use it", points(
        ["Written by the app", "from its own counts."],
        ["A lead, not a promise.", all && `Across the league, ${all.held_up}/${all.tested} listed habits held up.`],
        ["Counters are ours,", "not from the data."],
        ["Keep it within the team.", "This page holds match data."])))));
}
