// Where and when one team uses each ability. Browsing, not judging: it counts every match, not only earlier ones.
import { box, face, h, plural, rail, title } from "./dom.js";
import { heatBox } from "./heat.js";
import { drawMap } from "./map.js";
import { go, here, mapKit, mapName, screen, state, teamName, toggleWhen, when, zoneName } from "./state.js";

const GROUPS = { placeable: "Placed devices", recon: "Recon", smoke: "Smokes", stall: "Slow or block", flash: "Flashes" };
const WINDOWS = ["Before the round", "0 to 20 s", "20 to 40 s", "After 40 s"];
let side = ""; // which list is beside the map: abilities or zones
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
  const board = h("div", { class: "board" });
  side ||= chosen ? "zones" : "abilities";
  const list = side === "abilities" ? abilities(data, now) : chosen ? oneZone(chosen, data) : zoneList(zones, data);
  list.prepend(h("div", { class: "choices", role: "group", "aria-label": "What to show beside the map" }, [["abilities", "Abilities"], ["zones", "Zones"]].map(([id, words]) => h("button", {
    type: "button", "data-mark": `side-${id}`, "aria-pressed": String(side === id), onclick: press(`side-${id}`, () => { side = id; render(); }) }, words))));
  screen.replaceChildren(h("div", { class: "page utility" }, h("div", { class: "beside" },
    box("Where they cast from", h("p", { class: "sub" }, `${plural(data.rounds, "round")}${limits(data)}.${scope(data) ? ` ${title(scope(data))} only.` : ""} Press a zone to look closer.`), board, timeline(data, chosen)),
    list), kills(data)));
  const drawn = drawMap({
    board, ...mapKit(), starts: state.all.starts[data.map], when: when(), zoneName,
    data: { casts: data.casts, tells: [], earlier: { rounds: data.rounds } }, rounds: "",
    pick: { zones: !chosen || chosen.rounds ? zones : [...zones, chosen], chosen: chosen?.zone, onPick: pickZone }, onOpen: () => {}, onLight: () => {},
  });
  board.append(h("div", { class: "key" }, drawn.casts > 0
    ? h("span", {}, h("i", { class: "heat-key low" }), h("i", { class: "heat-key" }), `Brightest: cast within 4.5 m in ${drawn.most}/${data.rounds} rounds`)
    : h("span", { class: "no-place" }, data.rounds ? `${now.ability ? `${picked(data)?.ability ?? "This ability"} not` : "Nothing"} cast in ${when() == null ? "these rounds" : "this part of the round"}.` : "No rounds fit these filters.")));
  if (focusAfter) screen.querySelector(`[data-mark="${focusAfter}"]`)?.focus({ preventScroll: true });
  focusAfter = null;
}

/** Kills follow the filters for rounds, player and agent. An ability has no kills of its own. */
function kills(data) {
  const { options } = data, now = here(), player = now.player && options.players.find((p) => p.id === now.player)?.name, agent = now.agent && options.agents.find((a) => a.id === now.agent)?.name;
  return heatBox({ apart: true, heat: data.heat, who: [player || (agent ? `${teamName()}'s` : teamName()), agent].filter(Boolean).join(player ? " on " : " "),
    scope: `${mapName()} ${now.side}${now.patch ? `, patch ${now.patch}` : ""}${now.five === "1" ? ", with their usual five agents" : ""}${now.ability ? ", whichever ability is chosen" : ""}` });
}

const TOP = 6; // zones shown before the rest are folded away
const pickZone = (zone) => { side = "zones"; focusAfter = here().zone === String(zone) ? `zone-${zone}` : "back"; return go({ zone: here().zone === String(zone) ? "" : String(zone) }); };

function abilities(data, now) {
  const one = (a) => h("button", {
    class: "ability", title: `${a.agent} ${a.ability}`, "data-mark": a.id, "aria-pressed": String(now.ability === a.id),
    onclick: press(a.id, () => go({ ability: now.ability === a.id ? "" : a.id, zone: "" })),
  }, h("span", { class: "with-face" }, face(a.agent), h("b", {}, a.ability), h("small", {}, a.agent)), h("span", { class: "count" }, `${a.rounds}/${a.of}`), bar(a.rounds, a.of));
  const used = data.groups.filter((g) => g.abilities.length);
  return box("Pick an ability", h("p", { class: "sub" }, "Rounds where it was used, out of rounds with its agent."),
    now.ability && h("button", { class: "back", onclick: press(now.ability, () => go({ ability: "", zone: "" })) }, "Show all utility"),
    used.map((g) => [h("h3", { class: "group" }, GROUPS[g.group]), h("div", { class: "ability-grid" }, g.abilities.map(one))]),
    !used.length && h("p", {}, data.rounds ? "They used no utility in these rounds." : "No rounds fit these filters. Clear one to see more."));
}

function timeline(data, chosen) {
  const shown = data.casts.filter((c) => !chosen || c[5] === chosen.zone);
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

const scope = (data) => {
  const parts = [here().ability && picked(data)?.ability, when() != null && WINDOWS[when()].toLowerCase()];
  return parts.filter(Boolean).join(", ");
};

/** Which rounds these are: all of them, or those the filters leave. */
function limits(data) {
  const { options } = data, now = here(), find = (list, id) => list.find((x) => x.id === id)?.name ?? "someone not on this map";
  const parts = [now.player && find(options.players, now.player), now.agent && (options.agents.find((a) => a.id === now.agent)?.name ?? "an agent not used here"),
    now.ability && !now.agent && (picked(data)?.agent ?? "an agent not used here"), // an ability needs its agent
    now.patch && `patch ${now.patch}`, now.five === "1" && "their usual five agents"].filter(Boolean);
  return parts.length ? ` with ${parts.join(", ")}` : " from every match we have";
}

function zoneList(zones, data) {
  const row = (z) => h("button", { class: "zone-row", "data-mark": `zone-${z.zone}`, onclick: () => pickZone(z.zone) },
    h("b", {}, zoneName(z.zone)), h("span", { class: "count" }, `${z.rounds}/${data.rounds}`), bar(z.rounds, data.rounds),
    !here().ability && h("small", {}, byAbility(z.casts, data).slice(0, 2).map((a) => `${a.name} ${a.rounds}/${a.of}`).join(", ")));
  return box("Busiest zones", h("p", { class: "sub" }, "Press one to see what they cast there."),
    zones.slice(0, TOP).map(row), zones.length > TOP && h("details", { class: "more-zones" }, h("summary", {}, `Show ${zones.length - TOP} quieter zones`), zones.slice(TOP).map(row)));
}

function oneZone(z, data) {
  return box(`What they cast from ${zoneName(z.zone)}`, h("button", { class: "back", "data-mark": "back", onclick: () => pickZone(z.zone) }, "All zones"),
    h("p", { class: "from-zone" }, h("b", {}, `${z.rounds}/${data.rounds} rounds`), " with something cast from here."),
    byAbility(z.casts, data).map((a) => h("div", { class: "zone-row" }, h("b", {}, a.name), h("span", { class: "count" }, `${a.rounds}/${a.of}`), bar(a.rounds, a.of))));
}
