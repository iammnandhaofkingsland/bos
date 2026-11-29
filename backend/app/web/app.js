/* BOS web console. No build step, no third-party code: it must run on a venue laptop with patchy Wi-Fi.
   Voice in: browser speech recognition (continuous, waits for the pause you choose), or Wispr Flow dictating
   into the command bar. Voice out: a voice for the reply's own language on this device, else BOS's cloud
   voice, never another language's voice. Every screen follows the kind of business that is open. */
"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/* ---------------- storage (wrapped: some browsers throw in private mode) ---------------- */
const store = {
  get(k, d = null) { try { const v = localStorage.getItem("bos." + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem("bos." + k, JSON.stringify(v)); } catch {} },
  del(k) { try { localStorage.removeItem("bos." + k); } catch {} },
};

const S = {
  token: store.get("token"), refresh: store.get("refresh"), user: null, businesses: [], bizId: store.get("biz"),
  lang: store.get("lang", "en"), speak: store.get("speak", true), pause: store.get("pause", "normal"), voiceSrc: store.get("voiceSrc", "auto"),
  tab: "home", convo: [], dash: null, ops: null, meta: null, i18n: {}, wispr: false, lastLen: 0, phone: "",
  insightDays: 30, stockFilter: "all", indSeg: 0, ob: {}, kpis: null, inv: null,
};
const BCP = { en: "en-IN", hi: "hi-IN", kn: "kn-IN", ta: "ta-IN", te: "te-IN", ml: "ml-IN", mr: "mr-IN", bn: "bn-IN" };
const NATIVE = { en: "English", hi: "हिन्दी", kn: "ಕನ್ನಡ", ta: "தமிழ்", te: "తెలుగు", ml: "മലയാളം", mr: "मराठी", bn: "বাংলা" };
const SHORT = { en: "EN", hi: "हि", kn: "ಕ", ta: "த", te: "తె", ml: "മ", mr: "म", bn: "বা" };
/* how long BOS waits after you stop talking before it sends (Settings → pause) */
const PAUSE_MS = { short: 1500, normal: 2600, long: 4200, manual: Infinity };

function t(key, p = {}) {
  const s = (S.i18n[S.lang] && S.i18n[S.lang][key]) || (S.i18n.en && S.i18n.en[key]) || key;
  return s.replace(/\{(\w+)\}/g, (_, k) => (p[k] ?? ""));
}
const tl = (lang, key, p = {}) => ((S.i18n[lang] && S.i18n[lang][key]) || t(key, p)).replace(/\{(\w+)\}/g, (_, k) => (p[k] ?? ""));
const inr = (n) => {
  if (n == null || isNaN(n)) return "0";
  const neg = n < 0, cents = Math.round(Math.abs(n) * 100) % 100; n = Math.floor(Math.round(Math.abs(n) * 100) / 100);
  let s = String(n);
  if (s.length > 3) { const last = s.slice(-3); let head = s.slice(0, -3); const parts = []; while (head.length > 2) { parts.unshift(head.slice(-2)); head = head.slice(0, -2); } if (head) parts.unshift(head); s = parts.join(",") + "," + last; }
  return (neg ? "−" : "") + s + (cents ? "." + String(cents).padStart(2, "0") : "");
};
const short = (n) => { const a = Math.abs(n); return a >= 1e7 ? (n / 1e7).toFixed(1) + "Cr" : a >= 1e5 ? (n / 1e5).toFixed(1) + "L" : a >= 1e3 ? (n / 1e3).toFixed(a >= 1e4 ? 0 : 1) + "k" : String(Math.round(n)); };
const qty = (q) => (q == null ? "" : Number.isInteger(+q) ? String(+q) : (+q).toFixed(2).replace(/0+$/, "").replace(/\.$/, ""));
const money = (n) => (n < 0 ? `−₹${inr(-n)}` : `₹${inr(n)}`);
const time = (iso) => { try { return new Date(iso).toLocaleTimeString(BCP[S.lang], { hour: "numeric", minute: "2-digit" }); } catch { return ""; } };
const day = (iso) => { try { return new Date(iso).toLocaleDateString(BCP[S.lang], { day: "numeric", month: "short" }); } catch { return ""; } };

/* ---------------- motion helpers ---------------- */
const RM = matchMedia("(prefers-reduced-motion: reduce)").matches;
const wait = (ms) => new Promise((r) => setTimeout(r, RM ? 0 : ms));
function stagger(el, cls = "stagger", max = 14) {
  if (!el) return;
  [...el.children].forEach((c, i) => c.style.setProperty("--i", Math.min(i, max)));
  el.classList.remove(cls); void el.offsetWidth; el.classList.add(cls);
}
const FMT = { inr: (v) => "₹" + inr(v), money: (v) => money(v), short: (v) => "₹" + short(v), int: (v) => String(Math.round(v)), pct: (v) => Math.round(v) + "%" };
function countTo(el, to, fmt = "inr", from = 0, ms = 900) {
  const f = FMT[fmt] || FMT.inr;
  if (RM || !isFinite(to) || from === to || document.hidden) { el.textContent = f(to); return; }
  const t0 = performance.now(), run = (el.__count = {});
  const step = (now) => {
    if (el.__count !== run) return;
    const p = Math.min(1, (now - t0) / ms), e = 1 - Math.pow(1 - p, 4); el.textContent = f(p < 1 ? Math.round(from + (to - from) * e) : to);
    if (p < 1) requestAnimationFrame(step);
  };
  el.textContent = f(from); requestAnimationFrame(step);
  // browsers pause animation frames in background tabs, embedded previews and power saving: the real figure
  // must still land, so it is always written at the end
  setTimeout(() => { if (el.__count === run) { el.__count = null; el.textContent = f(to); } }, ms + 120);
}
/* figures animate only when they change: a screen reopened with the same totals shows them at once */
const SHOWN = new Map();
function enter(view) {
  stagger(view);
  $$("[data-count]", view).forEach((el, i) => {
    const key = (view.id || "") + ":" + i + ":" + (el.dataset.fmt || "inr"), to = +el.dataset.count;
    const from = SHOWN.has(key) ? SHOWN.get(key) : 0; SHOWN.set(key, to);
    countTo(el, to, el.dataset.fmt || "inr", from);
  });
  $$(".bar i", view).forEach((b, i) => b.style.setProperty("--i", Math.min(i, 16)));
}
/* a screen that could not load says so and offers to try again, instead of shimmering forever */
function failView(v, again) {
  if (!v || (v.innerHTML && !v.querySelector(".skel"))) return;     // keep what is already on screen
  v.innerHTML = `<div class="loadfail"><span class="ic">${icon("alert", 2)}</span><b>${esc(t("load_failed"))}</b>
    <small>${esc(t("error_network"))}</small><button class="btn lime sm">${esc(t("retry"))}</button></div>`;
  $("button", v).onclick = () => { v.innerHTML = skeleton(); again(); };
}
const skeleton = (kind) => kind === "home"
  ? `<div class="skel s"></div><div class="skel h"></div><div class="skel-grid"><div class="skel"></div><div class="skel"></div><div class="skel"></div><div class="skel"></div></div>`
  : `<div class="skel" style="height:48px;border-radius:999px"></div><div class="skel"></div><div class="skel"></div><div class="skel"></div><div class="skel"></div>`;

/* ---------------- icons ---------------- */
const P = {
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
  send: '<path d="M5 12h13M13 6l6 6-6 6"/>',
  home: '<path d="M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-4v-6h-6v6H5a1 1 0 0 1-1-1z"/>',
  talk: '<path d="M4 5h16v11H9l-5 4z"/><path d="M8 10h8M8 13h5"/>',
  stock: '<path d="m3 7 9-4 9 4-9 4-9-4z"/><path d="M3 7v10l9 4 9-4V7M12 11v10"/>',
  dues: '<path d="M6 3h12v18H6z"/><path d="M9 3v18M12 8h4M12 12h4"/>',
  chart: '<path d="M4 20V11M10 20V5M16 20v-6M2 20h20"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/>',
  speaker: '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16.5 8.5a5 5 0 0 1 0 7"/>',
  check: '<path d="m5 12 4.5 4.5L19 7"/>',
  wa: '<path d="M4 20l1.3-4A8 8 0 1 1 8 19z"/><path d="M9 9.5c.5 2 2.5 4 4.5 4.5l1.2-1.2 1.8.8-.5 1.6c-3.5.3-7.4-3.6-7-7l1.6-.5.8 1.8z"/>',
  kirana: '<path d="M3 10h18l-2-6H5zM5 10v10h14V10"/><path d="M10 20v-5h4v5"/>',
  construction: '<path d="M3 20h18M5 20v-6h6v6M13 20V9h6v11M5 14l3-4 3 4"/>',
  wholesale: '<path d="M2 7h12v10H2zM14 10h4l3 3v4h-7"/><circle cx="6" cy="18" r="2"/><circle cx="17" cy="18" r="2"/>',
  manufacturing: '<path d="M3 20V10l5 3V10l5 3V6h3l1 14z"/><path d="M3 20h18"/>',
  logistics: '<path d="M1 6h13v10H1zM14 9h5l3 3v4h-8"/><circle cx="5" cy="17.5" r="2"/><circle cx="18" cy="17.5" r="2"/>',
  medical: '<rect x="4" y="9" width="16" height="7" rx="3.5" transform="rotate(-35 12 12.5)"/><path d="m9.3 7.2 4.4 7.6"/>',
  textile: '<path d="M8 3 4 6v4l3-1v12h10V9l3 1V6l-4-3c0 2-1.8 3-4 3S8 5 8 3z"/>',
  retail: '<path d="M5 8h14l-1 13H6zM9 8V6a3 3 0 0 1 6 0v2"/>',
  services: '<path d="M14.5 6.5a4 4 0 0 0-5 5L3 18l3 3 6.5-6.5a4 4 0 0 0 5-5l-2.5 2.5-2.5-.5-.5-2.5z"/>',
  undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
  rupee: '<path d="M7 5h10M7 9h10M13 5c3 0 4 2 4 4s-1.5 4-5 4H8l7 6"/>',
  wallet: '<path d="M4 7h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a1 1 0 0 1-1-1z"/><path d="M4 7l11-3v3M16 13h2"/>',
  receipt: '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/>',
  ask: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7M12 17h.01"/>',
  alert: '<path d="M12 4 2.8 20h18.4z"/><path d="M12 10v4M12 17h.01"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5h.01"/>',
  shield: '<path d="M12 3 5 6v6c0 4 3 7 7 9 4-2 7-5 7-9V6z"/><path d="m9 12 2 2 4-4"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  brain: '<path d="M9 4a3 3 0 0 0-3 3 3 3 0 0 0-2 5 3 3 0 0 0 2 5 3 3 0 0 0 6 1V5a3 3 0 0 0-3-1z"/><path d="M15 4a3 3 0 0 1 3 3 3 3 0 0 1 2 5 3 3 0 0 1-2 5 3 3 0 0 1-6 1"/>',
  sparkle: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
  arrow: '<path d="M7 17 17 7M9 7h8v8"/>',
  back: '<path d="M15 18l-6-6 6-6"/>',
  plusbox: '<path d="m3 7 9-4 9 4-9 4-9-4z"/><path d="M3 7v10l9 4M12 11v4M19 15v6M16 18h6"/>',
  order: '<path d="M7 4h10l2 3v13H5V7z"/><path d="M5 7h14M9 11h6M9 15h4"/>',
  factory: '<path d="M3 20V10l5 3V10l5 3V6h3l1 14z"/><path d="M3 20h18"/>',
  used: '<path d="M4 7h16M6 7l1 13h10l1-13M9 7V4h6v3"/><path d="M10 11v5M14 11v5"/>',
  truck: '<path d="M1 6h13v10H1zM14 9h5l3 3v4h-8"/><circle cx="5" cy="17.5" r="2"/><circle cx="18" cy="17.5" r="2"/>',
  fuel: '<path d="M4 21V5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v16M3 21h12M6 9h6"/><path d="M14 8h2l3 3v6a1.5 1.5 0 0 1-3 0v-3h-2"/>',
  wrench: '<path d="M14.5 6.5a4 4 0 0 0-5 5L3 18l3 3 6.5-6.5a4 4 0 0 0 5-5l-2.5 2.5-2.5-.5-.5-2.5z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13 7 4 4"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
  merge: '<path d="M6 3v6a6 6 0 0 0 6 6h6M6 21v-6M15 12l3 3-3 3"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.5 3 14.5 0 18M12 3c-3 3.5-3 14.5 0 18"/>',
  qr: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><path d="M14 14h3v3h-3zM20 14v.01M14 20.5h.01M17.5 20.5H21V17"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  chev: '<path d="m6 15 6-6 6 6"/>',
  bank: '<path d="M3 10 12 4l9 6"/><path d="M5 10v8M9.5 10v8M14.5 10v8M19 10v8M3 20h18"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>',
  phone: '<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18.5h2"/>',
  pause: '<rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/>',
};
const icon = (n, sw = 1.9) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[n] || ""}</svg>`;

/* ---------------- each kind of business gets its own app ----------------
   tab: the fourth tab (what this business tracks most); qa: the four things to say from Home,
   each pointing at one of the business's own example sentences (ex: index) or a built one. */
const STOCK_QA = [{ k: "qa_sale", ic: "rupee", ex: 0 }, { k: "qa_payment", ic: "wallet", ex: 1 }, { k: "qa_stock_in", ic: "plusbox", stockIn: true }, { k: "qa_ask", ic: "ask", ex: 2 }];
const IND = {
  kirana:        { tab: "stock", label: "tab_stock", ic: "stock", qa: STOCK_QA },
  retail:        { tab: "stock", label: "tab_stock", ic: "stock", qa: STOCK_QA },
  construction:  { tab: "stock", label: "tab_materials", ic: "construction", qa: STOCK_QA },
  medical:       { tab: "stock", label: "tab_medicines", ic: "medical", qa: STOCK_QA, expiry: true },
  wholesale:     { tab: "orders", label: "tab_orders", ic: "order", qa: [{ k: "qa_order", ic: "order", ex: 0 }, { k: "qa_payment", ic: "wallet", ex: 1 }, { k: "qa_stock_in", ic: "plusbox", stockIn: true }, { k: "qa_ask", ic: "ask", ex: 2 }] },
  manufacturing: { tab: "production", label: "tab_production", ic: "factory", qa: [{ k: "qa_production", ic: "factory", ex: 0 }, { k: "qa_used", ic: "used", ex: 1 }, { k: "qa_payment", ic: "wallet", key: "ex_payment" }, { k: "qa_ask", ic: "ask", ex: 2 }] },
  textile:       { tab: "production", label: "tab_production", ic: "textile", qa: [{ k: "qa_production", ic: "factory", ex: 0 }, { k: "qa_sale", ic: "rupee", ex: 1 }, { k: "qa_payment", ic: "wallet", key: "ex_payment" }, { k: "qa_ask", ic: "ask", ex: 2 }] },
  logistics:     { tab: "fleet", label: "tab_fleet", ic: "truck", qa: [{ k: "qa_trip", ic: "truck", ex: 0 }, { k: "qa_diesel", ic: "fuel", ex: 1 }, { k: "qa_payment", ic: "wallet", key: "ex_payment" }, { k: "qa_ask", ic: "ask", ex: 2 }] },
  services:      { tab: "jobs", label: "tab_jobs", ic: "wrench", qa: [{ k: "qa_job", ic: "wrench", ex: 0 }, { k: "qa_payment", ic: "wallet", key: "ex_payment" }, { k: "qa_expense", ic: "receipt", key: "ex_expense" }, { k: "qa_ask", ic: "ask", ex: 2 }] },
};
const prof = () => IND[biz()?.type] || IND.kirana;
function biz() { return S.businesses.find((b) => b.id === S.bizId) || S.businesses[0]; }

/* ---------------- api ---------------- */
/* several screens ask at once when a session expires: they must share ONE refresh (each refresh revokes the
   previous token, so parallel refreshes would sign the owner out) */
let refreshing = null;
function refreshOnce() {
  if (!refreshing) {
    refreshing = (async () => {
      let rr;
      try { rr = await fetch("/v1/auth/refresh", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: S.refresh }) }); }
      catch { return "network"; }
      if (!rr.ok) return rr.status === 401 ? "signout" : "network";
      const j = await rr.json(); S.token = j.access_token; S.refresh = j.refresh_token; store.set("token", S.token); store.set("refresh", S.refresh);
      return "ok";
    })().finally(() => setTimeout(() => (refreshing = null), 0));
  }
  return refreshing;
}
async function api(path, opt = {}) {
  const h = { ...(opt.form ? {} : { "Content-Type": "application/json" }) };
  if (S.token) h.Authorization = "Bearer " + S.token;
  if (S.bizId && !opt.noBiz) h["X-Business-Id"] = S.bizId;
  let r;
  try {
    r = await fetch(path, { method: opt.method || (opt.body || opt.form ? "POST" : "GET"), headers: h, body: opt.form || (opt.body ? JSON.stringify(opt.body) : undefined) });
  } catch { if (!opt.quiet) toast(t("error_network")); throw new Error("network"); }
  if (r.status === 401 && S.refresh && !opt.retried) {
    const how = await refreshOnce();
    if (how === "ok") return api(path, { ...opt, retried: true });
    if (how === "network") { if (!opt.quiet) toast(t("error_network")); throw new Error("network"); }
    signOut(); throw new Error("auth");
  }
  const ct = r.headers.get("content-type") || "";
  const data = ct.includes("json") ? await r.json() : await r.blob();
  if (!r.ok) { const msg = (data && data.detail) || r.statusText; throw Object.assign(new Error(typeof msg === "string" ? msg : JSON.stringify(msg)), { status: r.status }); }
  return data;
}
// Older browsers without overflow: clip can still scroll the frame when a field takes focus; undo that at once.
$("#phone")?.addEventListener("scroll", (e) => { if (e.target.scrollTop) e.target.scrollTop = 0; });
function toast(msg, ms = 2800) {
  const el = $("#toast"); el.textContent = msg; el.classList.remove("on"); void el.offsetWidth; el.classList.add("on");
  clearTimeout(toast._t); toast._t = setTimeout(() => el.classList.remove("on"), ms);
}

/* ---------------- boot ---------------- */
function hideSplash() {
  const sp = $("#splash"); if (!sp || sp.classList.contains("out")) return;
  sp.classList.add("out"); setTimeout(() => sp.classList.add("gone"), RM ? 0 : 750);
}
async function boot() {
  const minSplash = wait(1000);
  let i18n, meta;
  try { [i18n, meta] = await Promise.all([fetch("i18n.json").then((r) => r.json()), fetch("/v1/meta").then((r) => r.json()).catch(() => null)]); }
  catch { await minSplash; hideSplash(); return bootFailed(); }
  await minSplash; hideSplash();
  S.i18n = i18n; S.meta = meta;
  document.documentElement.lang = S.lang;
  voicesReady();
  if (S.token) {
    try { const me = await api("/v1/me", { noBiz: true, quiet: true }); S.user = me.user; S.businesses = me.businesses; }
    catch (e) { return e.message === "network" ? bootFailed() : showOnboarding("lang"); }   // offline is not "signed out"
    if (!S.businesses.length) return showOnboarding("setup");
    if (!S.businesses.find((b) => b.id === S.bizId)) S.bizId = S.businesses[0].id;
    return showApp();
  }
  showOnboarding(store.get("lang") ? "start" : "lang");
}

/* the server could not be reached at start: say so plainly and try again (strings may not be loaded yet) */
function bootFailed() {
  const ob = $("#ob"); $("#app").hidden = true; ob.hidden = false;
  const msg = S.i18n?.en ? t("error_network") : "Can't reach BOS. Check your internet and try again.";
  const again = S.i18n?.en ? t("retry") : "Try again";
  ob.innerHTML = `<div class="spacer"></div><div class="loadfail big"><span class="ic">${icon("alert", 2)}</span><b>bos</b><small>${esc(msg)}</small>
    <button class="btn lime" id="bootAgain">${esc(again)}</button></div><div class="spacer"></div>`;
  $("#bootAgain").onclick = () => { ob.innerHTML = ""; boot().catch(bootFailed); };
}

/* ================================================================ onboarding
   Screen 1 language → screen 2 how to start:
     · Start my business: any live mobile number → code → name, business, type, how to start → an empty or
       starter app with a "Get started" checklist. A real account, kept between visits.
     · Explore the demo: a private guest account with nine sample businesses (no number, nothing shared).
     · I already use BOS: number → code → your businesses.
     · Shared demo numbers (demo servers only): the fixed rehearse/present/judge accounts. */
const OB_STEPS = { new: ["lang", "start", "phone", "otp", "setup"], signin: ["lang", "start", "phone", "otp"], demo: ["lang", "start", "guest"] };
const validPhone = (p) => /^[6-9]\d{9}$/.test(p);
function showOnboarding(step, opts = {}) {
  $("#app").hidden = true;
  const ob = $("#ob"); ob.hidden = false; S.ob.step = step;
  if (opts.path) S.ob.path = opts.path;
  const order = OB_STEPS[S.ob.path || "new"], at = Math.max(1, order.indexOf(step) + 1);
  const dir = at >= (S.ob.at || 0) ? "go-fwd" : "go-back", quiet = S.ob.quiet; S.ob.at = at; S.ob.quiet = false;
  clearInterval(S.ob.timer);
  const brand = `<div class="brand"><div class="mark">b</div><b>bos</b></div>${step === "setup" && S.token && S.businesses.length ? "" : `<div class="dots">${order.map((_, i) => `<i class="${i < at ? "on" : ""}"></i>`).join("")}</div>`}`;
  const stepLine = order.includes(step) ? `<div class="step">${esc(t("step_of", { n: at, total: order.length }))}</div>` : "";
  const back = (to, label) => `<button class="linkbtn" style="margin:14px auto 0" id="obBack">${icon("back")} ${esc(label)}</button>`;
  if (step === "lang") {
    ob.innerHTML = `${brand}${stepLine}<h1>${esc(t("tagline"))}</h1><p class="lead">${esc(t("choose_language"))}</p>
      <div class="langs">${Object.keys(NATIVE).map((l) => `<button data-l="${l}" class="${l === S.lang ? "on" : ""}" aria-pressed="${l === S.lang}"><b>${NATIVE[l]}</b><span>${esc(S.i18n[l]?.tagline || "")}</span></button>`).join("")}</div>
      <div class="spacer"></div><button class="btn lime wide" id="obNext">${esc(t("continue"))}</button>`;
    $$(".langs button", ob).forEach((b) => (b.onclick = () => { setLang(b.dataset.l); S.ob.quiet = true; showOnboarding("lang"); $(`.langs [data-l="${b.dataset.l}"]`)?.focus(); }));
    $("#obNext").onclick = () => showOnboarding("start");
  } else if (step === "start") {
    const demo = S.meta?.demo_mode;
    const card = (id, cls, ic, title, hint) => `<button class="pathcard ${cls}" id="${id}"><span class="ic">${icon(ic, 2)}</span><span><b>${esc(t(title))}</b><small>${esc(t(hint))}</small></span><span class="chev"></span></button>`;
    ob.innerHTML = `${brand}${stepLine}<h1>${esc(t("start_title"))}</h1><p class="lead">${esc(t("tagline"))}</p>
      <div class="paths">${card("pNew", "lime", "kirana", "start_new", "start_new_hint")}
        ${demo ? card("pDemo", "lav", "sparkle", "start_demo", "start_demo_hint") : ""}
        ${card("pIn", "dark", "shield", "start_signin", "start_signin_hint")}
        ${demo ? card("pShared", "dark", "talk", "start_rehearse", "start_rehearse_hint") : ""}</div>
      <div class="spacer"></div>${back("lang", t("language"))}`;
    $("#pNew").onclick = () => showOnboarding("phone", { path: "new" });
    $("#pIn").onclick = () => showOnboarding("phone", { path: "signin" });
    if ($("#pDemo")) $("#pDemo").onclick = () => startGuest();
    if ($("#pShared")) $("#pShared").onclick = () => { S.phone = "9999900001"; showOnboarding("phone", { path: "signin" }); };
    $("#obBack").onclick = () => showOnboarding("lang");
  } else if (step === "phone") {
    ob.innerHTML = `${brand}${stepLine}<h1>${esc(t("phone_title"))}</h1><p class="lead">${esc(t("phone_hint"))}</p>
      <label class="field"><span class="sr">${esc(t("mobile_label"))}</span><div class="phonebox"><div class="cc">+91</div><input id="phoneNum" inputmode="numeric" autocomplete="tel-national" maxlength="14" placeholder="98450 12345" value="${esc(S.phone)}"></div></label>
      <div class="err" id="err"></div>${S.meta?.sign_in?.code_on_screen ? `<p class="note">${esc(t("otp_test_mode"))}</p>` : ""}<div class="spacer"></div>
      <button class="btn lime wide" id="obNext">${esc(t("send_code"))}</button>${back("start", t("back"))}`;
    const inp = $("#phoneNum"); inp.focus();
    const go_ = async () => {
      S.phone = inp.value.replace(/\D/g, "").replace(/^(91|0)(?=\d{10}$)/, "").slice(-10);
      if (!validPhone(S.phone) && !(S.meta?.demo_mode && /^99999\d{5}$/.test(S.phone))) { $("#err").textContent = t("phone_invalid"); return; }
      const b = $("#obNext"); b.disabled = true; b.innerHTML = `<span class="spinner"></span>`;
      try { const r = await api("/v1/auth/otp/request", { body: { phone: S.phone }, noBiz: true }); S.ob.otp = r; showOnboarding("otp"); }
      catch (e) { $("#err").textContent = e.message; b.disabled = false; b.textContent = t("send_code"); }
    };
    $("#obNext").onclick = go_; inp.onkeydown = (e) => e.key === "Enter" && go_();
    $("#obBack").onclick = () => showOnboarding("start");
  } else if (step === "otp") {
    const r = S.ob.otp || {};
    ob.innerHTML = `${brand}${stepLine}<h1>${esc(t("otp_title"))}</h1><p class="lead">${esc(t("otp_sent_to", { phone: "+91 " + S.phone.replace(/(\d{5})(\d{5})/, "$1 $2") }))}</p>
      <div class="otp">${[0, 1, 2, 3, 4, 5].map((i) => `<input inputmode="numeric" maxlength="1" ${i ? "" : 'autocomplete="one-time-code"'} aria-label="${esc(t("digit_n", { n: i + 1 }))}">`).join("")}</div>
      <div class="err" id="err"></div>
      ${r.dev_otp ? `<button class="codebox" id="codeFill"><span>${esc(r.demo ? t("demo_hint") : t("otp_test_mode"))}</span><b>${esc(r.dev_otp)}</b><small>${esc(t("otp_tap_fill"))}</small></button>` : ""}
      <div class="otp-links"><button class="linkbtn" id="resend" disabled></button><button class="linkbtn" id="chg">${esc(t("change_number"))}</button></div>
      <div class="spacer"></div><button class="btn lime wide" id="obNext">${esc(t("verify"))}</button>`;
    const boxes = $$(".otp input", ob); boxes[0].focus();
    let checking = false;          // autofill, the last digit and the Verify button can all fire at once: check once
    const verify = async () => {
      const otp = boxes.map((b) => b.value).join("");
      if (otp.length < 6 || checking) return;
      checking = true; $("#obNext").disabled = true;
      try {
        const res = await api("/v1/auth/otp/verify", { body: { phone: S.phone, otp, language: S.lang }, noBiz: true });
        const box = $(".otp", ob); boxes.forEach((b, j) => b.style.setProperty("--j", j)); box.classList.add("good"); await wait(520);
        signedIn(res);
        if (S.businesses.length) { S.bizId = S.businesses[0].id; showApp(); } else showOnboarding("setup", { path: "new" });
      } catch (e) {
        $("#err").textContent = e.message; const box = $(".otp", ob); box.classList.remove("bad"); void box.offsetWidth; box.classList.add("bad");
        boxes.forEach((b) => (b.value = "")); boxes[0].focus();
      } finally { checking = false; const nb = $("#obNext"); if (nb) nb.disabled = false; }
    };
    const fill = (d) => { d.split("").slice(0, 6).forEach((c, k) => (boxes[k].value = c)); verify(); };
    boxes.forEach((b, i) => {
      b.oninput = () => {
        const v = b.value.replace(/\D/g, "");
        if (v.length >= 6) return fill(v);                  // the phone's one-time-code autofill puts all six in one box
        b.value = v.slice(-1);
        if (b.value) { b.classList.remove("pop"); void b.offsetWidth; b.classList.add("pop"); }
        if (b.value && i < 5) boxes[i + 1].focus(); if (boxes.every((x) => x.value)) verify();
      };
      b.onkeydown = (e) => { if (e.key === "Backspace" && !b.value && i) boxes[i - 1].focus(); };
      b.onpaste = (e) => { const d = (e.clipboardData.getData("text") || "").replace(/\D/g, ""); if (d.length >= 6) { e.preventDefault(); fill(d); } };
    });
    if ($("#codeFill")) $("#codeFill").onclick = () => fill(r.dev_otp);
    // a phone that supports it reads the SMS code by itself (Web OTP)
    if ("OTPCredential" in window && r.delivery === "sms") {
      S.ob.ac?.abort(); S.ob.ac = new AbortController();
      navigator.credentials.get({ otp: { transport: ["sms"] }, signal: S.ob.ac.signal }).then((c) => c?.code && fill(c.code)).catch(() => {});
    }
    let left = r.resend_after || 30; const rs = $("#resend");
    const tick = () => { if (left > 0) { rs.disabled = true; rs.textContent = t("resend_in", { n: left-- }); } else { rs.disabled = false; rs.textContent = t("resend"); clearInterval(S.ob.timer); } };
    tick(); S.ob.timer = setInterval(tick, 1000);
    rs.onclick = async () => { try { S.ob.otp = await api("/v1/auth/otp/request", { body: { phone: S.phone }, noBiz: true }); S.ob.quiet = true; showOnboarding("otp"); } catch (e) { $("#err").textContent = e.message; } };
    $("#chg").onclick = () => showOnboarding("phone");
    $("#obNext").onclick = verify;
  } else if (step === "setup") {
    const types = (S.meta?.business_types || []).map((b) => b.key), starts = ["starter", "empty", "sample"];
    S.ob.type = S.ob.type || "kirana"; S.ob.start = S.ob.start || "starter";
    const adding = S.token && S.businesses.length;
    ob.innerHTML = `${brand}${adding ? "" : stepLine}<h1>${esc(adding ? t("add_business") : t("setup_title"))}</h1>
      ${adding ? "" : `<label class="field"><span>${esc(t("your_name"))}</span><input id="oname" maxlength="80" autocomplete="name" value="${esc(S.user?.name && S.user.name !== "Guest" ? S.user.name : "")}"></label>`}
      <label class="field"><span>${esc(t("business_name"))}</span><input id="bname" maxlength="80" placeholder="${esc(t("bt_" + S.ob.type))}"></label>
      <div class="field"><span>${esc(t("business_type"))}</span></div>
      <div class="types">${types.map((k) => `<button data-k="${k}" class="${k === S.ob.type ? "on" : ""}" aria-pressed="${k === S.ob.type}">${icon(k)}<span>${esc(t("bt_" + k))}</span></button>`).join("")}</div>
      <label class="field" style="margin-top:14px"><span>${esc(t("city"))}</span><input id="bcity" maxlength="60" autocomplete="address-level2"></label>
      <div class="field"><span>${esc(t("how_start"))}</span></div>
      <div class="seg" id="startSeg" style="--n:3;--k:${starts.indexOf(S.ob.start)}">${starts.map((k) => `<button data-s="${k}" class="${S.ob.start === k ? "on" : ""}">${esc(t("start_" + k))}</button>`).join("")}</div>
      <p class="note" id="startHint" style="margin:8px 4px 0">${esc(t("start_" + S.ob.start + "_hint"))}</p>
      <div class="err" id="err"></div><div class="spacer"></div>
      <button class="btn lime wide" id="obNext">${esc(t("create_business"))}</button>
      ${adding ? `<button class="linkbtn" style="margin:14px auto 0" id="obBack">${icon("back")} ${esc(t("back"))}</button>` : ""}`;
    $$(".types button", ob).forEach((b) => (b.onclick = () => { S.ob.type = b.dataset.k; $("#bname").placeholder = t("bt_" + S.ob.type); $$(".types button", ob).forEach((x) => { x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", x === b); }); }));
    $$("#startSeg button").forEach((b) => (b.onclick = () => { S.ob.start = b.dataset.s; $("#startSeg").style.setProperty("--k", starts.indexOf(S.ob.start)); $$("#startSeg button").forEach((x) => x.classList.toggle("on", x === b)); $("#startHint").textContent = t("start_" + S.ob.start + "_hint"); }));
    if ($("#obBack")) $("#obBack").onclick = () => showApp();
    $("#obNext").onclick = async (e) => {
      const btn = e.currentTarget, name = $("#bname").value.trim() || t("bt_" + S.ob.type), owner = $("#oname")?.value.trim();
      if (name.length < 2) { $("#err").textContent = t("name_too_short"); return; }
      btn.disabled = true; btn.innerHTML = `<span class="spinner"></span>`;
      try {
        if (owner) { const u = await api("/v1/me", { method: "PATCH", body: { name: owner }, noBiz: true }); S.user = u.user; }
        const res = await api("/v1/businesses", { body: { name, type: S.ob.type, language: S.lang, city: $("#bcity").value.trim() || null, start: S.ob.start }, noBiz: true });
        S.businesses.push(res.business); S.bizId = res.business.id; S.tab = "home"; S.indSeg = 0; S.stockFilter = "all";
        store.del("gs." + res.business.id); showApp();
        if (S.user?.name) toast(t("welcome_new", { name: S.user.name }));
      } catch (er) { $("#err").textContent = er.message; btn.disabled = false; btn.textContent = t("create_business"); }
    };
  } else if (step === "guest") {
    ob.innerHTML = `${brand}${stepLine}<div class="spacer"></div><div class="guest-wait"><div class="sp-orb"></div><h1 style="text-align:center">${esc(t("start_demo"))}</h1><p class="lead" style="text-align:center">${esc(t("guest_loading"))}</p></div><div class="spacer"></div>`;
  }
  [...ob.children].forEach((c, i) => c.style.setProperty("--i", Math.min(i, 10)));
  $$(".langs > *, .types > *, .paths > *", ob).forEach((c, j) => c.style.setProperty("--j", j));
  ob.classList.remove("go-fwd", "go-back");
  if (!quiet) { void ob.offsetWidth; ob.classList.add(dir); }
}
function signedIn(r) {
  S.token = r.access_token; S.refresh = r.refresh_token; S.user = r.user; S.businesses = r.businesses || [];
  store.set("token", S.token); store.set("refresh", S.refresh);
}
/* Explore the demo: a private guest account with the nine sample businesses */
async function startGuest() {
  showOnboarding("guest", { path: "demo" });
  try {
    const r = await api("/v1/demo/guest", { body: { language: S.lang }, noBiz: true });
    signedIn(r); S.bizId = S.businesses[0]?.id; S.tab = "home"; showApp();
  } catch (e) { showOnboarding("start"); toast(e.message, 4000); }
}

/* changing the language changes everything at once: the words on screen, what the microphone listens for,
   and the voice that answers */
function setLang(l) {
  S.lang = l; store.set("lang", l); document.documentElement.lang = l;
  stopSpeaking();
  if (S.token && S.user) api("/v1/me", { method: "PATCH", body: { preferred_language: l }, noBiz: true }).catch(() => {});
}

/* ================================================================ main app */
const ORDER = ["home", "talk", "ind", "dues", "insights", "pay", "gst"];
function showApp(opts = {}) {
  store.set("biz", S.bizId);
  $("#ob").hidden = true; const app = $("#app"); app.hidden = false;
  app.classList.remove("enter"); void app.offsetWidth; app.classList.add("enter");
  $("#setBtn").innerHTML = icon("gear");
  $("#sendBtn").innerHTML = icon("send", 2.2);
  const p = prof();
  $("#tabs").innerHTML =
    tabBtn("home", "home", t("tab_home")) + tabBtn("talk", "talk", t("tab_talk")) +
    `<button class="fab" id="fab" aria-label="${esc(t("tell_bos"))}">${icon("mic", 2.2)}</button>` +
    tabBtn("ind", p.ic, t(p.label)) + tabBtn("dues", "dues", t("tab_dues"));
  chrome();
  $$(".tab").forEach((b) => (b.onclick = () => go(b.dataset.tab)));
  $("#fab").onclick = (e) => startListening(e);
  $("#bizBtn").onclick = openBusinesses; $("#langBtn").onclick = openLanguages; $("#setBtn").onclick = openSettings;
  $("#scrim").onclick = closeSheet;
  document.onkeydown = (e) => {
    if (e.key !== "Escape") return;
    if ($("#listen").classList.contains("on")) $("#recCancel").click();
    else if ($("#sheet").classList.contains("on")) closeSheet();
  };
  wireDock();
  S.prevTab = null; S.inv = null; S.ops = null;
  if (!opts.keepConvo) S.convo = [];            // a new business starts a new conversation; a new language does not
  $$(".view").forEach((x) => (x.innerHTML = ""));
  renderTalk();
  go(ORDER.includes(S.tab) ? S.tab : "home");
}
const tabBtn = (k, ic, label) => `<button class="tab" data-tab="${k}"><i>${icon(ic)}</i><span>${esc(label)}</span></button>`;
function chrome() {
  const b = biz(), hr = new Date().getHours();
  $("#bizBtn").innerHTML = `<span class="av">${icon(b?.type || "kirana")}</span><span class="who"><small>${esc(t(hr < 12 ? "greet_morning" : hr < 17 ? "greet_afternoon" : "greet_evening"))}</small><b>${esc(b?.name || "")}</b></span>`;
  $("#langBtn").textContent = SHORT[S.lang];
  $("#cmd").placeholder = t("type_or_dictate");
}
function go(tab) {
  const from = ORDER.indexOf(S.prevTab ?? tab), to = ORDER.indexOf(tab);
  S.tab = tab; S.prevTab = tab;
  $$(".view").forEach((v) => {
    const on = v.id === "v-" + tab;
    v.classList.toggle("on", on); v.classList.remove("from-right", "from-left");
    if (on && from !== to) { void v.offsetWidth; v.classList.add(to > from ? "from-right" : "from-left"); }
  });
  $$(".tab").forEach((b) => { const on = b.dataset.tab === tab || ((tab === "insights" || tab === "pay" || tab === "gst") && b.dataset.tab === "home"); b.classList.toggle("on", on); b.setAttribute("aria-current", on ? "page" : "false"); });
  ({ home: loadHome, talk: renderTalk, ind: loadInd, dues: loadDues, insights: loadInsights, pay: loadPay, gst: loadGst })[tab]();
  if (tab !== "talk") $("#body").scrollTop = 0;
}

/* ---------------- shared data loads ---------------- */
async function loadOps() { try { S.ops = await api("/v1/operations"); } catch { S.ops = S.ops || {}; } return S.ops; }
async function loadInv() { try { S.inv = await api(`/v1/inventory?lang=${S.lang}`); } catch { S.inv = S.inv || { items: [], totals: {}, reorder: [] }; } return S.inv; }
const needsOps = () => ["orders", "production", "fleet", "jobs"].includes(prof().tab);

/* the sentence a quick action suggests, in this business's words and the owner's language */
/* how an owner would say an item: without the pack size printed in its name ("UltraTech Cement 50kg" → "UltraTech Cement") */
const spoken = (name) => String(name || "").replace(/\s+\d+(?:\.\d+)?\s*(?:kg|g|gm|ml|l|ltr|mm|cm|m)\b/gi, "").trim();
function stockInExample() {
  const items = (S.inv?.items || []).filter((i) => !i.service);
  const it = (S.inv?.reorder || [])[0] || items[0];
  if (!it) return t("ex_sale");
  const q = it.suggested_reorder > 0 ? it.suggested_reorder : 10;
  return t("ex_stock_in_t", { qty: qty(q), unit: it.unit_label || it.unit, item: spoken(it.label || it.name) });
}
function qaExample(q) {
  const ex = S.dash?.examples || [];
  if (q.stockIn) return stockInExample();
  if (q.key) return t(q.key);
  return ex[q.ex] || ex[0] || t("ex_sale");
}

/* ---------------- home ---------------- */
async function loadHome() {
  const v = $("#v-home");
  if (!S.dash || !v.innerHTML) v.innerHTML = skeleton("home");
  try {
    const [d, pay, gst] = await Promise.all([api(`/v1/dashboard?lang=${S.lang}`), api(`/v1/payments?lang=${S.lang}`).catch(() => null), api(`/v1/gst`).catch(() => null), needsOps() ? loadOps() : null, prof().tab === "stock" || prof().tab === "orders" ? loadInv() : null]);
    S.dash = d; S.pay = pay || S.pay; S.gst = gst || S.gst;
  } catch { failView(v, loadHome); return; }
  if (S.tab !== "home") return;
  const d = S.dash, s = d.summary, p = prof(); S.kpis = s;
  const ch = s.sales_change_pct;
  const today = new Date().toLocaleDateString(BCP[S.lang], { weekday: "long", day: "numeric", month: "long" });
  v.innerHTML = `
    <div class="hello"><b>${esc(t("tell_bos"))}</b><span>${esc(today)}</span></div>
    <button class="mesh" data-go="insights" aria-label="${esc(t("see_insights"))}">
      <span class="eyebrow"><span class="spark-ic">${icon("sparkle", 2)}</span>${esc(t("ai_analysis"))}</span>
      ${spark(d.week || [])}
      <span class="big money" data-count="${s.sales_today}">₹${inr(s.sales_today)}</span>
      <span class="sub">${esc(t("sales_today"))}</span>
      <span class="row2">${ch == null ? "" : `<span class="pill ${ch >= 0 ? "up" : "down"}">${ch >= 0 ? "▲" : "▼"} ${esc(t("vs_yesterday", { pct: Math.abs(ch) }))}</span>`}<span class="pill ghost">${esc(t("bills", { n: s.bills_today }))}</span></span>
      <span class="insight"><span>${esc(heroLine(d))}</span><span class="go">${icon("arrow", 2.2)}</span></span>
    </button>
    ${gstStrip(S.gst)}
    ${demoCard()}
    ${upiStrip(S.pay)}
    ${gettingStarted(d)}
    <div class="quick">${p.qa.map((q, i) => `<button class="qa" data-qa="${i}"><i>${icon(q.ic, 2)}</i>${esc(t(q.k))}</button>`).join("")}</div>
    <div class="bento">${indTile(d)}
      <button class="tile pink" data-go="dues"><span class="ic">${icon("dues")}</span><span class="label">${esc(t("collect_today"))}</span><span class="money" data-count="${s.outstanding}">₹${inr(s.outstanding)}</span><small>${esc(t("customers_owe", { n: s.debtors }))}</small></button>
      <button class="tile lav" data-go="insights"><span class="ic">${icon("chart")}</span><span class="label">${esc(t("profit_today"))}</span><span class="money" data-count="${s.profit_today}" data-fmt="money">${money(s.profit_today)}</span><small>${esc(t("expenses"))} ₹${inr(s.expenses_today)}</small></button>
      ${weekTile(d.week || [])}
    </div>
    ${homeOps()}
    <h2 class="sec">${esc(t("try_saying"))}</h2>
    <div class="tries">${(d.examples || []).map((e) => `<button class="try">${esc(e)}</button>`).join("")}</div>
    <h2 class="sec">${esc(t("recent"))}</h2>
    <div class="lines">${d.recent.length ? d.recent.slice(0, 6).map(recentLine).join("") : `<div class="empty">${esc(t("empty_talk"))}</div>`}</div>`;
  $$("[data-go]", v).forEach((b) => (b.onclick = () => go(b.dataset.go)));
  $$(".try", v).forEach((b) => (b.onclick = () => send(b.textContent, "text")));
  const us = $("#upiSpeak", v); if (us) us.onclick = (e) => { e.stopPropagation(); readPayments(us); };
  $$(".qa", v).forEach((b) => (b.onclick = (e) => startListening(e, { say: qaExample(p.qa[+b.dataset.qa]) })));
  $$("[data-gs]", v).forEach((b) => (b.onclick = (e) => gsAction(b.dataset.gs, e)));
  const hide = $("#gsHide", v); if (hide) hide.onclick = () => { store.set("gs." + S.bizId, "hidden"); $(".gs", v).remove(); };
  wireDemoCard(v);
  enter(v); stagger($(".bento", v), "stagger-kids"); stagger($(".quick", v), "stagger-kids");
  $$(".tile .bars i", v).forEach((b, i) => b.style.setProperty("--i", i));
}

/* the first-run checklist: four things that make the books real, each one tap away */
function gsSteps(d) {
  const s = d.summary, p = prof(), kinds = new Set((d.recent || []).map((r) => r.kind));
  const stockDone = p.tab === "stock" || p.tab === "orders" ? (S.inv?.items || []).some((i) => !i.service && i.stock > 0)
    : (d.recent || []).length > 1;
  return [
    { k: "sale", label: p.tab === "stock" || p.tab === "orders" ? t("gs_sale") : t(p.qa[0].k), done: s.bills_today > 0 || kinds.has("sale") || kinds.has("order") || kinds.has("production") || kinds.has("shipment") },
    { k: "stock", label: p.tab === "stock" || p.tab === "orders" ? t("gs_stock") : t(p.qa[1].k), done: stockDone },
    { k: "due", label: t("gs_due"), done: s.debtors > 0 },
    { k: "voice", label: t("gs_voice"), done: !!store.get("voiceChecked") },
  ];
}
function gettingStarted(d) {
  const b = biz();
  if (!b || b.is_demo || store.get("gs." + b.id) === "hidden") return "";
  const steps = gsSteps(d), left = steps.filter((x) => !x.done).length;
  if (!left) { store.set("gs." + b.id, "hidden"); return ""; }
  return `<div class="gs"><header><b>${esc(t("getting_started"))}</b><span>${steps.length - left}/${steps.length}</span><button class="linkbtn" id="gsHide">${esc(t("dismiss"))}</button></header>
    <div class="bar"><i style="width:${(100 * (steps.length - left)) / steps.length}%"></i></div>
    ${steps.map((x) => `<button class="gsrow ${x.done ? "done" : ""}" data-gs="${x.k}" ${x.done ? "disabled" : ""}><span class="tick">${icon("check", 3)}</span><span>${esc(x.label)}</span>${x.done ? "" : icon("mic", 2)}</button>`).join("")}</div>`;
}
function gsAction(k, e) {
  const p = prof(), ex = S.dash?.examples || [];
  if (k === "voice") { store.set("voiceChecked", true); return openSettings(); }
  if (k === "sale") return startListening(e, { say: qaExample(p.qa[0]) });
  if (k === "stock") return startListening(e, { say: p.tab === "stock" || p.tab === "orders" ? stockInExample() : qaExample(p.qa[1]) });
  if (k === "due") return startListening(e, { say: t("gs_due_ex") || ex[0] });
}

/* the one sentence on the mesh card: the most useful thing for this kind of business right now */
function heroLine(d) {
  const s = d.summary, p = prof(), o = S.ops || {};
  if (p.tab === "orders" && o.orders_pending?.length) return t("hero_orders", { n: o.orders_pending.length, amt: inr(o.orders_pending.reduce((a, x) => a + (x.total || 0), 0)) });
  const po = (o.production || []).find((x) => x.status !== "completed");
  if (p.tab === "production" && po) return t("hero_production", { ref: po.reference, pct: Math.round(po.pct || 0) });
  if (p.tab === "fleet" && o.fleet) return t("hero_fleet", { n: o.fleet.on_road, pct: o.fleet.utilization });
  if (p.tab === "jobs") return t("hero_jobs", { n: (o.jobs || []).filter((j) => j.today).length, amt: inr(s.sales_today) });
  if (p.expiry && s.expiring_count) return t("hero_expiry", { n: s.expiring_count });
  if (s.outstanding > 0 && s.debtors) return t("hero_collect", { amt: inr(s.outstanding), n: s.debtors });
  if (s.low_stock_count) return t("hero_low", { n: s.low_stock_count });
  return t("hero_calm", { amt: inr(s.sales_today) });
}

/* the tall tile: what this business watches most */
function indTile(d) {
  const s = d.summary, p = prof(), o = S.ops || {};
  const open = (lbl, ic, cls, body) => `<button class="tile tall ${cls}" data-go="ind"><span class="ic">${icon(ic)}</span><span class="label">${esc(lbl)}</span>${body}</button>`;
  if (p.tab === "production") {
    const po = (o.production || []).find((x) => x.status !== "completed") || (o.production || [])[0];
    if (po) return open(po.reference, "factory", "lime", `${arc(po.pct || 0, 116, "#101014", "rgba(16,16,20,.14)", `${Math.round(po.pct || 0)}%`, t("done_of", { done: qty(po.done), target: qty(po.target) }))}`);
  }
  if (p.tab === "fleet" && o.fleet) return open(t("fleet_use"), "truck", "lime", arc(o.fleet.utilization, 116, "#101014", "rgba(16,16,20,.14)", `${o.fleet.utilization}%`, t("trips_today", { n: o.fleet.trips_today })));
  if (p.tab === "orders") {
    const list = o.orders_pending || [];
    return open(t("pending_orders", { n: list.length }), "order", "lime", `<span class="money" style="font-size:40px">${list.length}</span>
      <small style="white-space:normal">${esc(list.slice(0, 3).map((x) => x.party || x.number).join(", ") || t("all_good"))}</small>`);
  }
  if (p.tab === "jobs") {
    const jobs = (o.jobs || []).filter((j) => j.today);
    return open(t("jobs_today"), "wrench", "lime", `<span class="money" style="font-size:40px">${jobs.length}</span>
      <small style="white-space:normal">${esc(jobs.slice(0, 3).map((j) => j.job).join(", ") || t("all_good"))}</small>`);
  }
  const low = (S.inv?.items || []).filter((i) => !i.service && i.status !== "ok").slice(0, 4);
  const lbl = p.expiry && s.expiring_count ? t("expiring") : t("low_stock_alerts");
  const n = p.expiry && s.expiring_count ? s.expiring_count : s.low_stock_count;
  return open(lbl, p.ic, "lime", `<span class="money" style="font-size:40px" data-count="${n}" data-fmt="int">${n}</span>
    <span style="display:grid;gap:4px;margin-top:6px">${low.map((i) => `<small>${esc(i.label || i.name)} · ${i.below_zero ? "−" : ""}${qty(Math.abs(i.available))} ${esc(i.unit_label || i.unit)}</small>`).join("") || `<small>${esc(t("all_good"))}</small>`}</span>`);
}
function weekTile(week) {
  if (!week.length) return "";
  const vals = week.map((w) => w.sales || 0), max = Math.max(...vals, 1), tot = vals.reduce((a, b) => a + b, 0);
  return `<button class="tile teal wide" data-go="insights" style="flex-direction:row;align-items:flex-end;gap:16px">
    <span style="display:flex;flex-direction:column;gap:2px;min-width:0"><span class="ic">${icon("chart")}</span><span class="label">${esc(t("this_week"))}</span><span class="money">₹${short(tot)}</span></span>
    <span class="bars" style="flex:1" aria-hidden="true">${vals.map((x, i) => `<i class="${i === vals.length - 1 ? "now" : ""}" style="height:${Math.max(6, (x / max) * 100)}%"></i>`).join("")}</span></button>`;
}
/* a short preview of the industry screen under the tiles */
function homeOps() {
  const p = prof(), o = S.ops || {};
  const head = (title) => `<h2 class="sec">${esc(title)}<button data-go="ind">${esc(t("see_all"))}</button></h2>`;
  if (p.tab === "production" && o.production?.length) return head(t("in_progress")) + o.production.filter((x) => x.status !== "completed").slice(0, 2).map(pcard).join("");
  if (p.tab === "orders" && o.orders_pending?.length) return head(t("orders")) + o.orders_pending.slice(0, 2).map(ocard).join("");
  if (p.tab === "fleet" && o.fleet?.trips?.length) return head(t("trips_today", { n: o.fleet.trips.length })) + `<div class="lines">${o.fleet.trips.slice(0, 3).map(tripLine).join("")}</div>`;
  if (p.tab === "jobs" && o.jobs?.length) return head(t("jobs_today")) + `<div class="lines">${o.jobs.slice(0, 3).map(jobLine).join("")}</div>`;
  const re = S.inv?.reorder || [];
  if (p.tab === "stock" && re.length) return head(t("reorder_title")) + `<div class="lines">${re.slice(0, 3).map((i) => `<div class="line"><span class="ic">${icon("plusbox")}</span><div><span class="t">${esc(i.label || i.name)}</span><span class="s">${i.below_zero ? esc(t("below_zero")) : `${qty(i.available)} ${esc(i.unit_label || i.unit)} ${esc(t("in_stock"))}`}</span></div><span class="money">+${qty(i.suggested_reorder)} ${esc(i.unit_label || i.unit)}</span></div>`).join("")}</div>`;
  return "";
}
const PAYSRC = ["bank", "merchant", "verified"];
const viaLabel = (c) => c === "wispr" ? t("via_wispr") : c === "mic" ? t("via_mic") : PAYSRC.includes(c) ? t("src_" + c) : t("via_text");
/* where an entry came from: the owner's voice, the bank's SMS, the merchant app, or both checked together */
const srcChip = (c) => `<span class="src ${PAYSRC.includes(c) ? c : "voice"}">${icon(c === "verified" ? "shield" : c === "bank" ? "bank" : c === "merchant" ? "qr" : "mic", 2.2)}${esc(PAYSRC.includes(c) ? t("src_" + c) : t("src_voice"))}</span>`;
function recentLine(r) {
  const pay = PAYSRC.includes(r.channel);
  return `<div class="line ${r.status === "undone" ? "void" : ""}${pay ? " paid" : ""}"><span class="ic">${icon(pay ? "qr" : r.channel === "wispr" || r.channel === "mic" ? "mic" : "talk")}</span><div><span class="t">${esc(r.transcript)}</span><span class="s">${srcChip(r.channel)} ${time(r.created_at)}</span></div>${r.amount ? `<span class="money">₹${inr(r.amount)}</span>` : ""}</div>`;
}
function upiStrip(p) {
  if (!p) return "";
  const tt = p.totals, need = tt.waiting + tt.review;
  return `<button class="upi" data-go="pay"><span class="ic">${icon("qr", 2)}</span>
    <span class="u-main"><span class="label">${esc(t("pay_tile"))}</span><span class="money" data-count="${tt.received}">₹${inr(tt.received)}</span>
      <small>${esc(t("pay_tile_sub", { n: tt.count, v: tt.verified }))}${need ? ` · <em>${esc(t("pay_need", { n: need }))}</em>` : ""}</small></span>
    <span class="u-say" id="upiSpeak" role="button" tabindex="0" aria-label="${esc(t("pay_read"))}">${icon("speaker", 2)}</span></button>`;
}

/* ================================================================ UPI payments (bank SMS + merchant app) */
const PAYF = ["all", "bank", "merchant", "verified", "need"];
const PROV = { phonepe: "PhonePe", paytm: "Paytm", gpay: "Google Pay", bharatpe: "BharatPe", amazonpay: "Amazon Pay", razorpay: "Razorpay", pinelabs: "Pine Labs", mobikwik: "MobiKwik", cred: "CRED", bhim: "BHIM" };
async function loadPay() {
  const v = $("#v-pay");
  if (!v.innerHTML) v.innerHTML = skeleton();
  let d; try { d = await api(`/v1/payments?lang=${S.lang}`); } catch { failView(v, loadPay); return; }
  if (S.tab !== "pay") return;
  S.pay = d; S.payF = S.payF || "all";
  const tt = d.totals, bs = d.by_source || {};
  const pick = (x) => S.payF === "all" ? true : S.payF === "need" ? ["waiting", "review"].includes(x.status) : x.badge === S.payF && x.status !== "ignored";
  const rows = d.items.filter(pick);
  const total = Object.values(bs).reduce((a, x) => a + x.amount, 0) || 1;
  v.innerHTML = `<div class="ptop"><button class="iconbtn" data-go="home" aria-label="${esc(t("back"))}">${icon("back")}</button><h1>${esc(t("pay_title"))}</h1>
      <button class="btn sm" id="payConnect">${icon("link")}${esc(t("pay_connect"))}</button></div>
    <div class="tile teal wide payhero"><span class="label">${esc(t("pay_received"))}</span><span class="money" data-count="${tt.received}">₹${inr(tt.received)}</span>
      <small>${esc(t("pay_tile_sub", { n: tt.count, v: tt.verified }))}</small>
      <button class="btn sm dark" id="paySay">${icon("speaker")}${esc(t("pay_read"))}</button></div>
    <div class="sum3"><div class="lime"><span>${esc(t("src_verified"))}</span><b>${tt.verified}</b></div><div class="warn"><span>${esc(t("pay_waiting"))}</span><b>${tt.waiting}</b></div><div class="pink"><span>${esc(t("pay_review"))}</span><b>${tt.review}</b></div></div>
    <h2 class="sec">${esc(t("money_in"))}</h2>
    <div class="srcbar" role="img" aria-label="${esc(t("money_in"))}">${["voice", "bank", "merchant", "verified"].map((k) => bs[k]?.amount ? `<i class="${k}" style="flex:${bs[k].amount / total}"></i>` : "").join("")}</div>
    <div class="srclegend">${["voice", "bank", "merchant", "verified"].map((k) => `<div>${srcChip(k)}<b class="money">₹${inr(bs[k]?.amount || 0)}</b><small>${esc(t((bs[k]?.count || 0) === 1 ? "n_entry" : "n_entries", { n: bs[k]?.count || 0 }))}</small></div>`).join("")}</div>
    <h2 class="sec">${esc(t("pay_list"))}<small>${rows.length}</small></h2>
    <div class="seg" id="payF" style="--n:5;--k:${PAYF.indexOf(S.payF)}">${PAYF.map((f) => `<button data-f="${f}" class="${S.payF === f ? "on" : ""}">${esc(t("pf_" + f))}</button>`).join("")}</div>
    <div class="plist">${rows.map(payRow).join("") || `<div class="empty">${esc(d.items.length ? t("pay_none_here") : t("pay_empty"))}</div>`}</div>
    <p class="note">${icon("shield")}${esc(t("privacy_d"))}</p>`;
  $$("[data-go]", v).forEach((b) => (b.onclick = () => go(b.dataset.go)));
  $("#payConnect").onclick = openPayConnect;
  $("#paySay").onclick = (e) => readPayments(e.currentTarget, d);
  $$("#payF button").forEach((b) => (b.onclick = () => { S.payF = b.dataset.f; loadPay(); }));
  $$("[data-pv]", v).forEach((b) => (b.onclick = (e) => { e.stopPropagation(); const x = d.items.find((i) => i.id === b.dataset.pv); say(tl(d.summary.language, "upi_line", { amount: inr(x.amount), name: x.payer || t("someone"), src: t("src_" + x.badge) }), d.summary.language, true, b); }));
  $$("[data-pa]", v).forEach((b) => (b.onclick = (e) => payDecide(e, b.dataset.pa, "accept")));
  $$("[data-pi]", v).forEach((b) => (b.onclick = (e) => payDecide(e, b.dataset.pi, "ignore")));
  $$("[data-pd]", v).forEach((b) => (b.onclick = async (e) => { e.stopPropagation(); try { await api(`/v1/payments/${b.dataset.pd}`, { method: "DELETE" }); toast(t("pay_deleted")); } catch (err) { toast(err.message); return; } loadPay(); }));
  $$(".prow", v).forEach((r) => (r.onclick = () => r.classList.toggle("open")));
  enter(v);
}
function payRow(x) {
  const st = x.status === "recorded" ? "" : `<span class="tag ${x.status === "waiting" ? "low" : x.status === "review" ? "high" : x.status === "matched" ? "ok" : ""}">${esc(t("st_" + x.status))}</span>`;
  const who = x.payer || (x.vpa ? x.vpa : t("someone"));
  const from = x.provider && (x.badge !== "bank") ? PROV[x.provider] || x.provider : x.bank || "";
  const pairLine = x.pair ? `<p><b>${esc(t("src_" + x.pair.source))}</b> · ${esc(x.pair.bank || x.pair.provider || "")} · ${time(x.pair.received_at)}<br>${esc(x.pair.text)}</p>` : "";
  const btns = ["waiting", "review"].includes(x.status) ? `<button class="btn sm lime" data-pa="${x.id}">${icon("check")}${esc(t("pay_accept"))}</button><button class="btn sm" data-pi="${x.id}">${esc(t("pay_ignore"))}</button>`
    : x.status === "recorded" ? `<button class="btn sm" data-pi="${x.id}">${esc(t("pay_ignore"))}</button>` : x.status === "ignored" ? `<button class="btn sm" data-pa="${x.id}">${esc(t("pay_accept"))}</button>` : "";
  return `<div class="prow ${x.status}" data-id="${x.id}" tabindex="0">
    <span class="pic ${x.badge}">${icon(x.badge === "verified" ? "shield" : x.badge === "bank" ? "bank" : "qr", 2)}</span>
    <span class="pn"><em>${esc(who)}</em></span>
    <span class="money">₹${inr(x.amount)}</span>
    <span class="ps">${st}${srcChip(x.badge === "settlement" ? "bank" : x.badge)}<span>${esc(from)}${from ? " · " : ""}${time(x.received_at)}${x.kind === "payment_in" ? " · " + esc(t("against_dues")) : ""}</span></span>
    <button class="pv" data-pv="${x.id}" aria-label="${esc(t("pay_read"))}">${icon("speaker", 2)}</button>
    <div class="pmore"><p><b>${esc(t("src_" + (x.source === "settlement" ? "settlement" : x.source)))}</b>${x.ref ? ` · ${esc(t("ref"))} ${esc(x.ref)}` : ""}${x.account ? ` · ${esc(x.account)}` : ""}<br>${esc(x.text)}</p>${pairLine}
      <div class="rowbtns">${btns}${x.text !== "[deleted by owner]" ? `<button class="btn sm ghost" data-pd="${x.id}">${icon("trash")}${esc(t("pay_delete_text"))}</button>` : ""}</div></div></div>`;
}
async function payDecide(e, id, what) {
  e.stopPropagation();
  try { await api(`/v1/payments/${id}/${what}`, { method: "POST" }); toast(t(what === "accept" ? "pay_added" : "pay_ignored")); } catch (err) { toast(err.message); return; }
  S.kpis = null; loadPay();
}
async function readPayments(btn, d) {
  try { d = d || await api(`/v1/payments?lang=${S.lang}`); } catch { return; }
  const items = d.items.filter((x) => x.status === "recorded").slice(0, 8);
  const lang = d.summary.language;
  const list = items.map((x) => tl(lang, "upi_line", { amount: inr(x.amount), name: x.payer || t("someone"), src: t("src_" + x.badge) })).join(". ");
  say(d.summary.text + (items.length > 1 ? " " + list + "." : ""), lang, true, btn);
}

/* the sheet that links a phone: which QR the shop shows, checking against the bank, the phone link, a test message */
async function openPayConnect() {
  let d; try { d = await api("/v1/payments/settings"); } catch { return; }
  const st = d.settings, nat = window.BOSNative;
  const caps = nat && nat.capabilities ? JSON.parse(nat.capabilities()) : null;
  const native = caps && caps.capture ? caps : null;        // the Android app can read SMS and alerts; the iPhone app cannot
  openSheet(`<h3>${esc(t("pay_setup_title"))}</h3>
    <p class="note" style="margin:0 2px 12px">${esc(t("pay_setup_d"))}</p>
    <div class="modes">${["merchant", "bank"].map((m) => `<button class="opt mode ${st.mode === m ? "on" : ""}" data-mode="${m}"><span class="ic">${icon(m === "bank" ? "bank" : "qr")}</span><span><b>${esc(t("mode_" + m))}</b><small>${esc(t("mode_" + m + "_d"))}</small></span></button>`).join("")}</div>
    <label class="opt"><span><b>${esc(t("verify_t"))}</b><small>${esc(t(st.mode === "merchant" ? "verify_d" : "verify_d_bank"))}</small></span><input type="checkbox" class="switch" id="payVerify" ${st.verify ? "checked" : ""}></label>
    <h4>${esc(t("phone_t"))}</h4>
    ${native ? `<label class="opt"><span class="ic">${icon("phone")}</span><span><b>${esc(t("android_sms"))}</b><small>${esc(t("android_sms_d"))}</small></span><input type="checkbox" class="switch" id="natSms" ${native.sms ? "checked" : ""}></label>
      <label class="opt"><span class="ic">${icon("qr")}</span><span><b>${esc(t("android_notif"))}</b><small>${esc(t("android_notif_d"))}</small></span><input type="checkbox" class="switch" id="natNotif" ${native.notifications ? "checked" : ""}></label>`
      : `<div class="opt" style="display:block"><b>${esc(t("android_get"))}</b><small style="margin-top:4px">${esc(t("android_get_d"))}</small></div>
      <div class="opt" style="display:block"><b>${esc(t("iphone_t"))}</b><ol class="steps">${["iphone_s1", "iphone_s2", "iphone_s3", "iphone_s4", "iphone_s5"].map((k) => `<li>${esc(t(k))}</li>`).join("")}</ol>
        <button class="btn sm lime" id="mkLink">${icon("link")}${esc(t("link_make"))}</button><div id="linkOut"></div></div>`}
    ${d.devices.length ? `<h4>${esc(t("devices_t"))}</h4>${d.devices.map((x) => `<div class="opt"><span class="ic">${icon("phone")}</span><span><b>${esc(x.name)}</b><small>${x.last_seen_at ? esc(t("seen", { time: day(x.last_seen_at) + " " + time(x.last_seen_at) })) : esc(t("not_seen"))}</small></span><button class="btn sm" data-rm="${x.id}">${esc(t("remove"))}</button></div>`).join("")}` : ""}
    <h4>${esc(t("paste_t"))}</h4>
    <textarea class="paste" id="pasteTxt" rows="3" placeholder="${esc(t("paste_ph"))}"></textarea>
    <div class="actions" style="margin:8px 0 0"><button class="btn" id="pasteGo">${esc(t("paste_btn"))}</button><button class="linkbtn" id="pasteEx">${esc(t("paste_example"))}</button></div>
    <div id="pasteOut" aria-live="polite"></div>
    <h4>${esc(t("privacy_t"))}</h4><p class="note" style="margin:0 2px">${esc(t("privacy_d"))}</p>`);
  const save = async (patch) => { try { await api("/v1/payments/settings", { method: "PUT", body: patch }); } catch { /* shown by api() */ } };
  $$("[data-mode]").forEach((b) => (b.onclick = async () => { await save({ mode: b.dataset.mode }); openPayConnect(); }));
  $("#payVerify").onchange = (e) => save({ verify: e.target.checked });
  $$("[data-rm]").forEach((b) => (b.onclick = async () => { try { await api(`/v1/payments/devices/${b.dataset.rm}`, { method: "DELETE" }); } catch { return; } openPayConnect(); }));
  if (native) {
    const link = async () => { if (!native.linked) { const r = await api("/v1/payments/devices", { method: "POST", body: { name: native.model || "Android phone", kind: "android" } }); nat.link(r.inbox_url); } };
    const words = (k) => ({ title: t("disc_title_" + k), body: t("disc_body_" + k), agree: t("disc_agree"), cancel: t("disc_cancel") });
    const toggle = async (e, k) => {
      const on = e.target.checked;
      try { if (on) await link(); } catch { e.target.checked = false; return; }
      const st2 = await nat.setCapture(k, on, words(k === "sms" ? "sms" : "notif"));
      e.target.checked = !!st2[k];
      if (on && !st2[k]) toast(t(k === "sms" ? "disc_sms_off" : "disc_notif_off"));
    };
    $("#natSms").onchange = (e) => toggle(e, "sms");
    $("#natNotif").onchange = (e) => toggle(e, "notifications");
  } else {
    $("#mkLink").onclick = async () => {
      let r; try { r = await api("/v1/payments/devices", { method: "POST", body: { name: "iPhone", kind: "iphone" } }); } catch { return; }
      $("#linkOut").innerHTML = `<div class="codebox"><code>${esc(r.inbox_url)}</code><button class="btn sm" id="cpLink">${icon("copy")}${esc(t("link_copy"))}</button></div><p class="note">${esc(t("link_note"))}</p>`;
      $("#cpLink").onclick = () => navigator.clipboard?.writeText(r.inbox_url).then(() => toast(t("copied")));
    };
  }
  $("#pasteEx").onclick = () => { $("#pasteTxt").value = st.mode === "merchant" ? "₹350 received from Lakshmi Devi via PhonePe. UPI Ref 433112345681" : "Dear UPI user A/C X1234 credited by Rs350.00 trf from LAKSHMI DEVI Refno 433112345681 -SBI"; };
  $("#pasteGo").onclick = async () => {
    const text = $("#pasteTxt").value.trim(); if (!text) return;
    const merchant = /phone\s?pe|paytm|google\s?pay|gpay|bharat\s?pe|paid you/i.test(text) && !/a\/c|acct|account/i.test(text);
    let r; try { r = await api("/v1/payments/signals", { method: "POST", body: { text, source: merchant ? "notification" : "sms" } }); } catch { return; }
    const msg = r.status === "recorded" ? t("res_recorded", { amount: inr(r.amount), name: r.payer || t("someone") }) : t("res_" + r.status, { amount: inr(r.amount || 0) });
    $("#pasteOut").innerHTML = `<p class="note res ${r.status}">${esc(msg)}</p>`;
    if (r.command?.reply?.text && S.speak) say(r.command.reply.text, r.command.reply.language);
    S.pay = null;
  };
}

/* ================================================================ the industry tab */
async function loadInd() {
  const v = $("#v-ind"), p = prof();
  if (!v.innerHTML) v.innerHTML = skeleton();
  if (p.tab === "stock") return stockScreen(v, await loadInv());
  const [o, inv] = await Promise.all([loadOps(), loadInv()]);
  if (S.tab !== "ind") return;
  if (p.tab === "orders") {
    const segs = [t("orders"), t("stock_word")];
    if (S.indSeg === 1) return stockScreen(v, inv, segBar(segs));
    const list = o.orders_pending || [];
    v.innerHTML = `${segBar(segs)}
      <div class="sum3" style="margin-top:12px"><div class="lime"><span>${esc(t("pending_orders", { n: "" }).trim())}</span><b class="money">${list.length}</b></div>
        <div><span>${esc(t("total"))}</span><b class="money">₹${short(list.reduce((a, x) => a + (x.total || 0), 0))}</b></div>
        <div class="warn"><span>${esc(t("low"))}</span><b class="money">${inv.totals.low || 0}</b></div></div>
      ${list.map(ocard).join("") || `<div class="empty">${esc(t("all_good"))}</div>`}`;
  } else if (p.tab === "production") {
    const segs = [t("tab_production"), t("materials")];
    if (S.indSeg === 1) return stockScreen(v, inv, segBar(segs));
    const list = o.production || [];
    const open = list.filter((x) => x.status !== "completed"), done = list.filter((x) => x.status === "completed");
    v.innerHTML = `${segBar(segs)}<h2 class="sec">${esc(t("in_progress"))}<small>${open.length}</small></h2>
      ${open.map(pcard).join("") || `<div class="empty">${esc(t("all_good"))}</div>`}
      ${done.length ? `<h2 class="sec">${esc(t("s_completed"))}<small>${done.length}</small></h2>${done.map(pcard).join("")}` : ""}`;
  } else if (p.tab === "fleet") {
    const f = o.fleet || { vehicles: 0, on_road: 0, trips_today: 0, utilization: 0, trips: [], idle: [] };
    v.innerHTML = `<div class="fleet-hero">${arc(f.utilization, 150, "var(--lime)", "var(--s3)", `${f.utilization}%`, t("fleet_use"))}
        <div class="stats"><div>${esc(t("vehicles", { n: "" }).trim())}<b>${f.vehicles}</b></div><div>${esc(t("s_in_transit"))}<b>${f.on_road}</b></div>
        <div>${esc(t("trips_today", { n: "" }).trim())}<b>${f.trips_today}</b></div>
        <div>${esc(t("freight"))}<b class="money">₹${short((f.trips || []).reduce((a, x) => a + (x.freight || 0), 0))}</b></div></div></div>
      ${f.idle?.length ? `<div class="idle">${f.idle.map((r) => `<span>${esc(r)}</span>`).join("")}</div>` : ""}
      <h2 class="sec">${esc(t("trips_today", { n: (f.trips || []).length }))}</h2>
      <div class="lines">${(f.trips || []).map(tripLine).join("") || `<div class="empty">${esc(t("all_good"))}</div>`}</div>`;
  } else if (p.tab === "jobs") {
    const jobs = o.jobs || [], svc = (inv.items || []).filter((i) => i.service);
    const today = jobs.filter((j) => j.today);
    v.innerHTML = `<div class="sum3"><div class="lime"><span>${esc(t("jobs_today"))}</span><b class="money">${today.length}</b></div>
        <div><span>${esc(t("sales_today"))}</span><b class="money">₹${short(today.reduce((a, j) => a + (j.amount || 0), 0))}</b></div>
        <div class="pink"><span>${esc(t("due"))}</span><b class="money">₹${short(jobs.reduce((a, j) => a + Math.max(0, (j.amount || 0) - (j.paid || 0)), 0))}</b></div></div>
      <h2 class="sec">${esc(t("services_list"))}</h2>
      <div class="svc">${svc.map((i) => `<div><b>${esc(i.label || i.name)}</b><span class="money">₹${inr(i.sale_price)}</span></div>`).join("")}</div>
      <h2 class="sec">${esc(t("this_week"))}<small>${jobs.length}</small></h2>
      <div class="lines">${jobs.map(jobLine).join("") || `<div class="empty">${esc(t("all_good"))}</div>`}</div>`;
  }
  wireSeg(v); $$("[data-item]", v).forEach((b) => (b.onclick = () => openItem(b.dataset.item)));
  enter(v);
}
const segBar = (labels) => `<div class="seg" role="tablist" data-ind style="--n:${labels.length};--k:${S.indSeg}">${labels.map((l, i) => `<button role="tab" aria-selected="${S.indSeg === i}" data-s="${i}" class="${S.indSeg === i ? "on" : ""}">${esc(l)}</button>`).join("")}</div>`;
function wireSeg(v) {
  const seg = $(".seg[data-ind]", v); if (!seg) return;
  $$("button", seg).forEach((b) => (b.onclick = () => { seg.style.setProperty("--k", b.dataset.s); S.indSeg = +b.dataset.s; setTimeout(loadInd, RM ? 0 : 180); }));
}
function stockScreen(v, d, top = "") {
  const p = prof(), filters = p.expiry ? ["all", "low", "expiring"] : ["all", "low", "out"];
  if (!filters.includes(S.stockFilter)) S.stockFilter = "all";
  const f = S.stockFilter;
  const tracked = (d.items || []).filter((i) => !i.service);
  const items = tracked.filter((i) => f === "all" || (f === "expiring" ? i.days_to_expiry != null && i.days_to_expiry <= 60 : f === "out" ? i.status === "out" : i.status === f))
    .sort((a, b) => (f === "expiring" ? (a.days_to_expiry ?? 1e9) - (b.days_to_expiry ?? 1e9) : 0));
  v.innerHTML = `${top}<div class="sum3" ${top ? 'style="margin-top:12px"' : ""}><div class="lime"><span>${esc(t("stock_value"))}</span><b class="money">₹${short(d.totals.stock_value || 0)}</b></div>
      <div class="warn"><span>${esc(t("low"))}</span><b class="money">${d.totals.low || 0}</b></div>
      <div class="bad"><span>${esc(p.expiry ? t("expiring") : t("out"))}</span><b class="money">${p.expiry ? d.totals.expiring || 0 : d.totals.out || 0}</b></div></div>
    <div class="seg" role="tablist" data-f style="--n:3;--k:${filters.indexOf(f)}">${filters.map((k) => `<button role="tab" aria-selected="${f === k}" data-f="${k}" class="${f === k ? "on" : ""}">${esc(t(k))}</button>`).join("")}</div>
    ${d.reorder?.length && f === "all" ? `<h2 class="sec">${esc(t("reorder_title"))}</h2><div class="tile lime wide" style="min-height:0"><div class="list">${d.reorder.slice(0, 4).map((i) => `<div><b>${esc(i.label || i.name)}</b><span>+${qty(i.suggested_reorder)} ${esc(i.unit_label || i.unit)}</span></div>`).join("")}</div></div>` : ""}
    <h2 class="sec">${esc(t(p.label))}${canEdit() ? `<button id="addItem">+ ${esc(t("add_item"))}</button>` : ""}</h2>
    ${items.map(stockRow).join("") || `<div class="empty">${tracked.length ? esc(t("all_good")) : `${esc(t("start_empty_hint"))}${canEdit() ? `<br><br><button class="btn lime sm" id="addItem2">+ ${esc(t("add_item"))}</button>` : ""}`}</div>`}`;
  ["#addItem", "#addItem2"].forEach((sel) => { const b = $(sel, v); if (b) b.onclick = openAddItem; });
  $$(".seg[data-f] button", v).forEach((b) => (b.onclick = () => { $(".seg[data-f]", v).style.setProperty("--k", filters.indexOf(b.dataset.f)); S.stockFilter = b.dataset.f; setTimeout(() => stockScreen(v, d, top), RM ? 0 : 180); }));
  wireSeg(v); $$("[data-item]", v).forEach((b) => (b.onclick = () => openItem(b.dataset.item)));
  enter(v);
}
/* only the owner or a manager may change the item list: others never see buttons that would only refuse them */
const canEdit = () => ["owner", "manager"].includes(biz()?.role || "owner");
const priceText = (v, unit) => (v == null || +v === 0 ? "—" : `₹${inr(v)}/${unit}`);
function stockRow(i) {
  const neg = i.below_zero, cls = neg ? "neg" : i.status;
  const pct = neg ? 100 : Math.max(4, Math.min(100, i.reorder_level ? (100 * i.available) / (i.reorder_level * 3) : 70));
  const bits = [priceText(i.sale_price, esc(i.unit_label || i.unit))];
  if (i.reserved) bits.push(esc(t("reserved", { n: qty(i.reserved) })));
  if (!neg && i.days_of_cover != null && i.days_of_cover > 0) bits.push(esc(t("days_left", { n: i.days_of_cover })));
  if (i.days_to_expiry != null) bits.push(esc(t("expires_in", { n: i.days_to_expiry })));
  const tag = neg ? `<span class="tag neg">${esc(t("below_zero"))}</span>` : i.status !== "ok" ? `<span class="tag ${i.status}">${esc(t(i.status))}</span>` : "";
  return `<button class="row ${cls}" data-item="${i.id}"><span class="n"><em>${esc(i.label || i.name)}</em>${tag}</span>
    <span class="money" style="${neg ? "color:var(--bad)" : ""}">${neg ? "−" : ""}${qty(Math.abs(i.available))} <small>${esc(i.unit_label || i.unit)}</small></span>
    <span class="sub">${bits.join(" · ")}</span><div class="bar"><i style="width:${pct}%"></i></div></button>`;
}
function pcard(x) {
  const pct = Math.round(x.pct || 0), chips = [];
  chips.push(`<span class="tag ${x.status === "completed" ? "completed" : x.on_track ? "good" : "behind"}">${esc(x.status === "completed" ? t("s_completed") : x.on_track ? t("on_track") : t("behind"))}</span>`);
  if (x.days_left != null && x.status !== "completed") chips.push(`<span class="tag">${esc(t("due_in", { n: x.days_left }))}</span>`);
  if (x.needed_per_day && x.status !== "completed") chips.push(`<span class="tag">${esc(t("per_day_needed", { n: qty(x.needed_per_day) }))}</span>`);
  return `<div class="pcard">${arc(x.target ? pct : 0, 84, "var(--lime)", "var(--s3)", x.target ? pct + "%" : qty(x.done), "")}
    <div><h3>${esc(x.reference)}</h3><div class="meta">${esc(x.item || "")} · ${x.target ? esc(t("done_of", { done: qty(x.done), target: qty(x.target) })) : qty(x.done)}${x.today ? ` · +${qty(x.today)}` : ""}</div>
    <div class="chips">${chips.join("")}</div></div></div>`;
}
function ocard(o) {
  return `<div class="ocard"><header><b>${esc(o.party || "—")}</b><span class="tag ${o.status}">${esc(t("s_" + o.status))}</span></header>
    <div class="meta">${esc(o.number || "")}${o.invoice ? " · " + esc(o.invoice) : ""} · <span class="money">₹${inr(o.total)}</span></div>
    <ul>${(o.lines || []).map((l) => `<li><span>${esc(l.name)}</span><span>${qty(l.qty)} ${esc(l.unit || "")}${l.short ? ` <span class="short">−${qty(l.short)}</span>` : ""}</span></li>`).join("")}</ul></div>`;
}
const tripLine = (x) => `<div class="line"><span class="ic">${icon("truck")}</span><div><span class="t">${esc(x.vehicle)} · ${esc(x.destination || "")}</span><span class="s">${esc(x.party || "")}${x.completed_at ? " · " + time(x.completed_at) : ""}</span></div><span class="tag ${x.status}">${esc(t("s_" + x.status))}</span></div>`;
const jobLine = (j) => `<div class="line"><span class="ic">${icon("wrench")}</span><div><span class="t">${esc(j.job)}${j.party ? " · " + esc(j.party) : ""}</span><span class="s">${j.today ? time(j.created_at) : day(j.created_at)} · ${esc(j.mode || "")}</span></div><span class="money">₹${inr(j.amount)}</span></div>`;

/* a ring gauge: value 0..100 */
function arc(val, size, fg, bg, big, small) {
  const r = size / 2 - 9, c = 2 * Math.PI * r, v = Math.max(0, Math.min(100, val || 0)), off = c * (1 - v / 100), sw = size > 100 ? 12 : 9;
  return `<span class="gauge-arc" style="width:${size}px;height:${size}px"><svg viewBox="0 0 ${size} ${size}" width="${size}" height="${size}" aria-hidden="true">
    <circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="${bg}" stroke-width="${sw}"/>
    <circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="${fg}" stroke-width="${sw}" stroke-linecap="round" stroke-dasharray="${c}" stroke-dashoffset="${off}" transform="rotate(-90 ${size / 2} ${size / 2})" class="ring-draw" style="--c:${c};--off:${off}"/></svg>
    <span class="center"><b style="font-size:${size > 100 ? 28 : 18}px">${esc(big)}</b>${small ? `<span>${esc(small)}</span>` : ""}</span></span>`;
}

const UNITS = ["kg", "g", "l", "pcs", "packet", "bag", "box", "bottle", "strip", "m", "dozen", "crate", "carton", "ton", "roll"];
function openAddItem() {
  openSheet(`<h3>${esc(t("add_item"))}</h3>
    <label class="field"><span>${esc(t("item_name"))}</span><input id="aiName" maxlength="80" autocomplete="off"></label>
    <div class="field"><span>${esc(t("unit"))}</span><div class="unitpick">${UNITS.map((u, i) => `<button data-u="${u}" class="${i === 0 ? "on" : ""}">${esc(u)}</button>`).join("")}</div></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px"><label class="field"><span>${esc(t("price"))}</span><input id="aiPrice" inputmode="decimal"></label>
      <label class="field"><span>${esc(t("opening_stock"))}</span><input id="aiStock" inputmode="decimal" value="0"></label></div>
    <div class="err" id="aiErr"></div><button class="btn lime wide" id="aiGo">${esc(t("add"))}</button>`);
  let unit = "kg";
  $$(".unitpick button").forEach((b) => (b.onclick = () => { unit = b.dataset.u; $$(".unitpick button").forEach((x) => x.classList.toggle("on", x === b)); }));
  setTimeout(() => $("#aiName")?.focus(), 300);
  $("#aiGo").onclick = async () => {
    const name = $("#aiName").value.trim(), price = parseFloat($("#aiPrice").value), stock = parseFloat($("#aiStock").value) || 0;
    if (name.length < 2) { $("#aiErr").textContent = t("name_too_short"); return; }
    await itemAction(() => api("/v1/inventory/items", { body: { name, unit, sale_price: isFinite(price) ? price : null, stock, reorder_level: 0 } }), t("item_added"));
  };
}

/* one item: add stock by voice, rename, fold a duplicate into the real item, or take it off the list */
function openItem(id) {
  const it = (S.inv?.items || []).find((x) => x.id === id); if (!it) return;
  const others = (S.inv.items || []).filter((x) => x.id !== id && !x.service);
  openSheet(`<h3>${esc(it.label || it.name)}</h3>
    <div class="sum3" style="grid-template-columns:1fr 1fr"><div class="${it.below_zero ? "bad" : "lime"}"><span>${esc(t("stock_word"))}</span><b class="money">${it.below_zero ? "−" : ""}${qty(Math.abs(it.available))} ${esc(it.unit_label || it.unit)}</b></div>
      <div><span>₹/${esc(it.unit_label || it.unit)}</span><b class="money">${it.sale_price ? "₹" + inr(it.sale_price) : "—"}</b></div></div>
    ${it.below_zero ? `<p class="note" style="margin:0 2px 12px">${esc(t("below_zero_note"))}</p>` : ""}
    <button class="opt" id="iAdd"><span class="ic">${icon("mic")}</span><span><b>${esc(t("qa_stock_in"))}</b><small>${esc(t("ex_stock_in_t", { qty: qty(it.suggested_reorder || 10), unit: it.unit_label || it.unit, item: spoken(it.label || it.name) }))}</small></span></button>
    ${canEdit() ? `<button class="opt" id="iRen"><span class="ic">${icon("edit")}</span><span><b>${esc(t("edit_item"))}</b><small>${esc(it.name)}</small></span></button>
    <div id="renBox" class="reveal" hidden><label class="field"><span>${esc(t("item_name"))}</span><input id="renIn" maxlength="80" value="${esc(it.name)}"></label>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px"><label class="field"><span>${esc(t("price"))}</span><input id="renPrice" inputmode="decimal" value="${it.sale_price ?? ""}"></label>
      <label class="field"><span>${esc(t("reorder_level"))}</span><input id="renReorder" inputmode="decimal" value="${it.reorder_level ?? ""}"></label></div>
      <div class="err" id="renErr"></div><button class="btn lime wide" id="renGo">${esc(t("save"))}</button></div>` : ""}
    ${canEdit() && others.length ? `<button class="opt" id="iMerge"><span class="ic">${icon("merge")}</span><span><b>${esc(t("merge_into"))}</b><small>${esc(t("merge_hint"))}</small></span></button>
      <div id="mergeBox" hidden>${others.map((o) => `<button class="opt" data-into="${o.id}"><span><b>${esc(o.label || o.name)}</b><small>${qty(o.available)} ${esc(o.unit_label || o.unit)}</small></span></button>`).join("")}</div>` : ""}
    ${canEdit() ? `<button class="opt" id="iDel"><span class="ic" style="color:var(--bad)">${icon("trash")}</span><span><b style="color:var(--bad)">${esc(t("remove_item"))}</b><small>${esc(t("remove_hint"))}</small></span></button>` : ""}`);
  $("#iAdd").onclick = (e) => { closeSheet(); startListening(e, { say: t("ex_stock_in_t", { qty: qty(it.suggested_reorder || 10), unit: it.unit_label || it.unit, item: spoken(it.label || it.name) }) }); };
  if (!canEdit()) return;
  $("#iRen").onclick = () => { $("#renBox").hidden = false; $("#renIn").focus(); };
  $("#renGo").onclick = async () => {
    const name = $("#renIn").value.trim(), price = parseFloat($("#renPrice").value), reo = parseFloat($("#renReorder").value);
    if (name.length < 2) { $("#renErr").textContent = t("name_too_short"); return; }
    const body = { name };
    if (isFinite(price) && price >= 0) body.sale_price = price;
    if (isFinite(reo) && reo >= 0) body.reorder_level = reo;
    await itemAction(() => api(`/v1/inventory/items/${id}`, { method: "PATCH", body }), t("saved"));
  };
  const m = $("#iMerge"); if (m) m.onclick = () => { $("#mergeBox").hidden = false; };
  $$("[data-into]").forEach((b) => (b.onclick = () => itemAction(() => api(`/v1/inventory/items/${id}/merge`, { body: { into: b.dataset.into } }), t("merged"))));
  if ($("#iDel")) $("#iDel").onclick = (e) => {
    const b = e.currentTarget;
    if (!b.dataset.sure) { b.dataset.sure = "1"; $("small", b).textContent = t("remove_confirm"); return; }
    itemAction(() => api(`/v1/inventory/items/${id}`, { method: "DELETE" }), t("removed"));
  };
}
async function itemAction(fn, done) {
  try { await fn(); closeSheet(); toast(done); S.dash = null; S.inv = null; if (S.tab === "ind") loadInd(); else loadHome(); }
  catch (e) { toast(e.status === 403 ? t("owner_only") : e.message); }
}

/* ================================================================ talk */
function renderTalk() {
  const v = $("#v-talk");
  const k = S.kpis || S.dash?.summary;
  v.innerHTML = `<div class="kstrip" id="kstrip">${kstrip(k)}</div><div id="convo"></div>`;
  if (!k) api(`/v1/dashboard?lang=${S.lang}`).then((d) => { S.dash = d; S.kpis = d.summary; const ks = $("#kstrip"); if (ks) ks.innerHTML = kstrip(d.summary); }).catch(() => {});
  const c = $("#convo");
  if (!S.convo.length) {
    const ex = (S.dash?.examples || []).slice(0, 3);
    c.innerHTML = `<div class="card" style="margin-top:8px;text-align:center"><p style="margin:4px 0 14px;color:var(--muted)">${esc(t("empty_talk"))}</p>
      <div class="tries" style="flex-direction:column;align-items:stretch">${(ex.length ? ex : [t("ex_sale"), t("ex_payment"), t("ex_ask")]).map((e) => `<button class="try" style="max-width:none">${esc(e)}</button>`).join("")}</div></div>`;
    $$(".try", c).forEach((b) => (b.onclick = () => send(b.textContent, "text")));
  }
  S.convo.forEach((turn, i) => c.appendChild(turnEl(turn, false, i === S.convo.length - 1)));
  if (S.tab === "talk") requestAnimationFrame(() => { const lastYou = $$(".you", c).pop(); const b = $("#body"); b.scrollTop = lastYou ? topIn(b, lastYou) - 78 : 0; });
}
const thirdKpi = () => (prof().tab === "stock" ? ["low_stock_alerts", "low_stock_count"] : ["profit_today", "profit_today"]);
function kstrip(k) {
  if (!k) return "";
  const [lbl, key] = thirdKpi();
  return `<div><span>${esc(t("sales_today"))}</span><b class="money" data-k="sales_today">₹${inr(k.sales_today)}</b></div>
          <div><span>${esc(t("outstanding"))}</span><b class="money" data-k="outstanding">₹${inr(k.outstanding)}</b></div>
          <div><span>${esc(t(lbl))}</span><b class="money" data-k="${key}">${key === "low_stock_count" ? k[key] : money(k[key])}</b></div>`;
}
let TURN_ID = 0;
function turnEl(turn, animate, latest = true) {
  const wrap = document.createElement("div");
  turn.id = turn.id || ++TURN_ID; wrap.dataset.turn = turn.id;
  if (turn.role === "you") {
    wrap.className = "you";
    wrap.innerHTML = `<p>${esc(turn.text)}</p><span class="via ${turn.channel}"><span class="dot"></span>${esc(viaLabel(turn.channel))}</span>`;
    return wrap;
  }
  wrap.className = "bos";
  const r = turn.result;
  if (!r) {
    clearInterval(turn.timer);
    const st = [["st_heard", "mic"], ["st_understood", "brain"], ["st_matched", "link"], ["st_checked", "shield"], ["st_books", "receipt"], ["st_reply", "speaker"]];
    wrap.innerHTML = `<span class="av">b</span><div class="slip"><div class="pipe"><div class="ph"><i></i>${esc(t("bos_on_it"))}</div>
      <div class="stages">${st.map(([k, ic]) => `<span><b>${icon(ic, 2)}</b>${esc(t(k))}</span>`).join("")}</div></div></div>`;
    const spans = $$(".stages span", wrap); let k = 0;
    const tick = () => { spans.forEach((x, j) => { x.classList.toggle("done", j < k); x.classList.toggle("hot", j === k); }); k = Math.min(k + 1, spans.length - 1); };
    tick(); turn.timer = setInterval(tick, RM ? 1e6 : 260);
    return wrap;
  }
  clearInterval(turn.timer);
  const trace = (r.trace || []).filter((x) => x.agent !== "You");
  wrap.innerHTML = `<span class="av">b</span><div class="slip ${latest ? "open" : ""} ${animate ? "run" : ""}">
      <div class="reply"><span>${esc(r.reply.text)}</span><button class="speak" aria-label="${esc(t("play_reply"))}">${icon("speaker")}</button></div>
      ${r.cards?.length ? `<div class="receipts">${r.cards.map(cardEl).join("")}</div>` : ""}
      ${r.status === "needs_confirmation" ? confirmActions(r) : ""}
      ${r.status === "executed" && r.undo_available ? `<div class="actions"><button class="linkbtn" data-a="undo">${icon("undo")} ${esc(t("undo"))}</button></div>` : ""}
      ${trace.length ? `<button class="how" aria-expanded="${latest}"><b>${esc(t("how_bos"))}</b> · ${esc(t("agents_count", { n: trace.length }))}${r.latency_ms ? ` · ${r.latency_ms} ms` : ""}<span class="chev"></span></button>
      <ul class="agents" style="--p:${animate ? 0 : 1}">${trace.map((x) => `<li class="${animate ? "pending" : statusCls(x)}"><span class="tick">${icon("check", 3)}</span><span><b>${esc(x.agent)}</b> ${esc(x.title)}${x.ms != null ? `<span class="ms">${x.ms} ms</span>` : ""}<span class="d">${esc(x.detail || "")}</span></span></li>`).join("")}</ul>` : ""}
    </div>`;
  const sp = $(".speak", wrap); sp.onclick = () => say(r.reply.text, r.reply.language, true, sp);
  $$("[data-a]", wrap).forEach((b) => (b.onclick = () => followUp(b.dataset.a, r, b)));
  const how = $(".how", wrap);
  if (how) how.onclick = () => { const sl = $(".slip", wrap); sl.dataset.touched = "1"; sl.classList.toggle("open"); how.setAttribute("aria-expanded", sl.classList.contains("open")); };
  const fill = $(".fill", wrap);
  if (fill) fill.onsubmit = (e) => { e.preventDefault(); const val = $("input", fill).value.trim(); if (val) followUp("fill", r, $("button", fill), val); };
  return wrap;
}
function confirmActions(r) {
  const why = r.confirmation?.reason;
  if (why === "missing_amount" || why === "missing_party") {
    const amt = why === "missing_amount";
    return `<form class="actions fill"><input ${amt ? 'inputmode="decimal" placeholder="₹"' : `placeholder="${esc(t("name"))}"`} aria-label="${esc(amt ? t("amount_label") : t("name"))}" autocomplete="off">
      <button class="btn lime" type="submit">${esc(t("save"))}</button><button class="btn" type="button" data-a="no">${esc(t("cancel"))}</button></form>`;
  }
  return `<div class="actions"><button class="btn lime" data-a="yes">${icon("check", 2.4)} ${esc(t("confirm_yes"))}</button><button class="btn" data-a="no">${esc(t("cancel"))}</button></div>`;
}
const statusCls = (x) => x.status === "waiting" ? "done wait" : x.status === "blocked" || x.status === "error" ? "done blocked" : "done";
function cardEl(c) {
  const wa = c.meta?.whatsapp ? `<a href="${esc(c.meta.whatsapp)}" target="_blank" rel="noopener">${esc(t("remind"))}</a>` : "";
  const tone = { positive: "good", negative: "bad" }[c.tone] || c.tone || "neutral";
  const ic = { good: "check", warning: "info", bad: "alert", neutral: "info" }[tone] || "info";
  return `<div class="receipt ${tone}"><span class="ic">${icon(ic, 2.2)}</span><b>${esc(c.title)}</b>${c.amount != null ? `<span class="money" data-v="${c.amount}">${money(c.amount)}</span>` : "<span></span>"}<small>${esc(c.subtitle || "")}${wa ? " · " : ""}${wa}</small></div>`;
}
async function send(text, channel) {
  text = (text || "").trim(); if (!text) return;
  stopSpeaking();
  S.convo.push({ role: "you", text, channel }); const bos = { role: "bos", result: null }; S.convo.push(bos);
  if (S.tab !== "talk") go("talk"); else renderTalk();
  $("#body").scrollTop = 1e6;
  let r;
  try { r = await api("/v1/commands", { body: { text, channel, language: S.lang } }); }
  catch (e) { r = { reply: { text: e.message === "network" ? t("error_network") : e.message, language: S.lang }, trace: [], cards: [], status: "failed" }; }
  bos.result = r; landResult(bos);
}
function landResult(turn) {
  const c = $("#convo"); if (!c) return;
  // the reply replaces ITS OWN "BOS is on it" slot: with two sentences in flight, the first answer must not
  // overwrite the second one's placeholder
  const slot = turn.id ? $(`[data-turn="${turn.id}"]`, c) : null;
  $$(".slip.open", c).forEach((sl) => { sl.classList.remove("open"); const h = $(".how", sl); if (h) h.setAttribute("aria-expanded", "false"); });
  const isLast = !slot || slot === c.lastElementChild;
  const el = turnEl(turn, true, isLast);
  if (slot) c.replaceChild(el, slot); else c.appendChild(el);
  const you = el.previousElementSibling, body = $("#body");
  if (isLast) body.scrollTop = topIn(body, you || el) - 78;
  panel(turn.result);
  runPipeline(el, turn.result);
}
/* the automation, made visible: each agent ticks in order, then the answer writes itself in */
async function runPipeline(wrap, r) {
  const slip = $(".slip", wrap), list = $(".agents", wrap), lis = $$(".agents li", wrap);
  const trace = (r.trace || []).filter((x) => x.agent !== "You");
  for (let i = 0; i < lis.length; i++) {
    lis[i].className = "active"; await wait(lis.length > 8 ? 95 : 125);
    lis[i].className = statusCls(trace[i]); list.style.setProperty("--p", (i + 1) / lis.length);
  }
  await wait(120);
  const rep_ = $(".reply > span", wrap);
  if (rep_ && !RM) { let k = 0; rep_.innerHTML = r.reply.text.split(/(\s+)/).map((w) => (/^\s+$/.test(w) ? w : `<span class="w" style="--k:${Math.min(k++, 60)}">${esc(w)}</span>`)).join(""); }
  slip.classList.remove("run");
  const rc = $(".receipts", wrap);
  if (rc) { stagger(rc, "rise"); $$(".receipt .money", rc).forEach((m) => { const v = +m.dataset.v; if (v) countTo(m, v, "money", 0, 800); }); }
  const act = $(".actions", wrap); if (act) stagger(act, "rise");
  say(r.reply?.text, r.reply?.language || S.lang, false, $(".speak", wrap));
  if (r.kpis) { updateKpis(r.kpis); S.dash = null; S.inv = null; S.ops = null; }
  if (r.status === "executed" || r.status === "answered") { wrap.classList.remove("burst"); void wrap.offsetWidth; wrap.classList.add("burst"); }
  else if (r.status === "needs_confirmation") { slip.classList.add("hold"); const inp = $(".fill input", wrap); if (inp) setTimeout(() => inp.focus(), 300); }
  else if (r.status === "failed" || r.status === "not_understood") slip.classList.add("fail");
  if (r.status === "undone") {
    const prev = $$(".bos .slip", $("#convo")).slice(0, -1).reverse().find((x) => $(".receipts", x) && !$(".receipt.voided", x));
    if (prev) $$(".receipt", prev).forEach((x, i) => setTimeout(() => x.classList.add("voided"), RM ? 0 : i * 120));
  }
  await wait(1700);
  if (!slip.dataset.touched && $$(".bos", $("#convo")).pop() !== wrap) return;
  if (!slip.dataset.touched && lis.length) { slip.classList.remove("open"); const h = $(".how", wrap); if (h) h.setAttribute("aria-expanded", "false"); }
}
async function followUp(a, r, btn, value) {
  btn.disabled = true;
  const bos = { role: "bos", result: null };
  try {
    let res;
    if (a === "fill") {
      const amt = r.confirmation?.reason === "missing_amount";
      const num = parseFloat(String(value).replace(/[^\d.]/g, ""));
      if (amt && !(num > 0)) { btn.disabled = false; toast(t("amount_needed")); return; }
      S.convo.push({ role: "you", text: amt ? "₹" + inr(num) : value, channel: "text" }); S.convo.push(bos); renderTalk();
      res = await api(`/v1/commands/${r.command_id}/confirm`, { body: amt ? { amount: num } : { party: value } });
    } else if (a === "yes") { S.convo.push({ role: "you", text: t("confirm_yes"), channel: "text" }); S.convo.push(bos); renderTalk(); res = await api(`/v1/commands/${r.command_id}/confirm`, { body: {} }); }
    else if (a === "no") { S.convo.push({ role: "you", text: t("cancel"), channel: "text" }); S.convo.push(bos); renderTalk(); res = await api(`/v1/commands/${r.command_id}/cancel`, { body: {} }); }
    else {      // undo THIS entry, not whatever happens to be the latest
      S.convo.push({ role: "you", text: t("undo"), channel: "text" }); S.convo.push(bos); renderTalk();
      res = await api(`/v1/commands/undo?command_id=${encodeURIComponent(r.command_id)}`, { body: {} });
    }
    bos.result = res; landResult(bos);
  } catch (e) {
    S.convo = S.convo.filter((x) => x !== bos); renderTalk(); btn.disabled = false; toast(e.message);
  }
}
function updateKpis(k) {
  const old = S.kpis; S.kpis = k;
  const strip = $("#kstrip"); if (!strip) return;
  if (!strip.innerHTML) { strip.innerHTML = kstrip(k); return; }
  $$("[data-k]", strip).forEach((el) => {
    const key = el.dataset.k, from = old ? old[key] : 0, to = k[key];
    if (from === to || to == null) return;
    const tile = el.parentElement;
    tile.classList.remove("flash"); void el.offsetWidth; tile.classList.add("flash");
    countTo(el, to, key === "low_stock_count" ? "int" : "money", from || 0, 700);
    const diff = to - (from || 0), chip = document.createElement("span");
    chip.className = "kdelta" + (diff < 0 ? " neg" : "");
    chip.textContent = (diff > 0 ? "+" : "−") + (key === "low_stock_count" ? Math.abs(diff) : "₹" + inr(Math.abs(diff)));
    tile.appendChild(chip); setTimeout(() => chip.remove(), 1650);
  });
}
function topIn(box, el) { return el.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop; }

/* ---------------- dock: the Wispr Flow target ---------------- */
function wireDock() {
  const inp = $("#cmd");
  inp.oninput = (e) => {
    const grew = inp.value.length - S.lastLen;
    // Dictation tools insert whole phrases at once; typing adds one character at a time.
    if (e.inputType === "insertFromPaste" || e.inputType === "insertReplacementText" || (e.data && e.data.length >= 8) || grew >= 8) S.wispr = true;
    if (!inp.value) S.wispr = false;
    S.lastLen = inp.value.length;
    const tag = $("#flowTag"); tag.hidden = !S.wispr; tag.textContent = S.wispr ? "● " + t("via_wispr") : "";
  };
  $("#dock").onsubmit = (e) => {
    e.preventDefault(); const text = inp.value; const ch = S.wispr ? "wispr" : "text";
    inp.value = ""; S.wispr = false; S.lastLen = 0; $("#flowTag").hidden = true; send(text, ch);
  };
}

/* ================================================================ dues */
const AVC = ["var(--lime)", "var(--pink)", "var(--lav)", "var(--teal)", "var(--peach)", "var(--mint)"];
async function loadDues() {
  const v = $("#v-dues");
  if (!v.innerHTML) v.innerHTML = skeleton();
  let d; try { d = await api(`/v1/collections?lang=${S.lang}`); } catch { failView(v, loadDues); return; }
  if (S.tab !== "dues") return;
  S.lastDues = d.receivables;
  const initials = (n) => n.replace(/[^\p{L}\s]/gu, "").split(/\s+/).filter(Boolean).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  v.innerHTML = `<div class="tile pink wide" style="min-height:0;padding:20px">
      <span class="label" style="margin:0">${esc(t("total_outstanding"))}</span><span class="money" style="font-size:38px" data-count="${d.totals.outstanding}">₹${inr(d.totals.outstanding)}</span>
      <span style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px"><span class="pill" style="background:rgba(16,16,20,.12)">${esc(t("overdue"))} ₹${short(d.totals.overdue)}</span><span class="pill" style="background:rgba(16,16,20,.12)">${esc(t("collected_week"))} ₹${short(d.totals.collected_7d)}</span></span></div>
    <h2 class="sec">${esc(t("tab_dues"))}<small>${d.receivables.length}</small></h2>
    ${d.receivables.map((r, i) => `<div class="row withav">
        <span class="av2" style="background:${AVC[i % AVC.length]}">${esc(initials(r.name))}</span>
        <span class="n"><em>${esc(r.name)}</em><span class="tag ${r.status === "overdue" ? (r.risk === "high" ? "high" : "overdue") : "ok"}">${esc(r.status === "overdue" ? t("overdue") : t("due"))}</span></span>
        <span class="money">₹${inr(r.balance)}</span>
        <span class="sub">${esc(t("days", { n: r.days }))} · ${esc(r.recommendation)}</span>
        <div class="rowbtns">${r.whatsapp ? `<a class="btn sm wa" href="${esc(r.whatsapp)}" target="_blank" rel="noopener">${icon("wa")}WhatsApp</a>` : ""}
          <button class="btn sm" data-pay="${esc(r.name)}">${esc(t("record_payment"))}</button><button class="btn sm" data-k="${r.party_id}">${esc(t("khata"))}</button></div>
      </div>`).join("") || `<div class="empty">${esc(t("all_good"))}</div>`}`;
  $$("[data-pay]", v).forEach((b) => (b.onclick = (e) => startListening(e, { say: t("ex_paid_t", { name: b.dataset.pay }) })));
  $$("[data-k]", v).forEach((b) => (b.onclick = () => openKhata(b.dataset.k)));
  enter(v);
}
async function openKhata(id) {
  let d; try { d = await api(`/v1/parties/${id}`); } catch { return; }
  const dues = (S.lastDues || []).find((x) => x.party_id === id);
  openSheet(`<h3>${esc(d.party.name)}</h3><div class="sum3" style="grid-template-columns:1fr 1fr"><div class="pink"><span>${esc(t("due"))}</span><b class="money">₹${inr(d.party.balance)}</b></div><div><span>${esc(t("overdue"))}</span><b class="money">${esc(t("days", { n: d.party.days }))}</b></div></div>
    ${dues?.whatsapp ? `<div class="actions" style="margin:0 0 12px"><a class="btn wa" href="${esc(dues.whatsapp)}" target="_blank" rel="noopener">${icon("wa")}${esc(t("remind"))}</a></div>` : ""}
    <div class="lines">${d.ledger.map((e) => `<div class="line ${e.void ? "void" : ""}"><div><span class="t">${esc(e.note || "")}${e.items ? " · " + esc(e.items) : ""}</span><span class="s">${day(e.created_at)} · ₹${inr(e.balance_after)}</span></div><span class="money" style="color:${e.direction === "debit" ? "var(--pink)" : "var(--good)"}">${e.direction === "debit" ? "+" : "−"}₹${inr(e.amount)}</span></div>`).join("") || `<div class="empty">—</div>`}</div>`);
}

/* ================================================================ insights (from the mesh card) */
async function loadInsights() {
  const v = $("#v-insights");
  if (!v.innerHTML) v.innerHTML = skeleton();
  let d; try { d = await api(`/v1/analytics?days=${S.insightDays}`); } catch { failView(v, loadInsights); return; }
  if (S.tab !== "insights") return;
  const h = d.health, L = d.lending;
  v.innerHTML = `<button class="back" id="insBack">${icon("back", 2.2)}${esc(t("back"))}</button>
    <div class="hello" style="margin-top:0"><b>${esc(t("ai_report"))}</b><span>${esc(biz()?.name || "")}</span></div>
    <div class="seg" style="--n:3;--k:${[7, 30, 90].indexOf(S.insightDays)}">${[7, 30, 90].map((n) => `<button data-d="${n}" class="${S.insightDays === n ? "on" : ""}">${n}d</button>`).join("")}</div>
    <div class="sum3" style="margin-top:12px"><div class="lime"><span>${esc(t("revenue"))}</span><b class="money">₹${short(d.totals.sales)}</b></div>
      <div><span>${esc(t("profit"))}</span><b class="money">₹${short(d.totals.profit)}</b></div>
      <div class="pink"><span>${esc(t("expenses"))}</span><b class="money">₹${short(d.totals.expenses)}</b></div></div>
    <h2 class="sec">${esc(t("revenue"))} &amp; ${esc(t("profit"))}</h2><div class="chart" id="c1"></div>
    <h2 class="sec">${esc(t("cash_flow"))}</h2><div class="chart" id="c2"></div>
    <h2 class="sec">${esc(t("forecast"))}</h2><div class="chart" id="c3"></div>
    <h2 class="sec">${esc(t("health"))}</h2>
    <div class="chart"><div class="gauge">${arc(h.score, 130, "var(--lime)", "var(--s3)", String(h.score), h.label)}<div class="comp">${Object.entries(h.components).map(([k, val]) => `<span>${esc(k)}</span><b>${val}</b><div class="bar"><i style="width:${val}%"></i></div>`).join("")}</div></div></div>
    <h2 class="sec">${esc(t("lending"))}</h2>
    <div class="lend"><span class="label">${esc(t("working_capital"))}</span><span class="money" data-count="${L.indicative_working_capital}">₹${inr(L.indicative_working_capital)}</span><small>${esc(L.band)} · ${L.score}/100 · ${esc(t("indicative"))}</small></div>
    <h2 class="sec">${esc(t("top_items"))}</h2><div class="lines">${d.top_items.map((i) => `<div class="line"><div><span class="t">${esc(i.name)}</span></div><span class="money">₹${inr(i.amount)}</span></div>`).join("") || `<div class="empty">—</div>`}</div>
    <h2 class="sec">${esc(t("expense_breakdown"))}</h2><div class="lines">${d.expenses_by_category.map((i) => `<div class="line"><div><span class="t">${esc(i.category)}</span></div><span class="money">₹${inr(i.amount)}</span></div>`).join("") || `<div class="empty">—</div>`}</div>`;
  $("#insBack").onclick = () => go("home");
  $$(".seg button", v).forEach((b) => (b.onclick = () => { $(".seg", v).style.setProperty("--k", [7, 30, 90].indexOf(+b.dataset.d)); S.insightDays = +b.dataset.d; setTimeout(loadInsights, RM ? 0 : 180); }));
  lineChart($("#c1"), d.series, [{ k: "sales", label: t("revenue"), c: "var(--series-1)" }, { k: "profit", label: t("profit"), c: "var(--series-2)" }]);
  barChart($("#c2"), d.series.slice(-14), [{ k: "cash_in", label: t("cash_in"), c: "var(--series-1)" }, { k: "cash_out", label: t("cash_out"), c: "var(--series-out)" }]);
  const today = new Date(); const fc = d.forecast.next_7_days.map((val, i) => { const dt = new Date(today); dt.setDate(dt.getDate() + i + 1); return { date: dt.toISOString().slice(0, 10), sales: val }; });
  lineChart($("#c3"), [...d.series.slice(-14), ...fc.map((x) => ({ ...x, forecast: true }))], [{ k: "sales", label: t("forecast"), c: "var(--series-1)" }], 14);
  $$(".comp .bar i", v).forEach((b, i) => b.style.setProperty("--i", i));
  enter(v);
}
function spark(week) {
  const vals = week.map((w) => w.sales || 0);
  if (vals.length < 2) return "";
  const max = Math.max(...vals, 1), W = 120, H = 46;
  const pts = vals.map((v, i) => `${(i * W) / (vals.length - 1)},${H - 5 - (v / max) * (H - 12)}`);
  const [lx, ly] = pts[pts.length - 1].split(",");
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" aria-label="${esc(t("this_week"))}"><polyline pathLength="1" points="${pts.join(" ")}" fill="none" stroke="#fff" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/><circle cx="${lx}" cy="${ly}" r="4.5" fill="#fff"/></svg>`;
}
function axisFor(max) { const step = Math.pow(10, Math.floor(Math.log10(max || 1))); const nice = [1, 2, 2.5, 5, 10].map((m) => m * step).find((s) => max / s <= 4) || step * 10; return { top: Math.ceil((max || 1) / nice) * nice, step: nice }; }
function lineChart(el, data, series, splitAt = null) {
  const W = 360, H = 170, L = 40, R = 46, T = 10, B = 22;
  const vals = data.flatMap((d) => series.map((s) => d[s.k] || 0));
  const { top, step } = axisFor(Math.max(...vals, 1)); const bot = Math.min(0, ...vals);
  const x = (i) => L + (i * (W - L - R)) / Math.max(1, data.length - 1), y = (v) => T + ((top - v) * (H - T - B)) / (top - bot || 1);
  let g = "";
  for (let v = bot < 0 ? -step : 0; v <= top; v += step) g += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--rule)" stroke-width="1"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end" font-size="10" fill="var(--ink-3)">${short(v)}</text>`;
  [0, Math.floor((data.length - 1) / 2), data.length - 1].forEach((i) => { const dt = new Date(data[i].date); g += `<text x="${x(i)}" y="${H - 6}" text-anchor="middle" font-size="10" fill="var(--ink-3)">${dt.getDate()} ${dt.toLocaleString(BCP[S.lang], { month: "short" })}</text>`; });
  let lines = "", labels = ""; const usedY = [];
  series.forEach((s) => {
    const pts = data.map((d, i) => `${x(i)},${y(d[s.k] || 0)}`);
    if (splitAt != null) {
      lines += `<polyline class="draw" pathLength="1" points="${pts.slice(0, splitAt).join(" ")}" fill="none" stroke="${s.c}" stroke-width="2" stroke-linejoin="round"/>`;
      lines += `<polyline class="fc" points="${pts.slice(splitAt - 1).join(" ")}" fill="none" stroke="${s.c}" stroke-width="2" stroke-dasharray="5 4"/>`;
    } else lines += `<polyline class="draw" pathLength="1" points="${pts.join(" ")}" fill="none" stroke="${s.c}" stroke-width="2" stroke-linejoin="round"/>`;
    const last = data[data.length - 1][s.k] || 0;
    let ly = y(last) + 4;
    while (usedY.some((u) => Math.abs(u - ly) < 12)) ly += 12;
    usedY.push(ly);
    labels += `<circle class="dot-in" cx="${x(data.length - 1)}" cy="${y(last)}" r="4" fill="${s.c}" stroke="var(--s1)" stroke-width="2"/><text class="fc" x="${x(data.length - 1) + 7}" y="${ly}" font-size="10.5" font-weight="600" fill="var(--muted)">${short(last)}</text>`;
  });
  el.innerHTML = `<div class="legend">${series.map((s) => `<span><i style="background:${s.c}"></i>${esc(s.label)}</span>`).join("")}${splitAt != null ? `<span>- - ${esc(t("forecast"))}</span>` : ""}</div>
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(series.map((s) => s.label).join(", "))}">${g}${lines}${labels}<line data-xh x1="0" x2="0" y1="${T}" y2="${H - B}" stroke="var(--muted)" stroke-width="1" opacity="0"/><rect x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="transparent" class="hit"/></svg>`;
  hover(el, data, series, x, W);
}
function barChart(el, data, series) {
  const W = 360, H = 170, L = 40, R = 8, T = 10, B = 22;
  const { top, step } = axisFor(Math.max(...data.flatMap((d) => series.map((s) => d[s.k] || 0)), 1));
  const bw = (W - L - R) / data.length, inner = (bw - 4) / series.length;
  const y = (v) => T + ((top - v) * (H - T - B)) / top;
  let g = "";
  for (let v = 0; v <= top; v += step) g += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--rule)"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end" font-size="10" fill="var(--ink-3)">${short(v)}</text>`;
  let bars = "";
  data.forEach((d, i) => series.forEach((s, j) => { const v = d[s.k] || 0, h = Math.max(0, y(0) - y(v)); bars += `<rect class="gbar" style="--i:${i}" x="${L + i * bw + 2 + j * inner}" y="${y(v)}" width="${Math.max(1, inner - 2)}" height="${h}" rx="3" fill="${s.c}"/>`; }));
  [0, data.length - 1].forEach((i) => { const dt = new Date(data[i].date); g += `<text x="${L + i * bw + bw / 2}" y="${H - 6}" text-anchor="middle" font-size="10" fill="var(--ink-3)">${dt.getDate()} ${dt.toLocaleString(BCP[S.lang], { month: "short" })}</text>`; });
  const tot = (k) => data.reduce((a, d) => a + (d[k] || 0), 0);
  el.innerHTML = `<div class="legend">${series.map((s) => `<span><i style="background:${s.c}"></i>${esc(s.label)} ₹${short(tot(s.k))}</span>`).join("")}</div><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(series.map((s) => s.label).join(", "))}">${g}${bars}<line data-xh x1="0" x2="0" y1="${T}" y2="${H - B}" stroke="var(--muted)" opacity="0"/><rect x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="transparent" class="hit"/></svg>`;
  hover(el, data, series, (i) => L + i * bw + bw / 2, W);
}
function hover(el, data, series, x, W) {
  const svg = $("svg", el), hit = $(".hit", el), xh = $("[data-xh]", el), tip = $("#tip");
  const move = (e) => {
    const b = svg.getBoundingClientRect(), px = ((e.clientX - b.left) / b.width) * W;
    let i = 0, best = 1e9; data.forEach((_, k) => { const dd = Math.abs(x(k) - px); if (dd < best) { best = dd; i = k; } });
    xh.setAttribute("x1", x(i)); xh.setAttribute("x2", x(i)); xh.setAttribute("opacity", 0.6);
    const d = data[i]; const dt = new Date(d.date);
    tip.innerHTML = `${dt.getDate()} ${dt.toLocaleString(BCP[S.lang], { month: "short" })}${d.forecast ? ` (${esc(t("forecast"))})` : ""}<br>${series.map((s) => `${esc(s.label)}: ₹${inr(d[s.k] || 0)}`).join("<br>")}`;
    tip.style.display = "block"; tip.style.left = e.clientX + 12 + "px"; tip.style.top = e.clientY - 10 + "px";
  };
  hit.addEventListener("mousemove", move); hit.addEventListener("touchmove", (e) => move(e.touches[0]), { passive: true });
  const hide = () => { tip.style.display = "none"; xh.setAttribute("opacity", 0); };
  hit.addEventListener("mouseleave", hide); hit.addEventListener("touchend", hide);
}

