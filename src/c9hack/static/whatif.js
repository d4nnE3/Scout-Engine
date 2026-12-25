// What If: set up a situation on the map and see what happened in past rounds like it. Every move asks the app again.
import { h, howTo, plural, points, portrait, s, title } from "./dom.js";
import { at, ground, placeLabels, trim, viewBox, wholeMap } from "./map.js";
import { chips, rests, sending, text } from "./report.js";
import { go, here, league, mapKit, namedFor, screen, state, teamName, tellPlace, zoneName } from "./state.js";

const PARTS = ["Before it starts", "First 20 s", "20 to 40 s", "After 40 s"];
const FIVE = 5, SHORT_LIST = 10; // agents a side, and portraits shown before "More"
const SMALL_TEST = 10; // under this many matches, the page says the test of the board may be luck
const SAVED = "scout-engine-boards"; // kept by this browser, on this computer only
const PLAN = { plan: "Run this", why: "Why", next: "What they may do next", risk: "What could go wrong", alternative: "Or try" };
const MODES = { ours: "Our plan", theirs: "Counter their setup" };

let open = { t: "", o: "" }; // the agent whose kit is open, for each side
let hand = null; // the piece being placed: { piece, index } where index is the piece it replaces, or null
let more = { t: false, o: false };
let undo = []; // earlier boards of this page, newest last
let change = null; // what the last move did: { words, rounds, scope }
let mine = null; // the board, part and season `undo` and `change` belong to
let focusAfter = null;
let plan = null; // the AI's answer: { query, mode, answer } or { ..., waiting: true }
let saying = ""; // a short message, such as "Saved"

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
  change = { words, rounds: state.data.rounds, scope: state.data.scope };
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
  const attacks = (here().side === "attack") === (who === "t");
  return h("div", { class: `tray-team ${who}` },
    h("div", { class: "tray-head" }, h("h2", {}, who === "t" ? teamName() : "Our side"), h("span", { class: "muted" }, `${attacks ? "attacks" : "defends"}, ${team.size}/${FIVE}`)),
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
    h("p", {}, h("b", {}, agentName(agent)), h("span", { class: "muted" }, " Drag, or press and choose a place")),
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
    h("div", { class: "tray-head" }, h("h2", {}, "On the board"), h("span", { class: "muted" }, String(now.length))),
    now.length ? h("ul", {}, now.map((p, i) => h("li", { class: p.side },
      h("button", { type: "button", id: `piece-${i}`, class: "piece", disabled: "aob".includes(p.kind) || (p.kind === "h" && !p.zone), "aria-pressed": String(hand?.index === i), title: "Move",
        onclick: () => pickUp(p, i) }, h("b", {}, called(p)), h("span", {}, where(p))),
      h("button", { type: "button", class: "drop", "aria-label": `Remove ${spoken(p)}`, onclick: () => remove(i) }, "×"),
      hand?.index === i && placer())))
      : h("p", { class: "muted" }, "Nothing yet. Pick an agent above."),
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
  const board = { name, opponent: teamName(), ...Object.fromEntries(["league", "team", "map", "side", "when", "board", "wide"].map((k) => [k, now[k]])) };
  const rest = savedBoards().filter((b) => ["league", "team", "map", "side", "when", "board", "wide"].some((k) => b[k] !== board[k]));
  saying = keep([board, ...rest]) ? "Saved in this browser." : "This browser would not save it.";
  focusAfter = "save";
  render();
}
function load({ name, opponent, ...board }) {
  forget();
  showSaved = false;
  focusAfter = "load";
  go(board);
}
/** A different opponent, map or saved board starts a new history. */
function forget() { undo = []; change = null; hand = null; }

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
  board.replaceChildren(s("svg", { viewBox: viewBox(view), role: "group", "aria-label": "Map. The lists beside it hold every piece and every number." },
    ground(map, picture, shape, px(2)), s("g", trim(map, picture), puts), s("g", { class: "names" }, placeLabels(places ?? [], px, taken, view, [])), dots, marks));
  board.classList.toggle("placing", Boolean(hand));
}

const partOf = () => Number(here().when) || 0;
function clock() {
  const with_habits = state.data.habits.length;
  return h("div", { class: "parts", role: "group", "aria-label": "Part of the round" }, PARTS.map((words, i) => h("button", {
    type: "button", id: `part-${i}`, "aria-pressed": String(i === partOf()),
    onclick: () => { change = { words: `Now ${words.toLowerCase()}.`, rounds: state.data.rounds, scope: state.data.scope }; focusAfter = `part-${i}`; ours({ when: i ? String(i) : "" }); },
  }, h("b", {}, words), i === partOf() && h("small", {}, plural(with_habits, "habit", "habits")))));
}

