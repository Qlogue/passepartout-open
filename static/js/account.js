const $ = (id) => document.getElementById(id);
let token = "",
  widget = null,
  mode = "login";
const el = (t, x) => {
  const e = document.createElement(t);
  e.textContent = x;
  return e;
};
async function load() {
  const r = await fetch("api/saved");
  $("a").hidden = r.ok;
  $("mine").hidden = !r.ok;
  if (!r.ok) return;
  const d = await r.json();
  $("me").textContent = d.email;
  $("hello").textContent = d.name ? `Welcome, ${d.name}` : "Your saved places";
  $("who").hidden = !!d.name;
  $("list").textContent = "";
  if (!d.saved.length)
    $("list").append(
      el("p", "Nothing saved yet. Press Save under any result."),
    );
  for (const o of d.saved) {
    const box = el("div", "");
    box.style.cssText = "border-top:1px solid #e5e0d3;padding:12px 0";
    box.append(el("strong", o.title), el("div", o.price));
    if (/^https:\/\//.test(o.url)) {
      const l = el("a", "View & book →");
      l.href = o.url;
      l.target = "_blank";
      l.rel = "noopener";
      box.append(l);
    }
    const m = el("details", "");
    m.append(el("summary", "Details"));
    if (o.why) m.append(el("div", o.why));
    for (const [k, v] of Object.entries(o.details || {}))
      m.append(el("div", k + ": " + v));
    for (const c of o.checks || []) m.append(el("div", c));
    const x = el("button", "Remove");
    x.type = "button";
    x.className = "link";
    x.onclick = async () => {
      await fetch("api/saved/" + o.id, { method: "DELETE" });
      load();
    };
    box.append(m, x);
    $("list").append(box);
  }
}
let mail = false,
  linkToken = "";
const TITLES = {
  register: ["Register", "Register"],
  login: ["Log in", "Log in"],
  forgot: ["Reset your password", "Send me a link"],
  confirm: ["Confirm your email", "Confirm"],
  reset: ["Choose a new password", "Save password"],
};
function field(id, on) {
  $(id).hidden = !on;
  $(id).required = on;
}
function setMode(m) {
  mode = m;
  const [h, g] = TITLES[m];
  $("a").querySelector("h2").textContent = h;
  $("go").textContent = g;
  const reg = m === "register";
  field("name", reg);
  field("user", reg || m === "login");
  field("email", reg || m === "forgot");
  field("pw", m !== "forgot");
  field("pw2", reg || m === "reset");
  $("user").placeholder = reg ? "Username" : "Username or email";
  $("user").setAttribute("aria-label", $("user").placeholder);
  $("pw").placeholder = reg
    ? "Password, 8 characters or more"
    : m === "reset"
      ? "New password, 8 characters or more"
      : "Password";
  $("pw").autocomplete =
    m === "login" || m === "confirm" ? "current-password" : "new-password";
  $("blurb").hidden = !reg;
  $("agreeRow").hidden = !reg;
  $("agree").required = reg;
  $("showRow").hidden = m === "forgot";
  $("ask").textContent =
    m === "login"
      ? "Don't have an account? "
      : reg
        ? "Already have an account? "
        : "";
  $("swap").textContent =
    m === "login" ? "Register" : reg ? "Log in" : "Back to log in";
  $("forgotRow").hidden = !(mail && (m === "login" || m === "confirm"));
  $("human").hidden = m === "confirm" || m === "reset";
  $("status").textContent = "";
}
$("swap").onclick = () => setMode(mode === "login" ? "register" : "login");
$("forgot").onclick = () => setMode("forgot");
$("show").onchange = () => {
  $("pw").type = $("pw2").type = $("show").checked ? "text" : "password";
};
$("a").onsubmit = async (e) => {
  e.preventDefault();
  $("status").textContent = "";
  if (
    (mode === "register" || mode === "reset") &&
    $("pw").value !== $("pw2").value
  ) {
    $("status").textContent = "The two passwords do not match.";
    return;
  }
  if (
    mode === "register" &&
    !/^[A-Za-z0-9._-]{3,30}$/.test($("user").value.trim())
  ) {
    $("status").textContent =
      "Username: 3 to 30 letters, numbers, dots, dashes or underscores, with no spaces.";
    return;
  }
  $("go").disabled = true;
  const password = $("pw").value;
  const body =
    mode === "forgot"
      ? { email: $("email").value.trim() }
      : mode === "confirm" || mode === "reset"
        ? { token: linkToken, password }
        : mode === "login"
          ? { who: $("user").value.trim(), password }
          : {
              name: $("name").value.trim(),
              username: $("user").value.trim(),
              email: $("email").value.trim(),
              password,
              confirm: $("pw2").value,
              agree: $("agree").checked,
            };
  try {
    const r = await fetch("api/account/" + mode, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Turnstile": token },
      body: JSON.stringify(body),
    });
    const d = await r.json().catch(() => ({}));
    if (!r.ok)
      throw new Error(
        typeof d.detail === "string"
          ? d.detail
          : "Please check what you typed.",
      );
    if (d.message) $("status").textContent = d.message;
    else location.href = "./";
  } catch (x) {
    $("status").textContent = x.message;
  } finally {
    $("go").disabled = false;
    if (widget !== null) {
      turnstile.reset(widget);
      token = "";
    }
  }
};
$("who").onsubmit = async (e) => {
  e.preventDefault();
  await fetch("api/account/name", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: $("newname").value }),
  });
  load();
};
$("out").onclick = async () => {
  await fetch("api/account/logout", { method: "POST" });
  load();
};
$("bye").onclick = async () => {
  if (confirm("Delete your account and everything saved in it?")) {
    await fetch("api/account", { method: "DELETE" });
    load();
  }
};
fetch("api/config")
  .then((r) => r.json())
  .then((c) => {
    mail = c.mail;
    $("forgotRow").hidden = !(mail && (mode === "login" || mode === "confirm"));
    if (!c.sitekey) return;
    const s = document.createElement("script");
    s.src =
      "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit&onload=ready";
    window.ready = () => {
      widget = turnstile.render("#human", {
        sitekey: c.sitekey,
        callback: (t) => (token = t),
        "expired-callback": () => (token = ""),
      });
    };
    document.head.append(s);
  })
  .catch(() => {});
window.onhashchange = () => location.reload();
const [kind, value] = location.hash.slice(1).split("=");
if ((kind === "confirm" || kind === "reset") && value) {
  linkToken = value;
  setMode(kind);
} else {
  setMode(kind === "register" ? "register" : "login");
  load();
}
