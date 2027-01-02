// What If: set up a situation on the map and see what happened in past rounds like it. Every move asks the app again.
import { clipboard, press, sentData, spinner } from "./ai.js";
import { box, face, h, plural, portrait, s, title } from "./dom.js";
import { at, ground, placeLabels, trim, viewBox, wholeMap } from "./map.js";
import { go, here, mapKit, screen, state, teamName, zoneName } from "./state.js";

const PARTS = ["Before", "0 to 20 s", "20 to 40 s", "After 40 s"];
const FIVE = 5, SHORT_LIST = 10; // agents a side, and portraits shown before "More"
const SAVED = "scout-engine-boards"; // kept by this browser, on this computer only
const CHOICES = ["league", "team", "map", "side", "when", "wide", "board"]; // what a board is an answer to

let open = { t: "", o: "" }; // the agent whose kit is open, for each side
let hand = null; // the piece being placed: { piece, index } where index is the piece it replaces, or null
let more = { t: false, o: false };
let undo = []; // earlier boards of this page, newest last
let change = ""; // what the last move did, in words, for a screen reader: the numbers change beside the map
let mine = null; // the board, part and season `undo` and `change` belong to
let focusAfter = null;
let saying = ""; // a short message, such as "Saved"
let ideas = null; // the suggestions on screen: { key, waiting } or { key, plans: [plan A, plan B], shown, when, by, why, sent }
const sent = { open: false };
/** A setup picked for other players is out of date. */
export const forgetIdeas = () => { ideas = null; };

// ---- pieces. In the address: side, kind, agent (or buy level), ability, zone, x, y
const KINDS = { a: "agent", s: "seen", c: "cast", o: "operator", h: "hold", b: "buy" };
const read = (words) => words.split(";").filter(Boolean).map((part) => {
  const [side, kind, agent = "", ability = "", zone = "", x = "", y = ""] = part.split(":");
  return { side, kind, agent, ability, zone: Number(zone) || 0, x: x && Number(x), y: y && Number(y) };
});
const write = (pieces) => pieces.map((p) => [p.side, p.kind, p.agent, p.ability, p.zone || (p.kind === "c" ? 0 : ""), p.zone ? Math.round(p.x) : "", p.zone ? Math.round(p.y) : ""].join(":")).join(";");
const pieces = () => read(here().board);
const same = (a, b) => ["side", "kind", "agent", "ability", "zone"].every((k) => a[k] === b[k]);
export const boardOf = (piece) => write([{ side: "t", kind: piece.kind, agent: piece.agent, ability: piece.ability, zone: piece.zone, x: middle(piece.zone)[0], y: middle(piece.zone)[1] }]);
/** A board with one of our agents standing where a plan on Agents starts. */
export const ourBoard = ({ agent, zone, at: [x, y] }) => write([{ side: "o", kind: "s", agent, ability: "", zone, x, y }]);

const kit = () => state.data.kits;
const agentName = (id) => kit()[id]?.name ?? id;
const abilityName = (p) => kit()[p.agent]?.abilities.find((a) => a.id === p.ability)?.name ?? p.ability;
const middle = (zone) => state.all.shapes[here().map]?.zones[zone]?.at ?? [0, 0];
const whose = (side) => (side === "t" ? "Their" : "Our");
const called = (p) => ({ a: `${agentName(p.agent)}, played`, s: agentName(p.agent), c: `${agentName(p.agent)} ${abilityName(p)}`, b: p.agent,
  o: p.agent ? `${agentName(p.agent)}'s Operator` : "Operator, anyone", h: "Operator, anyone" })[p.kind];
const where = (p) => (p.zone ? `${p.kind === "c" ? "cast from" : "seen at"} ${zoneName(p.zone)}` : p.kind === "c" ? "cast from anywhere" : "");
const spoken = (p) => [`${whose(p.side)} ${called(p)}`, where(p)].filter(Boolean).join(", ");

/** Change the board, remember the old one, and say what the move did. */
function put(next, words, focus) {
  undo.push(here().board);
  hand = null;
  move(write(next), words, focus);
}
function move(board, words, focus) {
  change = words;
  focusAfter = focus;
  saying = "";
  return ours({ board });
}
/** Change the address ourselves. Any other change, such as Back or a habit from Prep, starts a new history. */
function ours(to) {
  mine = about({ ...here(), ...to });
  return go(to, true);
}
const about = (now) => ({ board: now.board, rest: [now.when, now.wide].join() });