// ---- the numbers
const outOf = (c) => `${c.k}/${c.n}`;
const range = (c) => `likely ${c.low} to ${c.high}%`;
const usual = (c) => (c.normal.n ? `Normal ${c.normal.rate}% (${c.normal.k}/${c.normal.n})` : "No normal rate");

/** One number. The board's own rate is bright; a normal rate is quiet and says what it is. `of` names the rounds counted, when not all of them. */
function number(c, words, detail, of = "") {
  const few = c.uses === "too few", ours = c.uses === "board";
  return h("div", { class: `number ${ours ? "ours" : few ? "few" : "usual"}` },
    h("div", {}, h("h3", {}, words), detail && h("p", {}, detail),
      few ? h("p", {}, `Too few rounds${of} to say. ${usual(c)}`)
        : ours ? h("p", {}, `Seen in ${outOf(c)}${of && ` rounds${of}`}, ${plural(c.matches, "match", "matches")}. ${usual(c)}`)
        : h("p", {}, `${c.normal.k}/${c.normal.n}${of && ` rounds${of}`}, ${plural(c.normal.matches, "match", "matches")}. Here ${outOf(c)}, ${plural(c.matches, "match", "matches")}`)),
    h("p", { class: "figure" }, h("b", {}, few ? outOf(c) : `${ours ? c.rate : c.normal.rate}%`), h("span", {}, few ? "seen" : ours ? range(c) : `normal, ${range(c.normal)}`)));
}

