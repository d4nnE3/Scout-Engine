// The first page: one number from each of the other pages, for the match-up chosen at the top. Every tile opens its page.
import { face, h, of, title, tone } from "./dom.js";
import { smallMap } from "./map.js";
import { openTeam } from "./opponents.js";
import { name } from "./prep.js";
import { advice, CLEAR, go, here, mapKit, screen, state, team, tellPlace, zoneName } from "./state.js";
import { showZones } from "./utility.js";

const bar = (n, all) => h("span", { class: "bar", "aria-hidden": "true" }, h("i", { style: `width:${all ? (100 * n) / all : 0}%` }));
/** A tile opens the very number it shows, so choices made earlier on that page do not come along. Back brings them back. */
const open = (view, more = {}) => () => go({ ...CLEAR, view, us: view === "us" ? "1" : "", open: "", weapon: "", ...more });

const tile = (kind, words, act, ...rest) => h("button", { type: "button", class: `card tile-${kind} dash-tile`, onclick: act }, h("h2", {}, words), rest);
/** One count, what it counts, and a bar when it is a share worth seeing. */
const stat = (n, all, words) => [h("span", { class: "big" }, `${n}/${all}`), h("p", {}, words), bar(n, all)];
const none = (words) => h("p", { class: "muted" }, words);
const VERDICT = { "held up": "Held up", faded: "Faded" };
const later = (t) => t.later.of > 0 && h("p", { class: "again" }, "Later ", h("b", {}, of(t.later)), " ", h("span", { class: `verdict ${tone(t.verdict)}` }, VERDICT[t.verdict] ?? "Untested"));
const what = (t) => h("div", { class: "who" }, face(t.agent), h("div", {}, h("h3", {}, name(t)), h("p", {}, `${t.zone ? tellPlace(t) : "Any map"}, ${t.when}`)));

function prep(t, skipped) {
  if (!t) return tile("prep", "Prep", open("prep"), none(skipped ? `You skip ${skipped > 1 ? `all ${skipped} habits` : "the one habit"} here.` : "No habit stands out here."));
  const { map, picture, shape } = mapKit();
  return tile("prep", "Prep", open("prep"), h("div", { class: "dash-prep" },
    h("div", {}, what(t), h("span", { class: "big" }, of(t.earlier)), h("p", {}, t.basis), later(t), t.doubt && h("p", { class: "doubt" }, t.doubt), t.planned && h("span", { class: "my-call" }, "Your plan")),
    t.zone && smallMap(map, picture, shape, t.spots)),
  h("p", { class: "advice" }, advice(t)));
}

export function render() {
  const { opponents: o, prep: habit, skipped, utility: u, agents: played, operator: gun, whatif: board, report: first, us, ours } = state.data, met = o.met.length;
  screen.replaceChildren(h("div", { class: "dash" }, prep(habit, skipped),
    ours && tile("us", "Us", open("us"), us ? h("div", { class: "dash-us" }, what(us), h("div", {}, h("span", { class: "big" }, of(us.earlier)), h("p", {}, us.basis), later(us)))
      : none(`No ${here().side} habit of ours stands out on ${title(state.data.map)}.`)),
    tile("opponents", "Opponents", () => openTeam(team().id), stat(o.record.won, o.record.played, "matches won"),
      ours && none(met ? `${ours} beat them ${o.met.filter((m) => m.won === false).length}/${met}` : `Never met ${ours}`)),
    tile("utility", "Utility", () => { showZones(); open("utility", u ? { zone: String(u.zone) } : {})(); }, u ? stat(u.n, u.of, `rounds cast from ${u.place}`) : none("No utility seen here.")),
    tile("agents", "Agents", open("agents", played ? { hero: played.id } : {}), played ? [stat(played.n, played.of, `rounds start at ${zoneName(played.zone)}`), h("div", { class: "who small" }, face(played.name), h("p", {}, `${played.name}, all teams`))] : none("Too few rounds here.")),
    tile("operator", "Operator", open("operator"), stat(gun.n, gun.of, "rounds with an Operator"),
      gun.holder && h("div", { class: "who small" }, face(gun.holder.agent), h("p", {}, `${gun.holder.player} ${gun.holder.n}/${gun.n}`))),
    tile("whatif", "What If?", open("whatif"), stat(board.n, board.of, board.theirs ? "rounds won against them" : `rounds won by the ${here().side === "attack" ? "defense" : "attack"}, all teams`)),
    tile("report", "Report", open("report"), first.earlier ? stat(first.earlier.n, first.earlier.of, "first kills") : none("No kills here yet."),
      first.others && none(`Other teams ${first.others.n}/${first.others.of}`))));
}