/* ================================================================ voice in: the recorder
   Opens as a circle growing out of the mic you tapped. The orb and waveform follow the real microphone level;
   words appear as they are heard. BOS keeps listening through short pauses (the browser's own recogniser stops
   after a breath, so BOS restarts it) and sends only after the pause you chose in Settings: a ring around the
   orb counts it down, and speaking again cancels the countdown. */
let LS = null, meter = null, recTimer = null, recT0 = 0, heardCount = 0;
const WAVE_N = 30;
function openRecorder(e, opts = {}) {
  const ov = $("#listen"), ph = $("#phone").getBoundingClientRect();
  const src = e?.currentTarget?.getBoundingClientRect ? e.currentTarget : $("#fab");
  const r = src && !src.hidden ? src.getBoundingClientRect() : null;
  if (r && r.width) { ov.style.setProperty("--ox", `${r.left + r.width / 2 - ph.left}px`); ov.style.setProperty("--oy", `${r.top + r.height / 2 - ph.top}px`); }
  const fab = $("#fab")?.getBoundingClientRect();
  if (fab?.width) { ov.style.setProperty("--cx", `${fab.left + fab.width / 2 - ph.left}px`); ov.style.setProperty("--cy", `${fab.top + fab.height / 2 - ph.top}px`); }
  $("#wave").innerHTML = Array.from({ length: WAVE_N }, () => "<i></i>").join("");
  heardCount = 0; $("#heard").innerHTML = `<span class="w interim">${esc(t("rec_speak_now"))}</span>`;
  $("#listenLang").textContent = NATIVE[S.lang];
  const say_ = $("#recSay"); say_.hidden = !opts.say; say_.innerHTML = opts.say ? `${esc(t("say_like"))}<b>“${esc(opts.say)}”</b>` : "";
  $("#recHint").textContent = PAUSE_MS[S.pause] === Infinity ? t("rec_tap_done") : t("rec_keep");
  $("#recDone").textContent = t("rec_done"); $("#recDone").hidden = false;
  ov.classList.remove("closing", "thinking", "counting"); ov.style.setProperty("--cd", 0); void ov.offsetWidth; ov.classList.add("on");
  ov.removeAttribute("aria-hidden"); ov.inert = false; $("#app").inert = true; setTimeout(() => $("#listenOrb")?.focus({ preventScroll: true }), 60);
  recT0 = Date.now(); $("#recTime").textContent = "0:00"; clearInterval(recTimer);
  recTimer = setInterval(() => { const sec = Math.floor((Date.now() - recT0) / 1000); $("#recTime").textContent = `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`; }, 250);
  startMeter(opts);
}
async function closeRecorder(text, then) {
  const ov = $("#listen"); clearInterval(recTimer); stopMeter();
  ov.classList.remove("counting");
  if (text || then) { ov.classList.add("thinking"); $("#recHint").textContent = t("rec_thinking"); $("#recDone").hidden = true; await wait(480); }
  ov.classList.add("closing"); ov.classList.remove("on");
  await wait(440); ov.classList.remove("closing", "thinking");
  ov.setAttribute("aria-hidden", "true"); ov.inert = true; $("#app").inert = false; $("#fab")?.focus({ preventScroll: true });
  if (then) then(); else if (text) send(text, "mic");
}
function showHeard(final, interim = "") {
  const words = (final + " " + interim).trim().split(/\s+/).filter(Boolean), nFinal = final.trim().split(/\s+/).filter(Boolean).length;
  const h = $("#heard");
  h.innerHTML = words.map((w, i) => `<span class="w${i < heardCount ? " still" : ""}${i >= nFinal ? " interim" : ""}">${esc(w)} </span>`).join("");
  heardCount = words.length; h.scrollTop = h.scrollHeight;
}
async function startMeter(opts = {}) {
  stopMeter();
  const m = (meter = { bump: 0, raf: 0, synth: true, floor: .05, ownsStream: false });
  try {
    // On Android (and in the native phone app), Google's Speech Recognition service owns the mic; calling
    // getUserMedia at the same time causes "cannot record now as Chrome/Opera is recording".
    if (opts.stream || (opts.micMeter !== false && navigator.mediaDevices?.getUserMedia && !window.BOSNative)) {
      const stream = opts.stream || await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
      if (meter !== m) { if (!opts.stream) stream.getTracks().forEach((x) => x.stop()); return; }
      const ctx = new (window.AudioContext || window.webkitAudioContext)(), an = ctx.createAnalyser();
      an.fftSize = 128; an.smoothingTimeConstant = .7; ctx.createMediaStreamSource(stream).connect(an);
      Object.assign(m, { stream, ctx, an, data: new Uint8Array(an.frequencyBinCount), synth: false, ownsStream: !opts.stream });
    }
  } catch { /* no microphone permission here: the waveform follows the words instead */ }
  const bars = $$("#wave i"), ov = $("#listen"), mid = (WAVE_N - 1) / 2;
  const loop = (now) => {
    if (meter !== m) return;
    let lvl, hs;
    if (!m.synth) {
      m.an.getByteFrequencyData(m.data);
      hs = bars.map((_, i) => m.data[1 + Math.round(Math.abs(i - mid) * 1.4)] / 255);
      lvl = m.data.slice(1, 24).reduce((a, v) => a + v, 0) / (23 * 255);
      // a slowly learnt noise floor: anything well above it counts as the owner still talking
      m.floor = lvl < m.floor ? m.floor * .9 + lvl * .1 : m.floor * .998 + lvl * .002;
      if (LS && !LS.done && lvl > m.floor * 2.2 + .06) LS.lastSound = Date.now();
    } else {
      m.bump *= .93; const base = .05 + m.bump * .9;
      hs = bars.map((_, i) => base * (.55 + .45 * Math.sin(now / 130 + i * .65)) * (1 - Math.abs(i - mid) / (mid * 1.6)) + Math.random() * m.bump * .25);
      lvl = m.bump;
    }
    bars.forEach((b, i) => b.style.setProperty("--h", Math.max(.06, Math.min(1, hs[i] * 1.25)).toFixed(3)));
    ov.style.setProperty("--lvl", Math.min(1, lvl * 1.6).toFixed(3));
    m.raf = requestAnimationFrame(loop);
  };
  m.raf = requestAnimationFrame(loop);
}
function stopMeter() {
  if (!meter) return;
  cancelAnimationFrame(meter.raf);
  if (meter.ownsStream) meter.stream?.getTracks().forEach((x) => x.stop());
  meter.ctx?.close?.().catch?.(() => {}); meter = null;
  $("#listen").style.setProperty("--lvl", 0);
}
/* the countdown shared by both ways of listening */
function pauseTicker(L, finish) {
  const pauseMs = PAUSE_MS[S.pause] ?? PAUSE_MS.normal, ov = $("#listen");
  return setInterval(() => {
    const now = Date.now();
    if (now - L.started > 90000) return finish(true);                       // a hard cap: 90 seconds
    if (!L.heardAny) { if (now - L.started > 12000) finish(true); return; }  // nothing at all: close and say so
    if (pauseMs === Infinity) return;
    const quiet = now - Math.max(L.lastHeard || 0, L.lastSound || 0), warnAt = Math.min(900, pauseMs * .4);
    if (quiet > warnAt) {
      ov.classList.add("counting"); ov.style.setProperty("--cd", Math.min(1, (quiet - warnAt) / (pauseMs - warnAt)).toFixed(3));
      $("#recHint").textContent = t("rec_finishing", { n: Math.max(1, Math.ceil((pauseMs - quiet) / 1000)) });
    } else if (ov.classList.contains("counting")) { ov.classList.remove("counting"); ov.style.setProperty("--cd", 0); $("#recHint").textContent = t("rec_keep"); }
    if (quiet >= pauseMs) finish(true);
  }, 100);
}
function startListening(e, opts = {}) {
  if (LS && !LS.done) return;
  stopSpeaking();
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) return serverRecord(e, opts);
  const android = /Android/i.test(navigator.userAgent);      // Android repeats words in continuous mode and delegates mic to Google Speech Services
  openRecorder(e, { ...opts, micMeter: !android });
  const L = (LS = { committed: "", session: "", interim: "", started: Date.now(), lastHeard: Date.now(), heardAny: false, done: false, rec: null, restarts: 0, fatal: null });
  const all = () => [L.committed, L.session, L.interim].filter(Boolean).join(" ").replace(/\s+/g, " ").trim();
  let ended = null;
  const begin = () => {
    const r = new SR(); L.rec = r;
    r.lang = BCP[S.lang]; r.interimResults = true; r.continuous = !android; r.maxAlternatives = 1;
    L.session = ""; L.interim = "";
    r.onresult = (ev) => {
      let fin = "", mid = "";
      for (let i = 0; i < ev.results.length; i++) { const x = ev.results[i]; if (x.isFinal) fin += x[0].transcript + " "; else mid += x[0].transcript + " "; }
      L.session = fin.trim(); L.interim = mid.trim(); L.heardAny = L.heardAny || !!(L.session || L.interim); L.lastHeard = Date.now();
      showHeard([L.committed, L.session].filter(Boolean).join(" "), L.interim);
      if (meter) meter.bump = Math.min(.9, meter.bump + .4);
    };
    r.onerror = (ev) => {
      if (["not-allowed", "service-not-allowed", "audio-capture"].includes(ev.error)) L.fatal = "mic";
      else if (ev.error === "network") L.fatal = "network";
      else if (ev.error === "language-not-supported") L.fatal = "lang";
    };
    r.onend = () => {
      L.committed = all(); L.session = ""; L.interim = "";
      if (L.done) { ended?.(); return; }
      if (L.fatal) return finish(false);
      if (++L.restarts > 60) return finish(true);
      try { begin(); } catch { finish(true); }       // the browser stopped by itself after a breath: keep listening
    };
    try { r.start(); } catch { finish(false); }
  };
  const finish = async (sendIt) => {
    if (L.done) return; L.done = true; clearInterval(L.tick);
    const gotEnd = new Promise((res) => { ended = res; setTimeout(res, 700); });   // let the last words arrive
    try { L.rec?.stop(); } catch { ended?.(); }
    await gotEnd;
    const text = all(); LS = null;
    if (L.fatal === "mic") toast(t("mic_unsupported"), 4000);
    else if (L.fatal === "network") toast(t("error_network"));
    else if (L.fatal === "lang") toast(t("voice_none", { lang: NATIVE[S.lang] }), 4000);
    else if (sendIt && !text) toast(t("rec_no_speech"), 3200);
    closeRecorder(sendIt && text ? text : null);
  };
  L.tick = pauseTicker(L, finish);
  $("#listenOrb").onclick = $("#recDone").onclick = () => finish(true);
  $("#recCancel").onclick = () => { L.done = true; clearInterval(L.tick); try { L.rec?.abort(); } catch {} LS = null; closeRecorder(null); };
  begin();
}
/* no speech recognition in this browser (Firefox): record, stop on the same pause, let the server transcribe */
let mrec = null;
async function serverRecord(e, opts = {}) {
  if (S.meta?.voice?.stt === "device" || !navigator.mediaDevices || !window.MediaRecorder) return toast(t("mic_unsupported"), 4000);
  if (mrec) { mrec.stop(); return; }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true }); const chunks = [];
    mrec = new MediaRecorder(stream); mrec.ondataavailable = (ev) => chunks.push(ev.data);
    const L = (LS = { started: Date.now(), heardAny: false, lastSound: 0, done: false });
    let cancelled = false;
    mrec.onstop = () => {
      stream.getTracks().forEach((x) => x.stop()); mrec = null; clearInterval(L.tick); LS = null;
      if (cancelled || !L.heardAny) { if (!cancelled) toast(t("rec_no_speech")); return closeRecorder(null); }
      closeRecorder(null, async () => {
        const fd = new FormData(); fd.append("file", new Blob(chunks, { type: "audio/webm" }), "speech.webm"); fd.append("language", S.lang);
        const bos = { role: "bos", result: null }, you = { role: "you", text: "…", channel: "mic" }; S.convo.push(you, bos); go("talk");
        try { bos.result = await api("/v1/voice/command", { form: fd }); you.text = bos.result.transcript; renderTalk(); landResult(bos); }
        catch (er) { S.convo = S.convo.filter((x) => x !== you && x !== bos); renderTalk(); toast(er.message); }
      });
    };
    openRecorder(e, { ...opts, stream }); $("#heard").innerHTML = `<span class="w">${esc(t("listening"))}</span>`;
    const finish = () => { if (L.done) return; L.done = true; mrec?.stop(); };
    // the meter marks sound; the first sound counts as "heard"
    const watch = setInterval(() => { if (L.lastSound) { L.heardAny = true; clearInterval(watch); } }, 100);
    L.tick = pauseTicker(L, finish);
    $("#listenOrb").onclick = $("#recDone").onclick = finish;
    $("#recCancel").onclick = () => { cancelled = true; clearInterval(watch); finish(); };
    mrec.start();
  } catch { toast(t("mic_unsupported")); }
}
/* rehearsal aid: the recorder with words typed in, for screenshots or a room with no microphone */
window.bosPreviewRecorder = (text, sendAfter = false, opts = {}) => {
  openRecorder(null, opts); const words = text.split(/\s+/); let i = 0;
  $("#listenOrb").onclick = $("#recDone").onclick = () => closeRecorder(text);
  $("#recCancel").onclick = () => closeRecorder(null);
  const iv = setInterval(() => { i++; showHeard(words.slice(0, i).join(" "), ""); if (meter) meter.bump = .85; if (i >= words.length) { clearInterval(iv); if (sendAfter) setTimeout(() => closeRecorder(text), 600); } }, 170);
};

