// Draws our own map: the floor comes from where players stood. Game x goes up the screen and y goes right.
import { h, of, s, tone } from "./dom.js";

const CELL = 150;
const at = ([x, y]) => [y, -x];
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
const wholeMap = (shape, pad = 250) => box(shape.floor.flat().map(at), pad);
const viewBox = (b) => `${b.left} ${b.top} ${b.width} ${b.height}`;

export function smallMap(shape, spots = [], frame = null) {
  const b = wholeMap(shape);
  return s("svg", { viewBox: viewBox(b), "aria-hidden": "true" },
    s("path", { class: "floor", d: path(shape.floor), "fill-rule": "evenodd", "stroke-width": 60 }),
    spots.map((p) => s("circle", { class: "dot", cx: at(p)[0], cy: at(p)[1], r: b.height / 26, "stroke-width": b.height / 110 })),
    frame && s("rect", { x: frame.left, y: frame.top, width: frame.width, height: frame.height, "stroke-width": b.height / 60 }));
}

// Rounds with a cast per 1.5 m square. Several casts in one round count once.
export function heatCells(casts, windowNumber) {
  const cells = new Map();
  for (const [x, y, when, turn] of casts) {
    if (windowNumber != null && when !== windowNumber) continue;
    const key = `${Math.floor(x / CELL)},${Math.floor(y / CELL)}`;
    if (!cells.has(key)) cells.set(key, new Set());
    cells.get(key).add(turn);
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

export function drawMap({ board, shape, starts = {}, data, open, when, zoneName, onOpen, onLight, pick, rounds = "earlier " }) {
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
  const most = Math.max(1, ...cells.map((c) => c[2]));
  const heat = cells.map(([cx, cy, n]) => s("rect", {
    class: "heat", x: cy * CELL, y: -(cx + 1) * CELL, width: CELL, height: CELL,
    "fill-opacity": ((open ? 0.45 : 0.8) * (0.12 + 0.88 * Math.sqrt(n / most))).toFixed(2),
  }, s("title", {}, `Some utility cast from here in ${n}/${data.earlier.rounds} ${rounds}rounds`)));

  const shown = open ? [open] : data.tells;
  const byZone = Map.groupBy(shown.filter((t) => shape.zones[t.zone]), (t) => t.zone);
  const went = open ? open.moved : [];
  const busy = new Set([...byZone.keys(), ...went.map((m) => m.zone)]);
  const plain = Object.entries(shape.zones).filter(([n]) => !busy.has(Number(n))).map(([n, zone]) => {
    const [x, y] = at(zone.at);
    // Step above a start label rather than print over it.
    const under = Object.values(starts).map(at).find(([sx, sy]) => Math.abs(sx - x) < px(60) && y > sy - px(14) && y < sy + px(34));
    return s("text", { class: "zone-label", x, y: under ? under[1] - px(12) : y + px(5), "font-size": px(13), "stroke-width": px(3) }, zoneName(n) === `Zone ${n}` ? n : zoneName(n));
  });
  const inView = ([, spot]) => {
    const [x, y] = at(spot);
    return x > view.left && x < view.left + view.width && y > view.top + px(10) && y < view.top + view.height - px(60);
  };
  const begin = Object.entries(starts).filter(inView).map(([side, spot]) => {
    const [x, y] = at(spot), text = side === "attack" ? "Attackers start" : "Defenders start";
    return s("g", { class: "start" },
      s("path", { d: `M${x} ${y - px(5)}l${px(5)} ${px(5)}l${-px(5)} ${px(5)}l${-px(5)} ${-px(5)}Z` }),
      s("text", { x: Math.min(Math.max(x, view.left + px(58)), view.left + view.width - px(58)), y: y + px(20), "font-size": px(14), "stroke-width": px(4) }, text));
  });

  const areas = [...byZone].map(([number, tells]) => {
    const zone = shape.zones[number];
    const names = tells.map((t) => `${t.number}, ${t.action}, ${t.verdict}`).join("; ");
    // A zone shared by several habits takes the colour of the one that matters most.
    const colour = ["held", "unsure", "faded"].find((c) => tells.some((t) => tone(t.verdict) === c));
    return s("g", {
      class: "area-link", "data-n": tells.map((t) => t.number).join(" "), tabindex: open ? null : 0,
      role: open ? "img" : "button", "aria-label": `${zoneName(number)}: habit ${names}`,
      onclick: () => open || onOpen(tells[0].number),
      onkeydown: (e) => { if (!open && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); onOpen(tells[0].number); } },
      onmouseenter: () => onLight(tells.map((t) => t.number)), onmouseleave: () => onLight([]),
      onfocus: () => onLight(tells.map((t) => t.number)), onblur: () => onLight([]),
    },
      s("path", { class: `area ${colour}`, d: path(zone.shape), "fill-rule": "evenodd", "stroke-width": px(2) }));
  });
  // Labels go above every area, so a neighbour never covers one.
  const tags = [...byZone].map(([number, tells]) => {
    const size = px(26), gap = px(4);
    let [x, y] = at(shape.zones[number].at);
    if (open) { // Sit above the zone, so the label never hides a cast spot inside it.
      const corner = shape.zones[number].shape.flat().map(at).reduce((a, b) => (b[1] < a[1] ? b : a));
      [x, y] = [corner[0], Math.max(corner[1] - px(30), view.top + px(28))];
    }
    const start = x - (tells.length * size + (tells.length - 1) * gap) / 2;
    return s("g", { class: "area-tag", "aria-hidden": "true" },
      tells.map((t, i) => [
        s("rect", { class: tone(t.verdict), onclick: () => open || onOpen(t.number), x: start + i * (size + gap), y: y - size * 0.8, width: size, height: size, rx: px(5) }),
        s("text", { x: start + i * (size + gap) + size / 2, y: y - size * 0.8 + px(19.5), "font-size": px(19) }, String(t.number)),
      ]).flat(),
      s("text", { class: "name", x, y: y + px(22), "font-size": px(15), "stroke-width": px(4) }, zoneName(number)));
  });

  const moved = went.filter((m) => shape.zones[m.zone]).map((m) => {
    const zone = shape.zones[m.zone], [x, y] = at(zone.at);
    const text = { class: "went-name", x, "font-size": px(15), "stroke-width": px(4) };
    return s("g", {},
      s("path", { class: "area went", d: path(zone.shape), "stroke-width": px(2), "stroke-dasharray": `${px(6)} ${px(5)}` }),
      s("text", { ...text, y }, zoneName(m.zone)), s("text", { ...text, y: y + px(18) }, `later ${of(m)}`));
  });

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

  const label = open ? `Map close-up for habit ${open.number}` : pick ? "Map. The list beside it names every zone with its count." : "Map with every habit that has a place";
  const picture = s("svg", { viewBox: viewBox(view), role: "group", "aria-label": label },
    s("path", { class: "floor", d: path(shape.floor), "fill-rule": "evenodd", "stroke-width": px(2) }),
    Object.values(shape.zones).map((zone) => s("path", { class: "wall", d: path(zone.shape), "stroke-width": px(1) })),
    heat, picks, begin, plain, moved, areas, tags, dots);
  board.replaceChildren(picture);
  if (open && view.width < wholeMap(shape).width) {
    const whole = wholeMap(shape);
    const left = Math.max(view.left, whole.left), top = Math.max(view.top, whole.top);
    const frame = {
      left, top, width: Math.min(view.left + view.width, whole.left + whole.width) - left,
      height: Math.min(view.top + view.height, whole.top + whole.height) - top,
    };
    board.append(h("div", { class: "locator" }, smallMap(shape, [], frame)));
  }
  return { most, stacked: marks.some((m) => m.n > 1), casts: data.casts.filter((c) => when == null || c[2] === when).length };
}

/** Black on white, so it survives any printer: numbers in circles, no color needed. */
export function sheetMap(shape, starts, tells, zoneName) {
  const b = wholeMap(shape, 500), unit = b.height / 300;
  const text = (x, y, words, size, more = {}) => s("text", { x, y, "font-size": size * unit, "stroke-width": 4 * unit, "text-anchor": "middle", class: "sheet-text", ...more }, words);
  return s("svg", { viewBox: viewBox(b), role: "img", "aria-label": "Map with the numbered habits" },
    s("path", { class: "sheet-floor", d: path(shape.floor), "fill-rule": "evenodd", "stroke-width": 1.5 * unit }),
    // Every area first, then the words, so a neighbour never covers a name.
    tells.filter((t) => shape.zones[t.zone]).map((t) => s("path", { class: "sheet-zone", d: path(shape.zones[t.zone].shape), "stroke-width": 1.5 * unit })),
    Object.entries(starts).map(([side, spot]) => {
      const [x, y] = at(spot); // step below a zone name rather than print over it
      const names = tells.filter((t) => shape.zones[t.zone]).map((t) => at(shape.zones[t.zone].at)).map(([a, b]) => [a, b + 23 * unit]);
      let low = y;
      for (const [a, b] of names.sort((p, q) => p[1] - q[1])) if (Math.abs(a - x) < 85 * unit && low > b - 38 * unit && low < b + 16 * unit) low = b + 16 * unit;
      return text(x, low, side === "attack" ? "Attackers start" : "Defenders start", 14.5);
    }),
    [...Map.groupBy(tells.filter((t) => shape.zones[t.zone]), (t) => t.zone)].map(([zone, list]) => {
      const [x, y] = at(shape.zones[zone].at);
      return [...list.flatMap((t, i) => {
          const cx = x + (i - (list.length - 1) / 2) * 20 * unit;
          return [s("circle", { class: "sheet-dot", cx, cy: y, r: 9 * unit }), text(cx, y + 4.5 * unit, String(t.number), 13, { class: "sheet-dot-text" })];
        }), text(x, y + 23 * unit, zoneName(zone), 14.5)];
    }).flat());
}

const SHAPES = { // a shape for each depth, so it never rests on color
  deep: (x, y, r) => s("rect", { x: x - r, y: y - r, width: 2 * r, height: 2 * r }),
  middle: (x, y, r) => s("circle", { cx: x, cy: y, r: r * 1.1 }),
  forward: (x, y, r) => s("path", { d: `M${x} ${y - r * 1.3}l${r * 1.25} ${r * 2.3}h${-2.5 * r}Z` }),
};
export const depthMark = (depth) => s("svg", { class: "depth-mark", viewBox: "0 0 14 14", "aria-hidden": "true" }, SHAPES[depth](7, 7, 4.5));

/** One part of the round: a mark for each round, zones shaded by how many marks they hold, and the busiest zones named. */
export function holdMap(board, shape, starts, found, zoneName) {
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
  const dots = found.spots.map(([x, y, depth]) => ({ at: at([x, y]), depth }));
  const begin = Object.entries(starts).map(([side, spot]) => {
    const [x, y] = at(spot), words = side === "attack" ? "Attackers start" : "Defenders start";
    const inside = Math.min(Math.max(x, view.left + px(56)), view.left + view.width - px(56));
    return s("g", { class: "start" }, s("text", { x: inside, y: y + px(5), "font-size": px(13), "stroke-width": px(4) }, words));
  });
  // Name the busiest zones, ties included, each in the free place nearby that hides the fewest marks.
  const least = Math.max(2, found.zones[Math.min(3, found.zones.length - 1)]?.rounds ?? 0);
  const wide = px(66), tall = px(37);
  const placed = Object.values(starts).map(at).map(([x, y]) => [Math.max(x, view.left + px(56)) - wide / 2, y - tall / 2]); // keep off the start labels
  const names = found.zones.filter((z) => z.rounds >= least && shape.zones[z.zone]).slice(0, 6).map((z) => {
    const [x, y] = at(shape.zones[z.zone].at), tries = [];
    for (let i = -6; i <= 6; i++) for (let j = -5; j <= 5; j++) {
      const left = x - wide / 2 + px(20 * i), top = y - tall / 2 + px(20 * j), gap = px(3);
      const out = left < view.left + gap || top < view.top + gap || left + wide > view.left + view.width - gap || top + tall > view.top + view.height - gap;
      if (out || placed.some(([a, b]) => left < a + wide + gap && a < left + wide + gap && top < b + tall + gap && b < top + tall + gap)) continue;
      const hides = dots.filter(({ at: [a, b] }) => a > left - px(5) && a < left + wide + px(5) && b > top - px(5) && b < top + tall + px(5)).length;
      tries.push([hides * 60 + Math.hypot(20 * i, 20 * j), left, top]);
    }
    const best = tries.sort((a, b) => a[0] - b[0])[0];
    if (!best) return null;
    const [, left, top] = best, middle = left + wide / 2;
    placed.push([left, top]);
    return s("g", { class: "hold-name" }, s("path", { d: `M${x} ${y}L${middle} ${top + tall / 2}`, "stroke-width": px(1) }),
      s("rect", { x: left, y: top, width: wide, height: tall, rx: px(6), "stroke-width": px(1) }),
      s("text", { x: middle, y: top + px(15), "font-size": px(13) }, zoneName(z.zone)),
      s("text", { class: "n", x: middle, y: top + px(32), "font-size": px(17) }, `${z.rounds}/${found.seen}`));
  });
  const words = found.zones.slice(0, 5).map((z) => `${zoneName(z.zone)} ${z.rounds}/${found.seen}`).join(", ");
  board.replaceChildren(s("svg", { viewBox: viewBox(view), role: "img", "aria-label": `Map. Most rounds: ${words || "none seen"}` },
    s("path", { class: "floor", d: path(shape.floor), "fill-rule": "evenodd", "stroke-width": px(1.5) }), zones, begin,
    s("g", { class: "hold-dots", "stroke-width": px(1.2) }, dots.map(({ at: [x, y], depth }) => SHAPES[depth](x, y, px(3.8)))), names));
}
