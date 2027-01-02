// The Report: one button. Pressing it fills three boxes: what was counted, what it may mean, and what to do.
import { clipboard, press, sentData, spinner } from "./ai.js";
import { h } from "./dom.js";
import { here, mapName, screen, state, team, teamName } from "./state.js";

const SECTIONS = { evidence: "Evidence", insight: "Insights", recommendation: "Game plan" };
const VERDICT = { "held up": ["held", "Held up"], faded: ["faded", "Faded"] };
const answers = new Map(); // question -> the report, or "waiting", kept until the page is reloaded
const sent = { open: false };
/** A report follows the coach's marks, so a changed mark makes it out of date. */
export const forgetReports = () => answers.clear();
let toStatus = false; // whether the keyboard goes to the status line after the next redraw

const sum = (counted) => h("mark", { title: `${counted.about}: ${counted.count} ${counted.basis}`.trim() }, counted.count);
const text = (parts) => parts.map((p) => (typeof p === "string" ? p : [sum(p), p.basis && ` ${p.basis}`]));
const chips = (verdicts) => [...new Map(verdicts.map((v) => VERDICT[v] ?? ["unsure", "Untested"])).entries()].map(([tone, words]) => h("span", { class: `verdict ${tone}` }, words));

/** Our safe and risky plan on lines of their own. */
const plans = (parts) => parts.map((p) => (typeof p !== "string" ? text([p]) : p.split(/(?=\b(?:Safe|Risky): )/).map((words) => {
  const [, plan, rest] = words.match(/^((?:Safe|Risky):)(.*)$/s) ?? [];
  return plan ? h("span", { class: "plan" }, h("b", {}, plan), rest) : words;
})));

/** An insight without a count in its words gets its counts under it. A game plan is what to do, and its counts are in the boxes above it. */
const item = (b, name) => h("li", {}, h("h3", {}, b.label, " ", chips(b.verdicts), b.planned && h("span", { class: "my-call" }, "Your plan")), h("p", {}, name === "recommendation" ? plans(b.parts) : text(b.parts)),
  b.care?.map((words) => h("p", { class: "doubt" }, words)), b.notes?.map((words) => h("p", { class: "my-note" }, h("b", {}, "Your note: "), words)),
  name !== "recommendation" && b.parts.every((p) => typeof p === "string") && h("p", { class: "rests" }, rests(b.rests_on)));

/** Each habit or total once, with its counts after it. */
const rests = (used) => [...Map.groupBy(used, (r) => r.about)].map(([about, counts], i) => [i > 0 && "; ", `${about}: `,
  counts.map((r, n) => [n > 0 && ", ", h("b", {}, r.count), ` ${n > 0 && r.basis === counts[0].basis ? "" : `${r.basis} `}${r.says}`])]);

async function write() {
  const { query } = state.data, before = answers.get(query);
  const redraw = () => { if (state.data?.query === query && here().view === "report") render(); };
  answers.set(query, "waiting");
  toStatus = true;
  redraw();
  const found = await press(query);
  answers.set(query, found.failed && before?.sections ? { ...before, failed: found.failed } : found);
  toStatus = document.activeElement === document.body || document.activeElement?.id === "ai-says";
  redraw();
}

function ask(answer) {
  const waiting = answer === "waiting", ready = answer?.sections, sends = answer?.sent ?? state.data.ai.sends, words = sends ? "AI report" : "Match report"; // no key, no AI
  const says = waiting ? "This can take a minute." : answer?.failed ? answer.failed
    : !ready ? "" : answer.by === "ai" ? "Written by AI. It can be wrong." : answer.why; // without a key there is nothing to say
  return h("section", { class: `panel ai-box${ready ? " done" : ""}`, "aria-label": words },
    clipboard(), h("h2", {}, words),
    h("div", { class: "ai-ask" }, h("button", { type: "button", id: "ai-write", disabled: waiting, onclick: write }, waiting && spinner(), waiting ? "Generating…" : ready ? "Generate again" : "Generate report"),
      ready && h("button", { type: "button", id: "print", onclick: () => print() }, "Print")),
    h("p", { id: "ai-says", role: "status", tabindex: -1 }, says),
    state.data.earlier.rounds === 0 && h("p", { class: "doubt" }, `No earlier match on ${mapName()}, so this rests on other maps.`),
    sends && sentData(sent, sends, Boolean(answer?.sent)));
}

export function render() {
  const answer = answers.get(state.data.query), us = team().us, side = here().side === "attack" ? "attack" : "defend";
  screen.replaceChildren(h("article", { class: "page report", "aria-label": "Report" }, ask(answer),
    answer?.sections && [
      h("header", { class: "on-paper" }, h("h2", {}, us ? `How others could read ${teamName()}` : teamName()), h("p", {}, `${mapName()}, when ${us ? "we" : "they"} ${side}. Holds match data: keep it within the team.`)),
      answer.sections.map(({ name, bullets }) => h("section", { class: `panel box report-part ${name}` }, h("h2", { class: "box-title" }, SECTIONS[name]), h("ul", {}, bullets.map((b) => item(b, name)))))]));
  if (toStatus) document.getElementById("ai-says").focus({ preventScroll: true });
  toStatus = false;
}