/* ================================================================ voice out
   The reply is spoken in its own language: a voice for that language on this device (natural/online voices
   first), else BOS's cloud voice when the server has one, else silence and a one-time tip. Never a voice for
   another language reading the wrong script. */
const VO = { ready: null, audio: null, cache: new Map(), hinted: new Set(), btn: null };
const voicesNow = () => (window.speechSynthesis ? speechSynthesis.getVoices() : []);
function voicesReady() {
  if (VO.ready) return VO.ready;
  VO.ready = new Promise((res) => {
    if (!window.speechSynthesis) return res([]);
    const v = voicesNow(); if (v.length) return res(v);
    const done = () => res(voicesNow());
    speechSynthesis.addEventListener?.("voiceschanged", done, { once: true });
    setTimeout(done, 1800);
  });
  return VO.ready;
}
function pickVoice(lang) {
  const code = BCP[lang].toLowerCase(), base = code.slice(0, 2), norm = (v) => (v.lang || "").replace("_", "-").toLowerCase();
  let c = voicesNow().filter((v) => norm(v) === code);
  if (!c.length) c = voicesNow().filter((v) => norm(v).split("-")[0] === base);
  if (!c.length) return null;
  const score = (v) => (/natural|neural|online/i.test(v.name) ? 4 : 0) + (/google/i.test(v.name) ? 2 : 0) + (norm(v) === code ? 1 : 0);
  return c.sort((a, b) => score(b) - score(a))[0];
}
const cloudVoice = () => !!(S.meta?.voice?.tts && S.meta.voice.tts !== "device");
function voiceStatus(l) {
  const v = pickVoice(l);
  if (S.voiceSrc === "cloud" && cloudVoice()) return { kind: "cloud" };
  if (v) return { kind: "ok", name: v.name };
  if (cloudVoice()) return { kind: "cloud" };
  return { kind: "none" };
}
function stopSpeaking() {
  try { window.speechSynthesis?.cancel(); } catch {}
  if (VO.audio) { VO.audio.pause(); VO.audio = null; }
  VO.btn?.classList.remove("playing"); VO.btn = null;
}
function chunks(text) {
  const parts = text.split(/(?<=[.!?।॥])\s+/).flatMap((p) => (p.length <= 180 ? [p] : p.match(/.{1,170}(\s|$)/g) || [p]));
  return parts.map((p) => p.trim()).filter(Boolean);
}
async function say(text, lang = S.lang, force = false, btn = null) {
  if (!text || (!S.speak && !force)) return;
  stopSpeaking();
  await voicesReady();
  const st = voiceStatus(lang);
  if (btn) { VO.btn = btn; btn.classList.add("playing"); }
  const done = () => { if (VO.btn === btn) { btn?.classList.remove("playing"); VO.btn = null; } };
  if (st.kind === "ok") {
    const v = pickVoice(lang), parts = chunks(text);
    parts.forEach((p, i) => { const u = new SpeechSynthesisUtterance(p); try { u.voice = v; } catch {} u.lang = v.lang || BCP[lang]; u.rate = 1; if (i === parts.length - 1) { u.onend = done; u.onerror = done; } speechSynthesis.speak(u); });
    return;
  }
  if (st.kind === "cloud") {
    const key = lang + "|" + text;
    try {
      let url = VO.cache.get(key);
      if (!url) {
        const blob = await api("/v1/voice/speak", { body: { text, language: lang }, noBiz: true, quiet: true });
        url = URL.createObjectURL(blob); VO.cache.set(key, url);
        if (VO.cache.size > 30) { const [k0, u0] = VO.cache.entries().next().value; URL.revokeObjectURL(u0); VO.cache.delete(k0); }
      }
      const a = new Audio(url); VO.audio = a; a.onended = done; a.onerror = done; await a.play();
    } catch (e) { done(); if (e?.name !== "NotAllowedError") voiceHint(lang); }   // autoplay blocked: the speaker button still plays it
    return;
  }
  done(); voiceHint(lang);
}
function voiceHint(lang) {
  if (VO.hinted.has(lang)) return; VO.hinted.add(lang);
  toast(t("voice_none", { lang: NATIVE[lang] }) + ". " + t("voice_fix"), 6500);
}
if (window.speechSynthesis) speechSynthesis.onvoiceschanged = () => { VO.ready = Promise.resolve(voicesNow()); };

