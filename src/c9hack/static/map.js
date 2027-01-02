// Draws our data on Riot's minimap, or on our own outline of where players stood when there is no picture.
// Game x goes up the screen and y goes right.
import { h, look, of, portrait, s } from "./dom.js";

const CELL = 150;
export const at = ([x, y]) => [y, -x];
const paths = new WeakMap();

function path(loops) {
  if (!paths.has(loops)) paths.set(loops, loops.map((loop) => `M${loop.map((p) => at(p).join(" ")).join("L")}Z`).join(""));
  return paths.get(loops);
}

function box(points, pad) {
  const xs = points.map((p) => p[0]), ys = points.map((p) => p[1]);
  const left = Math.min(...xs) - pad, top = Math.min(...ys) - pad;
  return { left, top, width: Math.max(...xs) + pad - left, height: Math.max(...ys) + pad - top };
}
export const wholeMap = (shape, pad = 250) => box(shape.floor.flat().map(at), pad);
export const viewBox = (b) => `${b.left} ${b.top} ${b.width} ${b.height}`;

/** The map itself. The mask trims our areas to the real floor. */
export function ground(map, picture, shape, line) {
  if (!picture) return [s("path", { class: "floor", d: path(shape.floor), "fill-rule": "evenodd", "stroke-width": line }), Object.values(shape.zones).map((zone) => s("path", { class: "wall", d: path(zone.shape), "stroke-width": line / 2 }))];
  const image = (more) => s("image", { href: `riot/maps/${map}.png`, x: picture.left, y: -picture.top, width: picture.width, height: picture.height, ...more });
  return [s("mask", { id: `floor-${map}`, style: "mask-type: alpha", maskUnits: "userSpaceOnUse", x: picture.left, y: -picture.top, width: picture.width, height: picture.height }, image()), image({ class: "riot-map" })];
}
export const trim = (map, picture) => (picture ? { mask: `url(#floor-${map})` } : {});

export function smallMap(map, picture, shape, spots = [], frame = null) {
  const b = wholeMap(shape);
  return s("svg", { viewBox: viewBox(b), "aria-hidden": "true" },
    picture ? s("image", { class: "riot-map", href: `riot/maps/${map}.png`, x: picture.left, y: -picture.top, width: picture.width, height: picture.height })
      : s("path", { class: "floor", d: path(shape.floor), "fill-rule": "evenodd", "stroke-width": 60 }),
    spots.map((p) => s("circle", { class: "dot", cx: at(p)[0], cy: at(p)[1], r: b.height / 26, "stroke-width": b.height / 110 })),
    frame && s("rect", { x: frame.left, y: frame.top, width: frame.width, height: frame.height, "stroke-width": b.height / 60 }));
}

// For each 1.5 m square, the rounds with a cast within 4.5 m of its middle. Several casts in one round count once.
const NEAR = 450;
export function heatCells(casts, windowNumber) {
  const cells = new Map(), reach = Math.ceil(NEAR / CELL);
  for (const [x, y, when, turn] of casts) {
    if (windowNumber != null && when !== windowNumber) continue;
    const cx = Math.floor(x / CELL), cy = Math.floor(y / CELL);
    for (let i = cx - reach; i <= cx + reach; i++) for (let j = cy - reach; j <= cy + reach; j++) {
      if (Math.hypot((i + 0.5) * CELL - x, (j + 0.5) * CELL - y) > NEAR) continue;
      const key = `${i},${j}`;
      if (!cells.has(key)) cells.set(key, new Set());
      cells.get(key).add(turn);
    }
  }
  return [...cells].map(([key, turns]) => [...key.split(",").map(Number), turns.size]);
}

