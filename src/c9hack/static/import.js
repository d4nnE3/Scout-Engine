// Import: a coach's own match files, added to a copy of the chosen league. The league itself never changes.
import { box, h, howTo, plural, title } from "./dom.js";
import { post, stale } from "./marks.js";
import { CLEAR, go, here, screen, state } from "./state.js";
import { forgetIdeas } from "./whatif.js";

const BIGGEST = 2 ** 31; // bytes; server.py refuses more
let going = ""; // what is being read now
let said = []; // what happened to each file last time
let toStatus = false;

/** Change something, then show the list as it is now. The league's copy is chosen while it has matches in it, so every page shows them. */
async function send(address, body) {
  const answer = await fetch(address, { method: "POST", body }).catch(() => null), found = await answer?.json().catch(() => null);
  if (!answer?.ok || !found) throw new Error(found?.title ?? "The app did not answer. Is it still running?");
  return found;
}

async function settle(league) {
  going = "";
  toStatus = true;
  Object.assign(state, { leagues: null, all: null, data: null }); // the league menu, its teams and every count can be different now
  return go({ ...CLEAR, league }, true);
}

const redraw = () => { if (here().view === "import" && state.data?.matches) render(); };

async function add(files) {
  if (going || !files.length) return;
  const { league, mine } = state.data;
  let added = state.data.matches.length > 0;
  said = [];
  for (const [i, file] of [...files].entries()) {
    going = `Reading ${files.length > 1 ? `${i + 1} of ${files.length}` : "the match"}…`;
    redraw();
    try {
      if (file.size > BIGGEST) throw new Error("This file is larger than 2 GB.");
      const { matches } = await send(`/api/import?${new URLSearchParams({ league })}`, file);
      added = matches.length > 0;
      said.push([file.name, "Added."]);
    } catch (problem) {
      said.push([file.name, problem.message, true]);
    }
  }
  return settle(added ? mine : league);
}

async function remove(match) {
  if (going) return;
  const { league, mine } = state.data;
  going = "Removing…";
  redraw();
  let left = true;
  try {
    left = (await send(`/api/forget?${new URLSearchParams({ league, match: match.id })}`)).matches.length > 0;
    said = [[match.title, "Removed."]];
  } catch (problem) {
    said = [[match.title, problem.message, true]];
  }
  return settle(left ? mine : league);
}

const over = (on) => (e) => { e.preventDefault(); e.currentTarget.classList.toggle("over", on && !going); };

function chooser() {
  return h("label", { class: "file-drop", "aria-busy": String(Boolean(going)), ondragover: over(true), ondragleave: over(false), ondrop: (e) => { over(false)(e); add(e.dataTransfer.files); } },
    h("input", { type: "file", id: "files", multiple: true, accept: ".zst,.jsonl,.zip,.gz", disabled: Boolean(going), onchange: (e) => add(e.target.files) }),
    h("b", {}, going || "Choose match files"), !going && h("span", {}, "or drop them here"));
}

const day = (when) => new Date(when).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });

function row(m) {
  const { mine } = state.data;
  return h("li", {}, h("div", {}, h("h3", {}, m.title), h("p", { class: "muted" }, `${day(m.started)}. ${m.event}`),
    h("p", { class: "muted" }, `${m.maps.map(title).join(", ")}: ${plural(m.rounds, "round")}`), m.left_out > 0 && h("p", { class: "doubt" }, `${plural(m.left_out, "map")} could not be used.`)),
  h("button", { type: "button", class: "back", "aria-label": `Open ${m.title}`, onclick: () => go({ ...CLEAR, league: mine, view: "opponents", open: "1", us: "", team: m.open, match: m.id, map: m.maps[0] }) }, "Open"),
  h("button", { type: "button", class: "back", "aria-label": `Remove ${m.title}`, disabled: Boolean(going), onclick: () => remove(m) }, "Remove"));
}

/** Everything the coach typed, and the one way to take it all back. The first press only asks, and is forgotten when the page is left. */
function typed(marked, rostered) {
  const { data } = state, says = h("p", { class: "saying", role: "status" });
  const press = async () => {
    if (!data.sure) { data.sure = true; render(); return document.getElementById("delete-mine").focus(); }
    data.sure = false;
    try {
      await post("/api/delete-mine");
      stale();
      forgetIdeas();
      toStatus = true;
      said = [["Your data:", "deleted."]];
      go({}, true);
    } catch (problem) { says.textContent = problem.message; }
  };
  return box("Your data", h("p", {}, marked === null ? "It could not be read." : `${plural(marked, "habit")} marked, over all leagues, and ${plural(rostered, "player")} in the roster.`),
    h("div", { class: "call-buttons" }, h("button", { type: "button", id: "delete-mine", class: "back", onclick: press }, data.sure ? "Delete for good" : "Delete my data"),
      data.sure && h("button", { type: "button", class: "back", onclick: () => { data.sure = false; render(); document.getElementById("delete-mine").focus(); } }, "Keep it")), says);
}

export function render() {
  const { name, matches, marked, rostered } = state.data;
  screen.replaceChildren(h("div", { class: "page" },
    box("Import", h("p", { class: "sub" }, "Add matches to ", h("b", {}, name)), chooser(),
      h("ul", { class: "said", id: "import-said", role: "status", tabindex: -1 }, said.map(([file, words, bad]) => h("li", { class: bad ? "doubt" : null }, h("b", {}, file), " ", words)))),
    matches.length > 0 && box("Your matches", h("ul", { class: "imported" }, matches.map(row))),
    (marked !== 0 || rostered !== 0) && typed(marked, rostered),
    howTo(["Files:", "one VALORANT match from GRID each, such as events_1234567_grid.jsonl.zst. A .jsonl, .gz or .zip works too."],
      ["Kept apart:", `your matches go in a copy, "${name} + yours", under League. ${name} itself never changes.`],
      ["Counted the same:", "GRID's invalid maps and unfinished maps are left out, as everywhere."],
      ["Private:", "files, notes and your roster stay on this computer. They are not encrypted, so anyone who can open your files can read them."])));
  if (toStatus) document.getElementById("import-said").focus({ preventScroll: true });
  toStatus = false;
}