function place(piece, index, zone, spot) {
  const now = pieces(), next = { ...piece, zone, x: spot[0], y: spot[1] };
  // An agent stands in one place, so placing one again moves it.
  const old = index ?? (piece.kind === "s" ? now.findIndex((p) => p.kind === "s" && p.side === piece.side && p.agent === piece.agent) : -1);
  const was = old >= 0 ? now[old] : null;
  if (was && same(was, next)) { now[old] = next; hand = null; focusAfter = `piece-${old}`; return ours({ board: write(now) }); } // only nudged inside its zone
  const twin = now.findIndex((p, i) => i !== old && same(p, next));
  if (twin >= 0) { saying = "That is already on the board."; hand = null; focusAfter = `piece-${twin}`; return render(); }
  if (was) now[old] = next; else now.push(next);
  const name = `${whose(piece.side)} ${called(piece)}`;
  put(now, was ? `${name} moved${was.zone ? ` from ${zoneName(was.zone)}` : ""} to ${zoneName(zone)}.` : `${name} added, ${where(next)}.`, `piece-${was ? old : now.length - 1}`);
}
function add(piece, words) { const now = pieces(); put([...now, piece], words, `piece-${now.length}`); }
function remove(index) {
  const now = pieces(), [gone] = now.splice(index, 1);
  put(now, `${whose(gone.side)} ${called(gone)} removed.`, now.length ? `piece-${Math.min(index, now.length - 1)}` : "undo");
}
function takeBack() {
  if (!undo.length) return;
  const back = undo.pop();
  hand = null;
  move(back, "Last move undone.", undo.length ? "undo" : "clear");
}
function pickUp(piece, index = null) {
  const again = hand && hand.index === index && same(hand.piece, piece);
  hand = again ? null : { piece, index };
  if (index != null) open[piece.side] = piece.agent;
  focusAfter = again ? (index != null ? `piece-${index}` : null) : "place";
  render();
}

// ---- dragging. A press that does not move is a click.
function draggable(node, piece, index = null) {
  node.addEventListener("pointerdown", (down) => {
    if (down.button) return;
    let ghost = null;
    const zoneAt = (e) => document.elementsFromPoint(e.clientX, e.clientY).find((n) => n.matches?.(".put"));
    const drag = (e) => {
      if (!ghost && Math.hypot(e.clientX - down.clientX, e.clientY - down.clientY) < 6) return;
      if (!ghost) {
        ghost = h("div", { class: `ghost ${piece.side}` }, piece.agent && h("img", { src: portrait(agentName(piece.agent)), alt: "" }), h("span", {}));
        document.body.append(ghost);
        screen.querySelector(".board").classList.add("placing");
      }
      const zone = zoneAt(e);
      for (const lit of screen.querySelectorAll(".put.over")) if (lit !== zone) lit.classList.remove("over");
      zone?.classList.add("over");
      ghost.style.transform = `translate(${e.clientX}px, ${e.clientY}px)`;
      ghost.lastChild.textContent = zone ? zoneName(zone.dataset.zone) : index != null ? "Let go to remove" : "";
    };
    const stop = (e) => {
      for (const [name, run] of [["pointermove", drag], ["pointerup", stop], ["pointercancel", stop]]) removeEventListener(name, run);
      if (!ghost) return;
      ghost.remove();
      screen.querySelector(".board")?.classList.remove("placing");
      const swallow = (click) => { click.stopPropagation(); click.preventDefault(); }; // the end of a drag is not a click
      addEventListener("click", swallow, { capture: true, once: true });
      setTimeout(() => removeEventListener("click", swallow, { capture: true })); // no click may follow, and the coach's next one is real
      if (e.type === "pointercancel") return;
      const zone = zoneAt(e);
      if (zone) place(piece, index, Number(zone.dataset.zone), spotOf(e)); else if (index != null) remove(index);
    };
    addEventListener("pointermove", drag); addEventListener("pointerup", stop); addEventListener("pointercancel", stop);
  });
  return node;
}
/** Where on the map the pointer is, as a game position. */
function spotOf(e) {
  const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(screen.querySelector(".board > svg").getScreenCTM().inverse());
  return [-p.y, p.x];
}

// ---- the tray: both teams, and the kit of the chosen agent
function tray() {
  return h("section", { class: "tray", "aria-label": "Pieces" }, side("t"), side("o"), onBoard());
}