/* ================================================================ sheets */
let sheetOpener = null;
function openSheet(html) {
  if (!$("#sheet").classList.contains("on")) sheetOpener = document.activeElement;
  const body = $("#sheetBody"); body.innerHTML = html; [...body.children].forEach((c, i) => c.style.setProperty("--i", Math.min(i, 12)));
  const sh = $("#sheet");
  sh.classList.remove("on"); void sh.offsetWidth; $("#scrim").classList.add("on"); sh.classList.add("on"); sh.scrollTop = 0;
  sh.removeAttribute("aria-hidden"); sh.inert = false; $("#app").inert = true;
  const h = $("h3", body); if (h) { h.id = "sheetTitle"; sh.setAttribute("aria-labelledby", "sheetTitle"); }
  setTimeout(() => ($("button, input, [tabindex]", body) || sh).focus?.({ preventScroll: true }), RM ? 0 : 320);
}
function closeSheet() {
  const sh = $("#sheet"), was = sh.classList.contains("on");
  $("#scrim").classList.remove("on"); sh.classList.remove("on");
  sh.setAttribute("aria-hidden", "true"); sh.inert = true; $("#app").inert = false;
  if (was && sheetOpener?.isConnected) sheetOpener.focus?.({ preventScroll: true });
  sheetOpener = null;
}
function openLanguages() {
  openSheet(`<h3>${esc(t("language"))}</h3>${Object.keys(NATIVE).map((l) => `<button class="opt ${l === S.lang ? "on" : ""}" data-l="${l}"><span class="ic">${SHORT[l]}</span><span><b style="font-size:18px">${NATIVE[l]}</b><small>${esc(S.i18n[l]?.tagline || "")}</small></span></button>`).join("")}`);
  $$("[data-l]", $("#sheet")).forEach((b) => (b.onclick = () => {
    setLang(b.dataset.l); S.dash = null; closeSheet(); showApp({ keepConvo: true });
    toast(t("listen_in", { lang: NATIVE[S.lang] }));
  }));
}
function openBusinesses() {
  const hasDemo = S.businesses.some((b) => b.is_demo);
  openSheet(`<h3>${esc(t("switch_business"))}</h3>${S.businesses.map((b) => `<button class="opt ${b.id === S.bizId ? "on" : ""}" data-b="${b.id}"><span class="ic">${icon(b.type)}</span><span><b>${esc(b.name)}</b><small>${esc(t("bt_" + b.type))}${b.is_demo ? " · " + esc(t("demo_badge")) : ""}</small></span></button>`).join("")}
    <h4>${esc(t("more"))}</h4>
    <button class="opt" id="addBiz"><span class="ic">${icon("plusbox")}</span><span><b>${esc(t("add_business"))}</b><small>${esc(t("add_business_hint"))}</small></span></button>
    ${S.meta?.demo_mode && !hasDemo ? `<button class="opt" id="demoAll"><span class="ic">${icon("sparkle")}</span><span><b>${esc(t("open_demo"))}</b><small>${esc(t("start_demo_hint"))}</small></span></button>` : ""}`);
  $("#addBiz").onclick = () => { closeSheet(); S.ob = {}; showOnboarding("setup", { path: "new" }); };
  $$("[data-b]", $("#sheet")).forEach((b) => (b.onclick = () => { S.bizId = b.dataset.b; S.dash = null; S.kpis = null; S.tab = "home"; S.indSeg = 0; S.stockFilter = "all"; closeSheet(); showApp(); }));
  const d = $("#demoAll"); if (d) d.onclick = async () => {
    const sm = $("small", d), was = sm.textContent; d.disabled = true; d.classList.add("busy"); sm.textContent = t("guest_loading");
    try { await api("/v1/demo/bootstrap", { body: {}, noBiz: true }); const me = await api("/v1/me", { noBiz: true }); S.businesses = me.businesses; openBusinesses(); }
    catch (e) { d.disabled = false; d.classList.remove("busy"); sm.textContent = was; toast(e.message); }
  };
}
async function openSettings() {
  await voicesReady();
  const cap = S.meta?.voice || {}, pauses = ["short", "normal", "long", "manual"];
  const rows = Object.keys(NATIVE).map((l) => { const st = voiceStatus(l); return { l, st }; });
  const missing = rows.some((r) => r.st.kind === "none");
  openSheet(`<h3>${esc(t("settings"))}</h3>
    <label class="opt"><span><b>${esc(t("speak_replies"))}</b><small>${esc(NATIVE[S.lang])} · ${esc(statusText(voiceStatus(S.lang)))}</small></span><input type="checkbox" class="switch" id="spk" ${S.speak ? "checked" : ""}></label>
    <h4>${esc(t("listen_pause"))}</h4>
    <div class="seg" id="pauseSeg" style="--n:4;--k:${pauses.indexOf(S.pause)}">${pauses.map((p) => `<button data-p="${p}" class="${S.pause === p ? "on" : ""}">${esc(t("pause_" + p))}</button>`).join("")}</div>
    <h4>${esc(t("voice_title"))}</h4>
    ${cloudVoice() ? `<div class="seg" id="srcSeg" style="--n:2;--k:${S.voiceSrc === "cloud" ? 1 : 0};margin-bottom:8px"><button data-v="auto" class="${S.voiceSrc !== "cloud" ? "on" : ""}">${esc(t("voice_device"))}</button><button data-v="cloud" class="${S.voiceSrc === "cloud" ? "on" : ""}">${esc(t("voice_cloud"))}</button></div>` : ""}
    <div class="vlist">${rows.map(({ l, st }) => `<div class="vrow"><b><span class="vdot ${st.kind}"></span>${NATIVE[l]}</b><small>${esc(statusText(st, l))}</small><button class="btn sm" data-test="${l}" ${st.kind === "none" ? "disabled" : ""}>${icon("speaker")}${esc(t("test"))}</button></div>`).join("")}</div>
    ${missing ? `<p class="note" style="margin:10px 2px 0">${esc(t("voice_fix"))}</p>` : ""}
    <h4>${esc(t("more"))}</h4>
    <div class="opt"><span class="ic">${esc((S.user?.name || "?").slice(0, 1).toUpperCase())}</span><span><b>${esc(S.user?.name || t("guest"))}</b><small>${S.user?.phone && !S.user.phone.startsWith("0") ? "+91 " + esc(S.user.phone) : esc(t("start_demo"))}</small></span></div>
    <button class="opt" id="sLang"><span class="ic">${icon("globe")}</span><span><b>${esc(t("language"))}</b><small>${NATIVE[S.lang]}</small></span></button>
    <button class="opt" id="sBiz"><span class="ic">${icon(biz()?.type || "kirana")}</span><span><b>${esc(t("switch_business"))}</b><small>${esc(biz()?.name || "")}</small></span></button>
    ${S.meta?.demo_mode ? `<button class="opt" id="sDemo"><span class="ic">${icon("sparkle")}</span><span><b>${esc(t("demo_title"))}</b><small>${esc(t("demo_all"))} · ${DEMOS.length}</small></span></button>` : ""}
    <button class="opt" id="sGst"><span class="ic">${icon("receipt")}</span><span><b>${esc(t("gst_title"))}</b><small>${esc(t("gst_sub"))}</small></span></button>
    <button class="opt" id="sPay"><span class="ic">${icon("qr")}</span><span><b>${esc(t("pay_title"))}</b><small>${esc(t("pay_setup_title"))}</small></span></button>
    <button class="opt" id="sIns"><span class="ic">${icon("chart")}</span><span><b>${esc(t("ai_report"))}</b><small>${esc(t("see_insights"))}</small></span></button>
    <div class="opt" style="display:block"><b>${esc(t("wispr_help_title"))}</b><small style="margin-top:4px">${esc(t("wispr_help_body"))}</small></div>
    ${S.meta?.demo_mode ? `<div class="opt" style="display:block"><small>Understanding: ${esc(cap.understanding || "")}<br>Speech in: ${esc(cap.stt || "")} · Speech out: ${esc(cap.tts || "")}<br>API: <a href="/docs" target="_blank" style="color:var(--lime)">/docs</a></small></div>` : ""}
    <button class="btn wide" id="sOut">${esc(t("sign_out"))}</button>`);
  $("#spk").onchange = (e) => { S.speak = e.target.checked; store.set("speak", S.speak); if (!S.speak) stopSpeaking(); };
  $$("#pauseSeg button").forEach((b) => (b.onclick = () => { S.pause = b.dataset.p; store.set("pause", S.pause); $("#pauseSeg").style.setProperty("--k", pauses.indexOf(S.pause)); $$("#pauseSeg button").forEach((x) => x.classList.toggle("on", x === b)); }));
  $$("#srcSeg button").forEach((b) => (b.onclick = () => { S.voiceSrc = b.dataset.v; store.set("voiceSrc", S.voiceSrc); openSettings(); }));
  $$("[data-test]").forEach((b) => (b.onclick = () => { store.set("voiceChecked", true); say(S.i18n[b.dataset.test]?.tagline || "BOS", b.dataset.test, true, b); }));
  $("#sLang").onclick = openLanguages; $("#sBiz").onclick = openBusinesses; $("#sOut").onclick = signOut;
  $("#sIns").onclick = () => { closeSheet(); go("insights"); };
  $("#sPay").onclick = () => { closeSheet(); go("pay"); };
  $("#sGst").onclick = () => { closeSheet(); go("gst"); };
  if ($("#sDemo")) $("#sDemo").onclick = openDemos;
}
function statusText(st, l = S.lang) {
  return st.kind === "ok" ? `${t("voice_device")}: ${st.name}` : st.kind === "cloud" ? t("voice_cloud") : t("voice_none", { lang: NATIVE[l] });
}
function signOut() {
  stopSpeaking();
  if (S.refresh) fetch("/v1/auth/logout", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: S.refresh }) }).catch(() => {});
  ["token", "refresh", "biz"].forEach(store.del); Object.assign(S, { token: null, refresh: null, user: null, businesses: [], bizId: null, convo: [], dash: null, kpis: null, inv: null, ops: null });
  closeSheet(); S.ob = {}; showOnboarding("start");
}

