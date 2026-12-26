// The heat map on Prep, Utility and What If: where a team gets its kills and where it dies, in the rounds the page is about.
// It shades and lists, and draws no marks. The Opponents page has the detailed one, with a mark for every kill.
import { bars, box, h, plural, s, title } from "./dom.js";
import { SHOW, shade } from "./kills.js";
import { at, ground, placeLabels, trim, viewBox, wholeMap } from "./map.js";
import { mapKit } from "./state.js";

const CELL = 150, PLACES = 5, PLACES_BESIDE = 9, FEW = 30;
const KINDS = ["kills", "deaths", "first"];
const LIST = { kills: "Most kills from", deaths: "Most deaths at", first: "Most first kills from" };
let show = "kills"; // kept while the page redraws

/** `who` is the team in words, `scope` says which rounds, and `more` is an optional button. `apart` puts the map and what it says in two boxes, side by side. */
export function heatBox({ heat, who, scope, more, apart = false }) {
  const board = h("div", { class: "big-board" }), under = h("div", { class: "heat-under" }), says = h("p", { class: "sub" });
  const fill = () => {
    const { n, spots, places } = heat[show], strongest = draw(board, spots);
    says.textContent = `${{ kills: `Where ${who} stood for each kill`, deaths: `Where ${who} died`, first: `Where ${who} stood for the first kill of a round` }[show]}. ${scope}.`;
    const named = places.reduce((sum, p) => sum + p.n, 0);
    const total = [h("b", {}, `${n} ${SHOW[show].toLowerCase()}`), ` in ${plural(heat.rounds, "round")}`], scale = n > 0 && [h("i", { class: `shade ${show}`, "aria-hidden": "true" }), `Brightest: ${strongest} within 4.5 m`];
    if (apart && scale) board.append(h("div", { class: "key" }, h("span", {}, scale)));
    under.replaceChildren(...[
      apart ? [h("h2", { class: "box-title" }, LIST[show]), h("p", { class: "sub" }, total)] : h("p", { class: "heat-scale" }, total, scale),
      spots.length < n && h("p", { class: "muted" }, `${n - spots.length}/${n} had no usable position.`),
      heat.rounds > 0 && heat.rounds < FEW && h("p", { class: "doubt" }, `Only ${plural(heat.rounds, "round")}. These are examples, not a pattern.`),
      named > 0 && [!apart && h("h3", {}, LIST[show]), bars(places.slice(0, apart ? PLACES_BESIDE : PLACES).map((p) => ({ label: p.place, n: p.n, of: named })), show)],
    ].flat(2).filter(Boolean));
    for (const node of pick.children) node.setAttribute("aria-pressed", String(node.dataset.show === show));
  };
  const pick = h("div", { class: "choices", role: "group", "aria-label": "What the heat map shows" }, KINDS.map((k) => h("button", {
    type: "button", id: `small-heat-${k}`, "data-show": k, onclick: () => { show = k; fill(); } }, SHOW[k])));
  requestAnimationFrame(() => board.isConnected && fill());
  if (apart) return h("div", { class: "beside" }, box("Kills and deaths", says, board), h("section", { class: "panel box", "aria-label": "Kills and deaths by place" }, pick, under, more));
  return box("Kills and deaths", says, pick, board, under, more);
}

/** Draws the shading, and returns the most events near any one square. */
function draw(board, spots) {
  const { map, picture, shape, places } = mapKit(), view = wholeMap(shape, 100);
  const unit = Math.max(view.width / board.clientWidth, view.height / board.clientHeight), px = (n) => n * unit;
  view.left -= (board.clientWidth * unit - view.width) / 2; view.top -= (board.clientHeight * unit - view.height) / 2;
  view.width = board.clientWidth * unit; view.height = board.clientHeight * unit;
  const cells = shade(spots), most = cells.reduce((top, c) => Math.max(top, c[2]), 0), strong = Math.max(most, 5); // two or three events never look like a hot spot
  board.replaceChildren(s("svg", { viewBox: viewBox(view), role: "img", "aria-label": `Heat map of ${title(show)}. The places with the most are listed under it.` }, ground(map, picture, shape, px(1.5)),
    s("g", trim(map, picture), s("g", { class: `shades ${show}` }, cells.map(([i, j, n]) => s("rect", { x: j * CELL, y: -(i + 1) * CELL, width: CELL + 2, height: CELL + 2, "fill-opacity": (0.95 * (n / strong) ** 0.8).toFixed(2) })))),
    placeLabels(places ?? [], px, [], view, [])));
  return most;
}