function side(who) {
  const on = pieces().filter((p) => p.side === who), team = new Set(on.map((p) => p.kind !== "b" && p.agent).filter(Boolean));
  const listed = state.data.agents[who === "t" ? "theirs" : "ours"], chosen = open[who];
  const short = listed.filter((a, i) => i < SHORT_LIST || team.has(a.id) || a.id === chosen), full = team.size >= FIVE;
  return h("div", { class: `tray-team ${who}` },
    h("div", { class: "tray-head" }, h("h2", {}, who === "t" ? teamName() : "Our side")),
    h("div", { class: "faces" }, (more[who] ? listed : short).map((a) => h("button", {
      type: "button", id: `pick-${who}-${a.id.replace("/", "")}`, class: team.has(a.id) ? "on" : null, "aria-pressed": String(a.id === chosen), disabled: full && !team.has(a.id),
      title: `${a.name}${a.rounds ? `, ${plural(a.rounds, "round")} here` : ""}`, "aria-label": `${whose(who)} ${a.name}${team.has(a.id) ? ", on the board" : ""}`,
      onclick: () => { open[who] = a.id === chosen ? "" : a.id; hand = null; focusAfter = `pick-${who}-${a.id.replace("/", "")}`; render(); },
    }, h("img", { src: portrait(a.name), alt: "", draggable: "false" }))).map((node, i) => (node.disabled ? node : draggable(node, blank(who, "s", (more[who] ? listed : short)[i].id)))),
    listed.length > SHORT_LIST && h("button", { type: "button", id: `more-${who}`, class: "more", "aria-expanded": String(more[who]), onclick: () => { more[who] = !more[who]; focusAfter = `more-${who}`; render(); } }, more[who] ? "Less" : "More")),
    chosen && kitOf(who, chosen, on),
    h("label", { class: "buy" }, h("span", {}, "Buy level"), h("select", { id: `buy-${who}`, onchange: (e) => setBuy(who, e.target.value) },
      h("option", { value: "" }, "Any"), state.data.buys.map((b) => h("option", { value: b, selected: on.some((p) => p.kind === "b" && p.agent === b) }, b)))));
}
const blank = (who, kind, agent = "", ability = "") => ({ side: who, kind, agent, ability, zone: 0, x: "", y: "" });

function kitOf(who, agent, on) {
  const tool = (words, piece) => draggable(h("button", {
    type: "button", class: "tool", id: `tool-${who}-${piece.kind}${piece.ability}`, "aria-pressed": String(Boolean(hand && hand.index == null && same(hand.piece, piece))), onclick: () => pickUp(piece),
  }, words), piece);
  const toggle = (words, kind) => {
    const index = pieces().findIndex((p) => p.side === who && p.kind === kind && p.agent === agent), there = index >= 0;
    return h("button", { type: "button", class: "tool toggle", id: `tool-${who}-${kind}`, "aria-pressed": String(there),
      onclick: () => (there ? remove(index) : add(blank(who, kind, agent), `${whose(who)} ${called(blank(who, kind, agent))} added.`)) }, words);
  };
  return h("div", { class: "kit" },
    h("p", {}, h("b", {}, agentName(agent)), h("span", { class: "muted" }, " Drag or press")),
    h("div", { class: "tools" }, tool("Seen at…", blank(who, "s", agent)), kit()[agent].abilities.map((a) => tool(a.name, blank(who, "c", agent, a.id))),
      toggle("Has Operator", "o"), !on.some((p) => p.agent === agent && p.kind !== "a" && p.kind !== "b") && toggle("Just playing", "a")),
    hand && hand.index == null && hand.piece.side === who && hand.piece.agent === agent && placer());
}

/** Choosing a place without the mouse. Nothing moves until the button is pressed, so typing in the list cannot place a piece. */
function placer() {
  const zones = Object.keys(mapKit().shape.zones).map((n) => [n, zoneName(n)]).sort((a, b) => a[1].localeCompare(b[1]));
  return h("form", { class: "placer", onsubmit: (e) => { e.preventDefault(); const zone = Number(e.target.elements.place.value); place(hand.piece, hand.index, zone, middle(zone)); } },
    h("label", {}, h("span", {}, `${hand.piece.kind === "c" ? "Cast from" : "Seen at"}`), h("select", { id: "place", name: "place" }, zones.map(([n, name]) => h("option", { value: n, selected: Number(n) === hand.piece.zone }, name)))),
    h("button", { type: "submit" }, hand.index == null ? "Place" : "Move"));
}