function sites(rows) {
  if (!rows.length) return null;
  const uses = rows.some((r) => r.uses === "board") ? "board" : rows[0].uses;
  return h("div", { class: `sites ${{ board: "ours", "too few": "few" }[uses] ?? "usual"}` }, h("h3", {}, "If planted, where"),
    h("table", {}, h("thead", {}, h("tr", {}, ["Site", uses === "board" ? "Rate" : "Normal", "Likely", "Seen here", ...(uses === "board" ? ["Normal"] : [])].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, rows.map((r) => {
        const own = r.uses === "board" ? r : r.normal;
        return h("tr", {}, h("th", { scope: "row" }, r.site), h("td", {}, h("b", {}, `${own.rate}%`), uses !== "board" && h("small", {}, ` ${r.normal.k}/${r.normal.n}`)), h("td", {}, `${own.low} to ${own.high}%`), h("td", {}, outOf(r)),
          uses === "board" && h("td", {}, `${r.normal.rate}%`, h("small", {}, ` ${r.normal.k}/${r.normal.n}`)));
      }))),
    h("p", { class: "muted" }, `Of plants, not rounds. ${plural(rows[0].matches, "match", "matches")} seen here${uses === "too few" ? ". Too few to say" : ""}.${late()}`));
}

/** Plants are counted over the whole round, so later on the spike may be down already. */
const late = () => (partOf() > 1 ? " The spike may already be down by now." : "");

function changed() {
  const { rounds, scope } = state.data;
  if (!change) return null;
  const other = scope !== change.scope;
  return h("p", { class: "changed", role: "status" }, h("b", {}, change.words), ` ${plural(rounds, "similar round")}, was ${change.rounds}.`,
    other && h("span", {}, ` These are now ${pool()}, so do not compare them with the last numbers.`));
}
const pool = () => (state.data.scope === "opponent" ? `${teamName()}'s own rounds` : "the whole league's rounds");

function matched() {
  const { rounds, matches, matched: used, ignored, exact, scope } = state.data;
  return h("div", { class: "similar" },
    h("p", { class: "how-many" }, h("b", {}, String(rounds)), ` ${used.length ? "similar " : ""}${rounds === 1 ? "round" : "rounds"} in ${plural(matches, "match", "matches")}`),
    h("p", { class: "muted" }, `${title(pool())}${state.data.wide.on ? `, ${state.data.wide.name} added` : ""}`),
    !pieces().length && state.data.scope === "league" && h("p", { class: "exact" }, h("b", {}, exact.opponent ? `Only ${plural(exact.opponent, "round")} from ${teamName()}` : `${teamName()} has no rounds here`), ", so these are from every team."),
    ignored.length > 0 && h("p", { class: "exact" }, h("b", {}, exact.league ? `Only ${plural(exact.league, "round")} had everything on the board` : used.length ? "No round had everything on the board" : "Too few rounds had any of this"), exact.league ? ` (${exact.opponent} from ${teamName()}), so we left some out.` : used.length ? ", so we left some out." : `. These are all ${scope === "opponent" ? "their" : "the league's"} rounds here.`),
    [["Matched", used], ["Ignored", ignored]].map(([words, list]) => list.length > 0 && h("div", { class: `tags ${words.toLowerCase()}` }, h("b", {}, words), h("ul", {}, list.map((t) => h("li", {}, t))))));
}

function results() {
  const { events, part, next, covered } = state.data, kill = ["setup", "0-20s"].includes(part) ? "first" : "next";
  const three = [[events.win, "Our side wins"], [events.plant, "Spike planted", late()], [events.kill, `Our side gets the ${kill} kill`]];
  const helped = three.filter(([c]) => c.uses === "board"), quiet = three.filter(([c]) => c.uses !== "board");
  const plain = events.site.some((r) => r.uses === "board"), castsHelp = events.casts.some((c) => c.uses === "board");
  // Whatever our test found a board can predict comes first.
  const cast_next = next && [h("h2", { class: "group" }, `They cast next, ${PARTS[partOf() + 1].toLowerCase()}`), !castsHelp && events.casts.length > 0 && h("p", { class: "muted" }, events.casts.every((c) => c.uses === "untested") ? "Not tested for a board like this." : "The board did not help predict these."),
    events.casts.length ? h("ol", { class: "casts" }, events.casts.map((c, i) => h("li", {}, h("span", { class: `next-number ${c.uses}` }, String(i + 1)), number(c, `${c.agent} ${c.ability}`, `cast from ${c.place}`, ` with ${c.agent}`))))
      : h("p", { class: "muted" }, "Too few rounds to say.")];
  return h("section", { class: "side list results", "aria-label": "What happened in similar rounds" }, h("div", { class: "scroll", tabindex: -1 },
    changed(), matched(),
    (helped.length > 0 || plain) && [h("h2", { class: "group" }, "In rounds like this"), helped.map(([c, words]) => number(c, words)), plain && sites(events.site)],
    castsHelp && cast_next,
    (quiet.length > 0 || !plain) && [h("h2", { class: "group" }, covered ? "Go by the normal rate" : "Beside the normal rate"), h("p", { class: "muted" }, notes()),
      quiet.map(([c, words, more]) => number(c, words, more)), !plain && sites(events.site)],
    !castsHelp && cast_next,
    h("div", { class: "foot" }, tested())), footer());
}

/** Why the normal rate is shown. A board our test never tried must not be called tested. */
function notes() {
  if (!state.data.tested) return "The board has not been tested on this league yet.";
  if (state.data.by_vote) return "Fewer than 4 of our 7 other leagues showed that buy levels help predict these.";
  if (state.data.covered) return "In our test, a board like this did not help predict these.";
  if (state.data.wide.on && pieces().length && pieces().every((p) => p.kind === "b")) return "Buy levels were not tested with last season added. Compare the counts.";
  return pieces().length ? "Not tested. We tested small boards of agents and abilities, and buy levels on their own. Compare the counts." : "Nothing is placed yet. Compare their count with everyone's.";
}

const EVENTS = { win: "who wins", plant: "if the spike is planted", site: "which site", kill: "who gets the next kill", casts: "what they cast next" };
function tested() {
  const found = state.data.tested;
  if (!found) return points(["Not tested yet.", `Run uv run c9hack build${league().id === "gc-na-2026" ? "" : ` --league ${league().id}`} to test the board on this league.`]);
  const when = (parts) => (parts.length === PARTS.length ? "in every part of the round" : parts.map((p) => PARTS[["setup", "0-20s", "20-40s", "40s+"].indexOf(p)].toLowerCase()).join(", "));
  const list = (helped) => Object.entries(helped).filter(([, parts]) => parts.length).map(([event, parts]) => h("li", {}, `${EVENTS[event]}, ${when(parts)}`));
  const good = list(found.helped), buys = found.buys && list(found.buys.helped);
  return [points(["Tested", `on the ${found.matches} newest matches, from ${found.from}. ${good.length ? "Agents and abilities beat the normal rate only for:" : "Agents and abilities never beat the normal rate."}`]),
    good.length > 0 && h("ul", { class: "helped" }, good),
    buys && points(["Buy levels", `on their own ${buys.length ? "beat it for:" : "never beat it."}`]), buys?.length > 0 && h("ul", { class: "helped" }, buys),
    found.buys?.by_vote && points(["Decided by", "our seven other leagues, because we had already looked at this league's newest matches."]),
    found.matches < SMALL_TEST && points(["A small test:", "with this few matches, it may be luck."])];
}

function footer() {
  const { ai } = state.data, waiting = plan?.waiting;
  return h("footer", { class: "caution plan-buttons" },
    ai.on ? Object.entries(MODES).map(([mode, words]) => h("button", { type: "button", id: `plan-${mode}`, disabled: waiting, onclick: () => ask(mode) }, waiting && plan.mode === mode ? "Writing…" : words))
      : h("button", { type: "button", id: "see-habits", onclick: () => jump("habits") }, "Habits and counters"),
    howTo(
      ["Similar rounds:", "past rounds with the same pieces. Under 20, we drop pieces in a fixed order and say which."],
      ["Our side:", `whoever played ${teamName()} in those rounds, not only Cloud9.`],
      ["Normal:", "every team's rounds on this map and side."],
      ["The bright rate", "is pulled toward normal when rounds are few, so it can differ from the count beside it."],
      ["Seen at:", "a player must be alive to be seen, so later parts favor whoever is still up."],
      ["Not a cause:", "these rounds looked alike. That does not show the setup won or lost them."]));
}
const jump = (id) => { const node = document.getElementById(id); node?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); node?.focus({ preventScroll: true }); };