// The part of the map to show for one habit: its zone, where it went, and where it was cast from.
function closeUp(shape, tell) {
  const zones = [tell.zone, ...tell.moved.map((m) => m.zone)].filter((z) => shape.zones[z]);
  const points = [...zones.flatMap((z) => shape.zones[z].shape.flat()), ...tell.spots].map(at);
  if (!points.length) return wholeMap(shape);
  const whole = wholeMap(shape), tight = box(points, 900);
  const least = Math.min(whole.width, whole.height) * 0.55;
  for (const [start, size] of [["left", "width"], ["top", "height"]]) {
    if (tight[size] < least) { tight[start] -= (least - tight[size]) / 2; tight[size] = least; }
  }
  return tight.width > whole.width * 0.85 && tight.height > whole.height * 0.85 ? whole : tight;
}

// Casts from nearly the same spot become one mark that grows with the count, so 58 and 1 never look alike.
function stacks(spots) {
  const found = [];
  for (const [x, y, later] of spots) {
    const same = found.find((g) => g.later === later && Math.hypot(g.x - x, g.y - y) < 60);
    if (same) same.n++; else found.push({ x, y, later, n: 1 });
  }
  return found;
}

/** A big A, B or C on the site itself, moved aside when a habit is already there. */
function siteLetter(place, px, taken) {
  const [x, y] = at(place.at), room = ([i, j]) => [x + px(i - 13), y + px(j - 15), px(26), px(30)];
  const clear = ([left, top, w, tall]) => !taken.some(([a, b, c, d]) => left < a + c && a < left + w && top < b + d && b < top + tall);
  const box = [[0, 0], [0, -26], [0, 26], [-30, 0], [30, 0], [-30, -26], [30, -26], [-30, 26], [30, 26], [-54, 0], [54, 0], [0, -50], [0, 50]].map(room).find(clear) ?? room([0, 0]);
  taken.push(box);
  return s("text", { class: "site", x: box[0] + px(13), y: box[1] + px(26), "font-size": px(32) }, place.area);
}

/** Names of places, most useful first. One that would cover another, or a habit's label, is left out. */
export function placeLabels(places, px, taken, view, said) {
  const rank = (p) => (/ Site$/.test(p.name) ? -1 : / (Long|Main|Garage|Link|Courtyard|Lobby)$/.test(p.name) ? 0 : 1);
  return places.filter((p) => !/ Spawn$/.test(p.name) && (/ Site$/.test(p.name) || !said.includes(p.name))).sort((a, b) => rank(a) - rank(b)).map((place) => {
    if (/ Site$/.test(place.name)) return siteLetter(place, px, taken);
    const [x, y] = at(place.at), words = place.name.replace(`${place.area} `, place.area === "Mid" ? "" : `${place.area} `);
    const wide = px(words.length * 7 + 8), tries = [5, 22, -12];
    const boxes = tries.map((down) => [x - wide / 2, y + px(down - 14), wide, px(18)]);
    const box = boxes.find(([left, top, w, tall]) => left > view.left && left + w < view.left + view.width && top > view.top && top < view.top + view.height - px(50)
      && !taken.some(([a, b, c, d]) => left < a + c && a < left + w && top < b + d && b < top + tall));
    if (!box) return null;
    taken.push(box);
    const line = box[1] + px(14);
    return s("text", { class: "place", x, y: line, "font-size": px(13), "stroke-width": px(3) }, words);
  });
}