function setBuy(who, level) {
  const next = pieces().filter((p) => !(p.side === who && p.kind === "b"));
  if (level) next.push(blank(who, "b", level));
  put(next, `${whose(who)} buy level: ${level ? level.toLowerCase() : "any"}.`, `buy-${who}`);
}

function onBoard() {
  const now = pieces(), kept = savedBoards();
  return h("div", { class: "on-board" },
    h("div", { class: "tray-head" }, h("h2", {}, "Placed"), h("span", { class: "muted" }, String(now.length))),
    now.length > 0 && h("ul", {}, now.map((p, i) => h("li", { class: `${p.side} ${state.data.dropped[i] ? `rare-${state.data.dropped[i]}` : ""}` },
      h("button", { type: "button", id: `piece-${i}`, class: "piece", disabled: "aob".includes(p.kind) || (p.kind === "h" && !p.zone), "aria-pressed": String(hand?.index === i), title: "Move",
        onclick: () => pickUp(p, i) }, h("b", {}, called(p)), h("span", {}, where(p))),
      h("button", { type: "button", class: "drop", "aria-label": `Remove ${spoken(p)}`, onclick: () => remove(i) }, "×"),
      hand?.index === i && placer()))),
    h("div", { class: "tray-buttons" },
      h("button", { type: "button", id: "undo", disabled: !undo.length, onclick: takeBack }, "Undo"),
      h("button", { type: "button", id: "clear", disabled: !now.length, onclick: () => put([], "Board cleared.", "undo") }, "Clear"),
      h("button", { type: "button", id: "save", disabled: !now.length, onclick: save }, "Save"),
      h("button", { type: "button", id: "load", disabled: !kept.length, "aria-expanded": String(showSaved), onclick: () => { showSaved = !showSaved; focusAfter = "load"; render(); } }, `Saved (${kept.length})`)),
    h("p", { class: "saying", role: "status" }, saying),
    showSaved && h("ul", { class: "saved" }, kept.map((b, i) => h("li", {},
      h("button", { type: "button", onclick: () => load(b) }, h("b", {}, b.name), h("span", {}, `${b.opponent}, ${title(b.map)}`)),
      h("button", { type: "button", class: "drop", "aria-label": `Forget ${b.name}`, onclick: () => { keep(kept.filter((_, n) => n !== i)); showSaved = kept.length > 1; focusAfter = kept.length > 1 ? "load" : "save"; render(); } }, "×")))));
}

let showSaved = false;
function savedBoards() {
  try { const found = JSON.parse(localStorage.getItem(SAVED)); return Array.isArray(found) ? found : []; } catch { return []; }
}
function keep(boards) {
  try { localStorage.setItem(SAVED, JSON.stringify(boards)); return true; } catch { return false; }
}
function save() {
  const now = here(), list = pieces(), name = `${called(list[0])}${list.length > 1 ? ` and ${list.length - 1} more` : ""}, ${PARTS[Number(now.when) || 0].toLowerCase()}`;
  const board = { name, opponent: teamName(), ...Object.fromEntries([...CHOICES, "risk"].map((k) => [k, now[k]])) };
  const rest = savedBoards().filter((b) => [...CHOICES, "risk"].some((k) => (b[k] ?? "") !== board[k]));
  saying = keep([board, ...rest]) ? "Saved in this browser." : "This browser would not save it.";
  focusAfter = "save";
  render();
}
function load({ name, opponent, ...board }) {
  forget();
  showSaved = false;
  focusAfter = "load";
  go({ risk: "", ...board }); // boards saved before the slider have no stop
}
/** A different opponent, map or saved board starts a new history. */
function forget() { undo = []; change = ""; hand = null; }