/* ---------------- judges' panel ---------------- */
function panel(r) {
  const p = $("#pbody"); if (!p || !r) return;
  const u = r.actions || [];
  p.innerHTML = `<p class="said">“${esc(r.transcript || "")}”</p>
    <dl class="facts"><dt>Input</dt><dd>${esc(viaLabel(r.channel))}</dd><dt>Language</dt><dd>${esc(NATIVE[r.language] || r.language || "—")}</dd>
      <dt>Business</dt><dd>${esc(t("bt_" + (biz()?.type || "kirana")))}</dd>
      <dt>Understood by</dt><dd>${esc(r.engine === "claude" ? "Claude (structured output)" : r.engine === "rules" ? "BOS rules engine (offline-safe)" : "—")}</dd>
      <dt>Status</dt><dd>${esc(r.status)}</dd><dt>Total time</dt><dd>${r.latency_ms ?? "—"} ms</dd></dl>
    <ol>${(r.trace || []).map((x, i) => `<li style="--i:${i}" class="${x.status === "waiting" ? "waiting" : x.status === "blocked" || x.status === "error" ? "blocked" : ""}"><b>${esc(x.agent)}</b><span class="ms">${x.ms ? x.ms + " ms" : ""}</span><p>${esc(x.title)}${x.detail ? " — " + esc(x.detail) : ""}</p></li>`).join("")}</ol>
    <h2>Structured understanding</h2><pre>${esc(JSON.stringify(u, null, 2))}</pre>
    <h2>Reply</h2><p>${esc(r.reply?.text || "")}</p>`;
}