export function drawMap({ board, map, picture, places = [], shape, starts = {}, data, open, when, zoneName, tellPlace = (tell) => zoneName(tell.zone), wentPlace = tellPlace, onOpen, onLight, pick, rounds = "earlier " }) {
  const width = board.clientWidth, height = board.clientHeight;
  const view = open ? closeUp(shape, open) : wholeMap(shape);
  const unit = Math.max(view.width / width, view.height / (height - 36)); // game units in one screen pixel
  // Match the box's proportions, and leave a strip at the bottom for the key.
  view.left -= (width * unit - view.width) / 2;
  view.top -= ((height - 36) * unit - view.height) / 2;
  view.width = width * unit;
  view.height = height * unit;
  const px = (n) => n * unit;

  const cells = heatCells(data.casts, when);
  const most = cells.reduce((top, c) => Math.max(top, c[2]), 1), strong = Math.max(most, 5); // two or three rounds never look like a hot spot
  const heat = cells.map(([cx, cy, n]) => s("rect", {
    class: "heat", x: cy * CELL, y: -(cx + 1) * CELL, width: CELL + 2, height: CELL + 2,
    "fill-opacity": ((open ? 0.5 : 0.95) * (n / strong) ** 0.8).toFixed(2),
  }, s("title", {}, `Some utility cast within 4.5 m in ${n}/${data.earlier.rounds} ${rounds}rounds`)));

  const shown = open ? [open] : data.tells;
  const byZone = Map.groupBy(shown.filter((t) => shape.zones[t.zone]), (t) => t.zone);
  const went = open ? open.moved : [];
  const inView = ([, spot]) => {
    const [x, y] = at(spot);
    return x > view.left && x < view.left + view.width && y > view.top + px(10) && y < view.top + view.height - px(28);
  };
  const begin = () => Object.entries(starts).filter(inView).map(([side, spot]) => {
    const [x, y] = at(spot), text = side === "attack" ? "Attackers start" : "Defenders start";
    const inside = (left) => Math.min(Math.max(left, view.left), view.left + view.width - px(116));
    const words = [[-58, 6], [-58, -24], [10, -9], [-126, -9], [10, 12], [-126, 12], [10, -30], [-126, -30], [-58, 30], [-58, -48]]
      .map(([i, j]) => [inside(x + px(i)), y + px(j), px(116), px(18)]).find((spot) => !hits(spot));
    if (words) taken.push(words);
    return s("g", { class: "start" },
      s("path", { d: `M${x} ${y - px(5)}l${px(5)} ${px(5)}l${-px(5)} ${px(5)}l${-px(5)} ${-px(5)}Z` }),
      words && !said.includes(side === "attack" ? "Attacker Spawn" : "Defender Spawn") && s("text", { x: words[0] + px(58), y: words[1] + px(14), "font-size": px(14), "stroke-width": px(4) }, text));
  });

  const spoken = (tells) => [...new Set(tells.flatMap((t) => tellPlace(t).split(" / ")))].join(" / "); // two habits in one zone can come from two places
  const marked = [...byZone].map(([number, tells]) => {
    const zone = shape.zones[number];
    const names = tells.map((t) => `${t.number}, ${t.action}, ${t.verdict}`).join("; ");
    // A zone shared by several habits takes the colour of the one that matters most.
    const colour = ["first", "held", "unsure", "faded"].find((c) => tells.some((t) => look(t) === c));
    return s("g", {
      class: "area-link", "data-n": tells.map((t) => t.number).join(" "), tabindex: open ? null : 0,
      role: open ? "img" : "button", "aria-label": `${spoken(tells)}: habit ${names}`,
      onclick: () => open || onOpen(tells[0].number),
      onkeydown: (e) => { if (!open && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); onOpen(tells[0].number); } },
      onmouseenter: () => onLight(tells.map((t) => t.number)), onmouseleave: () => onLight([]),
      onfocus: () => onLight(tells.map((t) => t.number)), onblur: () => onLight([]),
    },
      s("path", { class: `area ${colour}`, d: path(zone.shape), "fill-rule": "evenodd", "stroke-width": px(2) }));
  });
  // Labels go above every area, so a neighbour never covers one.
  const taken = []; // boxes already used by words: [left, top, width, height]
  const hits = ([x, y, w, tall]) => taken.some(([a, b, c, d]) => x < a + c && a < x + w && y < b + d && b < y + tall);
  const tags = [...byZone].map(([number, tells]) => {
    const size = px(38), gap = px(6);
    let [x, y] = at(shape.zones[number].at);
    if (open) { // Sit above the zone, so the label never hides a cast spot inside it.
      const corner = shape.zones[number].shape.flat().map(at).reduce((a, b) => (b[1] < a[1] ? b : a));
      [x, y] = [corner[0], Math.max(corner[1] - px(34), view.top + px(38))];
    }
    const wideRow = tells.length * (size + gap), clash = (i, j) => taken.some(([a, b, c, d]) => x + i - wideRow / 2 < a + c && a < x + i + wideRow / 2 && y + j - size < b + d && b < y + j + px(6));
    const step = [[0, 0], [0, -26], [0, 26], [-34, 0], [34, 0], [-34, 26], [34, 26], [-34, -26], [34, -26], [0, -46], [0, 46], [-60, 0], [60, 0]].map((s) => s.map(px)).find(([i, j]) => !clash(i, j)) ?? [0, 0];
    if (!open) [x, y] = [x + step[0], y + step[1]];
    const start = x - (tells.length * size + (tells.length - 1) * gap) / 2;
    // The name goes under the number, or above it when another habit is in the way. The list always has it too.
    const wide = px(spoken(tells).length * 7.8 + 8), row = tells.length * (size + gap);
    const spots = [y + px(24), y - px(36)].map((line) => [line, [x - wide / 2, line - px(14), wide, px(18)]]);
    const own = [x - row / 2, y - size * 0.8, row, size], [line] = spots.find(([, box]) => !hits(box)) ?? [null];
    taken.push(own);
    if (line != null) taken.push([x - wide / 2, line - px(14), wide, px(18)]);
    return s("g", { class: "area-tag", "aria-hidden": "true" },
      tells.map((t, i) => [
        marker(t, start + i * (size + gap) + size / 2, y - size * 0.3, px, () => open || onOpen(t.number)),
      ]).flat(),
      line != null && s("text", { class: "name", x, y: line, "font-size": px(15), "stroke-width": px(4) }, spoken(tells)));
  });

  const moved = went.filter((m) => shape.zones[m.zone]).map((m) => {
    const zone = shape.zones[m.zone], [x, y] = at(zone.at);
    const text = { class: "went-name", x, "font-size": px(15), "stroke-width": px(4) };
    taken.push([x - px(70), y - px(16), px(140), px(40)]);
    return s("g", {},
      s("text", { ...text, y }, wentPlace(m)), s("text", { ...text, y: y + px(18) }, `later ${of(m)}`));
  });

  const wentAreas = went.filter((m) => shape.zones[m.zone]).map((m) => s("path", { class: "area went", d: path(shape.zones[m.zone].shape), "stroke-width": px(2), "stroke-dasharray": `${px(6)} ${px(5)}` }));

  const marks = stacks(open ? open.spots : []);
  const dots = marks.map(({ x, y, later, n }) => {
    const [cx, cy] = at([x, y]), size = Math.min(14, 4 + 1.5 * Math.sqrt(n - 1));
    // Newer casts are rings, so one never hides an earlier cast from the same spot.
    return s("circle", { class: later ? "dot later" : "dot", cx, cy, r: px(later ? size + 4 : size), "stroke-width": px(later ? 2 : 1.2) },
      s("title", {}, `${n} ${later ? "newer" : "earlier"}`));
  });

  // When browsing, every zone with a count can be chosen.
  const picks = (pick?.zones ?? []).filter((z) => shape.zones[z.zone]).map((z) => s("path", {
    class: z.zone === pick.chosen ? "pick chosen" : "pick", d: path(shape.zones[z.zone].shape), "fill-rule": "evenodd", "stroke-width": px(2),
    onclick: () => pick.onPick(z.zone),
  }, s("title", {}, `${zoneName(z.zone)}: ${z.rounds}/${data.earlier.rounds} rounds`)));

  const glows = [...byZone].map(([number, tells]) => {
    const [x, y] = at(shape.zones[number].at), colour = tells.some((t) => t.first) ? "first" : tells.some((t) => look(t) === "held") ? "held" : null;
    return colour && !open && s("circle", { class: "glow", cx: x, cy: y, r: px(74), fill: `url(#glow-${colour})` });
  });
  const lamps = s("defs", {}, ["first", "held"].map((c) => s("radialGradient", { id: `glow-${c}`, class: c }, s("stop", { offset: "0" }), s("stop", { offset: "1", "stop-opacity": 0 }))));
  const label = open ? `Map close-up for habit ${open.number}` : pick ? "Map. The list beside it names every zone with its count." : "Map with every habit that has a place";
  if (open && view.width < wholeMap(shape).width) taken.push([view.left + view.width - px(130), view.top, px(130), px(130)]); // the small map sits here
  const said = [...shown.filter((t) => shape.zones[t.zone]).map(tellPlace), ...went.map(wentPlace)];
  const drawing = s("svg", { viewBox: viewBox(view), role: "group", "aria-label": label },
    lamps, ground(map, picture, shape, px(2)), glows, s("g", trim(map, picture), s("g", { class: "heats" }, heat)), s("g", trim(map, picture), picks, wentAreas, marked), moved, begin(), placeLabels(places, px, taken, view, said), tags, dots);
  board.replaceChildren(drawing);
  if (open && view.width < wholeMap(shape).width) {
    const whole = wholeMap(shape);
    const left = Math.max(view.left, whole.left), top = Math.max(view.top, whole.top);
    const frame = {
      left, top, width: Math.min(view.left + view.width, whole.left + whole.width) - left,
      height: Math.min(view.top + view.height, whole.top + whole.height) - top,
    };
    board.append(h("div", { class: "locator" }, smallMap(map, picture, shape, [], frame)));
  }
  return { most, stacked: marks.some((m) => m.n > 1), casts: data.casts.filter((c) => when == null || c[2] === when).length };
}