// ---- the map
function drawBoard(board) {
  const { map, picture, shape, places } = mapKit(), width = board.clientWidth, height = board.clientHeight, view = wholeMap(shape, 120);
  const unit = Math.max(view.width / width, view.height / height), px = (n) => n * unit;
  view.left -= (width * unit - view.width) / 2; view.top -= (height * unit - view.height) / 2; view.width = width * unit; view.height = height * unit;
  const now = pieces(), placed = now.map((p, i) => ({ p, i })).filter(({ p }) => p.zone && shape.zones[p.zone]), taken = [], spots = [];
  const puts = Object.entries(shape.zones).map(([n, zone]) => s("path", {
    class: "put", "data-zone": n, d: zone.shape.map((loop) => `M${loop.map((q) => at(q).join(" ")).join("L")}Z`).join(""), "fill-rule": "evenodd", "stroke-width": px(1.5),
    onclick: (e) => hand && place(hand.piece, hand.index, Number(n), spotOf(e)),
  }, s("title", {}, zoneName(n))));
  const marks = placed.map(({ p, i }) => {
    let [x, y] = at(p.x === "" ? middle(p.zone) : [p.x, p.y]);
    for (let n = 0; n < 12 && spots.some(([a, b]) => Math.hypot(a - x, b - y) < px(34)); n++) x += px(18); // two pieces on one spot sit side by side
    spots.push([x, y]);
    taken.push([x - px(20), y - px(20), px(40), px(p.kind === "c" ? 56 : 40)]);
    const node = s("g", { class: `on-map ${p.side} ${p.kind}${hand?.index === i ? " held" : ""}`, onclick: () => pickUp(p, i) },
      s("title", {}, spoken(p)),
      p.kind === "c" ? s("rect", { class: "ring", x: x - px(17), y: y - px(17), width: px(34), height: px(34), rx: px(5), "stroke-width": px(3) }) : s("circle", { class: "ring", cx: x, cy: y, r: px(18), "stroke-width": px(3) }),
      p.agent ? s("image", { href: portrait(agentName(p.agent)), x: x - px(15), y: y - px(15), width: px(30), height: px(30) }) : s("text", { x, y: y + px(5), "font-size": px(14) }, "OP"),
      p.kind === "c" && s("text", { class: "what", x, y: y + px(32), "font-size": px(13), "stroke-width": px(4) }, abilityName(p)));
    return draggable(node, p, i);
  });
  // Only casts our test could predict get a mark, and a likelier one is larger.
  const next = state.data.events.casts.map((c, i) => ({ ...c, rank: i + 1 })).filter((c) => c.uses === "board" && shape.zones[c.zone]), piles = new Map();
  const dots = next.map((c) => {
    const r = 8 + c.rate / 12, start = at(middle(c.zone)), pile = piles.get(c.zone) ?? 0;
    let [x, y] = [start[0] + px(pile), start[1]];
    piles.set(c.zone, pile + 2 * r + 3);
    for (let n = 0; n < 6 && spots.some(([a, b]) => Math.hypot(a - x, b - y) < px(20 + r)); n++) y -= px(14);
    taken.push([x - px(r), y - px(r), px(2 * r), px(2 * r)]);
    return s("g", { class: "next-mark" }, s("title", {}, `${c.agent} ${c.ability}, cast from ${c.place} next: ${outOf(c)} similar rounds`), s("circle", { cx: x, cy: y, r: px(r), "stroke-width": px(2) }), s("text", { x, y: y + px(5), "font-size": px(14) }, String(c.rank)));
  });
  // Suggestions are see-through until they are pressed. The list under the map holds the same ones.
  const faint = offered().filter((p) => shape.zones[p.zone]).map((p) => {
    let [x, y] = at(middle(p.zone));
    for (let n = 0; n < 12 && spots.some(([a, b]) => Math.hypot(a - x, b - y) < px(34)); n++) x += px(18);
    spots.push([x, y]);
    taken.push([x - px(20), y - px(20), px(40), px(p.ability ? 56 : 40)]);
    return s("g", { class: `on-map idea o ${p.kind}`, "data-idea": idOf(p), opacity: 0.55, onclick: () => accept([p]) }, s("title", {}, `Suggested: ${p.name}, ${p.place}. Press to place.`),
      p.ability ? s("rect", { class: "ring", x: x - px(17), y: y - px(17), width: px(34), height: px(34), rx: px(5), "stroke-width": px(3), "stroke-dasharray": `${px(6)} ${px(4)}` })
        : s("circle", { class: "ring", cx: x, cy: y, r: px(18), "stroke-width": px(3), "stroke-dasharray": `${px(6)} ${px(4)}` }),
      s("image", { href: portrait(agentName(p.agent)), x: x - px(15), y: y - px(15), width: px(30), height: px(30) }),
      p.ability && s("text", { class: "what", x, y: y + px(32), "font-size": px(13), "stroke-width": px(4) }, abilityName(p)));
  });
  board.replaceChildren(s("svg", { viewBox: viewBox(view), role: "group", "aria-label": "Map. The lists beside it hold every piece and every number." },
    ground(map, picture, shape, px(2)), s("g", trim(map, picture), puts), s("g", { class: "names" }, placeLabels(places ?? [], px, taken, view, [])), dots, faint, marks));
  board.classList.toggle("placing", Boolean(hand));
}

