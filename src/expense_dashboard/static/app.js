// Live expense dashboard. The server pushes a fresh "snapshot" over Server-Sent Events whenever the data changes;
// this file only draws it. Charts are plain SVG: no chart library, nothing loaded from the internet.
"use strict";

const $ = (id) => document.getElementById(id);
const NS = "http://www.w3.org/2000/svg";
const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
let cur = "₹";
const money = (x) => cur + inr.format(x);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

let source = null;      // the EventSource
let last = null;        // the previous snapshot
let seenIds = null;     // feed ids already on screen (so only really new rows flash)
let heroShown = 0;

// ---------- live connection ----------
function connect(month) {
  if (source) source.close();
  setLive("connecting");
  source = new EventSource("/api/stream" + (month ? "?month=" + month : ""));
  source.addEventListener("snapshot", (e) => { setLive("on"); $("problem").hidden = true; render(JSON.parse(e.data)); });
  source.addEventListener("problem", (e) => { const p = $("problem"); p.textContent = JSON.parse(e.data).error; p.hidden = false; });
  source.onerror = () => setLive("off");   // EventSource reconnects by itself
}

function setLive(state) {
  const el = $("live");
  el.className = "live " + state;
  el.querySelector("b").textContent = { on: "live", connecting: "connecting", off: "reconnecting" }[state];
}

$("month").addEventListener("change", (e) => switchMonth(e.target.value));

function switchMonth(month) { last = null; seenIds = null; connect(month); }

// Month / Year tabs on the big chart
let view = "month";
function setView(v) {
  view = v;
  $("tab-month").setAttribute("aria-selected", v === "month");
  $("tab-year").setAttribute("aria-selected", v === "year");
  $("month-view").hidden = v !== "month";
  $("year-view").hidden = v !== "year";
  $("line-legend").hidden = v !== "month";
  if (last) { if (v === "year") yearChart(last); else lineChart(last); setTitle(last); }
}
$("tab-month").addEventListener("click", () => setView("month"));
$("tab-year").addEventListener("click", () => setView("year"));

function setTitle(s) {
  $("line-title").textContent = view === "year" ? s.year.year + ", month by month" : "Spending through " + s.month_name + " (running total)";
}

// ---------- drawing ----------
function render(s) {
  cur = s.currency || "₹";
  fillMonths(s);
  $("updated").textContent = "updated " + new Date().toLocaleTimeString();

  const label = s.is_current_month ? "Spent this month" : "Spent in " + s.month_name;
  $("hero-label").textContent = label;
  animateHero(s.total, last !== null && s.total !== last.total);

  const d = $("delta");
  if (s.change_pct === null) {
    d.textContent = s.prev_same_days ? "" : "No spending in " + s.prev_month_name + " to compare with";
  } else {
    const up = s.change_pct > 0;
    const span = s.is_current_month ? "the same " + s.upto_day + " days of " + s.prev_month_name : s.prev_month_name;
    d.innerHTML = `<b class="${up ? "up" : "down"}">${up ? "▲" : "▼"} ${Math.abs(s.change_pct)}% ${up ? "more" : "less"}</b> than ${esc(span)} (${esc(money(s.prev_same_days))})`;
  }

  $("t-today").textContent = money(s.today_total);
  $("t-week").textContent = money(s.week_total);
  $("t-count").textContent = s.count;
  $("t-big").textContent = s.biggest ? money(s.biggest.amount) : "–";
  $("t-big-sub").textContent = s.biggest ? s.biggest.label + " · " + s.biggest.category : "";

  if (view === "year") yearChart(s); else lineChart(s);
  setTitle(s);
  categoryChart(s);
  feed(s);
  last = s;
}

function fillMonths(s) {
  const sel = $("month");
  const want = s.months.join(",");
  if (sel.dataset.months !== want) {
    sel.innerHTML = s.months.map((m) => `<option value="${m}">${monthName(m)}</option>`).join("");
    sel.dataset.months = want;
  }
  sel.value = s.month;
}

