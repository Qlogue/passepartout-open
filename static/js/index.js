const $ = (id) => document.getElementById(id);
const words = {
  detail: ["a glance", "a proper look", "small print", "forensic"],
  breadth: ["by the book", "a nudge", "creative", "wild card"],
};
const lines = {
  detail: [
    "A quick look it is.",
    "A proper look, then.",
    "I shall read the small print.",
    "Every footnote, mon ami.",
  ],
  breadth: [
    "We stick to your plan.",
    "Perhaps a side door?",
    "Now we are being inventive.",
    "Balloons are not ruled out.",
  ],
};
const band = (v) => Math.min(3, Math.floor(v / 25));
function say(t) {
  $("say").textContent = t;
}
function hop() {
  const s = $("scene");
  s.classList.remove("hop");
  void s.getBoundingClientRect();
  s.classList.add("hop");
}
function setKnob(k) {
  const e = $(k),
    v = +e.value;
  e.style.setProperty("--v", v + "%");
  e.style.setProperty(
    "--c",
    `hsl(${v < 50 ? 130 - v * 1.8 : 40 - (v - 50) * 0.7} 60% 42%)`,
  );
  e.setAttribute("aria-valuetext", words[k][band(v)]);
  $(k + "W").textContent = words[k][band(v)];
}
for (const k of ["detail", "breadth"]) {
  $(k).oninput = () => {
    setKnob(k);
    say(lines[k][band(+$(k).value)]);
  };
  $(k).onchange = hop;
  setKnob(k);
}
say("Bonjour! Where shall we go? Tell me your dates.");
const iso = (d) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const nice = (v) =>
  new Date(v + "T12:00").toLocaleDateString("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
  });