/* ================================================================ GST: the agent prepares, the owner approves, BOS files */
const FORM = { GSTR1: "GSTR-1", GSTR3B: "GSTR-3B", IFF: "IFF", CMP08: "CMP-08" };
const fdate = (iso) => { try { return new Date(iso + (iso.length === 10 ? "T00:00:00" : "")).toLocaleDateString(BCP[S.lang], { day: "numeric", month: "short", year: "numeric" }); } catch { return iso; } };
const stTag = (st) => `<span class="tag ${st === "filed" ? "ok" : st === "needs_payment" || st === "failed" ? "high" : st === "draft" || st === "running" ? "" : "low"}">${esc(t("gs_" + st))}</span>`;
function gstStrip(g) {
  if (!g) return "";
  if (g.setup) return `<button class="upi gstcard setup" data-go="gst"><span class="ic">${icon("receipt", 2)}</span>
    <span class="u-main"><span class="label">${esc(t("gst_title"))}</span><b class="gstline">${esc(t("gst_setup_t"))}</b>
      <small>${esc(t("gst_setup_d"))}</small></span><span class="go">${icon("arrow", 2.2)}</span></button>`;
  if (!g.next) return `<button class="upi gstcard" data-go="gst"><span class="ic">${icon("receipt", 2)}</span>
    <span class="u-main"><span class="label">${esc(t("gst_title"))} · GSTIN ${esc(g.profile?.gstin || "")}</span><b class="gstline">${esc(t("gst_all_filed"))}</b>
      <small>${esc(t("gst_all_filed_d"))}</small></span><span class="go">${icon("arrow", 2.2)}</span></button>`;
  const n = g.next, late = n.days < 0;
  return `<button class="upi gstcard" data-go="gst"><span class="ic">${icon("receipt", 2)}</span>
    <span class="u-main"><span class="label">${esc(t("gst_title"))} · ${esc(FORM[n.form])} · ${esc(periodLabel(n.period || ""))}</span>
      <b class="gstline">${esc(n.blocking ? t("gst_fix_n", { n: n.blocking }) : t("gs_" + n.status))}</b>
      <small${late ? ' class="late"' : ""}>${esc(late ? t("gst_overdue", { date: fdate(n.due_on) }) : t("gst_due", { date: fdate(n.due_on), n: n.days }))}</small></span><span class="go">${icon("arrow", 2.2)}</span></button>`;
}