const monthName = (ym) => new Date(ym + "-01T00:00:00").toLocaleString("en-IN", { month: "long", year: "numeric" });

function animateHero(target, bump) {
  const el = $("hero-value");
  const from = heroShown, start = performance.now(), ms = bump ? 700 : 0;
  const step = (t) => {
    const k = ms ? Math.min(1, (t - start) / ms) : 1;
    const v = from + (target - from) * (1 - Math.pow(1 - k, 3));
    el.textContent = money(Math.round(v));
    if (k < 1) requestAnimationFrame(step); else { el.textContent = money(target); heroShown = target; }
  };
  requestAnimationFrame(step);
  if (bump) { el.classList.remove("bump"); void el.offsetWidth; el.classList.add("bump"); }
}

function svg(tag, attrs = {}, parent) {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (parent) parent.appendChild(n);
  return n;
}

function niceMax(v) {
  if (v <= 0) return 1000;
  const p = Math.pow(10, Math.floor(Math.log10(v)));
  for (const m of [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * p >= v) return m * p;
  return 10 * p;
}
const tick = (v) => (v >= 10000 ? cur + inr.format(v / 1000) + "K" : cur + inr.format(v));

// Cumulative spending by day: this month (green, the story) against last month (grey, context).
function lineChart(s) {
  const box = $("line-chart");
  box.innerHTML = "";
  const W = Math.max(520, box.clientWidth), H = 270, L = 64, R = 150, T = 16, B = 30;   // drawn at real pixel size, so text stays readable
  const thisName = s.month_name.split(" ")[0], prevName = s.prev_month_name;
  const cum = s.cumulative, prev = s.prev_cumulative, days = s.days_in_month;
  const ymax = niceMax(Math.max(cum.at(-1) || 0, prev.at(-1) || 0));
  const x = (day) => L + ((day - 1) / Math.max(1, days - 1)) * (W - L - R);
  const y = (v) => T + (1 - v / ymax) * (H - T - B);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img",
    "aria-label": `Cumulative spending by day: ${thisName} ${money(cum.at(-1) || 0)} so far, ${prevName} ${money(prev.at(-1) || 0)} in total` }, box);

  for (let i = 0; i <= 4; i++) {
    const v = (ymax / 4) * i;
    svg("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: "grid" }, root);
    svg("text", { x: L - 10, y: y(v) + 4, "text-anchor": "end" }, root).textContent = tick(v);
  }
  for (const d of [1, 8, 15, 22, days]) svg("text", { x: x(d), y: H - 8, "text-anchor": "middle" }, root).textContent = d === 1 ? "1st" : d;

  const path = (vals) => vals.map((v, i) => `${i ? "L" : "M"}${x(i + 1).toFixed(1)},${y(v).toFixed(1)}`).join("");
  if (prev.length) svg("path", { d: path(prev), fill: "none", class: "context", "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, root);
  if (cum.length) {
    svg("path", { d: path(cum) + `L${x(cum.length)},${y(0)}L${x(1)},${y(0)}Z`, fill: "var(--series-wash)" }, root);
    svg("path", { d: path(cum), fill: "none", class: "series", "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, root);
  }

  // end labels: name + amount, kept apart if the two ends are close
  const ends = [];
  if (prev.length) ends.push({ name: prevName, v: prev.at(-1), px: x(prev.length), py: y(prev.at(-1)), cls: "context" });
  if (cum.length) ends.push({ name: thisName + (s.is_current_month ? " so far" : ""), v: cum.at(-1), px: x(cum.length), py: y(cum.at(-1)), cls: "series" });
  ends.sort((a, b) => a.py - b.py);
  if (ends.length === 2 && ends[1].py - ends[0].py < 34) { const mid = (ends[0].py + ends[1].py) / 2; ends[0].ly = mid - 17; ends[1].ly = mid + 17; }
  for (const e of ends) {
    const ly = e.ly ?? e.py;
    if (e.cls === "series") svg("circle", { cx: e.px, cy: e.py, r: 5, fill: "var(--series)", stroke: "var(--card)", "stroke-width": 2 }, root);
    const lx = W - R + 12;
    if (e.px < W - R - 4) svg("line", { x1: e.px + 6, x2: lx - 4, y1: e.py, y2: ly, stroke: "var(--line)", "stroke-width": 1 }, root);
    svg("text", { x: lx, y: ly - 2, class: "value-label" }, root).textContent = money(e.v);
    svg("text", { x: lx, y: ly + 14 }, root).textContent = e.name;
  }

  // hover: crosshair + tooltip for the day under the pointer
  const hair = svg("line", { y1: T, y2: H - B, stroke: "#4a4a4a", "stroke-width": 1, visibility: "hidden" }, root);
  const dotA = svg("circle", { r: 5, fill: "var(--series)", stroke: "var(--card)", "stroke-width": 2, visibility: "hidden" }, root);
  const dotB = svg("circle", { r: 5, fill: "var(--context)", stroke: "var(--card)", "stroke-width": 2, visibility: "hidden" }, root);
  const hit = svg("rect", { x: L, y: T, width: W - L - R, height: H - T - B, fill: "transparent" }, root);
  hit.addEventListener("pointermove", (ev) => {
    const r = root.getBoundingClientRect();
    const sx = ((ev.clientX - r.left) / r.width) * W;
    const day = Math.max(1, Math.min(days, Math.round(1 + ((sx - L) / (W - L - R)) * (days - 1))));
    hair.setAttribute("x1", x(day)); hair.setAttribute("x2", x(day)); hair.setAttribute("visibility", "visible");
    place(dotA, day <= cum.length, x(day), y(cum[day - 1] ?? 0));
    place(dotB, day <= prev.length, x(day), y(prev[day - 1] ?? 0));
    let html = `<b>Day ${day}</b>`;
    if (day <= cum.length) html += `<br><span class="k" style="background:var(--series)"></span>${esc(thisName)}: ${esc(money(cum[day - 1]))}`;
    if (day <= prev.length) html += `<br><span class="k" style="background:var(--context)"></span>${esc(prevName)}: ${esc(money(prev[day - 1]))}`;
    showTip(ev, html);
  });
  hit.addEventListener("pointerleave", () => { [hair, dotA, dotB].forEach((n) => n.setAttribute("visibility", "hidden")); hideTip(); });

  $("line-legend").innerHTML = `<span><i style="background:var(--series)"></i>${esc(thisName)}</span><span><i style="background:var(--context)"></i>${esc(prevName)}</span>`;
  const rows = Array.from({ length: days }, (_, i) => i).filter((i) => i < cum.length || i < prev.length)
    .map((i) => `<tr><td>${i + 1}</td><td class="num">${i < cum.length ? esc(money(cum[i])) : ""}</td><td class="num">${i < prev.length ? esc(money(prev[i])) : ""}</td></tr>`).join("");
  $("line-table").innerHTML = `<table><tr><th>Day</th><th class="num">${esc(thisName)}</th><th class="num">${esc(prevName)}</th></tr>${rows}</table>`;
}

// The year: one column per month, one colour. Click a month to open it.
function yearChart(s) {
  const Y = s.year, box = $("year-chart");
  box.innerHTML = "";
  const stat = (label, value) => `<div>${esc(label)}<b>${esc(value)}</b></div>`;
  $("year-stats").innerHTML =
    stat(Y.year === Number(s.today.slice(0, 4)) ? Y.year + " so far" : "Total " + Y.year, money(Y.total)) +
    (Y.average !== null ? stat(`Average month (${Y.average_months} full month${Y.average_months === 1 ? "" : "s"})`, money(Math.round(Y.average))) : "") +
    (Y.top_month ? stat("Most expensive month", Y.top_month.name + " · " + money(Y.top_month.amount)) : "") +
    (Y.top_category ? stat("Top category", Y.top_category.category + " · " + money(Y.top_category.amount)) : "");

  const W = Math.max(520, box.clientWidth), H = 230, L = 64, R = 110, T = 22, B = 30;
  const vals = Y.months.map((m) => m.amount ?? 0);
  const ymax = niceMax(Math.max(...vals, Y.average || 0));
  const band = (W - L - R) / 12, barW = Math.min(24, band * 0.6);
  const x = (i) => L + band * i + band / 2;
  const y = (v) => T + (1 - v / ymax) * (H - T - B);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img",
    "aria-label": `Spending by month in ${Y.year}: ` + Y.months.filter((m) => m.amount !== null).map((m) => `${m.name} ${money(m.amount)}`).join(", ") }, box);
  for (let i = 0; i <= 4; i++) {
    const v = (ymax / 4) * i;
    svg("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: "grid" }, root);
    svg("text", { x: L - 10, y: y(v) + 4, "text-anchor": "end" }, root).textContent = tick(v);
  }
  const topIdx = vals.indexOf(Math.max(...vals));
  Y.months.forEach((m, i) => {
    const selected = m.month === s.month;
    svg("text", { x: x(i), y: H - 8, "text-anchor": "middle", class: "month-name" + (selected ? " selected" : "") }, root).textContent = m.name;
    if (m.amount === null) return;
    const h = Math.max(m.amount > 0 ? 2 : 0, y(0) - y(m.amount)), r = Math.min(4, h / 2), x0 = x(i) - barW / 2, top = y(0) - h;
    if (h > 0) svg("path", { d: `M${x0},${y(0)}V${top + r}Q${x0},${top} ${x0 + r},${top}H${x0 + barW - r}Q${x0 + barW},${top} ${x0 + barW},${top + r}V${y(0)}Z`,
      fill: "var(--series)", opacity: selected ? 1 : 0.55 }, root);
    if (m.amount > 0 && (selected || i === topIdx)) svg("text", { x: x(i), y: top - 6, "text-anchor": "middle", class: "value-label" }, root).textContent = money(Math.round(m.amount));
    const hit = svg("rect", { x: L + band * i, y: T, width: band, height: H - T - B + 20, fill: "transparent", class: "col-hit", tabindex: 0,
      "aria-label": `${m.name}: ${money(m.amount)}. Open this month` }, root);
    hit.addEventListener("pointermove", (ev) => showTip(ev, `<b>${esc(monthName(m.month))}</b><br>${esc(money(m.amount))}${m.month === s.month ? "" : "<br><span class='dim'>click to open</span>"}`));
    hit.addEventListener("pointerleave", hideTip);
    hit.addEventListener("click", () => { hideTip(); if (m.month !== s.month) switchMonth(m.month); });
    hit.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && m.month !== s.month) switchMonth(m.month); });
  });
  if (Y.average) {   // the average month, as a dashed reference line with its name and number
    svg("line", { x1: L, x2: W - R, y1: y(Y.average), y2: y(Y.average), class: "ref" }, root);
    svg("text", { x: W - R + 8, y: y(Y.average) - 2, class: "value-label" }, root).textContent = money(Math.round(Y.average));
    svg("text", { x: W - R + 8, y: y(Y.average) + 14 }, root).textContent = "average";
  }
  $("year-table").innerHTML = `<table><tr><th>Month</th><th class="num">Spent</th></tr>` +
    Y.months.filter((m) => m.amount !== null).map((m) => `<tr><td>${esc(monthName(m.month))}</td><td class="num">${esc(money(m.amount))}</td></tr>`).join("") + "</table>";
}

