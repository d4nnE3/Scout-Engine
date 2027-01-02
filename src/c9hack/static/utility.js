// Where and when one team uses each ability. Browsing, not judging: it counts every match, not only earlier ones.
import { box, face, h, howTo, plural, rail, title } from "./dom.js";
import { drawMap, drawPairs } from "./map.js";
import { go, here, mapKit, screen, state, toggleWhen, when, zoneName } from "./state.js";

const GROUPS = { placeable: "Placed devices", recon: "Recon", smoke: "Smokes", stall: "Stalls", flash: "Flashes" };
const WINDOWS = ["Before", "0 to 20 s", "20 to 40 s", "After 40 s"];
let side = ""; // which list is beside the map: abilities, zones or combos
export const showZones = () => { side = "zones"; };
let focusAfter = null; // what was just pressed, so the keyboard stays there after a redraw

const bar = (n, of) => h("span", { class: "bar", "aria-hidden": "true" }, h("i", { style: `width:${of ? (100 * n) / of : 0}%` }));
const press = (mark, act) => () => { focusAfter = mark; act(); };

export function render() {
  const { data } = state, now = here();
  const inWindow = data.casts.filter((c) => when() == null || c[2] === when());
  const zones = [...Map.groupBy(inWindow.filter((c) => c[5]), (c) => c[5])]
    .map(([zone, casts]) => ({ zone, casts, rounds: new Set(casts.map((c) => c[3])).size }))
    .sort((a, b) => b.rounds - a.rounds || a.zone - b.zone);
  // A chosen zone stays open with 0 rounds when nothing there fits, so the panel, map and time bar always agree.
  const real = state.all.shapes[data.map].zones[now.zone];
  const chosen = zones.find((z) => String(z.zone) === now.zone) ?? (real ? { zone: Number(now.zone), casts: [], rounds: 0 } : null);
  const board = h("div", { class: "board" }), pair = data.combos.find((c) => c.id === now.combo);
  side ||= pair ? "combos" : chosen ? "zones" : "abilities";
  const list = side === "combos" ? combos(data, pair) : side === "abilities" ? abilities(data, now) : chosen ? oneZone(chosen, data) : zoneList(zones, data);
  list.prepend(h("div", { class: "choices", role: "group", "aria-label": "What to show beside the map" }, [["abilities", "Abilities"], ["zones", "Zones"], ["combos", "Combos"]].map(([id, words]) => h("button", {
    type: "button", "data-mark": `side-${id}`, "aria-pressed": String(side === id), onclick: press(`side-${id}`, () => { side = id; render(); }) }, words))));
  screen.replaceChildren(h("div", { class: "page utility" }, h("div", { class: "beside" },
    box("Cast spots", h("p", { class: "sub" }, `${plural(data.rounds, "round")}${limits(data)}${scope(data, pair) ? `. ${title(scope(data, pair))} only` : ""}`), board, timeline(pair ? pair.casts : data.casts, pair ? null : chosen)),
    list), notes()));
  const drawn = drawMap({
    board, ...mapKit(), starts: state.all.starts[data.map], when: when(), zoneName,
    data: { casts: pair ? [] : data.casts, tells: [], earlier: { rounds: data.rounds } }, rounds: "",
    pick: { zones: !chosen || chosen.rounds ? zones : [...zones, chosen], chosen: chosen?.zone, onPick: pickZone }, onOpen: () => {}, onLight: () => {},
  });
  board.append(h("div", { class: "key" }, pair ? pairKey(pair, drawPairs(board, pair, when())) : drawn.casts > 0
    ? h("span", {}, h("i", { class: "heat-key low" }), h("i", { class: "heat-key" }), `Brightest: cast within 4.5 m in ${drawn.most}/${data.rounds} rounds`)
    : h("span", { class: "no-place" }, data.rounds ? `${now.ability ? `${picked(data)?.ability ?? "This ability"} not` : "Nothing"} cast in ${when() == null ? "these rounds" : "this part of the round"}.` : "No rounds fit these filters.")));
  if (focusAfter) screen.querySelector(`[data-mark="${focusAfter}"]`)?.focus({ preventScroll: true });
  focusAfter = null;
}

const TOP = 6; // zones shown before the rest are folded away
const pickZone = (zone) => { side = "zones"; focusAfter = here().zone === String(zone) ? `zone-${zone}` : "back"; return go({ zone: here().zone === String(zone) ? "" : String(zone), combo: "" }); };

function abilities(data, now) {
  const one = (a) => h("button", {
    class: "ability", title: `${a.agent} ${a.ability}`, "data-mark": a.id, "aria-pressed": String(now.ability === a.id),
    onclick: press(a.id, () => go({ ability: now.ability === a.id ? "" : a.id, zone: "", combo: "" })),
  }, h("span", { class: "with-face" }, face(a.agent), h("b", {}, a.ability), h("small", {}, a.agent)), h("span", { class: "count" }, `${a.rounds}/${a.of}`), bar(a.rounds, a.of));
  const used = data.groups.filter((g) => g.abilities.length);
  return h("section", { class: "panel box", "aria-label": "Abilities" }, h("p", { class: "sub" }, "Out of rounds with its agent."),
    now.ability && h("button", { class: "back", onclick: press(now.ability, () => go({ ability: "", zone: "" })) }, "Show all utility"),
    used.map((g) => [h("h3", { class: "group" }, GROUPS[g.group]), h("div", { class: "ability-grid" }, g.abilities.map(one))]),
    !used.length && h("p", {}, data.rounds ? "They used no utility in these rounds." : "No rounds fit these filters. Clear one to see more."));
}