/* ================================================================ mentor demos
   Each demo plays a real event into the demo shop (same reader, same books, same GST builder as real life),
   then opens the screen where it shows and explains, in the owner's language, what BOS did with it. */
const DEMOS = [
  { k: "gst", ic: "receipt", tone: "lime" }, { k: "bank", ic: "bank", tone: "teal" }, { k: "merch", ic: "qr", tone: "lav" },
  { k: "dues", ic: "dues", tone: "pink" }, { k: "multi", ic: "talk", tone: "lime" }, { k: "return", ic: "undo", tone: "lav" },
  { k: "ask", ic: "globe", tone: "teal" },
];
function demoCard() {
  const b = biz();
  if (!b || !S.meta?.demo_mode) return "";
  const top = DEMOS.slice(0, 3);
  return `<div class="democard"><header><b>${esc(t("demo_title"))}</b><button class="linkbtn" id="demoAll">${esc(t("demo_all"))} (${DEMOS.length})</button></header>
    <small>${esc(b.is_demo ? t("demo_sub") : t("demo_real"))}</small>
    <div class="dchips">${top.map((d) => `<button class="dchip ${d.tone}" data-demo="${d.k}"><i>${icon(d.ic, 2)}</i><span>${esc(t("demo_" + d.k + "_t"))}</span></button>`).join("")}</div></div>`;
}
function wireDemoCard(v) {
  const all = $("#demoAll", v); if (all) all.onclick = openDemos;
  $$("[data-demo]", v).forEach((b) => (b.onclick = () => runDemo(b.dataset.demo)));
}
function openDemos() {
  openSheet(`<h3>${esc(t("demo_title"))}</h3><p class="lede">${esc(biz()?.is_demo ? t("demo_sub") : t("demo_real"))}</p>
    <div class="dlist">${DEMOS.map((d) => `<button class="opt demo" data-demo="${d.k}"><span class="ic ${d.tone}">${icon(d.ic)}</span>
      <span><b>${esc(t("demo_" + d.k + "_t"))}</b><small>${esc(t("demo_" + d.k + "_d"))}</small></span><span class="btn sm lime">${esc(t("demo_run"))}</span></button>`).join("")}</div>`);
  $$("#sheet [data-demo]").forEach((b) => (b.onclick = () => { closeSheet(); runDemo(b.dataset.demo); }));
}
/* demos never touch a real shop: from a real shop, open (or create) the demo kirana first */
async function toDemoShop() {
  if (biz()?.is_demo) return true;
  try {
    const r = await api("/v1/demo/open", { body: {}, noBiz: true });
    if (!S.businesses.find((b) => b.id === r.business.id)) S.businesses.push(r.business);
    S.bizId = r.business.id; S.dash = null; S.kpis = null; S.gst = null; S.pay = null; S.tab = "home";
    showApp();
    toast(t("demo_open_shop") + " · " + r.business.name);
    return true;
  } catch (e) { toast(e.message); return false; }
}
async function runDemo(k) {
  coach({ title: t("demo_" + k + "_t"), body: t("coach_wait"), busy: true });
  if (!(await toDemoShop())) return coach(null);
  try {
    if (k === "gst") {
      const r = await api("/v1/demo/scenario/gst_reset", { body: {} });
      S.gst = null; $("#v-gst").innerHTML = "";
      go("gst"); await waitFor(() => S.gst && S.tab === "gst" && $("#v-gst .gstnext [data-ret]"));
      const id = S.gst?.next?.id; if (id) await openReturn(id);
      coach({ title: t("demo_gst_t"), body: t("coach_gst"), steps: t("coach_gst_steps", { item: r.item_to_fix || "" }) });
    } else if (k === "bank" || k === "dues") {
      const r = await api(`/v1/demo/scenario/${k === "bank" ? "bank_sms" : "dues_upi"}`, { body: {} });
      go("pay"); await waitFor(() => S.tab === "pay" && $(`#v-pay .prow[data-id="${r.result?.id}"]`));
      flashRow(r.result?.id);
      const x = r.result || {};
      coach({ title: t("demo_" + k + "_t"), read: r.message, from: r.sender,
              body: k === "bank" ? t("coach_bank", { amount: inr(x.amount), payer: x.payer || "" })
                : t("coach_dues", { party: r.party?.name || x.payer || "", amount: inr(x.amount), before: inr(r.party?.before), after: inr(r.party?.after) }) });
    } else if (k === "merch") {
      const r = await api("/v1/demo/scenario/merchant", { body: {} });
      go("pay"); await waitFor(() => S.tab === "pay" && $(`#v-pay .prow[data-id="${r.result?.id}"]`));
      flashRow(r.result?.id);
      coach({ title: t("demo_merch_t"), read: r.message, from: r.sender, body: t("coach_merch", { amount: inr(r.result?.amount), payer: r.result?.payer || "" }),
              next: { label: t("coach_merch_next"), run: async () => {
                coach({ title: t("demo_merch_t"), body: t("coach_wait"), busy: true });
                const b = await api("/v1/demo/scenario/merchant_bank", { body: { params: r.next.params } });
                S.pay = null; await loadPay(); flashRow(b.result?.id);
                coach({ title: t("demo_merch_t"), read: b.message, from: b.sender, body: t("coach_verified", { amount: inr(b.result?.amount) }) });
              } } });
    } else {
      const text = k === "multi" ? "sold 4 biscuits 10 rupees each and 2 tea 50" : k === "return" ? "Ramesh returned 1 kg sugar 50" : t("demo_ask_text");
      coach(null);
      await send(text, "text");
      coach({ title: t("demo_" + k + "_t"), body: t("coach_" + k) });
    }
  } catch (e) { coach({ title: t("demo_" + k + "_t"), body: e.message }); }
}
function waitFor(fn, ms = 6000) {
  return new Promise((res) => { const t0 = Date.now(); const tick = () => { let ok = false; try { ok = !!fn(); } catch { ok = false; } if (ok || Date.now() - t0 > ms) res(ok); else setTimeout(tick, 80); }; tick(); });
}
function flashRow(id) {
  const row = id && $(`#v-pay .prow[data-id="${id}"]`);
  if (!row) return;
  row.scrollIntoView({ block: "center", behavior: RM ? "auto" : "smooth" });
  row.classList.add("flash", "open"); setTimeout(() => row.classList.remove("flash"), 2600);
}
/* the coach: a panel above the tab bar that says what just happened and what to do next */
function coach(c) {
  let el = $("#coach");
  if (!c) { if (el) el.remove(); return; }
  if (!el) { el = document.createElement("aside"); el.id = "coach"; el.setAttribute("role", "status"); $("#phone").appendChild(el); }
  el.classList.remove("min");
  el.innerHTML = `<header id="coachH"><b>${esc(c.title || "")}</b><span style="display:flex;gap:6px"><button class="iconbtn mn" id="coachMin" aria-label="${esc(c.title || "")}">${icon("chev", 2.2)}</button><button class="iconbtn" id="coachX" aria-label="${esc(t("coach_done"))}">${icon("close", 2.2)}</button></span></header>
    ${c.read ? `<div class="cread"><small>${esc(t("coach_read"))}${c.from ? " · " + esc(c.from) : ""}</small><q>${esc(c.read)}</q></div>` : ""}
    <div class="cdid">${c.read ? `<small>${esc(t("coach_did"))}</small>` : ""}<p>${c.busy ? `<span class="spin"></span>` : ""}${esc(c.body || "")}</p>${c.steps ? `<p class="steps">${esc(c.steps)}</p>` : ""}</div>
    <div class="cact">${c.next ? `<button class="btn lime" id="coachNext">${esc(c.next.label)}</button>` : ""}${c.busy ? "" : `<button class="btn" id="coachOk">${esc(t("coach_done"))}</button>`}</div>`;
  $("#coachX").onclick = (e) => { e.stopPropagation(); coach(null); };
  $("#coachH").onclick = () => el.classList.toggle("min");
  const ok = $("#coachOk"); if (ok) ok.onclick = () => coach(null);
  const nx = $("#coachNext"); if (nx) nx.onclick = () => c.next.run();
}

async function loadGst() {
  const v = $("#v-gst");
  if (!v.innerHTML) v.innerHTML = skeleton();
  let g; try { g = await api("/v1/gst"); } catch { failView(v, loadGst); return; }
  if (S.tab !== "gst") return;
  S.gst = g;
  if (g.setup) return gstSetup(v, g.profile);
  const pr = g.profile, periods = {};
  g.returns.forEach((r) => (periods[r.period] = periods[r.period] || []).push(r));
  v.innerHTML = `<div class="ptop"><button class="iconbtn" data-go="home" aria-label="${esc(t("back"))}">${icon("back")}</button><h1>${esc(t("gst_title"))}</h1>
      <button class="btn sm" id="gstSet">${icon("gear")}${esc(t("gst_settings"))}</button></div>
    <div class="gsthead"><b>${esc(pr.legal_name || S.businesses.find((b) => b.id === S.bizId)?.name || "")}</b><span>GSTIN ${esc(pr.gstin)} · ${esc(pr.state_name || "")}</span>
      <span>${esc(t(pr.scheme === "composition" ? "gst_comp" : pr.frequency === "quarterly" ? "gst_qrmp" : "gst_monthly"))}</span>
      ${pr.practice ? `<span class="tag low">${esc(t("gst_practice"))}</span>` : ""}</div>
    ${(g.alerts || []).map((a) => `<div class="note warnbox">${icon("alert")}${esc(a.text)}</div>`).join("")}
    ${g.next ? `<div class="tile lime wide gstnext"><span class="label">${esc(t("gst_next"))}</span><b>${esc(FORM[g.next.form])} · ${esc(periodLabel(g.next.period || ""))}</b>
      <small>${esc(g.next.days < 0 ? t("gst_overdue", { date: fdate(g.next.due_on) }) : t("gst_due", { date: fdate(g.next.due_on), n: g.next.days }))}</small>
      <button class="btn sm dark" data-ret="${g.next.id}">${esc(t(g.next.blocking ? "gst_fix" : "gst_review"))}</button></div>` : ""}
    ${Object.entries(periods).map(([p, rs]) => `<h2 class="sec">${esc(periodLabel(p))}</h2><div class="plist">${rs.map(retRow).join("")}</div>`).join("")}
    <p class="note">${icon("shield")}${esc(t("gst_how"))}</p>`;
  $$("[data-go]", v).forEach((b) => (b.onclick = () => go(b.dataset.go)));
  $$("[data-ret]", v).forEach((b) => (b.onclick = () => openReturn(b.dataset.ret)));
  $("#gstSet").onclick = () => gstSetup(v, pr, true);
  enter(v);
}
function retRow(r) {
  const money = r.status === "filed" ? r.tax : (r.payable ?? r.tax);
  return `<button class="prow gst ${r.status}" data-ret="${r.id}">
    <span class="pic ${r.status === "filed" ? "verified" : "bank"}">${icon(r.status === "filed" ? "check" : "receipt", 2)}</span>
    <span class="pn"><em>${esc(FORM[r.form])}</em></span><span class="money">₹${inr(money || 0)}</span>
    <span class="ps">${stTag(r.status)}${r.blocking && r.status !== "filed" ? `<span class="tag high">${esc(t("gst_fix_n", { n: r.blocking }))}</span>` : ""}
      <span>${r.status === "filed" ? esc("ARN " + (r.arn || "")) : esc(t("gst_due_short", { date: fdate(r.due_on) }))} · ${esc(t("gst_sales_n", { n: r.sales_count }))}</span></span></button>`;
}