function place(dot, show, cx, cy) {
  dot.setAttribute("visibility", show ? "visible" : "hidden");
  dot.setAttribute("cx", cx); dot.setAttribute("cy", cy);
}

// Spending by category: one series, so one colour; sorted, value at the bar's tip.
function categoryChart(s) {
  const box = $("cat-chart");
  box.innerHTML = "";
  const cats = s.categories;
  $("cat-title").textContent = "By category · " + s.month_name;
  if (!cats.length) { box.innerHTML = '<p class="dim">No expenses this month yet.</p>'; $("cat-table").innerHTML = ""; return; }
  const W = Math.max(320, box.clientWidth), rowH = 34, bar = 20, L = 120, R = 96, T = 4;
  const H = T + cats.length * rowH;
  const max = Math.max(...cats.map((c) => c.amount));
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Spending by category: " + cats.map((c) => `${c.category} ${money(c.amount)}`).join(", ") }, box);
  cats.forEach((c, i) => {
    const cy = T + i * rowH + rowH / 2;
    const w = Math.max(2, (c.amount / max) * (W - L - R));
    svg("text", { x: L - 12, y: cy + 4, "text-anchor": "end" }, root).textContent = c.category;
    // 4px rounded at the data end, square at the baseline
    const r = Math.min(4, w / 2);
    svg("path", { d: `M${L},${cy - bar / 2}H${L + w - r}Q${L + w},${cy - bar / 2} ${L + w},${cy - bar / 2 + r}V${cy + bar / 2 - r}Q${L + w},${cy + bar / 2} ${L + w - r},${cy + bar / 2}H${L}Z`, fill: "var(--series)" }, root);
    svg("text", { x: L + w + 8, y: cy + 4, class: "value-label" }, root).textContent = money(c.amount);
    const hit = svg("rect", { x: 0, y: cy - rowH / 2, width: W, height: rowH, fill: "transparent" }, root);
    hit.addEventListener("pointermove", (ev) => showTip(ev, `<b>${esc(c.category)}</b><br>${esc(money(c.amount))} · ${c.count} expense${c.count === 1 ? "" : "s"} · ${c.share}% of the month`));
    hit.addEventListener("pointerleave", hideTip);
  });
  $("cat-table").innerHTML = `<table><tr><th>Category</th><th class="num">Amount</th><th class="num">Expenses</th><th class="num">Share</th></tr>` +
    cats.map((c) => `<tr><td>${esc(c.category)}</td><td class="num">${esc(money(c.amount))}</td><td class="num">${c.count}</td><td class="num">${c.share}%</td></tr>`).join("") + "</table>";
}

