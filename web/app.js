/* MileCheck UI. Consumes the /api/run event stream (SSE) and renders only what the stream contains.
   Rule: a value that is absent from the stream is shown as "not verified", never filled in. */
(function () {
  "use strict";

  var CHIPS = {
    VERIFIED:      { icon: "✔", color: "#166534", help: "Confirmed by a verification tool call in this run" },
    GROUNDED:      { icon: "⚓", color: "#1e40af", help: "Backed by a grounding source returned in this run" },
    ATHLETE_DATA:  { icon: "⌚︎", color: "#9a3412", help: "From the athlete's own Strava account" },
    SELF_REPORTED: { icon: "✎", color: "#6b21a8", help: "Typed in by the runner, not checked" },
    PAGE_DATA:     { icon: "▤", color: "#0f766e", help: "Read from the store's own product page" },
    HEURISTIC:     { icon: "≈", color: "#854d0e", help: "Rule of thumb, not a measurement" },
    UNVERIFIED:    { icon: "?",      color: "#334155", help: "Could not be verified" }
  };
  var BANNERS = {
    rate_capped: "Promo verification cap reached",
    rate_limited: "Rate limited",
    merchant_not_found: "Merchant not found",
    strava_unavailable: "Strava unavailable",
    price_unavailable: "Live price unavailable",
    stream_lost: "Connection lost"
  };
  var EVENT_TYPES = ["run_started", "need", "call", "budget", "merchants", "deal", "price", "verdict", "unverified", "banner", "done", "error", "outcome"];

  var S = fresh();
  var es = null;
  var pageParams = new URLSearchParams(location.search);

  function fresh() {
    return { phase: "idle", mode: null, runId: null, need: null, merchants: null, deal: null, price: null, verdict: null,
             unverified: null, calls: [], budget: null, banners: [], revealed: false, outcome: null };
  }

  // ---------- DOM helpers (textContent only; stream text is never treated as HTML) ----------
  function el(tag, attrs) {
    var n = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      var v = attrs[k];
      if (v === null || v === undefined || v === false) return;
      if (k === "style") n.style.cssText = v; else if (k === "text") n.textContent = v;
      else if (k.slice(0, 2) === "on") n.addEventListener(k.slice(2), v); else n.setAttribute(k, v === true ? "" : v);
    });
    for (var i = 2; i < arguments.length; i++) {
      var c = arguments[i];
      if (c === null || c === undefined || c === false) continue;
      n.appendChild(typeof c === "string" || typeof c === "number" ? document.createTextNode(String(c)) : c);
    }
    return n;
  }
  function body(id) { var b = document.querySelector("#" + id + " .body"); b.textContent = ""; return b; }
  function has(v) { return v !== null && v !== undefined && v !== ""; }
  function num(v) { return typeof v === "number" && isFinite(v) ? v : (typeof v === "string" && v.trim() !== "" && isFinite(Number(v)) ? Number(v) : null); }
  function pick(o) { if (!o) return undefined; for (var i = 1; i < arguments.length; i++) if (has(o[arguments[i]])) return o[arguments[i]]; return undefined; }
  function notVerified(what) { return el("span", { class: "nv" }, (what ? what + ": " : "") + "not verified"); }
  function fmtTime(v) { if (!has(v)) return null; var d = new Date(v); return isNaN(d) ? String(v) : d.toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", second: "2-digit" }); }
  function fmtDate(v) { if (!has(v)) return null; var d = new Date(/^\d{4}-\d{2}-\d{2}$/.test(v) ? v + "T12:00:00" : v); return isNaN(d) ? String(v) : d.toLocaleDateString([], { year: "numeric", month: "short", day: "numeric" }); }
  function fmtClock(v) { var d = has(v) ? new Date(v) : null; return d && !isNaN(d) ? d.toLocaleTimeString([], { hour12: false }) : (has(v) ? String(v).slice(0, 8) : "--:--:--"); }
  function money(p, cur) { var n = num(p); if (n === null) return null; try { return new Intl.NumberFormat("en-US", { style: "currency", currency: cur || "USD" }).format(n) + (cur ? "" : " (currency not stated)"); } catch (e) { return n.toFixed(2) + " " + cur; } }
  function safeUrl(u) { if (typeof u !== "string" || !u.trim()) return null; try { var x = new URL(u, location.href); return x.protocol === "https:" || x.protocol === "http:" ? x.href : null; } catch (e) { return null; } }

  /** Status chip: icon + text (never color alone). Click or hover shows source + as_of. */
  function chip(status, source, asOf) {
    var key = String(status || "UNVERIFIED").toUpperCase();
    var c = CHIPS[key] || CHIPS.UNVERIFIED;
    var detail = c.help + " · Source: " + (has(source) ? source : "not stated") + " · As of: " + (fmtTime(asOf) || "not stated");
    var wrap = el("span", { style: "display:inline-block" });
    var src = el("span", { class: "chip-src", hidden: true, text: detail });
    var b = el("button", { type: "button", class: "chip", style: "color:" + c.color + ";border-color:" + c.color, title: detail, "aria-expanded": "false",
      onclick: function () { src.hidden = !src.hidden; b.setAttribute("aria-expanded", String(!src.hidden)); } },
      el("span", { "aria-hidden": "true", text: c.icon }), CHIPS[key] ? key : "UNVERIFIED");
    wrap.appendChild(b); wrap.appendChild(src);
    return wrap;
  }
  function placeholder(b, idleText) {
    if (S.phase === "idle") b.appendChild(el("p", { class: "muted", style: "margin:0", text: idleText }));
    else if (S.phase === "running") { b.appendChild(el("div", { class: "skel", style: "width:60%" })); b.appendChild(el("div", { class: "skel", style: "width:85%" })); }
    else b.appendChild(el("p", { style: "margin:0" }, notVerified("This step returned nothing"), " ", chip("UNVERIFIED", "no event in this run", null)));
  }
  function line(label, valueNode, chipNode) {
    return el("div", { class: "row", style: "margin-top:8px" }, el("span", { style: "font-weight:700;min-width:11rem" }, label), valueNode, chipNode || null);
  }

  // ---------- Cards ----------
  function renderNeed() {
    var b = body("needCard"), n = S.need;
    if (!n) return placeholder(b, "Shoe and mileage appear here after you press Run MileCheck.");
    var status = pick(n, "status") || (n.source === "manual" ? "SELF_REPORTED" : n.source === "strava" ? "ATHLETE_DATA" : "UNVERIFIED");
    var srcName = n.source === "strava" ? "Strava gear" : n.source === "manual" ? "Typed in by the runner" : n.source;
    if (n.ok === false) {
      b.appendChild(el("p", { style: "margin:0;font-weight:700" }, "Could not read shoe mileage. ", notVerified()));
      if (has(n.error)) b.appendChild(el("p", { class: "muted", style: "margin:6px 0 0", text: String(n.error) }));
      b.appendChild(el("p", { style: "margin:6px 0 0", text: "Use “Enter shoe + miles manually” above to continue with self-reported numbers." }));
      return;
    }
    var name = pick(n, "shoe_name") || [n.brand, n.model].filter(has).join(" ");
    b.appendChild(el("div", { class: "row" }, has(name) ? el("span", { class: "big", text: name }) : notVerified("Shoe"), chip(status, srcName, n.as_of)));
    var miles = num(n.miles), lo = num(pick(n, "threshold_low_miles", "threshold_low")), hi = num(pick(n, "threshold_high_miles", "threshold_high", "threshold_miles"));
    b.appendChild(line("Miles on this pair", miles !== null ? el("span", { class: "big", text: Math.round(miles).toLocaleString() + " mi" }) : notVerified(), chip(miles !== null ? status : "UNVERIFIED", srcName, n.as_of)));
    if (miles !== null && hi !== null) {
      var max = Math.max(hi * 1.15, miles * 1.05), from = lo !== null ? lo : hi;
      var bar = el("div", { class: "bar", role: "img", "aria-label": Math.round(miles) + " miles; typical retirement range " + (lo !== null ? Math.round(lo) + " to " : "") + Math.round(hi) + " miles" },
        el("div", { class: "zone", style: "left:" + (from / max * 100) + "%;width:" + Math.max((hi - from) / max * 100, 1) + "%" }),
        el("div", { class: "fill", style: "width:" + Math.min(miles / max * 100, 100) + "%" }));
      b.appendChild(el("div", { style: "margin-top:10px" }, bar));
      b.appendChild(el("div", { class: "row", style: "margin-top:6px;font-size:.85rem" },
        el("span", { text: "Striped band = typical retirement range " + (lo !== null ? Math.round(lo) + "–" : "") + Math.round(hi) + " mi" }),
        chip(pick(n, "threshold_status") || "HEURISTIC", pick(n, "threshold_source") || "general running-shoe guidance", n.as_of)));
    } else if (miles !== null) {
      b.appendChild(el("p", { style: "margin:8px 0 0" }, notVerified("Retirement range")));
    }
    var mpw = num(n.miles_per_week_4w);
    b.appendChild(line("Miles / week (last 4 wk)", mpw !== null ? el("span", { style: "font-weight:800", text: mpw.toFixed(1) + " mi" }) : notVerified(), mpw !== null ? chip(status, srcName, n.as_of) : null));
    var pd = pick(n, "projected_date", "projected_retirement_date");
    b.appendChild(line("Projected retirement", has(pd) ? el("span", { style: "font-weight:800", text: fmtDate(pd) }) : notVerified(),
      has(pd) ? chip("HEURISTIC", "miles and weekly pace projected to the range", n.as_of) : null));
    var link = safeUrl(pick(n, "strava_url"));
    if (n.source === "strava") b.appendChild(el("p", { class: "muted", style: "margin:10px 0 0;font-size:.85rem" }, "Powered by Strava", link ? " · " : null, link ? el("a", { href: link, target: "_blank", rel: "noopener", style: "color:#c2410c;font-weight:800", text: "View on Strava" }) : null));
  }

  function renderMerchants() {
    var b = body("merchantsCard"), m = S.merchants;
    if (!m) return placeholder(b, "Merchants and their trust evidence appear here.");
    var list = Array.isArray(m) ? m : (m.merchants || m.items || []);
    if (!list.length) { b.appendChild(el("p", { style: "margin:0" }, notVerified("No merchant"))); return; }
    var ol = el("ol", { style: "list-style:none;margin:0;padding:0" });
    list.forEach(function (x, i) {
      var chips = el("span", { class: "row", style: "gap:6px" });
      var cs = x.chips || x.trust_chips || x.trust;
      if (Array.isArray(cs) && cs.length) cs.forEach(function (c) {
        chips.appendChild(el("span", { class: "row", style: "gap:4px" }, has(c.label) ? el("span", { style: "font-size:.85rem;font-weight:700", text: c.label }) : null, chip(c.status, c.source, c.as_of || x.as_of)));
      }); else chips.appendChild(chip(x.status || "UNVERIFIED", x.source, x.as_of));
      ol.appendChild(el("li", { style: "padding:8px 0;" + (i ? "border-top:1px solid #e2e8f0" : "") },
        el("div", { class: "row" }, el("span", { class: "big", style: "font-size:1.4rem", text: "#" + (has(x.rank) ? x.rank : i + 1) }),
          el("span", { style: "font-weight:800;font-size:1.15rem", text: pick(x, "name", "merchant_name", "domain") || "unnamed" }),
          has(x.domain) ? el("span", { class: "muted", text: x.domain }) : null),
        el("div", { style: "margin-top:4px" }, chips),
        has(x.note) ? el("div", { class: "muted", style: "font-size:.85rem;margin-top:2px", text: x.note }) : null));
    });
    b.appendChild(ol);
  }

  function renderCapsule(v) {
    if (!has(v)) return notVerified("Proof");
    if (typeof v !== "object") return el("p", { style: "margin:6px 0 0", text: String(v) });
    var dl = el("dl", { class: "kv" });
    Object.keys(v).forEach(function (k) {
      var val = v[k];
      if (!has(val)) return;
      dl.appendChild(el("dt", { text: k.replace(/_/g, " ") }));
      dl.appendChild(el("dd", { text: Array.isArray(val) ? val.map(function (y) { return typeof y === "object" ? JSON.stringify(y) : y; }).join("; ") : typeof val === "object" ? JSON.stringify(val) : String(val) }));
    });
    return dl;
  }

  function renderDeal() {
    var b = body("dealCard"), d = S.deal;
    if (!d) return placeholder(b, "A deal appears here only if a code or offer was verified in this run.");
    if (d.ok === false || d.found === false) {
      b.appendChild(el("p", { style: "margin:0;font-weight:700" }, "No verified deal for this merchant. ", chip("UNVERIFIED", d.source, d.as_of)));
      if (has(d.reason || d.error)) b.appendChild(el("p", { class: "muted", style: "margin:6px 0 0", text: String(d.reason || d.error) }));
      return;
    }
    var status = d.status || "UNVERIFIED", vAt = pick(d, "verified_at", "as_of"), src = d.source || "SimplyCodes";
    var rate = pick(d, "rate", "discount", "title");
    b.appendChild(el("div", { class: "row" }, has(rate) ? el("span", { class: "big", text: String(rate) }) : notVerified("Rate"), chip(status, src, vAt)));
    var who = pick(d, "merchant_name", "merchant_domain");
    if (has(who) || (has(d.title) && d.title !== rate)) b.appendChild(el("p", { style: "margin:6px 0 0;font-weight:700", text: [who, d.title !== rate ? d.title : null].filter(has).join(" · ") }));
    b.appendChild(el("p", { style: "margin:6px 0 0" }, has(vAt) ? "SimplyCodes – verified " + fmtTime(vAt) : notVerified("Verification date")));
    b.appendChild(el("div", { style: "margin-top:8px;border-left:4px solid #0f172a;padding-left:12px" }, el("div", { style: "font-weight:800", text: "Proof capsule" }), renderCapsule(pick(d, "proof_capsule", "proof"))));
    var url = safeUrl(d.reveal_url);
    var act = el("div", { class: "row", style: "margin-top:12px" });
    if (url) act.appendChild(el("a", { class: "btn", href: url, target: "_blank", rel: "noopener", style: "text-decoration:none;color:#0f172a",
      onclick: function () { S.revealed = true; setTimeout(renderDeal, 0); } }, "Reveal code at SimplyCodes ↗"));
    else act.appendChild(notVerified("Reveal link"));
    b.appendChild(act);
    if (S.revealed) {
      var o = el("div", { class: "row", style: "margin-top:10px" }, el("span", { style: "font-weight:700", text: "Did it work at checkout?" }));
      [["worked", "✔ It worked"], ["failed", "✘ It did not work"]].forEach(function (p) {
        o.appendChild(el("button", { type: "button", class: "btn", style: "padding:6px 12px", disabled: !!S.outcome, onclick: function () { reportOutcome(p[0]); } }, p[1]));
      });
      b.appendChild(o);
      if (S.outcome) b.appendChild(el("p", { style: "margin:6px 0 0;font-weight:700", text: S.outcome }));
    }
  }

  function renderPrice() {
    var b = body("priceCard"), p = S.price;
    if (!p) return placeholder(b, "The price is read from the store's own page at run time.");
    var m = p.ok === false ? null : money(p.price, p.currency);
    if (m === null) {
      b.appendChild(el("p", { style: "margin:0;font-weight:700" }, "The store page did not give us a price. ", notVerified("Price"), " ", chip("UNVERIFIED", p.merchant_domain, p.as_of)));
      if (has(p.error)) b.appendChild(el("p", { class: "muted", style: "margin:6px 0 0", text: String(p.error) }));
      return;
    }
    b.appendChild(el("div", { class: "row" }, el("span", { class: "big", text: m }), chip(p.status || "PAGE_DATA", (p.merchant_domain || "store page") + " JSON-LD", p.as_of)));
    b.appendChild(el("p", { style: "margin:6px 0 0" }, el("strong", { text: "As of " }), fmtTime(p.as_of) || "time not stated",
      has(p.merchant_domain) ? " · " + p.merchant_domain : "", " · Stock: ", has(p.availability) ? String(p.availability) : "not stated"));
    b.appendChild(el("p", { class: "muted", style: "margin:4px 0 0;font-size:.85rem", text: "List price on the page before any code. We do not compute savings we cannot verify." }));
  }

  function renderVerdict() {
    var card = document.getElementById("verdictCard"), b = body("verdictCard"), v = S.verdict;
    card.style.borderColor = "#cbd5e1"; card.style.background = "#fff"; document.getElementById("verdictPill").hidden = true;
    if (!v) return placeholder(b, "BUY NOW, WAIT, or UNVERIFIED, with the reasons.");
    var word = String(pick(v, "verdict", "decision") || "UNVERIFIED").toUpperCase().replace(/_/g, " ");
    var look = word === "BUY NOW" ? ["✔", "#166534", "#f0fdf4"] : word === "WAIT" ? ["❚❚", "#92400e", "#fffbeb"] : ["?", "#334155", "#f8fafc"];
    if (look[0] === "?") word = word === "UNVERIFIED" ? word : "UNVERIFIED (" + word + ")";
    card.style.borderColor = look[1]; card.style.background = look[2];
    b.appendChild(el("div", { class: "row" }, el("span", { class: "word", style: "color:" + look[1] }, el("span", { "aria-hidden": "true", text: look[0] + " " }), word)));
    if (has(v.headline)) b.appendChild(el("p", { style: "margin:8px 0 0;font-size:1.2rem;font-weight:700", text: v.headline }));
    function bullets(title, items) {
      b.appendChild(el("div", { style: "font-weight:800;margin-top:12px", text: title }));
      if (!Array.isArray(items) || !items.length) { b.appendChild(el("p", { style: "margin:4px 0 0" }, notVerified())); return; }
      var ul = el("ul", { class: "tight" });
      items.forEach(function (it) {
        var o = typeof it === "object" && it ? it : { text: it };
        ul.appendChild(el("li", null, String(pick(o, "text", "reason", "message") || ""), has(o.status) ? " " : null, has(o.status) ? chip(o.status, o.source, o.as_of) : null));
      });
      b.appendChild(ul);
    }
    var pill = document.getElementById("verdictPill"); pill.hidden = false; pill.textContent = look[0] + " " + word; pill.style.color = look[1]; pill.style.borderColor = look[1]; pill.style.background = look[2];
    bullets("Why", pick(v, "why", "reasons"));
    bullets("What would change this", pick(v, "what_would_change", "would_change"));
  }

  function renderBudget() {
    var b = body("budgetCard"), g = S.budget, promoCalls = S.calls.filter(function (c) { return c.counts_toward_promo_cap; }).length;
    function meter(label, used, limit) {
      var u = num(used), l = num(limit);
      b.appendChild(el("div", { class: "row", style: "justify-content:space-between;margin-top:6px" }, el("span", { style: "font-weight:700", text: label }),
        el("span", { style: "font-weight:900;font-size:1.2rem", text: (u !== null ? u : "?") + " / " + (l !== null ? l : "limit not reported") })));
      if (u !== null && l) b.appendChild(el("div", { class: "bar", style: "height:14px", role: "img", "aria-label": label + " " + u + " of " + l }, el("div", { class: "fill", style: "width:" + Math.min(u / l * 100, 100) + "%;background:" + (u >= l ? "#b91c1c" : "#0f172a") })));
    }
    if (S.phase === "idle") { b.appendChild(el("p", { class: "muted", style: "margin:0", text: "Tool calls used in this run, and how many count toward the promo cap." })); return; }
    meter("Tool calls this run", g ? pick(g, "calls_used", "used") : S.calls.length, g ? pick(g, "calls_limit", "limit") : null);
    meter("Counts toward promo cap", g && has(pick(g, "promo_used")) ? g.promo_used : promoCalls, g ? pick(g, "promo_cap", "promo_limit") : null);
  }

  function renderLog() {
    var log = document.getElementById("log"); log.textContent = "";
    if (!S.calls.length) { log.appendChild(el("div", { style: "color:#94a3b8", text: S.phase === "idle" ? "$ waiting for a run…" : "$ no tool calls yet…" })); return; }
    S.calls.forEach(function (c) {
      var st = String(pick(c, "status") || "?"), ok = /^(ok|200|success)$/i.test(st), pend = /^(pending|running|cached|replayed)$/i.test(st);
      log.appendChild(el("div", { class: "log-row" },
        el("span", { style: "color:#94a3b8", text: fmtClock(c.ts) }),
        el("span", null, el("span", { style: "color:#7dd3fc", text: (c.server || "?") + " " }), el("span", { style: "font-weight:700", text: c.tool || "?" }),
          c.counts_toward_promo_cap ? el("span", { style: "margin-left:8px;border:1px solid #fbbf24;color:#fbbf24;border-radius:4px;padding:0 5px;font-size:.7rem;font-weight:800", title: "This call counts toward the promo verification cap", text: "PROMO CAP" }) : null,
          el("span", { style: "display:block;color:" + (ok ? "#86efac" : pend ? "#fde68a" : "#fca5a5"), text: (ok ? "✔ " : pend ? "… " : "✘ ") + st + (has(c.note) ? " · " + c.note : "") })),
        el("span", { style: "text-align:right;color:#cbd5e1", text: num(c.latency_ms) !== null ? Math.round(num(c.latency_ms)) + " ms" : "" })));
    });
    log.scrollTop = log.scrollHeight;
  }

  function renderUnverified() {
    var b = body("unverifiedCard"), u = S.unverified;
    if (!u) {
      b.appendChild(el("p", { style: "margin:0", class: S.phase === "done" ? "" : "muted", text: S.phase === "idle" ? "After a run, everything we could not verify is listed here. It is never hidden." :
        S.phase === "running" ? "Collecting…" : "This run did not report an unverified list. Treat anything without a chip as not verified." }));
      return;
    }
    var items = Array.isArray(u) ? u : (u.items || []);
    if (!items.length) { b.appendChild(el("p", { style: "margin:0", text: "This run reported nothing unverified." })); return; }
    var ul = el("ul", { class: "tight" });
    items.forEach(function (it) {
      var o = typeof it === "object" && it ? it : { item: it };
      ul.appendChild(el("li", null, el("strong", { text: String(pick(o, "item", "what", "claim", "text") || "") }), has(pick(o, "reason", "why")) ? " – " + pick(o, "reason", "why") : "", " ", chip("UNVERIFIED", o.source, o.as_of)));
    });
    b.appendChild(ul);
  }

  function renderBanners() {
    var host = document.getElementById("banners"); host.textContent = "";
    S.banners.forEach(function (x) {
      host.appendChild(el("div", { class: "banner", role: "alert" }, el("span", { "aria-hidden": "true", text: "⚠ " }),
        (BANNERS[x.kind] || String(x.kind || "Notice").replace(/_/g, " ")) + (has(x.message) ? ": " + x.message : "")));
    });
  }

  function renderMode() {
    var m = S.mode ? String(S.mode).toUpperCase() : (pageParams.get("mock") === "1" ? "MOCK" : S.phase === "idle" ? "IDLE" : "MODE UNKNOWN");
    var look = { LIVE: ["● LIVE", "#166534", "#f0fdf4"], REPLAY: ["↻ REPLAY · recorded run", "#1e40af", "#eff6ff"], MOCK: ["⚑ MOCK · synthetic data", "#86198f", "#fdf4ff"] }[m] || [m, "#334155", "#fff"];
    var bdg = document.getElementById("modeBadge");
    bdg.textContent = look[0]; bdg.style.color = look[1]; bdg.style.borderColor = look[1]; bdg.style.background = look[2];
  }

  function render() {
    renderMode(); renderBanners(); renderNeed(); renderMerchants(); renderDeal(); renderPrice(); renderVerdict(); renderBudget(); renderLog(); renderUnverified();
    var btn = document.getElementById("runBtn"); btn.disabled = S.phase === "running"; btn.textContent = S.phase === "running" ? "Checking…" : S.phase === "done" ? "Run again" : "Run MileCheck";
  }

  // ---------- Stream ----------
  function handle(type, d) {
    switch (type) {
      case "run_started": S.mode = pick(d, "mode") || S.mode; S.runId = pick(d, "run_id"); if (d.budget) S.budget = d.budget; break;
      case "need": S.need = d; break;
      case "call": S.calls.push(d); break;
      case "budget": S.budget = d; break;
      case "merchants": S.merchants = d; break;
      case "deal": S.deal = d; break;
      case "price": S.price = d; break;
      case "verdict": S.verdict = d; break;
      case "unverified": S.unverified = d; break;
      case "outcome": S.outcome = pick(d, "message") || "Outcome recorded."; break;
      case "banner":
        S.banners.push(d);
        if (d.kind === "strava_unavailable") openManual(true);
        break;
      case "error": S.banners.push({ kind: pick(d, "kind") || "error", message: pick(d, "message", "error") || "The run failed." }); finish(); return;
      case "done": finish(); return;
      default: return; // unknown event types are ignored, never rendered
    }
    render();
    if (type === "verdict") document.getElementById("verdictCard").scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
  }
  function finish() { if (es) { es.close(); es = null; } S.phase = "done"; render(); }
  function onEvent(e) {
    var d; try { d = JSON.parse(e.data); } catch (err) { return; }
    var type = e.type && e.type !== "message" ? e.type : pick(d, "type", "event");
    var payload = d && typeof d.data === "object" && d.data ? d.data : d && typeof d.payload === "object" && d.payload ? d.payload : d;
    handle(type, payload || {});
  }

  function run(ev) {
    if (ev) ev.preventDefault();
    if (es) es.close();
    var keepMode = S.mode; S = fresh(); S.phase = "running"; S.mode = null; void keepMode;
    var q = new URLSearchParams();
    q.set("product_url", document.getElementById("productUrl").value.trim());
    var shoe = document.getElementById("manualShoe").value.trim(), miles = document.getElementById("manualMiles").value.trim();
    var manual = !document.getElementById("manualForm").hidden && shoe && miles !== "";
    q.set("source", manual ? "manual" : "strava");
    if (manual) { q.set("shoe", shoe); q.set("miles", miles); }
    ["mock", "replay", "scenario", "speed"].forEach(function (k) { if (pageParams.has(k)) q.set(k, pageParams.get(k)); });
    render();
    es = new EventSource("/api/run?" + q.toString());
    es.onmessage = onEvent;
    EVENT_TYPES.forEach(function (t) { es.addEventListener(t, onEvent); });
    es.onerror = function () {
      if (S.phase !== "running") return;
      S.banners.push({ kind: "stream_lost", message: "the server stopped sending. Anything missing below was not verified." });
      finish();
    };
  }

  function reportOutcome(outcome) {
    var d = S.deal || {};
    S.outcome = "Reporting…"; renderDeal();
    fetch("/api/outcome" + (pageParams.get("mock") === "1" ? "?mock=1" : ""), { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ run_id: S.runId, merchant_domain: d.merchant_domain, code_id: pick(d, "code_id", "id"), outcome: outcome }) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (x) { S.outcome = x.ok ? (pick(x.j, "message") || "Outcome reported.") : "Outcome was NOT reported: " + (pick(x.j, "message", "detail") || "server error"); renderDeal(); })
      .catch(function () { S.outcome = "Outcome was NOT reported: could not reach the server."; renderDeal(); });
  }

  function openManual(open) {
    var f = document.getElementById("manualForm"), t = document.getElementById("manualToggle");
    f.hidden = !open; t.setAttribute("aria-expanded", String(open));
    t.textContent = open ? "Use Strava instead" : "Enter shoe + miles manually";
  }

  function loadHero() {
    function apply(h) {
      if (!h || !Array.isArray(h.retailers)) return;
      var dl = document.getElementById("heroUrls"), input = document.getElementById("productUrl");
      h.retailers.forEach(function (r) { dl.appendChild(el("option", { value: r.product_url, label: r.name })); });
      if (!input.value && h.retailers[0]) input.value = h.retailers[0].product_url;
      document.getElementById("heroLine").textContent = "Demo shoe: " + h.shoe_model + " · " + h.retailers.map(function (r) { return r.name; }).join(", ");
    }
    fetch("/api/hero").then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(apply)
      .catch(function () { fetch("hero.json").then(function (r) { return r.ok ? r.json() : null; }).then(apply).catch(function () {}); });
  }

  document.getElementById("runForm").addEventListener("submit", run);
  document.getElementById("manualToggle").addEventListener("click", function () { openManual(document.getElementById("manualForm").hidden); });
  loadHero();
  render();
  if (pageParams.get("autorun") === "1") run();
  window.MileCheck = { handle: handle, state: function () { return S; } }; // for tests and the console
})();