// ---- under the board: habits, the plan, and rounds to watch
function habits() {
  const VERDICT = { "held up": "Held up", faded: "Less often now" };
  return h("section", { class: "panel" }, h("h2", { class: "group", id: "habits", tabindex: -1 }, "Their habits in this part"),
    state.data.habits.length ? h("ul", { class: "board-habits" }, state.data.habits.map((t) => h("li", { class: t.on_board ? "on" : null },
      h("h3", {}, [t.player && `${t.player}:`, t.agent, t.action].filter(Boolean).join(" "), " ", h("span", { class: `verdict ${{ "held up": "held", faded: "faded" }[t.verdict] ?? "unsure"}` }, VERDICT[t.verdict] ?? "Not tested yet")),
      h("p", { class: "muted" }, `${t.zone ? `${t.piece.kind === "h" ? "Seen at" : "Cast from"} ${tellPlace(t)}` : "On any map"}: ${t.earlier.rounds}/${t.earlier.of} ${t.basis}${t.later.of ? `, then ${t.later.rounds}/${t.later.of}` : ""}.`),
      t.doubt && h("p", { class: "doubt" }, t.doubt),
      h("p", {}, h("b", {}, "Counter: "), namedFor(t, t.counter)),
      t.on_board ? h("p", { class: "muted" }, "On the board") : h("button", { type: "button", class: "clear", id: `habit-${t.number}`, onclick: () => addHabit(t) }, "Put on the board"))))
      : h("p", { class: "muted" }, `We found no habit of theirs in this part of the round on ${title(state.data.map)}.`));
}
function addHabit({ piece }) {
  const [x, y] = middle(piece.zone), next = { side: "t", kind: piece.kind, agent: piece.agent, ability: piece.ability, zone: piece.zone, x, y };
  const team = new Set([...pieces().filter((p) => p.side === "t" && p.kind !== "b").map((p) => p.agent), next.agent].filter(Boolean));
  if (team.size > FIVE) { saying = "They already have five agents on the board."; focusAfter = `habit-${piece.number}`; return render(); }
  add(next, `Their ${called(next)} added${next.zone ? `, ${where(next)}` : ""}.`);
}