function feed(s) {
  const fresh = seenIds ? s.feed.filter((e) => !seenIds.has(e.id)).map((e) => e.id) : [];
  $("feed").innerHTML = s.feed.map((e) => {
    const when = new Date(e.date + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });
    return `<tr class="${fresh.includes(e.id) ? "new" : ""}"><td class="when">${esc(when)}</td>` +
      `<td class="what">${esc(e.label)}${fresh.includes(e.id) ? '<span class="tag">NEW</span>' : ""}</td>` +
      `<td class="cat">${esc(e.category)}</td><td class="amt">${esc(money(e.amount))}</td></tr>`;
  }).join("") || '<tr><td class="dim">No expenses yet.</td></tr>';
  seenIds = new Set(s.feed.map((e) => e.id));
}

// ---------- tooltip ----------
function showTip(ev, html) {
  const t = $("tip");
  t.innerHTML = html; t.hidden = false;
  const pad = 14, w = t.offsetWidth, h = t.offsetHeight;
  let left = ev.clientX + pad, top = ev.clientY + pad;
  if (left + w > innerWidth - 8) left = ev.clientX - w - pad;
  if (top + h > innerHeight - 8) top = ev.clientY - h - pad;
  t.style.left = left + "px"; t.style.top = top + "px";
}
const hideTip = () => { $("tip").hidden = true; };

// charts are drawn at their real width, so redraw them when the window size changes
let resizeTimer;
addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => { if (last) { if (view === "year") yearChart(last); else lineChart(last); categoryChart(last); } }, 150); });

connect(null);