let ways = 2;
function paint() {
  const f = $("from").value,
    t = $("to").value;
  [...$("trip").children].forEach((b) =>
    b.classList.toggle("on", +b.dataset.v === ways),
  );
  $("calHint").textContent = !f
    ? "Tap your departure date"
    : ways === 2 && !t
      ? `Departing ${nice(f)}. Now tap your return date`
      : nice(f) + (t ? " to " + nice(t) : "");
  $("dates").textContent = f
    ? nice(f) +
      (ways === 2 ? (t ? " → " + nice(t) : " → add return") : " · one way")
    : "Choose your dates";
  document.querySelectorAll("#months button").forEach((b) => {
    const d = b.dataset.d;
    b.classList.toggle("sel", d === f || d === t);
    b.classList.toggle("mid", !!(f && t && d > f && d < t));
  });
}
function buildCal() {
  const box = $("months"),
    now = new Date(),
    today = iso(now);
  for (let m = 0; m < 12; m++) {
    const first = new Date(now.getFullYear(), now.getMonth() + m, 1),
      h = document.createElement("h3"),
      g = document.createElement("div");
    g.className = "grid";
    h.textContent = first.toLocaleDateString("en-GB", {
      month: "long",
      year: "numeric",
    });
    for (const w of "MTWTFSS") {
      const e = document.createElement("span");
      e.textContent = w;
      g.append(e);
    }
    for (let i = 0; i < (first.getDay() + 6) % 7; i++)
      g.append(document.createElement("i"));
    const n = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
    for (let day = 1; day <= n; day++) {
      const b = document.createElement("button"),
        d = iso(new Date(first.getFullYear(), first.getMonth(), day));
      b.type = "button";
      b.textContent = day;
      b.dataset.d = d;
      b.setAttribute("aria-label", nice(d));
      b.disabled = d < today;
      b.onclick = () => {
        const f = $("from").value;
        if (ways === 1 || !f || $("to").value || d < f) {
          $("from").value = d;
          $("to").value = "";
        } else $("to").value = d;
        paint();
      };
      g.append(b);
    }
    box.append(h, g);
  }
}
$("dates").onclick = () => {
  if (!$("months").children.length) buildCal();
  paint();
  $("cal").showModal();
};
[...$("trip").children].forEach(
  (b) =>
    (b.onclick = () => {
      ways = +b.dataset.v;
      if (ways === 1) $("to").value = "";
      paint();
    }),
);
$("calClear").onclick = () => {
  $("from").value = $("to").value = "";
  paint();
};
$("calDone").onclick = () => $("cal").close();
function pick(b) {
  [...$("bands").children].forEach((c) => c.classList.toggle("on", c === b));
}
[...$("bands").children].forEach(
  (b) =>
    (b.onclick = () => {
      [$("min").value, $("max").value] = b.dataset.r.split(",");
      pick(b);
    }),
);
$("min").oninput = $("max").oninput = () => pick(null);
function collect() {
  const lo = $("min").value,
    hi = $("max").value;
  if (lo && hi && +lo > +hi) {
    $("min").value = hi;
    $("max").value = lo;
  }
  const a = $("min").value,
    z = $("max").value;
  $("budget").value =
    a || z ? `${$("cur").value} ${a || 0} to ${z || "no upper limit"}` : "";
  $("when").value = [
    $("from").value && "depart " + $("from").value,
    $("to").value && "return " + $("to").value,
  ]
    .filter(Boolean)
    .join(", ");
}
$("scene").onclick = () => {
  hop();
  say("At your service!");
};
document.querySelectorAll(".chips:not(#bands) button").forEach(
  (b) =>
    (b.onclick = () => {
      $("message").value = b.textContent;
      say("An excellent choice.");
      hop();
    }),
);
function mark(n, total) {
  $("route").style.display = "flex";
  [...$("route").children].forEach((d, i) => {
    d.style.visibility = i < total ? "visible" : "hidden";
    d.className = i + 1 < n ? "done" : i + 1 === n ? "now" : "";
  });
}
function el(tag, text) {
  const e = document.createElement(tag);
  e.textContent = text;
  return e;
}
function more(o) {
  const m = document.createElement("details");
  m.className = "more";
  m.append(el("summary", "Details"));
  for (const [k, v] of Object.entries(o.details || {}))
    m.append(el("div", k[0].toUpperCase() + k.slice(1) + ": " + v));
  for (const c of o.checks || []) m.append(el("div", c));
  m.append(
    el(
      "div",
      "These details come from web pages, so confirm them, and anything missing, with the provider.",
    ),
  );
  return m;
}
const short = (o) => [o.price, o.flag].filter(Boolean).join(" · ");
function keeper(o) {
  const box = el("div", "");
  if (!o.url) return box;
  const b = el("button", "🔖 Save");
  b.type = "button";
  b.className = "save";
  b.onclick = async () => {
    b.disabled = true;
    const { title, price, url, why, details, checks } = o;
    const r = await fetch("api/saved", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title,
        price: short({ price, flag: o.flag }),
        url,
        why: why || "",
        details: details || {},
        checks: checks || [],
      }),
    }).catch(() => null);
    if (r && r.ok) {
      b.textContent = "Saved ✓";
      return;
    }
    b.disabled = false;
    if (r && r.status === 401) {
      const a = el("a", "Log in or register, then press Save again");
      a.href = "account";
      a.target = "_blank";
      box.querySelector("a")?.remove();
      box.append(a);
    } else b.textContent = "Could not save, try again";
  };
  box.append(b);
  return box;
}
function show(data, asked) {
  const out = $("out");
  out.textContent = "";
  const link = (u) => {
    if (!/^https:\/\//.test(u || "")) return null;
    const x = el("a", "View provider →");
    x.href = u;
    x.target = "_blank";
    x.rel = "noopener";
    return x;
  };
  const card = el("article", "");
  card.className = "card";
  card.append(el("h3", "Here's what I found"));
  if (asked) {
    const q = el(
      "small",
      "You asked: " +
        [asked.message, asked.when, asked.budget].filter(Boolean).join(" · "),
    );
    q.style.display = "block";
    card.append(q);
  }
  (data.top || []).slice(0, 3).forEach((o, i) => {
    const d = el("div", "");
    d.style.cssText =
      "margin:14px 0;padding-top:12px;border-top:1px solid #e5e0d3";
    const t = el("strong", `${i + 1}. ${o.title || ""}`);
    t.style.display = "block";
    d.append(t);
    if (o.price) d.append(el("div", short(o)));
    if (o.why) {
      const w = el("small", o.why);
      w.style.display = "block";
      d.append(w);
    }
    const l = link(o.url);
    if (l) d.append(l);
    d.append(keeper(o), more(o));
    card.append(d);
  });
  const rest = (data.others || []).slice(0, 5);
  if (rest.length) {
    card.append(el("h3", "Other options"));
    const u = el("ul", "");
    for (const o of rest) {
      const li = el(
          "li",
          [o.title, short(o)].filter(Boolean).join(" · ") + " ",
        ),
        l = link(o.url);
      if (l) li.append(l);
      li.append(keeper(o), more(o));
      u.append(li);
    }
    card.append(u);
  }
  if (!(data.top || []).length)
    card.append(
      el(
        "p",
        "Nothing I could stand behind. Try other dates or a wider budget.",
      ),
    );
  const n = el(
    "small",
    "Source excerpts and prices are not live quotes or independent verification. Check the option, dates, total and terms yourself.",
  );
  n.style.display = "block";
  card.append(n);
  if (data.note) {
    const x = el("small", data.note);
    x.style.display = "block";
    card.append(x);
  }
  out.append(card);
  suggestions(data, out);
}
function suggestions(data, out) {
  const list = (data.suggest || []).length
    ? data.suggest
    : [
        ["Somewhere to stay?", "hotels"],
        ["Somewhere good to eat?", "restaurants"],
        ["Bags to drop off?", "luggage storage near the airport"],
        ["A few hours to kill?", "hourly day-use hotels"],
        ["Need local cash?", "currency exchange near the airport"],
        ["Staying connected?", "travel eSIM"],
      ].map(([label, a]) => ({
        label,
        ask: `${a} for: ${$("message").value}`,
      }));
  const card = el("article", "");
  card.className = "card";
  card.append(el("h3", "While you're at it"));
  for (const s of list) {
    const d = el("div", "");
    d.className = "idea";
    d.append(el("strong", s.label));
    const b = el("button", "Ask him");
    b.type = "button";
    b.onclick = () => {
      $("message").value = s.ask;
      $("min").value = $("max").value = $("budget").value = "";
      [...$("bands").children].forEach((x) => x.classList.remove("on"));
      $("f").scrollIntoView({ behavior: "smooth" });
      $("status").textContent =
        "Ready when you are. Check the box below and press Send Passepartout.";
    };
    const a = el("a", "Quick look →");
    a.href = "https://www.google.com/search?q=" + encodeURIComponent(s.ask);
    a.target = "_blank";
    a.rel = "noopener";
    const row = el("div", "");
    row.append(b, a);
    d.append(row);
    card.append(d);
  }
  const n = el(
    "small",
    "Ask him uses one of your free searches. Quick look opens Google and is free.",
  );
  n.style.display = "block";
  card.append(n);
  out.append(card);
}
let stop,
  token = "",
  widget = null;
$("f").onsubmit = async (e) => {
  e.preventDefault();
  collect();
  $("go").disabled = true;
  $("out").textContent = "";
  $("status").textContent = "He is searching. This can take a minute or two.";
  $("scene").classList.add("busy");
  say("Setting off…");
  $("status").scrollIntoView({ behavior: "smooth", block: "center" });
  let secs = 0;
  const tick = setInterval(() => {
    secs += 1;
    if ($("go").disabled && !$("out").children.length)
      $("status").textContent =
        `He is searching. This usually takes a minute or two (${secs}s)`;
  }, 1000);
  try {
    const body = {
      message: $("message").value,
      budget: $("budget").value,
      when: $("when").value,
      detail: +$("detail").value,
      breadth: +$("breadth").value,
      acknowledge_external_processing: $("agree").checked,
    };
    const r = await fetch("api/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Turnstile": token },
      body: JSON.stringify(body),
    });
    if (r.status === 402) {
      const why = await r.json().catch(() => ({}));
      location.href =
        "join?why=" +
        (String(why.detail).startsWith("Today")
          ? "today"
          : String(why.detail).startsWith("That")
            ? "used"
            : "soon");
      return;
    }
    if (!r.ok) {
      const j = await r.json().catch(() => ({}));
      throw new Error(
        typeof j.detail === "string" ? j.detail : "Something went wrong.",
      );
    }
    const rd = r.body.getReader(),
      dec = new TextDecoder();
    let buf = "";
    const line = (t) => {
      const d = JSON.parse(t);
      if (d.error) $("status").textContent = d.error;
      else if (d.status) {
        mark(d.pass, 2);
        say(d.status);
      } else {
        clearInterval(tick);
        show(d.result, body);
        $("status").textContent = "";
        $("out").scrollIntoView({ behavior: "smooth" });
        say("Voilà!");
        hop();
      }
    };
    for (;;) {
      const { done, value } = await rd.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      const l = buf.split("\n");
      buf = l.pop();
      l.filter(Boolean).forEach(line);
    }
  } catch (x) {
    $("status").textContent = x.message;
  } finally {
    clearInterval(tick);
    $("go").disabled = false;
    $("scene").classList.remove("busy");
    if (widget !== null) {
      turnstile.reset(widget);
      token = "";
    }
  }
};
fetch("api/saved")
  .then((r) => (r.ok ? r.json() : null))
  .then((d) => {
    if (!d) return;
    const n = $("nav");
    n.textContent = "";
    const s = el("a", "Your saved places");
    s.href = "account";
    const o = el("a", "Log out");
    o.href = "#";
    o.onclick = async (e) => {
      e.preventDefault();
      await fetch("api/account/logout", { method: "POST" });
      location.reload();
    };
    n.append(s, " · ", o);
    if (d.name) {
      const w = el("p", `Welcome, ${d.name}`);
      w.style.cssText = "font-weight:600;color:var(--p)";
      document.querySelector("header h1").after(w);
      say(`Bonjour, ${d.name}! Where shall we go?`);
    }
  })
  .catch(() => {});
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