/** Where both abilities of a pair were cast from, with a line between two cast close together. Returns how many such lines there are in this part of the round. */
export function drawPairs(board, { casts, links, abilities }, when) {
  const drawing = board.querySelector("svg"), px = (n) => (n * drawing.viewBox.baseVal.width) / board.clientWidth;
  const now = links.filter(([a, b]) => when == null || casts[a][2] === when || casts[b][2] === when), on = [...new Set(now.flat())];
  drawing.append(s("g", { class: "pairs" }, now.map(([a, b]) => { const [[x, y], [u, v]] = [at(casts[a]), at(casts[b])]; return s("path", { d: `M${x} ${y}L${u} ${v}`, "stroke-width": px(1.5) }); }),
    on.map((i) => {
      const [x, y] = at(casts[i]), which = casts[i][4], name = s("title", {}, `${abilities[which].agent} ${abilities[which].ability}, cast from here`), r = px(6);
      return which ? s("rect", { class: "b", x: x - r, y: y - r, width: 2 * r, height: 2 * r, "stroke-width": px(1.5) }, name) : s("circle", { class: "a", cx: x, cy: y, r, "stroke-width": px(1.5) }, name);
    })));
  return now.length;
}

/** A plan on a map that is already drawn: where the agent is, and where its one or two abilities in this part of the round were cast from.
 *  The portrait stands beside its spot, on the side where it hides the fewest casts, with a line to the spot itself. */
