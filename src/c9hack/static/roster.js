// Roster: the coach's own players, what each can play, and the fives they make for one map. Only the coach rates a player.
import { box, face, h, howTo, plural, title } from "./dom.js";
import { post } from "./marks.js";
import { CLEAR, go, here, screen, state } from "./state.js";
import { forgetIdeas } from "./whatif.js";

const FIVE = 5, MEANS = { 1: "Has tried it", 2: "Not ready for a match", 3: "Would play it in a match", 4: "Strong", 5: "Best agent" };
const fresh = new Map(); // agents added to a player and not rated yet. Only a rating is saved
const waiting = new Map(); // players with typing that is not saved yet, each with its timer
let saving = Promise.resolve(); // one at a time
let says = { words: "" };

const nameOf = (p) => p.name.trim() || `Player ${state.data.players.indexOf(p) + 1}`;
const list = (words) => (words.length > 1 ? `${words.slice(0, -1).join(", ")} and ${words.at(-1)}` : words[0] ?? "");
const agentName = (id) => state.data.agents.find((a) => a.id === id)?.name ?? id;

function say(words, wrong = false) {
  says = { words, wrong };
  const line = document.getElementById("roster-says");
  if (line) { line.textContent = words; line.classList.toggle("doubt", wrong); }
}

/** Save one change. What is being typed stays as it is on the page, and only what the change decides is drawn again. */
function send(change, after) {
  const data = state.data, { league } = here();
  saving = saving.then(async () => {
    let found;
    try { found = await post("/api/players", { league, map: data.map, ...change }); } catch (problem) { return say(`Not saved. ${problem.message}`, true); }
    forgetIdeas(); // a setup picked for another five
    if (here().view !== "roster") return;
    if (state.data !== data) { state.data.query = ""; return go({}, true); } // the coach left and came back while it was saved
    const local = new Map(data.players.map((p) => [p.id, p]));
    Object.assign(data, found, { players: found.players.map((p) => local.get(p.id) ?? p) });
    say(state.me?.name ? "Saved." : "Saved until you sign out.");
    if (after) { render(); after(data); } else drawFives();
  });
  return saving;
}
const savePlayer = ({ id, name, note, ratings }) => send({ player: { id, name, note, ratings } });
function typed(p) {
  clearTimeout(waiting.get(p)?.timer);
  waiting.set(p, { timer: setTimeout(() => flush(p), 600) });
}
function flush(p) {
  if (!waiting.has(p)) return;
  clearTimeout(waiting.get(p).timer);
  waiting.delete(p);
  savePlayer(p);
}

// ---- players
const dots = (n) => [1, 2, 3, 4, 5].map((i) => h("i", { class: i <= n ? "on" : null }));

/** One agent a player plays. A press on a mark rates it, and the card stays in place. */
function rated(p, agent, redraw) {
  const name = agentName(agent), buttons = [1, 2, 3, 4, 5].map((n) => h("button", { type: "button", title: MEANS[n], "aria-label": `${n}, ${MEANS[n].toLowerCase()}`, onclick: () => {
    p.ratings[agent] = n;
    fresh.get(p.id)?.delete(agent);
    show();
    waiting.delete(p); // the whole player is saved, with anything typed
    savePlayer(p);
  } }, h("i", {})));
  const show = () => buttons.forEach((b, i) => { b.classList.toggle("on", i < (p.ratings[agent] ?? 0)); b.setAttribute("aria-pressed", String(i + 1 === p.ratings[agent])); });
  show();
  return h("li", {}, face(name), h("span", {}, name), h("span", { class: "rating", role: "group", "aria-label": `${nameOf(p)} on ${name}` }, buttons),
    h("button", { type: "button", class: "drop", "aria-label": `Remove ${name} from ${nameOf(p)}`, onclick: () => {
      const had = agent in p.ratings;
      delete p.ratings[agent];
      fresh.get(p.id)?.delete(agent);
      redraw();
      if (had) savePlayer(p);
    } }, "×"));
}

function player(p, i) {
  const agents = h("div", {});
  const redraw = (focus = `add-agent-${p.id}`) => {
    const on = [...Object.keys(p.ratings), ...(fresh.get(p.id) ?? [])];
    agents.replaceChildren(h("ul", { class: "rated" }, on.map((a) => rated(p, a, redraw))),
      h("select", { id: `add-agent-${p.id}`, "aria-label": `Add an agent to ${nameOf(p)}`, onchange: (e) => {
        fresh.set(p.id, (fresh.get(p.id) ?? new Set()).add(e.target.value));
        redraw();
        agents.querySelector("li:last-child .rating button").focus();
      } }, h("option", { value: "" }, "Add agent"), state.data.agents.filter((a) => !on.includes(a.id)).map((a) => h("option", { value: a.id }, a.name))));
    if (focus) document.getElementById(focus)?.focus({ preventScroll: true });
  };
  redraw(null);
  const field = (key, words, longest) => h("input", { type: "text", id: `${key}-${p.id}`, value: p[key], maxlength: longest, placeholder: words, "aria-label": `${words}, player ${i + 1}`, autocomplete: "off",
    oninput: (e) => { p[key] = e.target.value; typed(p); }, onblur: () => flush(p) });
  return h("li", {}, h("div", { class: "player-head" }, field("name", `Player ${i + 1}`, 24), p.example && h("span", { class: "my-call" }, "Example"),
    h("button", { type: "button", class: "drop", "aria-label": `Remove ${nameOf(p)}`, onclick: () => { waiting.delete(p); fresh.delete(p.id); send({ remove: p.id }, () => document.getElementById("add-player").focus()); } }, "×")),
  agents, field("note", "Add a note", 200));
}