const partOf = () => Number(here().when) || 0;
function clock() {
  return h("div", { class: "parts", role: "group", "aria-label": "Part of the round" }, PARTS.map((words, i) => h("button", {
    type: "button", id: `part-${i}`, "aria-pressed": String(i === partOf()),
    onclick: () => { change = `${words}.`; focusAfter = `part-${i}`; ours({ when: i ? String(i) : "" }); },
  }, h("b", {}, words))));
}

// ---- suggestions: places for our side, picked from spots we counted
const STOPS = ["Safe", "Mostly safe", "Usual", "Mostly risky", "Risky"]; // the slider, from -2 to 2
const keyOf = (now) => JSON.stringify([...CHOICES, "risk"].map((k) => now[k]));
const idOf = (p) => `idea-${p.kind}-${p.agent}-${p.ability}`.replace(/[^a-z0-9-]/g, "");
const isOn = (p, list) => list.some((q) => q.side === "o" && ["kind", "agent", "ability", "zone"].every((k) => p[k] === q[k]));
/** One plan's picks that are not on the board yet. */
const left = (plan, list = pieces()) => (plan ?? []).filter((p) => !isOn(p, list));
const offered = () => left(ideas?.plans?.[ideas.shown]);

/** Ask for a setup. `counted` is for the slider: it uses our own counts, never the AI, and leaves the screen as it is until they arrive. */
async function suggest(counted = false) {
  const key = keyOf(here()), shown = counted ? ideas.shown : 0;
  if (!counted) { ideas = { key, waiting: true }; focusAfter = "ideas-say"; render(); }
  const { picks, plan_b: other, ...found } = await press(`${state.data.query.replace("/api/board", "/api/suggest")}&risk=${here().risk}${counted ? "&counted=1" : ""}`);
  if (ideas?.key !== key) return; // the board changed while the AI was thinking
  ideas = { key, ...found, plans: picks?.length ? [picks, other?.picks] : null, when: other?.switch, shown: other ? shown : 0 };
  if (here().view !== "whatif") return;
  if (!counted && ["ideas-say", undefined, ""].includes(document.activeElement?.id)) focusAfter = picks?.length ? idOf(picks[0]) : "ideas-say";
  render();
}

/** Move the slider. A setup on screen is picked again at the new stop. */
async function setRisk(stop) {
  const risk = stop ? String(stop) : "", again = Boolean(ideas?.plans);
  ideas = again ? { ...ideas, key: keyOf({ ...here(), risk }) } : null;
  focusAfter = "risk";
  await ours({ risk });
  if (again && ideas) suggest(true);
}

/** Put suggestions on the board. What the other plan had placed for the same agents makes way, and the rest stays. */
function accept(picks) {
  const { plans, shown } = ideas, moving = new Set(picks.map((p) => p.agent)), other = plans[1 - shown] ?? [];
  const stays = pieces().filter((q) => !(q.side === "o" && moving.has(q.agent) && isOn(q, other.map((p) => ({ ...p, side: "o" }))) && !isOn(q, plans[shown].map((p) => ({ ...p, side: "o" })))));
  const next = [...stays, ...picks.map((p) => ({ side: "o", kind: p.kind, agent: p.agent, ability: p.ability, zone: p.zone, x: middle(p.zone)[0], y: middle(p.zone)[1] }))];
  const rest = left(plans[shown], next), more = left(other, next).length > 0;
  ideas = rest.length || more ? { ...ideas, key: keyOf({ ...here(), board: write(next) }) } : null;
  put(next, picks.length > 1 ? `${picks.length} suggestions placed.` : `Our ${picks[0].name} added, ${picks[0].place}.`, rest.length ? idOf(rest[0]) : more ? `plan-${1 - shown}` : "suggest");
}

/** The coach's own taste, not a forecast: it only changes which counted places come first. */
function slider(waiting) {
  const stop = Number(here().risk);
  return h("div", { class: "risk", title: "Safe: places that met the first fight less often. Risky: more often. It is not a forecast." }, h("span", {}, "Safe"),
    h("input", { type: "range", id: "risk", min: -2, max: 2, step: 1, value: stop, disabled: waiting, "aria-label": "Safe to risky", "aria-valuetext": STOPS[stop + 2],
      oninput: (e) => e.target.setAttribute("aria-valuetext", STOPS[Number(e.target.value) + 2]), onchange: (e) => setRisk(Number(e.target.value)) }),
    h("span", {}, "Risky"), !state.data.slider_held && h("small", {}, "Not proven to hold in later matches"));
}