export function drawPlan(board, { casts, stands, label }) {
  const drawing = board.querySelector("svg"), px = (n) => (n * drawing.viewBox.baseVal.width) / board.clientWidth, r = px(5);
  const marks = casts.map(({ spot, second }) => { const [x, y] = at(spot);
    return second ? s("rect", { class: "b", x: x - r, y: y - r, width: 2 * r, height: 2 * r, "stroke-width": px(1) }) : s("circle", { class: "a", cx: x, cy: y, r, "stroke-width": px(1) }); });
  const taken = [], faces = stands.map(({ spot, agent, number, words }) => {
    const [x, y] = at(spot), hidden = ([i, j]) => casts.filter((c) => Math.hypot(at(c.spot)[0] - x - i, at(c.spot)[1] - y - j) < px(23)).length + 1000 * taken.some(([a, b]) => Math.hypot(a - x - i, b - y - j) < px(42));
    const [i, j] = [[0, -44], [44, 0], [-44, 0], [0, 44], [31, -31], [-31, -31], [31, 31], [-31, 31], [0, -70], [70, 0], [-70, 0], [0, 70]].map((way) => way.map(px)).reduce((best, way) => (hidden(way) < hidden(best) ? way : best));
    taken.push([x + i, y + j]);
    return s("g", { class: words ? "stand past area-tag" : "stand area-tag" }, s("path", { d: `M${x} ${y}L${x + i} ${y + j}`, "stroke-width": px(2.5) }), s("circle", { class: "foot", cx: x, cy: y, r: px(4), "stroke-width": px(1.5) }),
      marker({ agent, number, first: true }, x + i, y + j, px), words && s("text", { class: "name", x: x + i, y: y + j + px(34), "font-size": px(14), "stroke-width": px(4) }, words));
  });
  drawing.setAttribute("aria-label", label);
  drawing.append(s("g", { class: "pairs plan-casts" }, marks), ...faces);
}

