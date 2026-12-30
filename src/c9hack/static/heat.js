// Where a team gets its kills and where it dies, on one map and side. Only Prep has it.
// A kill sits where the killer stood and a death where the victim stood, so the two can never be read as one thing.
import { bars, box, h, plural, s, title } from "./dom.js";
import { ground, placeLabels, trim, viewBox, wholeMap } from "./map.js";
import { mapKit } from "./state.js";

const CELL = 150, NEAR = 450; // a square is shaded by how many events happened within 4.5 m of it
const PLACES = 9, FEW = 30;
const SHOW = { kills: "Kills", deaths: "Deaths", first: "First kills" };
let show = "kills"; // kept while the page redraws

export function heatBox(heat) {
  const board = h("div", { class: "big-board" }), under = h("div", { class: "heat-under" });
  const fill = () => {
    const { n, spots, places } = heat[show], strongest = draw(board, spots), named = places.reduce((sum, p) => sum + p.n, 0);
    if (n) board.append(h("div", { class: "key" }, h("span", {}, h("i", { class: `shade ${show}`, "aria-hidden": "true" }), `Brightest: ${strongest} within 4.5 m`)));
    under.replaceChildren(...[
      h("p", { class: "sub" }, h("b", {}, `${n} ${SHOW[show].toLowerCase()}`), ` in ${plural(heat.rounds, "round")}`, spots.length < n && `, ${n - spots.length} with no position`),
      heat.rounds > 0 && heat.rounds < FEW && h("p", { class: "doubt" }, `Only ${plural(heat.rounds, "round")}: examples, not a pattern.`),
      named > 0 && bars(places.slice(0, PLACES).map((p) => ({ label: p.place, n: p.n, of: named })), show)].filter(Boolean));
    for (const node of pick.children) node.setAttribute("aria-pressed", String(node.dataset.show === show));
  };
  const pick = h("div", { class: "choices", role: "group", "aria-label": "What the map shows" }, Object.entries(SHOW).map(([k, words]) => h("button", {
    type: "button", id: `small-heat-${k}`, "data-show": k, onclick: () => { show = k; fill(); } }, words)));
  requestAnimationFrame(() => board.isConnected && fill());
  return h("div", { class: "beside" }, box("Kill map", board), box("Top spots", pick, under));
}

/** Squares of 1.5 m, each with how many events happened within 4.5 m of its middle. */
function shade(spots) {
  const cells = new Map(), reach = Math.ceil(NEAR / CELL);
  for (const [x, y] of spots) {
    const cx = Math.floor(x / CELL), cy = Math.floor(y / CELL);
    for (let i = cx - reach; i <= cx + reach; i++) for (let j = cy - reach; j <= cy + reach; j++) {
      if (Math.hypot((i + 0.5) * CELL - x, (j + 0.5) * CELL - y) <= NEAR) cells.set(`${i},${j}`, (cells.get(`${i},${j}`) ?? 0) + 1);
    }
  }
  return [...cells].map(([name, n]) => [...name.split(",").map(Number), n]);
}

/** Draws the shading, and returns the most events near any one square. */
function draw(board, spots) {
  const { map, picture, shape, places } = mapKit(), view = wholeMap(shape, 100);
  const unit = Math.max(view.width / board.clientWidth, view.height / board.clientHeight), px = (n) => n * unit;
  view.left -= (board.clientWidth * unit - view.width) / 2; view.top -= (board.clientHeight * unit - view.height) / 2;
  view.width = board.clientWidth * unit; view.height = board.clientHeight * unit;
  const cells = shade(spots), most = cells.reduce((top, c) => Math.max(top, c[2]), 0), strong = Math.max(most, 5); // two or three events never look like a hot spot
  board.replaceChildren(s("svg", { viewBox: viewBox(view), role: "img", "aria-label": `Heat map of ${title(show)}. The places with the most are listed beside it.` }, ground(map, picture, shape, px(1.5)),
    s("g", trim(map, picture), s("g", { class: `shades ${show}` }, cells.map(([i, j, n]) => s("rect", { x: j * CELL, y: -(i + 1) * CELL, width: CELL + 2, height: CELL + 2, "fill-opacity": (0.95 * (n / strong) ** 0.8).toFixed(2) })))),
    placeLabels(places ?? [], px, [], view, [])));
  return most;
}