function rounds() {
  const { examples, rounds: all } = state.data;
  return h("section", { class: "panel" }, h("h2", { class: "group" }, "Rounds to watch"),
    h("p", { class: "muted" }, all > examples.length ? `The ${examples.length} newest of ${all} similar rounds.` : `All ${all}.`),
    h("table", { class: "plain" }, h("thead", {}, h("tr", {}, ["Match", "Round", "Spike", `${here().side === "attack" ? "Attack" : "Defense"} won?`].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, examples.map((r) => h("tr", {}, h("td", {}, h("b", {}, `${r.them} vs ${r.us}`), h("br"), h("span", { class: "muted" }, `${r.date}, match ${r.match}`)), h("td", {}, String(r.round)), h("td", {}, r.planted ? "Planted" : "No plant"), h("td", {}, r.won ? "No" : "Yes"))))));
}

async function ask(mode) {
  const { query } = state.data, address = `${query.replace("/api/board?", "/api/plan?")}&mode=${mode}`;
  plan = { query, mode, waiting: true };
  focusAfter = "plan-says";
  render();
  jump("plan-says");
  let answer;
  try {
    const got = await fetch(address, { method: "POST" });
    answer = await got.json();
    if (!got.ok) answer = { plan: null, why: answer.title };
  } catch {
    answer = { plan: null, why: "The app did not answer. Is it still running?" };
  }
  plan = { query, mode, answer };
  if (here().view === "whatif") {
    if (document.activeElement === document.body || document.activeElement?.id === "plan-says") focusAfter = "plan-says";
    render();
  }
}

function planPanel() {
  const { ai } = state.data, answer = plan?.answer, written = answer?.plan, old = plan && plan.query !== state.data.query;
  const says = plan?.waiting ? ["Writing.", "This can take a few minutes. You can keep using the board."]
    : written ? ["Written by AI from the counts shown.", "The app filled in every count and checked that each point names its evidence."]
    : answer ? ["No AI plan.", answer.why] : ai.on ? ["No plan yet.", "Choose one. The AI sees this board's counts, and may look up a few more."]
    : ["AI plans are off.", "Their habits and our counters work without it. To turn it on, set ANTHROPIC_API_KEY before starting the app."];
  const item = (b) => [h("p", {}, text(b.parts)), h("p", { class: "rests" }, "Rests on ", rests(b.rests_on))];
  return h("section", { class: `panel plan report-part${old ? " old" : ""}` }, h("h2", { class: "group" }, plan ? MODES[plan.mode] : "Plan"),
    old && h("p", { class: "out-of-date" }, h("b", {}, "Out of date."), " This was asked for an earlier board. Ask again for this one."),
    h("p", { id: "plan-says", tabindex: -1, role: "status", class: written ? "ai" : "muted" }, h("b", {}, says[0]), " ", says[1]),
    ai.on && h("div", { class: "report-buttons" }, Object.entries(MODES).map(([mode, words]) => h("button", { type: "button", disabled: plan?.waiting, onclick: () => ask(mode) }, words))),
    written && [h("ul", {}, written.items.map((b) => h("li", { class: b.name }, h("h3", {}, `${PLAN[b.name]}: ${b.label}`, " ", chips(b.verdicts)), item(b)))),
      h("h2", { class: "group" }, "Notes on the numbers"), h("ul", {}, written.notes.map((b) => h("li", {}, h("h3", {}, b.label), item(b))))],
    answer?.sent ? sending(answer.sent, "See exactly what was sent") : ai.on && !plan && wouldSend());
}

/** What would be sent, fetched only when the coach opens it. */
function wouldSend() {
  const node = h("details", { class: "sent" }, h("summary", { class: "lively" }, "See exactly what would be sent first"));
  node.addEventListener("toggle", async () => {
    if (!node.open || node.children.length > 1) return;
    const got = await fetch(`${state.data.query.replace("/api/board?", "/api/plan?")}&mode=ours`).then((r) => r.json()).catch(() => null);
    const full = got?.sends && sending(got.sends, "");
    node.append(...(full ? [...full.children].slice(1) : [h("p", {}, "The app did not answer.")]));
  });
  return node;
}

let match_up_was = ""; // the match-up the open kits belong to
export function render() {
  const now = here(), match_up = [now.league, now.team, now.map, now.side].join();
  if (match_up_was !== match_up) { if (match_up_was) forget(); match_up_was = match_up; open = { t: "", o: "" }; }
  const is = about(now);
  if (mine && mine.board !== is.board) forget(); else if (mine && mine.rest !== is.rest) change = null;
  mine = is;
  const board = h("div", { class: "board" }), held = focusAfter ?? document.activeElement?.id, scrolled = screen.querySelector(".results .scroll")?.scrollTop ?? 0;
  screen.replaceChildren(h("div", { class: "stage three what-if" }, tray(), h("div", { class: "left" }, board, clock()), results()),
    h("div", { class: "under-board" }, habits(), planPanel(), rounds()));
  drawBoard(board);
  screen.querySelector(".results .scroll").scrollTop = scrolled;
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
