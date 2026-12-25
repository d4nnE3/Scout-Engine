// The sign-in page, and signing out. The demo needs no account, so a judge gets in with one click.
import { h } from "./dom.js";
import { screen, state } from "./state.js";

const send = (path, body = {}) => fetch(path, { method: "POST", body: JSON.stringify(body) });
let tried = false; // we were let in once, so if we are asked again the browser did not keep the cookie

/** `enter` shows the view in the address. */
export function render(enter) {
  const { account, damaged } = state.me;
  document.body.classList.add("signed-out");
  const says = h("p", { class: "says", role: "alert" });
  const tell = (words) => { says.textContent = words; };

  async function come(path, body, button) {
    button.disabled = true;
    tell("");
    let wait = 0;
    try {
      const answer = await send(path, body), found = await answer.json();
      if (answer.ok) {
        tried = true;
        return enter();
      }
      wait = found.wait ?? 0;
      tell(`${found.title}${wait ? ` Wait ${wait} ${wait === 1 ? "second" : "seconds"}, then try again.` : ""}${found.damaged ? ` Move or delete ${found.damaged}, then reload this page.` : ""}`);
    } catch {
      tell("The app is not running. Start it again, then reload this page.");
    }
    setTimeout(() => { button.disabled = false; if (document.activeElement === document.body) button.focus(); }, wait * 1000);
  }

  const name = h("input", { id: "name", name: "username", autocomplete: "username", autocapitalize: "none", spellcheck: "false", maxlength: 64, required: true });
  const password = h("input", { id: "password", name: "password", type: "password", autocomplete: account ? "current-password" : "new-password", minlength: account ? null : 8, maxlength: 256, required: true,
    "aria-describedby": account ? null : "password-rule" });
  const submit = h("button", { id: "sign-in" }, account ? "Sign in" : "Create account");
  const form = h("form", { onsubmit: (e) => { e.preventDefault(); come(account ? "/sign-in" : "/sign-up", { name: name.value, password: password.value }, submit); } },
    h("h2", {}, account ? "Sign in" : "Create your account"),
    h("label", { for: "name" }, "Username"), name,
    h("label", { for: "password" }, "Password"), password,
    !account && h("p", { id: "password-rule", class: "muted" }, "At least 8 characters. It stays on this computer."),
    h("label", { class: "check" }, h("input", { type: "checkbox", onchange: (e) => { password.type = e.target.checked ? "text" : "password"; } }), "Show password"),
    submit,
    account && h("details", {}, h("summary", { class: "lively" }, "Forgot the password?"), h("p", { class: "muted" }, "Delete derived/account.json in the app's folder, then reload this page to make a new account.")));
  const demo = h("div", { class: "demo" }, h("button", { type: "button", id: "demo", onclick: (e) => come("/demo", {}, e.currentTarget) }, "Open the demo"),
    h("p", { class: "muted" }, "No account needed. It has every view and all the matches."));
  const or = h("p", { class: "or" }, h("span", {}, "or"));
  screen.replaceChildren(h("section", { class: "sign-in", "aria-label": "Sign in" }, h("p", { class: "name" }, "SCOUT ENGINE"), h("p", { class: "muted" }, "Find an opponent's habits, and see which ones hold up."),
    says, account ? [form, or, demo] : [demo, or, form]));
  screen.setAttribute("aria-busy", "false");
  (account ? name : demo.firstChild).focus();
  if (damaged) tell(`The account file is damaged. Move or delete ${damaged}, then reload this page.`);
  else if (tried) tell("You are signed out. If you just signed in, allow cookies for this page.");
}

/** Reloading drops everything this page still remembers. */
export async function leave() {
  try {
    const { ok } = await send("/sign-out");
    if (!ok) throw ok;
    location.assign("/");
  } catch {
    location.reload(); // the app stopped, and its sessions with it
  }
}
