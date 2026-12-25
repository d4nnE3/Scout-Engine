// The bounce. style.css lifts a control on hover or focus and squashes it while it is held down. This finishes the
// click: most clicks redraw the page, which replaces the pressed control before it can spring back, so its twin springs instead.
const LIVELY = "button:not(.ability, .zone-row, .row-pick, .when button), select, summary.lively, fieldset label span, .check, .marker";
const calm = matchMedia("(prefers-reduced-motion: reduce)");

const words = (node) => node.getAttribute("aria-label") ?? node.textContent;

/** The same control after a redraw, looked for where the click or the keyboard was. */
function twin(node, event) {
  if (node.isConnected) return node;
  if (node.id) return document.getElementById(node.id);
  const now = (event.detail ? document.elementFromPoint(event.clientX, event.clientY) : document.activeElement)?.closest(LIVELY);
  return now && words(now) === words(node) ? now : null;
}

function spring(node) {
  if (!node || calm.matches) return;
  const { transitionTimingFunction: easing } = getComputedStyle(node);
  node.animate([{ transform: "scale(var(--press, .96))" }, {}], { duration: 280, easing });
}

export function start() {
  document.addEventListener("click", (e) => {
    const node = e.target.closest(LIVELY);
    if (node && !node.matches("select, span, .check")) spring(twin(node, e)); // those three answer to "change" below
  });
  document.addEventListener("change", (e) => {
    const node = e.target.type === "radio" ? e.target.nextElementSibling : e.target.closest(LIVELY);
    if (node) spring(twin(node, e));
  });
}
