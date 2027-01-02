const $ = (id) => document.getElementById(id);
let token = "",
  widget = null;
const WHY = {
  used: [
    "You've used your 3 free searches",
    "But don't worry. Leave your email to stay tuned for more freebies, or tick the box and we'll send you pricing when it's ready. Nothing to pay today.",
  ],
  today: [
    "Today's free searches have all gone",
    "This one hasn't been counted against yours, so do come back tomorrow. You can also leave your email to hear about freebies and pricing.",
  ],
};
const why = WHY[new URLSearchParams(location.search).get("why")];
if (why) {
  $("head").textContent = why[0];
  $("intro").textContent = why[1];
}
fetch("api/config")
  .then((r) => r.json())
  .then((c) => {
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
$("j").onsubmit = async (e) => {
  e.preventDefault();
  $("go").disabled = true;
  try {
    const r = await fetch("api/join", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Turnstile": token },
      body: JSON.stringify({
        email: $("email").value,
        consent: $("ok").checked,
        pricing: $("pricing").checked,
      }),
    });
    if (!r.ok) {
      const d = await r.json().catch(() => ({}));
      throw new Error(
        typeof d.detail === "string"
          ? d.detail
          : "Please check your email address.",
      );
    }
    $("status").textContent = "You are on the list. Bon voyage!";
  } catch (x) {
    $("status").textContent = x.message;
    $("go").disabled = false;
    if (widget !== null) {
      turnstile.reset(widget);
      token = "";
    }
  }
};