/** What one pick's card says under its name. An agent that stays was counted for plan A, so its count is there. */
const counts = (p) => (p.stays ? `Stays at ${p.place}` : `${p.ability ? "Cast from " : ""}${p.place}, won ${p.won}/${p.of}${p.wider ? " in less similar rounds" : ""}${
  p.ability ? "" : `, ${partOf() > 1 ? "next" : "first"} fight ${p.fights}/${p.of}`}`);

function suggestions() {
  const found = ideas, waiting = Boolean(found?.waiting), plans = found?.plans, picks = offered();
  const says = waiting ? "This can take a minute." : !found ? "" : found.failed ?? [found.by === "ai" ? "Picked by AI." : found.why, found.ours && `Our five: ${found.ours.join(", ")}.`].filter(Boolean).join(" "); // without a key there is nothing to say
  return h("section", { class: "ideas", "aria-label": "Suggestions" },
    h("div", { class: "ideas-head" }, h("button", { type: "button", id: "suggest", class: "ai-button", disabled: waiting, onclick: () => suggest() }, waiting ? spinner() : clipboard(), waiting ? "Thinking…" : "Suggest setup"),
      slider(waiting), h("p", { id: "ideas-say", role: "status", tabindex: -1 }, says)),
    plans && h("div", { class: "plans" },
      plans[1] && h("div", { class: "plan-pick", role: "group", "aria-label": "Plan" }, ["Plan A", "Plan B"].map((words, i) => h("button", { type: "button", id: `plan-${i}`, "aria-pressed": String(i === found.shown),
        onclick: () => { ideas.shown = i; focusAfter = `plan-${i}`; render(); } }, words))),
      picks.length > 1 && h("button", { type: "button", class: "clear", id: "place-all", onclick: () => accept(picks) }, "Place all"),
      h("button", { type: "button", class: "clear", id: "hide-ideas", onclick: () => { ideas = null; focusAfter = "suggest"; render(); } }, "Hide"),
      (found.shown === 1 || !picks.length) && h("p", {}, [found.shown === 1 && found.when, !picks.length && "All on the board."].filter(Boolean).join(" "))),
    picks.length > 0 && h("ul", {}, picks.map((p) => h("li", {}, h("button", { type: "button", id: idOf(p), class: "idea-card", title: "Place it", onclick: () => accept([p]) }, face(agentName(p.agent)),
      h("span", {}, h("b", {}, p.name), p.player && h("span", { class: "plays" }, p.player), h("span", { class: "muted" }, counts(p)), p.job && h("span", {}, p.job)))))),
    found?.sent && sentData(sent, found.sent, true));
}

// ---- the numbers
const outOf = (c) => `${c.k}/${c.n}`;
const range = (c) => `likely ${c.low} to ${c.high}%`;
const usual = (c) => (c.normal.n ? `Normal ${c.normal.rate}% (${c.normal.k}/${c.normal.n})` : "No normal rate");

const tested = (c) => c.uses === "board";
const share = (c) => (tested(c) ? c.rate : c.n ? (100 * c.k) / c.n : 0);
/** The whole evidence for one line, for a pointer or a screen reader. */
const spelled = (c) => `${tested(c) ? `${c.rate}%, ${range(c)}, from ${outOf(c)}` : outOf(c)}. ${usual(c)}.`;

/** The count drawn to scale, with a mark where every team's normal rate is. A tested rate also shows its likely range. */
const gauge = (c) => h("span", { class: "gauge", role: "img", "aria-label": spelled(c) },
  tested(c) && h("i", { class: "range", style: `left:${c.low}%;width:${c.high - c.low}%` }), h("i", { class: "fill", style: `width:${share(c)}%` }),
  c.normal.n > 0 && h("i", { class: "normal", style: `left:${c.normal.rate}%` }));

/** One result on one line: what, how often, and the bar. Every line reads the same way. */
function line(c, words, { agent, mark, below } = {}) {
  return h("li", { class: { board: "ours", "too few": "few" }[c.uses] ?? "usual", title: spelled(c) },
    agent && h("span", { class: "who" }, face(agent), mark && h("i", {}, String(mark))),
    h("span", { class: "what" }, h("b", {}, words), below && h("small", {}, below), c.uses === "too few" && h("small", { class: "doubt" }, "Too few to say")),
    h("span", { class: "much" }, tested(c) && [h("small", {}, outOf(c)), " "], h("b", {}, tested(c) ? `${c.rate}%` : outOf(c))), gauge(c));
}