/** One habit on the map: its agent in a ring, with the habit's number. */
function marker(tell, x, y, px, onclick) {
  const kind = look(tell), r = 17;
  return s("g", { class: `marker ${kind}`, onclick },
    s("circle", { class: "ring", cx: x, cy: y, r: px(r + 1.5), "stroke-width": px(3) }),
    tell.agent ? [s("image", { href: portrait(tell.agent), x: x - px(r), y: y - px(r), width: px(2 * r), height: px(2 * r) }),
      s("circle", { class: "badge", cx: x + px(14), cy: y - px(13), r: px(9), "stroke-width": px(2) }),
      s("text", { x: x + px(14), y: y - px(8.5), "font-size": px(13) }, String(tell.number))]
      : s("text", { class: "alone", x, y: y + px(6.5), "font-size": px(19) }, String(tell.number)));
}

/** A cone from the holder toward someone they killed. Its length means nothing: it always reaches as far. */
function cone([x, y], to, long) {
  const [dx, dy] = at(to), turn = (a) => `${x + long * (dx * Math.cos(a) - dy * Math.sin(a))} ${y + long * (dx * Math.sin(a) + dy * Math.cos(a))}`;
  return s("path", { class: "cone", d: `M${x} ${y}L${turn(-0.21)}A${long} ${long} 0 0 1 ${turn(0.21)}Z` });
}

