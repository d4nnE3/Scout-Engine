// What the two AI buttons share: asking, and showing word for word what was sent.
import { h, points, s } from "./dom.js";

/** Ask the app to ask the AI. It always answers with something to show, even when the AI did not. */
export async function press(address) {
  try {
    const answer = await fetch(address, { method: "POST" }), found = await answer.json();
    return answer.ok ? found : { failed: found.title };
  } catch {
    return { failed: "The app did not answer. Is it still running?" };
  }
}

/** A coach's clipboard with a play on it: an X, an O and the way between them. */
export const clipboard = () => h("span", { class: "ai-icon" }, s("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" },
  s("path", { d: "M9 4.5H6.5A1.5 1.5 0 0 0 5 6v14a1.5 1.5 0 0 0 1.5 1.5h11A1.5 1.5 0 0 0 19 20V6a1.5 1.5 0 0 0-1.5-1.5H15" }), s("rect", { x: 9, y: 2.5, width: 6, height: 4, rx: 1 }),
  s("path", { d: "M8 15.5l3 3M11 15.5l-3 3" }), s("circle", { cx: 14.8, cy: 10.8, r: 1.7 }), s("path", { d: "M9.5 13c0-1.6.8-2.2 2.4-2.2" })));

export const spinner = () => h("i", { class: "spinner", "aria-hidden": "true" });

/** Everything that leaves this computer. `box` remembers whether it is open while the page is redrawn. */
export function sentData(box, sends, already) {
  const { model, instructions, messages, settings } = sends, pre = (words) => h("pre", { tabindex: 0 }, words);
  return h("details", { class: "sent", open: box.open, ontoggle: (e) => { box.open = e.target.open; } }, h("summary", { class: "lively" }, already ? "Data sent" : "What's sent"),
    points(["Never sent:", "team or player names, dates, positions or single rounds."], ["Goes to:", `Google, for ${model}, billed to your key.`],
      ["Use a paid key.", "Free keys work, but Google trains on what they send, and the match data's license forbids that."]),
    messages.map((m, i) => [h("h3", {}, messages.length > 1 ? `Try ${i + 1}` : "Counts"), pre(m)]), h("h3", {}, "Instructions"), pre(instructions), h("h3", {}, "Settings"), pre(settings));
}
