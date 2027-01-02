// The coach's own call on a habit: plan for it, skip it, or a note. It is shown beside what the app says and never changes a count.
import { h } from "./dom.js";
import { forgetReports } from "./report.js";
import { go, here, state } from "./state.js";

const NONE = { call: "", note: "" };
export const call = (tell) => tell.mark?.call ?? "";
/** What a card says about the coach's call, in the coach's own color. */
export const tag = (tell) => call(tell) && h("span", { class: "my-call" }, call(tell) === "plan" ? "Your plan" : "You skip this");
export const noteOf = (tell) => tell.mark?.note && h("p", { class: "my-note" }, h("b", {}, "Your note: "), tell.mark.note);

/** Post what was typed in the body, so it is never in an address. */
export async function post(address, body = {}) {
  const answer = await fetch(address, { method: "POST", body: JSON.stringify(body) }).catch(() => null), found = await answer?.json().catch(() => null);
  if (!answer?.ok || !found) throw new Error(found?.title ?? "The app did not answer. Is it still running?");
  return found;
}

/** Everything that follows marks must be asked for again. */
export function stale() {
  if (state.data) state.data.query = "";
  forgetReports();
}

let saving = Promise.resolve(); // one at a time, so a note and a press right after it cannot overwrite each other

function keep(tell, change, where, done) {
  saving = saving.then(async () => {
    const { call: now, note } = { ...(tell.mark ?? NONE), ...change };
    try {
      const { mark } = await post("/api/mark", { ...where, habit: { ...tell.key, zone: tell.zone ?? 0 }, call: now, note });
      tell.mark = mark;
      stale();
      done(state.me?.name ? "Saved." : "Saved until you sign out.");
    } catch (problem) {
      done(`Not saved. ${problem.message}`, true);
    }
    if (here().view !== "prep" || here().tell !== String(tell.number)) go({}, true); // the coach moved on while it was saved
  });
}

/** The two buttons and the note on an opened habit. They change in place, so typing and then pressing a button never loses the press. */
export function yourCall(tell) {
  const now = here(), where = { league: now.league, team: state.data.team, side: now.side, map: state.data.map };
  const says = h("p", { class: "saying", role: "status" });
  const note = h("input", { type: "text", id: "my-note", maxlength: 200, value: tell.mark?.note ?? "", placeholder: "Add a note", "aria-label": "Your note", autocomplete: "off",
    onchange: () => keep(tell, { note: note.value }, where, done) });
  const button = (what, words) => h("button", { type: "button", id: `call-${what}`, "aria-pressed": String(call(tell) === what),
    onclick: () => keep(tell, { call: call(tell) === what ? "" : what, note: note.value }, where, done) }, words);
  const buttons = { plan: button("plan", "Plan for it"), skip: button("skip", "Skip it") };
  function done(words, wrong) {
    says.textContent = words;
    says.classList.toggle("doubt", Boolean(wrong));
    for (const [what, node] of Object.entries(buttons)) node.setAttribute("aria-pressed", String(call(tell) === what));
  }
  return h("div", { class: "your-call", role: "group", "aria-label": "Your call" }, h("p", { class: "label" }, "Your call"), h("div", { class: "call-buttons" }, Object.values(buttons)), note, says);
}