/** One part of the round: zones shaded by how many rounds they hold, and the busiest zones named. With one holder chosen, their portrait stands there too. */
export function holdMap(board, { map, picture, shape }, starts, found, zoneName, one = false) {
  const view = wholeMap(shape, 100), unit = Math.max(view.width / board.clientWidth, view.height / (board.clientHeight - 24));
  view.left -= (board.clientWidth * unit - view.width) / 2;
  view.top -= (board.clientHeight * unit - view.height) / 2;
  view.width = board.clientWidth * unit;
  view.height = board.clientHeight * unit;
  const px = (n) => n * unit, count = new Map(found.zones.map((z) => [z.zone, z.rounds]));
  // At least 12 rounds for full strength, so 1 round in 4 never looks like a pattern.
  const zones = Object.entries(shape.zones).map(([n, zone]) => s("path", {
    class: "hold-zone", d: path(zone.shape), "fill-rule": "evenodd", "stroke-width": px(1),
    "fill-opacity": Math.min(0.85, (2.6 * (count.get(Number(n)) ?? 0)) / Math.max(found.seen, 12)).toFixed(2),
  }, s("title", {}, `${zoneName(n)}: ${count.get(Number(n)) ?? 0}/${found.seen} rounds`)));
  const begin = Object.entries(starts).map(([side, spot]) => {
    const [x, y] = at(spot), words = side === "attack" ? "Attackers start" : "Defenders start";
    const inside = Math.min(Math.max(x, view.left + px(56)), view.left + view.width - px(56));
    return s("g", { class: "start" }, s("text", { x: inside, y: y + px(5), "font-size": px(13), "stroke-width": px(4) }, words));
  });
  // Name the busiest zones, ties included, each in the nearest free place.
  const least = Math.max(one ? 1 : 2, found.zones[Math.min(3, found.zones.length - 1)]?.rounds ?? 0);
  const tall = px(37);
  const placed = Object.values(starts).map(at).map(([x, y]) => [Math.max(x, view.left + px(56)) - px(50), y - tall / 2, px(100)]); // keep off the start labels
  const busy = found.zones.filter((z) => z.rounds >= least && shape.zones[z.zone]).slice(0, 6), shots = one ? found.shots : [], r = 17;
  // A portrait at the busiest places, and wherever they killed someone, so every cone has a face.
  const icons = one ? found.icons.filter((i) => [...busy, ...shots].some((z) => z.zone === i.zone)) : [];
  const aimed = shots.map((k) => {
    let from = k.zone && icons.find((i) => i.zone === k.zone);
    if (!from) icons.push(from = { zone: k.zone, x: k.x, y: k.y, agent: k.agent });
    return cone(at([from.x, from.y]), k.to, px(95));
  });
  placed.push(...icons.map((i) => { const [x, y] = at([i.x, i.y]); return [x - px(r + 2), y - tall / 2, px(2 * r + 4)]; })); // and off the portraits
  const holders = icons.map((i) => {
    const [x, y] = at([i.x, i.y]);
    return s("g", { class: "hold-face" }, s("circle", { cx: x, cy: y, r: px(r + 1.5), "stroke-width": px(3) }),
      s("image", { href: portrait(i.agent), x: x - px(r), y: y - px(r), width: px(2 * r), height: px(2 * r) }), i.zone > 0 && s("title", {}, i.rounds ? `${zoneName(i.zone)}: ${i.rounds}/${found.seen} rounds` : `${zoneName(i.zone)}: a kill from here`));
  });
  const names = busy.map((z) => {
    const [x, y] = at(shape.zones[z.zone].at), tries = [], wide = px(Math.max(56, zoneName(z.zone).length * 6.6 + 14));
    for (let i = -6; i <= 6; i++) for (let j = -5; j <= 5; j++) {
      const left = x - wide / 2 + px(20 * i), top = y - tall / 2 + px(20 * j), gap = px(3);
      const out = left < view.left + gap || top < view.top + gap || left + wide > view.left + view.width - gap || top + tall > view.top + view.height - gap;
      if (out || placed.some(([a, b, c]) => left < a + c + gap && a < left + wide + gap && top < b + tall + gap && b < top + tall + gap)) continue;
      tries.push([Math.hypot(20 * i, 20 * j), left, top]);
    }
    const best = tries.sort((a, b) => a[0] - b[0])[0];
    if (!best) return null;
    const [, left, top] = best, middle = left + wide / 2;
    placed.push([left, top, wide]);
    return s("g", { class: "hold-name" }, s("path", { d: `M${x} ${y}L${middle} ${top + tall / 2}`, "stroke-width": px(1) }),
      s("rect", { x: left, y: top, width: wide, height: tall, rx: px(6), "stroke-width": px(1) }),
      s("text", { x: middle, y: top + px(15), "font-size": px(13) }, zoneName(z.zone)),
      s("text", { class: "n", x: middle, y: top + px(32), "font-size": px(17) }, `${z.rounds}/${found.seen}`));
  });
  const words = found.zones.slice(0, 5).map((z) => `${zoneName(z.zone)} ${z.rounds}/${found.seen}`).join(", ");
  board.replaceChildren(s("svg", { viewBox: viewBox(view), role: "img", "aria-label": `Map. Most rounds: ${words || "none seen"}` },
    ground(map, picture, shape, px(1.5)), s("g", trim(map, picture), zones), aimed, begin, names, holders));
}