/** Plants are counted over the whole round, so later on the spike may be down already. */
const late = () => (partOf() > 1 ? "The spike may already be down" : "");
const pool = (scope) => (scope === "opponent" ? teamName() : "every team");

/** Which past rounds the numbers come from. The pieces that were too rare are marked where they are listed, in Placed. */
function matched() {
  const { rounds, matches, exact, scope, wide, dropped } = state.data, rare = dropped.filter(Boolean).length;
  return [
    h("p", { class: "sub" }, h("b", {}, plural(rounds, pieces().length ? "similar round" : "round")), `, ${plural(matches, "match", "matches")}, ${pool(scope)}${wide.on ? `, with ${wide.name}` : ""}`,
      !pieces().length && scope === "league" && ` (${teamName()} has ${exact.opponent})`),
    rare > 0 && h("p", { class: "doubt" }, `${rare}/${plural(dropped.length, "piece")} too rare to match exactly`)];
}

/** Everything the board says, beside the map, one line each. A rate is only shown where our test says the board predicts it. */
function info() {
  const { events, part, next } = state.data, kill = ["setup", "0-20s"].includes(part) ? "first" : "next", they = here().side === "attack";
  const casts = events.casts.some(tested) ? events.casts : events.casts.toSorted((a, b) => b.k / b.n - a.k / a.n);
  const every = [events.win, events.kill, events.plant, ...events.site, ...(next ? events.casts : [])];
  const all = box("Info", matched(), change && h("p", { class: "unseen", role: "status" }, change),
    h("div", {}, h("ul", { class: "odds" }, line(events.win, "Our wins"), line(events.kill, `Our ${kill} kill`), line(events.plant, they ? "Their plants" : "Our plants", { below: late() })),
    events.site.length > 0 && h("ul", { class: "odds split" }, events.site.map((r) => line(r, r.site)))),
    next && h("div", {}, h("h3", { class: "group" }, "Next casts"), casts.length ? h("ul", { class: "odds" }, casts.map((c, i) => line(c, c.ability, { agent: c.agent, mark: tested(c) && i + 1, below: `From ${c.place}` })))
      : h("p", { class: "muted" }, "Too few rounds to say.")),
    h("ul", { class: "odds-key" }, h("li", {}, h("i", { class: "normal" }), "Normal, every team"),
      every.some(tested) && h("li", {}, h("i", { class: "tested" }), "Tested, pulled toward normal"), every.some((c) => !tested(c)) && h("li", {}, h("i", { class: "past" }), "Past counts, not a prediction")));
  all.classList.add("info");
  return all;
}

let match_up_was = ""; // the match-up the open kits belong to
export function render() {
  const now = here(), match_up = [now.league, now.team, now.map, now.side].join();
  if (match_up_was !== match_up) { if (match_up_was) forget(); match_up_was = match_up; open = { t: "", o: "" }; }
  const is = about(now);
  if (mine && mine.board !== is.board) forget(); else if (mine && mine.rest !== is.rest) change = "";
  mine = is;
  if (ideas && ideas.key !== keyOf(now)) ideas = null; // made for another board
  const board = h("div", { class: "board" }), held = focusAfter ?? document.activeElement?.id;
  screen.replaceChildren(h("div", { class: "page what-if" },
    h("div", { class: "beside" }, box("Setup", clock(), h("div", { class: "set-up" }, tray(), h("div", { class: "set-up-map" }, board, suggestions()))), info())));
  drawBoard(board);
  const to = held && document.getElementById(held); // a piece with no place cannot be moved, so go to its remove button
  if (to) (to.disabled ? to.nextElementSibling?.disabled === false ? to.nextElementSibling : screen.querySelector(".faces button") : to).focus({ preventScroll: held !== "place" });
  focusAfter = null;
}

export function keys(e) {
  if (e.key === "Escape" && hand) { const { index } = hand; hand = null; focusAfter = index != null ? `piece-${index}` : null; render(); }
  const index = e.target.id?.startsWith("piece-") ? Number(e.target.id.slice(6)) : -1;
  if (index >= 0 && (e.key === "Delete" || e.key === "Backspace")) { e.preventDefault(); remove(index); }
}
addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "z" && here().view === "whatif" && !e.target.closest?.("input, textarea")) { e.preventDefault(); takeBack(); }
});