function players() {
  const { players: all, most } = state.data, blank = { id: "", name: "", note: "", ratings: {} };
  return box("Players", all.length > 0 && h("ul", { class: "players" }, all.map(player)),
    h("div", { class: "call-buttons" },
      h("button", { type: "button", id: "add-player", disabled: all.length >= most, onclick: () => send({ player: blank }, (data) => document.getElementById(`name-${data.players.at(-1).id}`).focus()) }, "Add player"),
      !all.length && h("button", { type: "button", id: "example", onclick: () => send({ example: true }, () => document.getElementById("add-player").focus()) }, "Load example"),
      h("p", { class: `saying${says.wrong ? " doubt" : ""}`, id: "roster-says", role: "status" }, says.words)));
}

// ---- the fives
const seats = (best) => h("ul", { class: "seats" }, best.agents.map(({ agent, player: id, rating }) => h("li", {}, face(agent), h("b", {}, agent), h("span", {}, state.data.names[id]),
  h("span", { class: "rating", role: "img", "aria-label": `Rated ${rating}` }, dots(rating)))));

function five(f) {
  const { names, chosen, teams, line_ups: all, players: every, map } = state.data, mine = f.five.join() === chosen.join();
  const out = every.filter((p) => !f.five.includes(p.id)).map((p) => names[p.id]);
  return h("li", { class: mine ? "chosen" : null }, h("div", { class: "five-head" }, h("h3", {}, out.length ? `Without ${list(out)}` : "All five"),
    h("button", { type: "button", id: `five-${f.five.join("-")}`, "aria-pressed": String(mine), "aria-label": `Our five on ${title(map)}: ${list(f.five.map((id) => names[id]))}`, onclick: () => choose(mine ? [] : f.five, `five-${f.five.join("-")}`) }, mine ? "Our five" : "Choose")),
  f.best ? seats(f.best) : h("p", {}, list(f.five.map((id) => names[id]))),
  h("p", { class: "muted" }, f.best && ["Teams played this in ", h("b", {}, `${f.best.maps}/${teams}`), " maps. "], "Can fill ", h("b", {}, `${f.fills}/${all}`), " line-ups."),
  f.missing && h("p", { class: "doubt" }, `${f.best ? "Not the most played. " : ""}${f.missing}`));
}
const choose = (ids, focus) => send({ five: ids }).then(() => document.getElementById(focus)?.focus({ preventScroll: true }));

function fives() {
  const { players: all, fives: some, of: every, names, map, maps, teams, top, chosen } = state.data;
  const move = (e) => { const to = e.target.value; saving.then(() => go({ ...CLEAR, map: to })); }; // after anything typed is saved
  return [h("div", { class: "five-map" }, h("label", {}, h("span", {}, "Map"), " ", h("select", { id: "roster-map", onchange: move }, maps.map((m) => h("option", { value: m.map, selected: m.map === map }, title(m.map))))),
    top && h("p", {}, "Most played: ", h("b", {}, list(top.agents)), `, ${top.maps}/${teams} team maps`)),
  chosen.length > 0 && h("div", { class: "five-map" }, h("p", {}, h("b", {}, `Our five on ${title(map)}: `), list(chosen.map((id) => names[id]))), h("button", { type: "button", class: "back", id: "no-five", onclick: () => choose([], "roster-map") }, "Clear")),
  all.length < FIVE ? h("p", { class: "muted" }, `Add ${plural(FIVE - all.length, "more player", "more players")} to see who can play together.`)
    : [h("p", { class: "muted" }, `In order of the lowest rating in the line-up, then the total.${every > some.length ? ` The first ${some.length} of ${every} fives.` : ""}`), h("ol", { class: "fives" }, some.map(five))]];
}
/** Draw the fives again, and nothing else, so a name or note being typed is left alone. */
function drawFives() {
  const at = document.getElementById("fives"), was = document.activeElement?.id;
  if (!at) return;
  at.replaceChildren(...fives().flat(Infinity).filter(Boolean));
  if (was && document.activeElement === document.body) document.getElementById(was)?.focus({ preventScroll: true });
}

export function render() {
  const was = document.activeElement, id = was?.id, caret = was?.selectionStart;
  screen.replaceChildren(h("div", { class: "page roster" }, players(), box("Line-up", h("div", { id: "fives" }, fives())),
    howTo(["Ratings:", "five marks for their best agent, three for one they would play in a match, none for no. Only you rate a player: the app never fills one in."],
      ["Line-up:", "the most played five agents on this map that these players can fill, each with three marks or more."],
      ["Our five:", "Suggest setup on What If? then uses only agents those five can play on this map, and names who plays each."],
      ["Not a forecast:", "the counts are how often teams played a line-up here. They do not say how your players would do."],
      ["Private:", "this stays on this computer and is never sent to the AI. It is not encrypted, so anyone who can open your files can read it. Delete it under Import."])));
  const again = id && document.getElementById(id);
  if (again && document.activeElement === document.body) { again.focus({ preventScroll: true }); if (caret != null && again.setSelectionRange) again.setSelectionRange(caret, caret); }
}