/** Pairs this team casts together clearly more often than other teams. Pressing one shows both on the map. */
function combos(data, pair) {
  const one = (c) => h("button", { class: "ability combo", "data-mark": c.id, "aria-pressed": String(c === pair), onclick: press(c.id, () => go({ combo: c === pair ? "" : c.id, zone: "" })) },
    h("span", { class: "with-face" }, c.abilities.map((a) => face(a.agent)), h("b", {}, both(c)), h("small", {}, c.abilities.map((a) => a.agent).join(" and "))), h("span", { class: "count" }, `${c.rounds}/${c.of}`), bar(c.rounds, c.of),
    h("span", { class: "others" }, `Other teams ${c.others.rounds}/${c.others.of}`, c.matches === 1 ? h("span", { class: "doubt" }, " One match only") : `. In ${c.matches}/${c.of_matches} matches`));
  const first = data.combos.slice(0, TOP), rest = data.combos.slice(TOP);
  return h("section", { class: "panel box", "aria-label": "Combos" }, h("p", { class: "sub" }, "Cast within 3 s of each other, out of rounds with both agents."),
    first.map(one), rest.length > 0 && h("details", { class: "more-zones", open: rest.includes(pair) }, h("summary", {}, `Show ${rest.length} more`), rest.map(one)),
    !first.length && h("p", {}, data.rounds ? "No pair here stands out from other teams." : "No rounds fit these filters. Clear one to see more."));
}
const both = (c) => c.abilities.map((a) => a.ability).join(" + ");
const pairKey = (pair, shown) => (shown ? pair.abilities.map((a, i) => h("span", {}, h("i", { class: `pair-key ${"ab"[i]}` }), `${a.agent} ${a.ability}, cast from`))
  : h("span", { class: "no-place" }, "Not cast together in this part of the round."));

const notes = () => howTo(["Combos:", "two abilities from two agents, cast within 3 s of each other after the round starts. One is listed when this team did it in 5 rounds or more, and clearly more often than other teams that had both agents."],
  ["Not a plan:", "casts close in time may be chance. The counts do not say it was planned, or that it works."]);

function timeline(casts, chosen) {
  const shown = casts.filter((c) => !chosen || c[5] === chosen.zone);
  return h("div", { class: "when", role: "group", "aria-label": "When in the round. Choose one to filter the map." },
    WINDOWS.map((words, number) => h("button", {
      "data-mark": `when-${number}`, "aria-pressed": String(when() === number),
      onclick: press(`when-${number}`, () => toggleWhen(number)),
    }, h("b", {}, words), h("small", {}, `${shown.filter((c) => c[2] === number).length}/${shown.length} casts`), rail(number))));
}

/** The abilities behind some casts, most rounds first, each out of the rounds with its agent. */
const byAbility = (casts, data) => [...Map.groupBy(casts, (c) => c[4])]
  .map(([number, list]) => {
    const [id, name] = data.abilities[number];
    return { name, rounds: new Set(list.map((c) => c[3])).size, of: data.groups.flatMap((g) => g.abilities).find((a) => a.id === id).of };
  })
  .sort((a, b) => b.rounds - a.rounds || a.name.localeCompare(b.name));

/** The chosen ability, with its agent. */
const picked = (data) => data.groups.flatMap((g) => g.abilities).find((a) => a.id === here().ability);

const scope = (data, pair) => {
  const parts = [pair ? both(pair) : here().ability && picked(data)?.ability, when() != null && WINDOWS[when()].toLowerCase()];
  return parts.filter(Boolean).join(", ");
};

/** Which rounds these are: all of them, or those the filters leave. */
function limits(data) {
  const { options } = data, now = here(), find = (list, id) => list.find((x) => x.id === id)?.name ?? "someone not on this map";
  const parts = [now.player && find(options.players, now.player), now.agent && (options.agents.find((a) => a.id === now.agent)?.name ?? "an agent not used here"),
    now.ability && !now.agent && (picked(data)?.agent ?? "an agent not used here"), // an ability needs its agent
    now.patch && `patch ${now.patch}`, now.five === "1" && "their usual five agents"].filter(Boolean);
  return parts.length ? ` with ${parts.join(", ")}` : ", every match";
}

function zoneList(zones, data) {
  const row = (z) => h("button", { class: "zone-row", "data-mark": `zone-${z.zone}`, onclick: () => pickZone(z.zone) },
    h("b", {}, zoneName(z.zone)), h("span", { class: "count" }, `${z.rounds}/${data.rounds}`), bar(z.rounds, data.rounds),
    !here().ability && h("small", {}, byAbility(z.casts, data).slice(0, 2).map((a) => `${a.name} ${a.rounds}/${a.of}`).join(", ")));
  return h("section", { class: "panel box", "aria-label": "Zones" },
    zones.slice(0, TOP).map(row), zones.length > TOP && h("details", { class: "more-zones" }, h("summary", {}, `Show ${zones.length - TOP} quieter zones`), zones.slice(TOP).map(row)));
}

function oneZone(z, data) {
  return box(zoneName(z.zone), h("button", { class: "back", "data-mark": "back", onclick: () => pickZone(z.zone) }, "All zones"),
    h("p", { class: "from-zone" }, h("b", {}, `${z.rounds}/${data.rounds} rounds`), " with a cast here"),
    byAbility(z.casts, data).map((a) => h("div", { class: "zone-row" }, h("b", {}, a.name), h("span", { class: "count" }, `${a.rounds}/${a.of}`), bar(a.rounds, a.of))));
}