/* ---------- setup: the agent asks for the GSTIN once ---------- */
function gstSetup(v, p, editing) {
  const reg = p.registered || editing;
  v.innerHTML = `<div class="ptop"><button class="iconbtn" id="gsBack" aria-label="${esc(t("back"))}">${icon("back")}</button><h1>${esc(t(editing ? "gst_settings" : "gst_setup"))}</h1></div>
    ${editing ? "" : `<p class="lede">${esc(t("gst_setup_d"))}</p>
    <div class="modes"><button class="opt mode ${reg ? "on" : ""}" data-reg="1"><span class="ic">${icon("receipt")}</span><span><b>${esc(t("gst_yes"))}</b><small>${esc(t("gst_yes_d"))}</small></span></button>
      <button class="opt mode ${reg ? "" : "on"}" data-reg="0"><span class="ic">${icon("info")}</span><span><b>${esc(t("gst_no"))}</b><small>${esc(t("gst_no_d"))}</small></span></button></div>`}
    <form id="gsForm" class="gform" ${reg || editing ? "" : "hidden"}>
      <label class="field"><span>${esc(t("gst_gstin"))}</span><input id="fGstin" maxlength="15" autocomplete="off" spellcheck="false" value="${esc(p.gstin || "")}" placeholder="29ABCDE1234F1Z5"><small id="gstinMsg" aria-live="polite"></small></label>
      <label class="field"><span>${esc(t("gst_legal"))}</span><input id="fLegal" value="${esc(p.legal_name || "")}"></label>
      <label class="field"><span>${esc(t("gst_from"))}</span><input id="fFrom" type="date" value="${esc(p.registered_from || "")}"></label>
      <div class="field"><span>${esc(t("gst_scheme"))}</span><div class="seg" style="--n:2;--k:${p.scheme === "composition" ? 1 : 0}"><button type="button" data-sc="regular" class="${p.scheme !== "composition" ? "on" : ""}">${esc(t("gst_regular"))}</button><button type="button" data-sc="composition" class="${p.scheme === "composition" ? "on" : ""}">${esc(t("gst_comp"))}</button></div></div>
      <div class="field" id="fFreqBox" ${p.scheme === "composition" ? "hidden" : ""}><span>${esc(t("gst_freq"))}</span><div class="seg" style="--n:2;--k:${p.frequency === "quarterly" ? 1 : 0}"><button type="button" data-fq="monthly" class="${p.frequency !== "quarterly" ? "on" : ""}">${esc(t("gst_monthly"))}</button><button type="button" data-fq="quarterly" class="${p.frequency === "quarterly" ? "on" : ""}">${esc(t("gst_qrmp"))}</button></div></div>
      <label class="field" id="fCompBox" ${p.scheme === "composition" ? "" : "hidden"}><span>${esc(t("gst_comp_type"))}</span><select id="fComp">${["trader", "manufacturer", "restaurant", "service"].map((k) => `<option value="${k}" ${p.comp_type === k ? "selected" : ""}>${esc(t("gct_" + k))}</option>`).join("")}</select></label>
      <label class="opt"><span><b>${esc(t("gst_incl"))}</b><small>${esc(t("gst_incl_d"))}</small></span><input type="checkbox" class="switch" id="fIncl" ${p.prices_include_tax !== false ? "checked" : ""}></label>
      <label class="opt"><span><b>${esc(t("gst_big"))}</b><small>${esc(t("gst_big_d"))}</small></span><input type="checkbox" class="switch" id="fBig" ${p.aato === "above5cr" ? "checked" : ""}></label>
      <div class="field"><span>${esc(t("gst_default"))}</span><small>${esc(t("gst_default_d"))}</small>
        <div class="two"><select id="fRate"><option value="">${esc(t("gst_rate"))}</option>${[0, 0.25, 3, 5, 18, 40].map((r) => `<option value="${r}" ${String(p.default_rate) === String(r) ? "selected" : ""}>${r}%</option>`).join("")}</select>
        <input id="fHsn" inputmode="numeric" maxlength="8" placeholder="HSN" value="${esc(p.default_hsn || "")}"></div></div>
      <h4>${esc(t("gst_portal"))}</h4>
      <ol class="steps">${["gst_api_s1", "gst_api_s2", "gst_api_s3"].map((k) => `<li>${esc(t(k))}</li>`).join("")}</ol>
      <label class="field"><span>${esc(t("gst_user"))}</span><input id="fUser" autocomplete="off" value="${esc(p.portal_username || "")}"><small>${esc(t("gst_user_d"))}</small></label>
      <label class="opt"><span><b>${esc(t("gst_api"))}</b><small>${esc(t("gst_api_d"))}</small></span><input type="checkbox" class="switch" id="fApi" ${p.api_enabled ? "checked" : ""}></label>
      <label class="opt"><span><b>${esc(t("gst_auto"))}</b><small>${esc(t("gst_auto_d"))}</small></span><input type="checkbox" class="switch" id="fAuto" ${p.auto_prepare !== false ? "checked" : ""}></label>
      <div class="actions"><button class="btn lime" type="submit">${icon("check")}${esc(t("gst_save"))}</button></div>
    </form>
    <div id="gsNo" class="note" ${reg || editing ? "hidden" : ""}>${icon("info")}${esc(t("gst_threshold"))}</div>`;
  let scheme = p.scheme || "regular", freq = p.frequency || "monthly";
  $("#gsBack").onclick = () => (editing ? loadGst() : go("home"));
  $$("[data-reg]", v).forEach((b) => (b.onclick = () => { $$("[data-reg]", v).forEach((x) => x.classList.toggle("on", x === b)); $("#gsForm").hidden = b.dataset.reg !== "1"; $("#gsNo").hidden = b.dataset.reg === "1"; }));
  $$("[data-sc]", v).forEach((b) => (b.onclick = () => { scheme = b.dataset.sc; $$("[data-sc]", v).forEach((x) => x.classList.toggle("on", x === b)); b.parentElement.style.setProperty("--k", scheme === "composition" ? 1 : 0); $("#fFreqBox").hidden = scheme === "composition"; $("#fCompBox").hidden = scheme !== "composition"; }));
  $$("[data-fq]", v).forEach((b) => (b.onclick = () => { freq = b.dataset.fq; $$("[data-fq]", v).forEach((x) => x.classList.toggle("on", x === b)); b.parentElement.style.setProperty("--k", freq === "quarterly" ? 1 : 0); }));
  const gi = $("#fGstin");
  gi.oninput = async () => {
    gi.value = gi.value.toUpperCase().replace(/[^0-9A-Z]/g, "");
    const m = $("#gstinMsg");
    if (gi.value.length < 15) { m.textContent = ""; m.className = ""; return; }
    try { const c = await api(`/v1/gst/check-gstin?gstin=${encodeURIComponent(gi.value)}`); m.textContent = c.ok ? t("gst_gstin_ok") : c.reason; m.className = c.ok ? "ok" : "bad"; } catch { /* offline */ }
  };
  if (gi.value) gi.oninput();
  $("#gsForm").onsubmit = async (e) => {
    e.preventDefault();
    const body = { registered: true, gstin: gi.value, legal_name: $("#fLegal").value.trim() || null, registered_from: $("#fFrom").value || null,
      scheme, frequency: freq, comp_type: $("#fComp").value, prices_include_tax: $("#fIncl").checked, aato: $("#fBig").checked ? "above5cr" : "upto5cr",
      default_rate: $("#fRate").value === "" ? null : Number($("#fRate").value), default_hsn: $("#fHsn").value.trim() || null,
      portal_username: $("#fUser").value.trim() || null, api_enabled: $("#fApi").checked, auto_prepare: $("#fAuto").checked };
    Object.keys(body).forEach((k) => body[k] === null && delete body[k]);
    try { await api("/v1/gst/profile", { method: "PUT", body }); toast(t("gst_saved")); } catch (err) { toast(err.message); return; }
    loadGst();
  };
  enter(v);
}

/* ---------- one return: figures, what to fix, approve, code, ARN ---------- */
async function openReturn(id) {
  let r; try { r = await api(`/v1/gst/returns/${id}`); } catch { return; }
  const s = r.summary || {}, blocks = (r.issues || []).filter((i) => i.level === "block"), others = (r.issues || []).filter((i) => i.level !== "block");
  const pay = s.payable, src = s.sources || {}, tot = Object.values(src).reduce((a, x) => a + x.amount, 0) || 1;
  const owner = (S.businesses.find((b) => b.id === S.bizId)?.role || "owner") === "owner";
  r.label = periodLabel(r.period);
  openSheet(`<h3>${esc(FORM[r.form])} · ${esc(r.label)} ${stTag(r.status)}</h3>
    ${r.practice ? `<p class="note warnbox">${icon("info")}${esc(t("gst_practice_d"))}</p>` : ""}
    ${r.error ? `<p class="note warnbox">${icon("alert")}${esc(r.error)}</p>` : ""}
    <div class="sum3 gsum"><div><span>${esc(t("gst_sales"))}</span><b>₹${inr(s.invoice_value || 0)}</b></div><div><span>${esc(t("gst_taxable"))}</span><b>₹${inr(s.taxable || 0)}</b></div>
      <div class="lime"><span>${esc(t(pay ? "gst_payable" : "gst_tax"))}</span><b>₹${inr(pay ? pay.total : s.tax || 0)}</b></div></div>
    <table class="gtab"><tr><th>CGST</th><th>SGST</th><th>IGST</th>${s.nil ? `<th>${esc(t("gst_nil"))}</th>` : ""}</tr>
      <tr><td>₹${inr(s.cgst || 0)}</td><td>₹${inr(s.sgst || 0)}</td><td>₹${inr(s.igst || 0)}</td>${s.nil ? `<td>₹${inr(s.nil)}</td>` : ""}</tr></table>
    ${s.itc ? `<p class="note">${esc(t("gst_itc", { amt: inr(s.itc.total), n: s.itc.purchases }))}</p>` : ""}
    <h4>${esc(t("gst_from_src"))}</h4>
    <div class="srcbar">${["voice", "bank", "merchant", "verified"].map((k) => src[k]?.amount ? `<i class="${k}" style="flex:${src[k].amount / tot}"></i>` : "").join("")}</div>
    <div class="srclegend">${["voice", "bank", "merchant", "verified"].filter((k) => src[k]?.count).map((k) => `<div>${srcChip(k)}<b class="money">₹${inr(src[k].amount)}</b></div>`).join("")}</div>
    ${blocks.length ? `<h4 class="bad">${esc(t("gst_fix_first"))}</h4>${blocks.map(issueRow).join("")}` : ""}
    ${others.length ? `<h4>${esc(t("gst_check"))}</h4>${others.map(issueRow).join("")}` : ""}
    ${(s.by_rate || []).length ? `<h4>${esc(t("gst_by_rate"))}</h4><table class="gtab"><tr><th>${esc(t("gst_rate"))}</th><th>${esc(t("gst_taxable"))}</th><th>${esc(t("gst_tax"))}</th></tr>${s.by_rate.map((x) => `<tr><td>${x.rate}%</td><td>₹${inr(x.taxable)}</td><td>₹${inr(x.tax)}</td></tr>`).join("")}</table>` : ""}
    ${(s.b2b || []).length ? `<h4>${esc(t("gst_b2b"))}</h4><table class="gtab"><tr><th>${esc(t("gst_buyer"))}</th><th>${esc(t("gst_invoices"))}</th><th>${esc(t("gst_value"))}</th></tr>${s.b2b.map((x) => `<tr><td>${esc(x.name)}<small>${esc(x.gstin)}</small></td><td>${x.invoices}</td><td>₹${inr(x.value)}</td></tr>`).join("")}</table>` : ""}
    ${(s.hsn || []).length ? `<h4>${esc(t("gst_hsn"))}</h4><table class="gtab"><tr><th>HSN</th><th>${esc(t("gst_rate"))}</th><th>${esc(t("gst_taxable"))}</th></tr>${s.hsn.map((x) => `<tr><td>${esc(x.hsn || "—")}<small>${esc(x.desc)}${x.kind === "b2b" ? " · B2B" : ""}</small></td><td>${x.rate}%</td><td>₹${inr(x.taxable)}</td></tr>`).join("")}</table>` : ""}
    ${s.docs ? `<p class="note">${esc(t("gst_docs", { from: s.docs.from, to: s.docs.to, n: s.docs.count }))}</p>` : ""}
    ${s.challan ? `<div class="note warnbox">${icon("wallet")}${esc(t("gst_challan", { amt: inr(s.challan.total) }))}</div>` : ""}
    <div class="actions wrap">
      ${r.status === "filed" ? `<p class="note okbox">${icon("check")}${esc(t("gst_filed_on", { arn: r.arn, date: fdate(r.filed_at) }))}</p>` : ""}
      ${owner && (r.status === "draft" || r.status === "running") ? `<button class="btn lime" id="rApprove" ${blocks.length ? "disabled" : ""}>${icon("check")}${esc(t("gst_approve"))}</button>` : ""}
      ${owner && r.status === "otp_sent" ? `<button class="btn lime" id="rCode">${icon("check")}${esc(t("gst_enter_code"))}</button>` : ""}
      ${owner && r.status === "needs_payment" ? `<button class="btn lime" id="rPaid">${icon("wallet")}${esc(t(r.practice ? "gst_paid_practice" : "gst_paid"))}</button>` : ""}
      ${!owner && r.status !== "filed" ? `<p class="note">${esc(t("gst_owner_only"))}</p>` : ""}
      <button class="btn" id="rSay">${icon("speaker")}${esc(t("pay_read"))}</button>
      <a class="btn" href="/v1/gst/returns/${r.id}/json" id="rJson">${icon("copy")}${esc(t("gst_json"))}</a>
    </div>`);
  $("#rSay").onclick = (e) => say(t(pay ? "gst_say" : "gst_say1", { form: FORM[r.form], period: r.label, sales: inr(s.invoice_value || 0), tax: inr(s.tax || 0), pay: inr(pay ? pay.total : 0) }), S.lang, true, e.currentTarget);
  $("#rJson").onclick = async (e) => { e.preventDefault(); const res = await fetch(`/v1/gst/returns/${r.id}/json`, { headers: { Authorization: "Bearer " + S.token, "X-Business-Id": S.bizId } }); const b = await res.blob(); const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = `${r.form}_${r.period}.json`; a.click(); };
  $$("[data-fix]").forEach((b) => (b.onclick = () => fixIssue(JSON.parse(b.dataset.fix), id)));
  const ap = $("#rApprove"); if (ap) ap.onclick = () => confirmApprove(r);
  const cd = $("#rCode"); if (cd) cd.onclick = () => askCode(r, null);
  const pd = $("#rPaid"); if (pd) pd.onclick = async () => { let x; try { x = await api(`/v1/gst/returns/${r.id}/paid`, { method: "POST" }); } catch (err) { toast(err.message); return; } askCode(r, x); };
}
const periodLabel = (p) => {
  try {
    const y = +p.slice(0, 4);
    if (p.includes("Q")) { const q = +p.slice(-1), a = new Date(y, 3 * q - 3, 1), b = new Date(y, 3 * q - 1, 1), f = { month: "short" }; return `${a.toLocaleDateString(BCP[S.lang], f)}–${b.toLocaleDateString(BCP[S.lang], f)} ${y}`; }
    return new Date(y, +p.slice(5, 7) - 1, 1).toLocaleDateString(BCP[S.lang], { month: "long", year: "numeric" });
  } catch { return p; }
};
function issueText(i) {
  const k = "gi_" + i.code, p = { ...(i.params || {}) };
  if (p.amount != null) p.amount = inr(p.amount);
  if (p.date) p.date = fdate(p.date);
  const s = t(k, p);
  return s && s !== k ? s : i.text;
}
function issueRow(i) {
  return `<div class="issue ${i.level}"><span>${icon(i.level === "block" ? "alert" : "info")}</span><p>${esc(issueText(i))}</p>${i.fix ? `<button class="btn sm" data-fix='${esc(JSON.stringify(i.fix))}'>${esc(t("gst_fix"))}</button>` : ""}</div>`;
}
async function fixIssue(fix, rid) {
  if (fix.type === "profile") { closeSheet(); const v = $("#v-gst"); if (S.tab !== "gst") await go("gst"); gstSetup($("#v-gst") || v, S.gst.profile, true); return; }
  if (fix.type === "items") {
    let d; try { d = await api("/v1/gst/items"); } catch { return; }
    const list = d.items.filter((x) => fix.ids.includes(x.id));
    openSheet(`<h3>${esc(t("gst_items_t"))}</h3><p class="note">${esc(t("gst_items_d"))}</p>
      ${list.map((x) => `<div class="itax" data-id="${x.id}"><b>${esc(x.name)}</b>
        ${x.suggest.length ? `<div class="chips">${x.suggest.map((sg) => `<button type="button" class="chip" data-h="${sg.hsn}" data-r="${sg.rate}" title="${esc(sg.desc)}">${sg.hsn} · ${sg.rate}%</button>`).join("")}</div><small>${esc(x.suggest[0].desc)} — ${esc(t("gst_suggest_note"))}</small>` : ""}
        <div class="two"><input class="iH" inputmode="numeric" maxlength="8" placeholder="HSN" value="${esc(x.hsn || "")}"><select class="iR"><option value="">${esc(t("gst_rate"))}</option>${[0, 0.25, 3, 5, 18, 40].map((r) => `<option value="${r}" ${x.rate === r ? "selected" : ""}>${r}%</option>`).join("")}</select></div></div>`).join("")}
      <div class="actions"><button class="btn lime" id="iSave">${icon("check")}${esc(t("gst_save"))}</button></div>`);
    $$(".itax .chip").forEach((c) => (c.onclick = () => { const row = c.closest(".itax"); $(".iH", row).value = c.dataset.h; $(".iR", row).value = c.dataset.r; }));
    $("#iSave").onclick = async () => {
      for (const row of $$(".itax")) {
        const hsn = $(".iH", row).value.trim(), rate = $(".iR", row).value;
        if (!hsn || rate === "") continue;
        try { await api(`/v1/gst/items/${row.dataset.id}`, { method: "PUT", body: { hsn, rate: Number(rate) } }); } catch (err) { toast(err.message); return; }
      }
      toast(t("gst_saved")); openReturn(rid);
    };
    return;
  }
  if (fix.type === "parties") {
    let d; try { d = await api("/v1/gst/parties"); } catch { return; }
    const list = d.parties.filter((x) => fix.ids.includes(x.id));
    openSheet(`<h3>${esc(t("gst_parties_t"))}</h3>${list.map((x) => `<label class="field" data-id="${x.id}"><span>${esc(x.name)}</span><input class="pG" maxlength="15" value="${esc(x.gstin || "")}"></label>`).join("")}
      <div class="actions"><button class="btn lime" id="pSave">${icon("check")}${esc(t("gst_save"))}</button></div>`);
    $("#pSave").onclick = async () => {
      for (const row of $$("[data-id]")) {
        try { await api(`/v1/gst/parties/${row.dataset.id}`, { method: "PUT", body: { gstin: $(".pG", row).value.trim().toUpperCase() } }); } catch (err) { toast(err.message); return; }
      }
      toast(t("gst_saved")); openReturn(rid);
    };
  }
}
function confirmApprove(r) {
  const s = r.summary, pay = s.payable;
  openSheet(`<h3>${esc(t("gst_confirm_t"))}</h3>
    <p class="lede">${esc(t("gst_confirm", { form: FORM[r.form], period: r.label, gstin: S.gst.profile.gstin }))}</p>
    <table class="gtab"><tr><td>${esc(t("gst_sales"))}</td><td>₹${inr(s.invoice_value)}</td></tr><tr><td>${esc(t("gst_taxable"))}</td><td>₹${inr(s.taxable)}</td></tr>
      <tr><td>${esc(t("gst_tax"))}</td><td>₹${inr(s.tax)}</td></tr>${pay ? `<tr><td><b>${esc(t("gst_payable"))}</b></td><td><b>₹${inr(pay.total)}</b></td></tr>` : ""}</table>
    <label class="opt"><span><b>${esc(t("gst_checked"))}</b></span><input type="checkbox" class="switch" id="cOk"></label>
    <div class="actions"><button class="btn lime" id="cGo" disabled>${icon("check")}${esc(t("gst_send_code"))}</button><button class="linkbtn" id="cNo">${esc(t("cancel"))}</button></div>`);
  $("#cOk").onchange = (e) => ($("#cGo").disabled = !e.target.checked);
  $("#cNo").onclick = () => openReturn(r.id);
  $("#cGo").onclick = async () => {
    let x; try { x = await api(`/v1/gst/returns/${r.id}/approve`, { method: "POST" }); } catch (err) { toast(err.message); openReturn(r.id); return; }
    askCode(r, x);
  };
}
function askCode(r, x) {
  openSheet(`<h3>${esc(t("gst_code_t"))}</h3>
    <p class="lede">${esc(t(x && x.step === "session" ? "gst_code_session" : "gst_code_d"))}</p>
    ${x && x.practice_code ? `<p class="note warnbox">${icon("info")}${esc(t("gst_code_practice", { code: x.practice_code }))}</p>` : ""}
    <input id="otpIn" class="otp" inputmode="numeric" maxlength="8" autocomplete="one-time-code" aria-label="${esc(t("gst_code_t"))}">
    <div class="actions"><button class="btn lime" id="otpGo">${icon("check")}${esc(t("gst_file_now"))}</button></div><div id="otpOut" aria-live="polite"></div>`);
  $("#otpIn").focus();
  $("#otpGo").onclick = async () => {
    const otp = $("#otpIn").value.trim(); if (!otp) return;
    $("#otpGo").disabled = true;
    let res; try { res = await api(`/v1/gst/returns/${r.id}/file`, { method: "POST", body: { otp } }); } catch (err) { $("#otpOut").innerHTML = `<p class="note warnbox">${esc(err.message)}</p>`; $("#otpGo").disabled = false; return; }
    if (res.status === "otp_sent") return askCode(r, res);
    if (res.status === "needs_payment") { toast(t("gst_challan", { amt: inr(res.challan.total) })); openReturn(r.id); return; }
    if (res.status === "filed") {
      const msg = t("gst_filed_say", { form: FORM[r.form], period: r.label, arn: res.arn });
      openSheet(`<div class="done"><span class="big">${icon("check", 2.5)}</span><h3>${esc(t("gs_filed"))}</h3><p>${esc(msg)}</p>${res.practice ? `<p class="note">${esc(t("gst_practice_d"))}</p>` : ""}
        <div class="actions"><button class="btn lime" id="dOk">${esc(t("done"))}</button></div></div>`);
      if (S.speak) say(msg, S.lang);
      $("#dOk").onclick = () => { closeSheet(); loadGst(); };
    }
  };
}

/* the phone's back button: close what is open, then go home, then leave the app */
window.__bosBack = () => {
  if ($("#listen")?.classList.contains("on")) { $("#recCancel").click(); return true; }
  if ($("#sheet")?.classList.contains("on")) { closeSheet(); return true; }
  if (!$("#app").hidden && S.tab && S.tab !== "home") { go("home"); return true; }
  return false;
};

boot().catch((e) => { console.error(e); hideSplash(); bootFailed(); });
