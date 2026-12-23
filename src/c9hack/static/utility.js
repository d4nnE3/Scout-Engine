// Where and when one team uses each ability. Browsing, not judging: it counts every match, not only earlier ones.
import { face, h, plural, rail, title } from "./dom.js";
import { drawMap } from "./map.js";
import { go, here, mapKit, mapName, screen, state, teamName, toggleWhen, when, zoneName } from "./state.js";

const GROUPS = { placeable: "Placed devices", recon: "Recon", smoke: "Smokes", stall: "Slow or block", flash: "Flashes" };
const WINDOWS = ["Before the round", "0 to 20 s", "20 to 40 s", "After 40 s"];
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
  screen.replaceChildren(h("div", { class: "stage three" }, abilities(data, now),
    h("div", { class: "left" }, board, timeline(data, chosen)), chosen ? oneZone(chosen, data) : zoneList(zones, data)));
  const drawn = drawMap({
    board, ...mapKit(), starts: state.all.starts[data.map], when: when(), zoneName,
    data: { casts: data.casts, tells: [], earlier: { rounds: data.rounds } }, rounds: "",
    pick: { zones: !chosen || chosen.rounds ? zones : [...zones, chosen], chosen: chosen?.zone, onPick: pickZone }, onOpen: () => {}, onLight: () => {},
  });
  board.append(h("div", { class: "key" }, drawn.casts > 0
    ? h("span", {}, h("i", { class: "heat-key low" }), h("i", { class: "heat-key" }), `Cast from here in up to ${drawn.most}/${data.rounds} rounds`)
    : h("span", { class: "no-place" }, data.rounds ? `${now.ability ? `${picked(data)?.ability ?? "This ability"} not` : "Nothing"} cast in ${when() == null ? "these rounds" : "this part of the round"}.` : "No rounds fit these filters.")));
  if (focusAfter) screen.querySelector(`[data-mark="${focusAfter}"]`)?.focus({ preventScroll: true });
  focusAfter = null;
}

const pickZone = (zone) => { focusAfter = here().zone === String(zone) ? `zone-${zone}` : "back"; return go({ zone: here().zone === String(zone) ? "" : String(zone) }); };

function abilities(data, now) {
  const one = (a) => h("button", {
    class: "ability", "data-mark": a.id, "aria-pressed": String(now.ability === a.id),
    onclick: press(a.id, () => go({ ability: now.ability === a.id ? "" : a.id, zone: "" })),
  }, h("span", { class: "with-face" }, face(a.agent), h("b", {}, a.ability), h("small", {}, a.agent)), h("span", { class: "count" }, `${a.rounds}/${a.of}`), bar(a.rounds, a.of));
  const used = data.groups.filter((g) => g.abilities.length);
  return h("section", { class: "side", "aria-label": "Abilities" },
    h("p", { class: "muted" }, "Rounds where it was used, out of rounds with its agent."),
    now.ability && h("button", { class: "back", onclick: press(now.ability, () => go({ ability: "", zone: "" })) }, "Show all utility"),
    used.map((g) => [h("h2", { class: "group" }, GROUPS[g.group]), ...g.abilities.map(one)]),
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
  return h("section", { class: "side", "aria-label": "Zones" },
    h("h2", { class: "panel-title" }, `Where ${teamName()} cast from`),
    h("p", { class: "muted" }, `${mapName()} ${here().side}, ${plural(data.rounds, "round")}${limits(data)}${scope(data) && `. ${title(scope(data))} only`}.`),
    zones.map((z) => h("button", { class: "zone-row", "data-mark": `zone-${z.zone}`, onclick: () => pickZone(z.zone) },
      h("b", {}, zoneName(z.zone)), h("span", { class: "count" }, `${z.rounds}/${data.rounds}`), bar(z.rounds, data.rounds),
      !here().ability && h("small", {}, byAbility(z.casts, data).slice(0, 2).map((a) => `${a.name} ${a.rounds}/${a.of}`).join(", ")))));
}

function oneZone(z, data) {
  return h("section", { class: "side", "aria-label": zoneName(z.zone) },
    h("button", { class: "back", "data-mark": "back", onclick: () => pickZone(z.zone) }, "All zones"),
    h("h2", { class: "panel-title" }, zoneName(z.zone)),
    h("p", {}, h("span", { class: "big" }, `${z.rounds}/${data.rounds}`), " rounds with something cast from here"),
    scope(data) && h("p", { class: "muted" }, `${title(scope(data))} only.`),
    byAbility(z.casts, data).map((a) => h("div", { class: "zone-row" }, h("b", {}, a.name), h("span", { class: "count" }, `${a.rounds}/${a.of}`), bar(a.rounds, a.of))));
}
