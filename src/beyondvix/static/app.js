// BeyondVIX interface: a vanilla ES module with no build step. Every number comes from the local API.
const $ = (s) => document.querySelector(s);
const state = { meta: null, loaded: {}, seq: {} };

// ---------------------------------------------------------------- utilities
function qs(params) {
  const u = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    if (Array.isArray(v)) v.forEach((x) => u.append(k, x)); else u.append(k, v);
  }
  return u.toString();
}
async function api(path, params = {}, opts = {}) {
  const url = `/api/${path}${Object.keys(params).length ? "?" + qs(params) : ""}`;
  const r = await fetch(url, opts);
  if (!r.ok) {
    let msg = r.statusText;
    try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch {}
    throw new Error(msg);
  }
  return r.json();
}
// Only the latest request per key may render, so a slow response never overwrites a newer one.
function invalidate(key) { state.seq[key] = (state.seq[key] || 0) + 1; }
async function guarded(key, fn) {
  const id = (state.seq[key] = (state.seq[key] || 0) + 1);
  try { const res = await fn(); return id === state.seq[key] ? res : null; }
  catch (e) { if (id === state.seq[key]) toast(e.message); return null; }
}
function toast(msg) { const t = $("#toast"); t.textContent = msg; t.hidden = false; clearTimeout(t._h); t._h = setTimeout(() => (t.hidden = true), 6000); }
const f = (x, d = 4) => (x === null || x === undefined || Number.isNaN(x) ? "—" : Number(x).toFixed(d).replace(/^-/, "−"));
const fs = (x, d = 4) => (x === null || x === undefined || Number.isNaN(x) ? "—" : (x > 0 ? "+" : "") + f(x, d));  // explicit sign
const n0 = (x) => Number(x).toLocaleString("en-US");
const pf = (x) => (x === null || x === undefined ? "—" : x < 0.001 ? "<0.001" : Number(x).toFixed(3));
const pTxt = (x) => (x === null || x === undefined ? "n/a" : x < 0.001 ? "p < 0.001" : `p = ${Number(x).toFixed(3)}`);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const debounce = (fn, ms = 250) => { let h; return (...a) => { clearTimeout(h); h = setTimeout(() => fn(...a), ms); }; };
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const modelInfo = (id) => state.meta.models.find((m) => m.id === id);
const periodInfo = (id) => state.meta.periods.find((p) => p.id === id);
const label = (id) => modelInfo(id)?.label ?? id;
const N = (x) => `<span class="num">${x}</span>`;
const SIG = 0.05;
const listJoin = (xs) => (xs.length <= 1 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`);
// Categorical color follows the entity (its position in the model list), never the selection order.
const seriesColor = (i) => css(`--s${(i % 8) + 1}`);
const modelColor = (id) => seriesColor(Math.max(0, state.meta.models.findIndex((m) => m.id === id)));
const periodColor = (id) => css(`--p${(Math.max(0, state.meta.periods.findIndex((p) => p.id === id)) % 2) + 1}`);
function rgba(hex, a) {
  const h = hex.replace("#", ""), n = parseInt(h.length === 3 ? h.split("").map((c) => c + c).join("") : h, 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
}

// ---------------------------------------------------------------- charts
function axis(base, extra = {}) {
  const out = { ...base, ...extra };
  const t = extra.title;
  out.title = { ...(base.title || {}), ...(typeof t === "string" ? { text: t } : t || {}) };
  return out;
}
function layout(extra = {}) {
  const small = window.innerWidth < 640;
  const ax = {
    gridcolor: css("--rule"), linecolor: css("--rule-strong"), zerolinecolor: css("--muted"), zerolinewidth: 1,
    tickfont: { size: small ? 11 : 12, color: css("--muted") }, automargin: true,
    title: { font: { size: 12, color: css("--muted") }, standoff: 8 },
  };
  return {
    paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
    font: { family: css("--sans"), color: css("--ink-2"), size: 12 },
    xaxis: axis({ ...ax, showgrid: false, showline: true, ticks: "outside", tickcolor: css("--rule-strong"), ticklen: 4 }, extra.xaxis),
    yaxis: axis({ ...ax, showline: false, ticks: "" }, extra.yaxis),
    legend: { orientation: "h", traceorder: "normal", x: 0, xanchor: "left", y: 1.01, yanchor: "bottom", font: { size: 12, color: css("--ink-2") }, bgcolor: "rgba(0,0,0,0)" },
    hoverlabel: { bgcolor: css("--surface"), bordercolor: css("--rule-strong"), font: { family: css("--sans"), color: css("--ink"), size: 12 } },
    ...Object.fromEntries(Object.entries(extra).filter(([k]) => !["xaxis", "yaxis", "margin"].includes(k))),
    margin: { l: 52, r: 12, t: 34, b: 40, ...(extra.margin || {}) },
  };
}
const PLOTS = new Map();  // element -> build(): lets theme and font changes restyle a chart without refetching
function plot(el, build) {
  if (!window.Plotly) { el.textContent = "The charting library did not load."; return; }
  PLOTS.set(el, build);
  const { traces, lay } = build();
  // Size from the CSS box; Plotly otherwise falls back to a fixed 450 px height.
  Plotly.react(el, traces, layout({ height: el.clientHeight || undefined, ...lay }), { responsive: true, displaylogo: false, displayModeBar: "hover",
    modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"] });
}
function replotAll() { for (const [el, build] of PLOTS) plot(el, build); for (const [el, x] of BALANCES) drawBalance(el, x); }
// Re-fit charts whose CSS height changed at a breakpoint; Plotly's responsive mode handles widths.
window.addEventListener("resize", debounce(() => {
  for (const [el, build] of PLOTS) {
    if (el.clientHeight && el._fullLayout && Math.abs(el._fullLayout.height - el.clientHeight) > 2) plot(el, build);
  }
  for (const [el, x] of BALANCES) if (Math.abs((el._w || 0) - el.clientWidth) > 2) drawBalance(el, x);
}, 200));
// Plotly measures text when it draws: wait briefly for the typeface, and redraw if it arrives later.
const FONTS_READY = document.fonts
  ? Promise.race([Promise.all(['400 12px "Instrument Sans"', '600 12px "Instrument Sans"', '400 12px "BeyondVIX Symbols"']
      .map((s) => document.fonts.load(s, "ΔR₁"))).catch(() => {}), new Promise((r) => setTimeout(r, 2500))])
  : Promise.resolve();
document.fonts?.addEventListener?.("loadingdone", debounce(replotAll, 100));

// The risk balance: the decomposition ΔR = −G + E₁ − E₀ drawn as steps on a beam that pivots at zero.
const BALANCES = new Map();
const SVGNS = "http://www.w3.org/2000/svg";
function niceCeil(v) {
  const e = 10 ** Math.floor(Math.log10(v));
  return [1, 2, 2.5, 5, 10].map((m) => m * e).find((x) => x >= v);
}
function drawBalance(el, x) {
  BALANCES.set(el, x);
  const W = Math.max(300, el.clientWidth || 600), narrow = W < 400;
  el._w = el.clientWidth;
  const s1 = -x.G, s2 = s1 + x.E1, s3 = s2 - x.E0;
  const rows = [
    { name: "Information gain", sym: "−G", from: 0, to: s1, val: -x.G, cls: "--g" },
    { name: "Model risk, better-informed", short: "Model risk, I₁", sym: "+E₁", from: s1, to: s2, val: x.E1, cls: "--e1" },
    { name: "Model risk, baseline", short: "Model risk, I₀", sym: "−E₀", from: s2, to: s3, val: -x.E0, cls: "--e0" },
    { name: "Net expected difference", short: "Net difference", sym: "ΔR", from: 0, to: x.delta_R, val: x.delta_R, cls: "--ink", net: true },
  ];
  const M = niceCeil(Math.max(1e-6, ...rows.flatMap((r) => [Math.abs(r.from), Math.abs(r.to)])) * 1.02);
  const compact = W < 640, labelW = narrow ? 0 : compact ? 118 : Math.min(220, Math.round(W * 0.3));
  const x0 = labelW + 64, x1 = W - 64, mid = (x0 + x1) / 2, half = (x1 - x0) / 2;
  const sx = (v) => mid + (v / M) * half;
  const top = 30, rowH = narrow ? 50 : 40, barH = 14;
  const parts = [];
  const t = (x_, y, txt, cls, anchor = "start") => parts.push(`<text x="${x_}" y="${y}" class="${cls}" text-anchor="${anchor}">${txt}</text>`);
  t(sx(-M), 14, half < 150 ? "← I₁ wins" : "← Better-informed wins", "bl-side");
  t(sx(M), 14, half < 150 ? "I₀ wins →" : "Baseline wins →", "bl-side", "end");
  let yEnd = top;
  rows.forEach((r, i) => {
    const y = top + i * rowH + (r.net ? 14 : 0) + (narrow ? 18 : 0);
    const a = Math.min(sx(r.from), sx(r.to)), b = Math.max(sx(r.from), sx(r.to));
    if (r.net) parts.push(`<line x1="0" x2="${W}" y1="${y - 13 - (narrow ? 18 : 0)}" y2="${y - 13 - (narrow ? 18 : 0)}" class="bl-axis"/>`);
    if (narrow) t(0, y - 6, `${r.sym} · ${r.name}`, "bl-label");
    else { t(labelW, y + barH / 2 + 1, compact ? (r.short || r.name) : r.name, "bl-label", "end"); t(labelW, y + barH / 2 + 15, r.sym, "bl-sub", "end"); }
    parts.push(`<rect x="${a}" y="${y}" width="${Math.max(1.5, b - a)}" height="${barH}" rx="2" fill="var(${r.cls})"><title>${r.sym} = ${f(r.val)}</title></rect>`);
    const left = r.to < r.from;
    t(left ? a - 6 : b + 6, y + barH / 2 + 4.5, fs(r.val), "bl-val", left ? "end" : "start");
    if (i < 2) parts.push(`<line x1="${sx(r.to)}" x2="${sx(r.to)}" y1="${y + barH}" y2="${y + rowH}" class="bl-guide"/>`);
    yEnd = y + barH;
  });
  const base = yEnd + 14;
  parts.unshift(`<line x1="${mid}" x2="${mid}" y1="${top - 6}" y2="${base}" class="bl-zero"/>`);
  parts.push(`<path d="M${mid} ${base} l8 12 h-16 z" class="bl-fulcrum"/>`);
  t(sx(-M), base + 11, f(-M, 2), "bl-sub");
  t(sx(M), base + 11, f(M, 2), "bl-sub", "end");
  t(mid, base + 26, "0", "bl-sub", "middle");
  const H = base + 32;
  el.innerHTML = `<svg xmlns="${SVGNS}" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="presentation">${parts.join("")}</svg>`;
}

function fillSelect(sel, items, value) {
  sel.innerHTML = items.map((i) => `<option value="${esc(i.id)}">${esc(i.label)}</option>`).join("");
  if (value !== undefined) sel.value = value;
}
function stat(k, v, s = "", cls = "") { return `<div class="stat ${cls}"><div class="k">${k}</div><div class="v">${v}</div><div class="s">${s}</div></div>`; }
function roleTag(id) {
  const r = modelInfo(id)?.role;
  if (r === "post_holdout_benchmark") return ' <span class="tag post">post-holdout</span>';
  if (r === "oracle") return ' <span class="tag hyp">oracle</span>';
  return "";
}
const execTag = (e) => `<span class="tag${e === "archived" ? " arch" : e === "exact_computation" ? " hyp" : ""}">${esc(String(e).replace(/_/g, " "))}</span>`;
function periodNote(pid) {
  const p = periodInfo(pid);
  const status = { historical: "Historical evaluation", retrospective_holdout: "Retrospective holdout, not a prospective test",
    synthetic: "Synthetic data, not empirical evidence" }[p.status] ?? p.status;
  return `<b>${esc(status)}.</b> ${esc(p.note)}`;
}
const pCell = (p) => `<td class="num p-cell${p !== null && p !== undefined && p < SIG ? " sig" : ""}">${pf(p)}</td>`;

// ---------------------------------------------------------------- tabs and theme
function showTab(name) {
  document.querySelectorAll(".tabs button").forEach((b) => {
    const on = b.dataset.tab === name;
    b.setAttribute("aria-selected", String(on));
    b.tabIndex = on ? 0 : -1;
  });
  document.querySelectorAll(".panel").forEach((p) => (p.hidden = p.id !== `tab-${name}`));
  history.replaceState(null, "", `#${name}`);
  if (!state.loaded[name]) { state.loaded[name] = true; LOADERS[name]?.(); }
  window.scrollTo({ top: 0 });
  window.dispatchEvent(new Event("resize"));
}
document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
document.querySelectorAll("[data-goto]").forEach((b) => b.addEventListener("click", (e) => { e.preventDefault(); showTab(b.dataset.goto); }));
document.querySelector(".tabs").addEventListener("keydown", (e) => {
  if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
  e.preventDefault();
  const tabs = [...document.querySelectorAll(".tabs button")];
  const i = tabs.indexOf(document.activeElement);
  const n = e.key === "Home" ? tabs[0] : e.key === "End" ? tabs[tabs.length - 1]
    : tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
  n.focus(); n.click();
});
// Typing or pasting a section address (for example #backtest) switches the tab without a reload.
window.addEventListener("hashchange", () => {
  const name = location.hash.slice(1).split("/")[0];
  if (state.meta && (name in LOADERS || name === "overview") && $(`#tab-${name}`)?.hidden) showTab(name);
});
// Links in the Methods contents scroll within the page without replacing the tab in the URL.
document.querySelectorAll(".doc-toc a").forEach((a) => a.addEventListener("click", (e) => {
  e.preventDefault(); document.querySelector(a.getAttribute("href"))?.scrollIntoView({ behavior: "smooth", block: "start" });
}));
function syncThemeButton() {
  const dark = document.documentElement.classList.contains("dark");
  $("#theme").textContent = dark ? "Light theme" : "Dark theme";
  $("#theme").setAttribute("aria-pressed", String(dark));
}
$("#theme").addEventListener("click", () => {
  const dark = document.documentElement.classList.toggle("dark");
  localStorage.setItem("bvx-theme", dark ? "dark" : "light");
  syncThemeButton();
  replotAll();
});
syncThemeButton();

// ---------------------------------------------------------------- overview
// The default two-regime example; the lab opens with the same values.
const LAB_DEFAULT = { sigma_low: 1, sigma_high: 2, p_high: 0.5, k_q1: 1.5, k_s1: 1.5, k_q0: 1, k_s0: 1 };
function renderOverview() {
  const m = state.meta, pv = m.provenance, syn = m.mode === "synthetic";
  const b = $("#banner"), chip = $("#mode-chip");
  b.className = `banner ${m.mode}`;
  b.innerHTML = syn
    ? `<span><b>Synthetic demonstration data.</b> Simulated from a known process on a fictional calendar that starts in 2101; not evidence about real markets.
       Last simulated date ${esc(pv.last_observed_date)}.</span>`
    : `<span><b>Local research mode.</b> Archived forecasts are replayed and rescored without refitting. Last observed date ${esc(pv.last_observed_date)}.
       Do not redistribute. <span class="src">Source: ${esc(pv.source)}.</span></span>`;
  chip.hidden = false;
  chip.className = `mode-chip ${m.mode}`;
  chip.textContent = syn ? "Synthetic data" : "Research data (local)";
  if (window.BVX_DEMO) $("#foot-net").textContent = "Runs in your browser. No analytics, and nothing you enter is sent to a server.";
  const nOracle = m.models.filter((x) => x.role === "oracle").length;
  const facts = [
    ["Data", syn ? "Synthetic demonstration" : "Local research archive"],
    ["Records", n0(pv.record_count)],
    ["Markets", m.markets.map((x) => x.id).join(", ")],
    ["Models", `${m.models.length}${nOracle ? `, including ${nOracle} oracles` : ""}`],
    ["Periods", m.periods.map((p) => `${p.id} (${n0(p.n_dates)} days)`).join("; ")],
    ["Primary pair", `${label(m.primary_pair.rich)} against ${label(m.primary_pair.baseline)}`],
    ["Tail probability", `α = ${m.alpha}`],
    ["G, E₁, E₀ identifiable", m.decomposition_identifiable ? "Yes: the data-generating process is known" : "No: real data reveal ΔR only"],
  ];
  $("#status-grid").innerHTML = facts.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("");
  $("#ov-result-title").textContent = syn ? "Result on the synthetic demonstration data" : "Result on the research data";
  $("#ov-tested").innerHTML = `Tested (two-sided): does the expected FZ0 loss of ${esc(label(m.primary_pair.rich))} (better-informed, I₁) differ from that of
    ${esc(label(m.primary_pair.baseline))} (baseline, I₀), market by market and period by period? Paired block bootstrap with 999 draws, Holm-adjusted across markets within each period.`;
  loadOverviewFinding();
  loadOverviewBalance();
}
async function loadOverviewBalance() {
  const r = await guarded("ovbal", () => api("lab/example", {}, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(LAB_DEFAULT) }));
  if (!r) { $("#ov-balance-cap").textContent = "The example could not be computed."; return; }
  const x = r.result;
  drawBalance($("#ov-balance"), x);
  $("#ov-balance-cap").innerHTML = `<b>A hypothetical two-regime example with known parameters.</b>
    The better-informed forecaster observes the volatility regime, but its VaR and ES are 50% larger in magnitude than its oracle’s; the baseline matches its own oracle.
    Its information gain (G = ${f(x.G)}) is ${x.rich_wins ? "larger" : "smaller"} than its model risk (E₁ = ${f(x.E1)}), so it ${x.rich_wins ? "wins" : "loses"} in expectation.
    Not market data.`;
}
// Plain-language summary of the primary contrasts, per period, Holm-adjusted within each period.
function contrastSummary(g, rich, base) {
  const rows = g.rows.filter((r) => !r.error);
  const periods = [...new Set(rows.map((r) => r.period))];
  const parts = periods.map((per) => {
    const rr = rows.filter((r) => r.period === per);
    const neg = rr.filter((r) => r.mean_diff < 0).length;
    const sigRich = rr.filter((r) => r.holm_boot < SIG && r.mean_diff < 0).length;
    const sigBase = rr.filter((r) => r.holm_boot < SIG && r.mean_diff > 0).length;
    const adj = sigRich + sigBase === 0 ? "none of the differences is significant after Holm adjustment"
      : `after Holm adjustment, the difference is significant in favor of ${listJoin([
        sigRich ? `${esc(rich)} in ${sigRich} market${sigRich === 1 ? "" : "s"}` : "", sigBase ? `${esc(base)} in ${sigBase} market${sigBase === 1 ? "" : "s"}` : ""].filter(Boolean))}`;
    return `<b>${esc(per)}:</b> the point estimate favors ${esc(rich)} in ${N(neg)} of ${N(rr.length)} markets; ${adj}.`;
  });
  const markets = [...new Set(rows.map((r) => r.market))];
  let flips = 0;
  if (periods.length >= 2) {
    for (const mk of markets) {
      const signs = new Set(rows.filter((r) => r.market === mk).map((r) => Math.sign(r.mean_diff)));
      if (signs.size > 1) flips += 1;
    }
  }
  return { parts, flips, markets: markets.length };
}
async function loadOverviewFinding() {
  const m = state.meta, rich = label(m.primary_pair.rich), base = label(m.primary_pair.baseline);
  const g = await guarded("ovf", () => api("contrasts", { model_a: m.primary_pair.rich, model_b: m.primary_pair.baseline, draws: 999 }));
  if (!g) { $("#ov-finding").textContent = "The primary comparison could not be computed."; return; }
  const s = contrastSummary(g, rich, base);
  $("#ov-finding").innerHTML = `${s.parts.join(" ")}
    ${s.flips ? `The sign of the point estimate changes between periods in ${N(s.flips)} of ${N(s.markets)} markets; that change is descriptive, not a tested break.` : ""}
    <span class="tag">new execution · 999 draws</span>`;
}

// ---------------------------------------------------------------- risk forecasts
function initDashboard() {
  const m = state.meta;
  fillSelect($("#d-market"), m.markets);
  fillSelect($("#d-period"), m.periods);
  const defaults = [m.primary_pair.baseline, m.primary_pair.rich];
  $("#d-models").insertAdjacentHTML("beforeend", m.models.map((x) =>
    `<label><input type="checkbox" value="${esc(x.id)}" ${defaults.includes(x.id) ? "checked" : ""}>
      <span class="swatch" style="background:${modelColor(x.id)}"></span>${esc(x.label)}</label>`).join(""));
  $("#d-models").addEventListener("change", (e) => {
    const on = [...$("#d-models").querySelectorAll("input:checked")];
    if (on.length > 4) { e.target.checked = false; toast("Select up to four models for the chart."); }
    if (on.length === 0) { e.target.checked = true; }
    loadDashboard();
  });
  const resetDates = () => {
    const p = periodInfo($("#d-period").value);
    for (const id of ["#d-start", "#d-end"]) { $(id).min = p.start; $(id).max = p.end; }
    $("#d-start").value = p.start; $("#d-end").value = p.end;
  };
  $("#d-period").addEventListener("change", () => { resetDates(); loadDashboard(); });
  $("#d-market").addEventListener("change", loadDashboard);
  $("#d-start").addEventListener("change", debounce(loadDashboard));
  $("#d-end").addEventListener("change", debounce(loadDashboard));
  $("#d-export").addEventListener("click", () => {
    window.location = `/api/export.csv?${qs(dashParams())}`;
  });
  resetDates();
  loadDashboard();
}
function dashParams() {
  return {
    period: $("#d-period").value, market: $("#d-market").value,
    models: [...$("#d-models").querySelectorAll("input:checked")].map((x) => x.value),
    start: $("#d-start").value, end: $("#d-end").value,
  };
}
function dashFinding(sc) {
  const rows = [...sc.rows].sort((a, b) => a.rank_fz0 - b.rank_fz0);
  if (!rows.length) return "No scores for this selection.";
  const best = rows[0], worst = rows[rows.length - 1];
  const fitted = rows.filter((r) => modelInfo(r.model)?.role !== "oracle");
  let s = `Over ${N(n0(sc.n_common_dates))} common dates, ${esc(label(best.model))} has the lowest mean FZ0 (${N(f(best.mean_fz0))})
    and ${esc(label(worst.model))} the highest (${N(f(worst.mean_fz0))}).`;
  if (modelInfo(best.model)?.role === "oracle" && fitted.length) {
    s += ` Oracles are available only because the data-generating process is known; among fitted models, ${esc(label(fitted[0].model))} has the lowest (${N(f(fitted[0].mean_fz0))}).`;
  }
  const rates = rows.map((r) => 100 * r.hit_rate);
  const rej = rows.filter((r) => r.kupiec_p !== null && r.kupiec_p < SIG).length;
  s += ` Breach rates range from ${N(f(Math.min(...rates), 2) + "%")} to ${N(f(Math.max(...rates), 2) + "%")} against a 5% target;
    ${rej === 0 ? `the Kupiec test does not reject correct coverage at 5% for any of the ${N(rows.length)} models`
      : `the Kupiec test rejects correct coverage at 5% for ${N(rej)} of the ${N(rows.length)} models`} (unadjusted).`;
  return s;
}
async function loadDashboard() {
  const p = dashParams();
  if (p.start && p.end && p.start > p.end) { invalidate("dash"); toast("The start date is after the end date."); return; }
  $("#d-period-note").innerHTML = periodNote(p.period);
  $("#d-chart").classList.add("loading");
  const res = await guarded("dash", () => Promise.all([
    api("series", p), api("scores", { period: p.period, market: p.market, start: p.start, end: p.end }),
  ]));
  $("#d-chart").classList.remove("loading");
  if (!res) return;
  const [s, sc] = res;
  const mk = state.meta.markets.find((x) => x.id === p.market);
  $("#d-fig-title").textContent = `${mk ? mk.label : p.market}: one-day 5% VaR and ES against realized returns`;
  plot($("#d-chart"), () => {
    const traces = [{ x: s.dates, y: s.returns, type: "bar", name: "Realized return", marker: { color: css("--ret"), line: { width: 0 } },
      hovertemplate: "%{x}<br>Return %{y:.3f}%<extra></extra>" }];
    p.models.forEach((mid) => {
      const d = s.models[mid], c = modelColor(mid), nm = esc(label(mid));
      traces.push({ x: s.dates, y: d.q, mode: "lines", name: `${nm} VaR`, legendgroup: mid, line: { color: c, width: 1.5 },
        hovertemplate: `%{x}<br>${nm} VaR %{y:.3f}%<extra></extra>` });
      traces.push({ x: s.dates, y: d.e, mode: "lines", name: `${nm} ES`, legendgroup: mid, line: { color: c, width: 1, dash: "dot" },
        hovertemplate: `%{x}<br>${nm} ES %{y:.3f}%<extra></extra>` });
      const hx = [], hy = [];
      d.hits.forEach((h, j) => { if (h) { hx.push(s.dates[j]); hy.push(s.returns[j]); } });
      traces.push({ x: hx, y: hy, mode: "markers", name: `${nm} breaches (${hx.length})`, legendgroup: mid,
        marker: { color: c, size: 8, symbol: "x-thin", line: { width: 2, color: c } },
        hovertemplate: `%{x}<br>Breach: return %{y:.3f}%<extra>${nm}</extra>` });
    });
    return { traces, lay: { yaxis: { title: "Daily log return, %" }, bargap: 0, hovermode: "closest", margin: { t: 54 } } };
  });
  $("#d-finding").innerHTML = dashFinding(sc);
  const sel = new Set(p.models);
  const rows = sc.rows.map((r) => `<tr class="${r.rank_fz0 === 1 ? "best" : ""}">
    <td>${sel.has(r.model) ? `<span class="swatch" style="background:${modelColor(r.model)}"></span> ` : ""}${esc(label(r.model))}${roleTag(r.model)}</td><td class="num">${r.rank_fz0}</td>
    <td class="num">${f(r.mean_fz0)}</td><td class="num">${f(r.mean_pinball)}</td>
    <td class="num">${r.hits} / ${n0(r.n)}</td><td class="num">${f(100 * r.hit_rate, 2)}%</td>
    ${pCell(r.kupiec_p)}${pCell(r.christoffersen_cc_p)}<td class="num">${f(r.min_es, 2)}</td></tr>`).join("");
  $("#d-table").innerHTML = `<h2 class="table-title"><span class="fig-no">Table 1</span> Scores on the common sample ${execTag(sc.execution)}</h2>
    <table><thead><tr><th>Model</th><th>Rank</th><th>Mean FZ0 ↓</th><th>Mean pinball ↓</th>
    <th>Breaches / n</th><th>Breach rate (target 5%)</th><th>Kupiec p</th><th>Christoffersen CC p</th><th>Lowest ES, %</th></tr></thead><tbody>${rows}</tbody></table>
    <p class="tablefoot">${esc(sc.note)} Sample: ${esc(sc.start)} to ${esc(sc.end)}, ${n0(sc.n_common_dates)} common dates.
    Coverage p-values are unadjusted single-model checks (CC: conditional coverage); bold marks p &lt; 0.05. A color swatch marks the models plotted in Figure 1.</p>`;
}

// ---------------------------------------------------------------- model comparison
function initComparison() {
  const m = state.meta;
  fillSelect($("#c-a"), m.models, m.primary_pair.rich);
  fillSelect($("#c-b"), m.models, m.primary_pair.baseline);
  fillSelect($("#c-market"), m.markets);
  fillSelect($("#c-period"), m.periods);
  ["#c-a", "#c-b", "#c-block", "#c-draws"].forEach((id) => $(id).addEventListener("change", () => { loadCompare(); loadGrid(); }));
  ["#c-market", "#c-period"].forEach((id) => $(id).addEventListener("change", loadCompare));
  $("#c-primary").addEventListener("click", () => { $("#c-a").value = m.primary_pair.rich; $("#c-b").value = m.primary_pair.baseline; loadCompare(); loadGrid(); });
  loadCompare(); loadGrid();
}
function cmpParams() {
  const block = Math.max(1, Math.min(60, parseInt($("#c-block").value, 10) || 10));
  $("#c-block").value = block;
  return { model_a: $("#c-a").value, model_b: $("#c-b").value, block, draws: $("#c-draws").value };
}
function cmpFinding(c) {
  const b = c.bootstrap, A = esc(label(c.model_a)), B = esc(label(c.model_b));
  const fav = c.mean_diff_fz0 < 0 ? A : B;
  const bootRej = b.p_centered !== null && b.p_centered < SIG, hacRej = c.hac.p_two_sided !== null && c.hac.p_two_sided < SIG;
  let s = `On ${esc(c.market)}, ${esc(c.period)}, the mean FZ0 difference is ${N(f(c.mean_diff_fz0))} (95% bootstrap interval ${N(f(b.ci_lower, 3))} to ${N(f(b.ci_upper, 3))}; n = ${N(n0(c.n))}), so the point estimate favors ${fav}. `;
  if (bootRej && hacRej) s += `Both the bootstrap (${pTxt(b.p_centered)}) and the HAC test (${pTxt(c.hac.p_two_sided)}) reject equal expected loss at 5%. This is one unadjusted comparison; Table 2 gives the Holm-adjusted view.`;
  else if (bootRej || hacRej) s += `The bootstrap (${pTxt(b.p_centered)}) and HAC (${pTxt(c.hac.p_two_sided)}) tests disagree at 5%, so the evidence is borderline.`;
  else s += `Neither the bootstrap (${pTxt(b.p_centered)}) nor the HAC test (${pTxt(c.hac.p_two_sided)}) rejects equal expected loss at 5%. That does not show the two models perform equally well.`;
  return s;
}
async function loadCompare() {
  const p = { ...cmpParams(), market: $("#c-market").value, period: $("#c-period").value };
  if (p.model_a === p.model_b) { invalidate("cmp"); $("#c-kpis").innerHTML = ""; toast("Choose two different models."); return; }
  $("#c-cum").classList.add("loading");
  const c = await guarded("cmp", () => api("compare", p));
  $("#c-cum").classList.remove("loading");
  if (!c) return;
  const b = c.bootstrap, A = label(c.model_a), B = label(c.model_b);
  $("#c-tested").innerHTML = `H₀: E[FZ0(A) − FZ0(B)] = 0, with A = ${esc(A)} and B = ${esc(B)}, on ${esc(c.market)} over ${esc(c.period)}. Negative values favor A.`;
  $("#c-finding").innerHTML = cmpFinding(c);
  $("#c-kpis").innerHTML =
    stat("Mean FZ0 difference, A − B", f(c.mean_diff_fz0), `point estimate favors ${esc(c.mean_diff_fz0 < 0 ? A : B)}`) +
    stat("95% bootstrap interval", `${f(b.ci_lower, 3)} to ${f(b.ci_upper, 3)}`, `block ${b.block}, ${n0(b.draws)} draws`, "range") +
    stat("Bootstrap p", pf(b.p_centered), "centered, two-sided, unadjusted") +
    stat(`HAC p, ${c.hac.lags} lags`, pf(c.hac.p_two_sided), `t = ${f(c.hac.t_stat, 2)}`) +
    stat("Pinball difference, A − B", f(c.mean_diff_pinball, 5), "VaR only") +
    stat("Sample", n0(c.n), `${esc(c.start)} to ${esc(c.end)}`);
  $("#c-cum-title").textContent = `Cumulative FZ0 loss difference, ${A} minus ${B}: ${c.market}, ${c.period}`;
  plot($("#c-cum"), () => ({
    traces: [{ x: c.dates, y: c.cumulative_diff, mode: "lines", line: { color: css("--ink"), width: 1.75 }, name: "Cumulative difference",
      hovertemplate: "%{x}<br>Cumulative %{y:.3f}<extra></extra>" }],
    lay: { showlegend: false, margin: { t: 16 }, yaxis: { title: "Cumulative FZ0 difference, A − B", zeroline: true, zerolinecolor: css("--ink-2") } },
  }));
  $("#c-alt").innerHTML = `<table><thead><tr><th>Shape parameter p</th><th>Mean difference, A − B</th><th>HAC s.e.</th><th>p, two-sided</th><th>Point estimate favors</th></tr></thead><tbody>${
    c.alternative_scores.map((r) => `<tr><td>${r.shape === 1 ? "1 (FZ0)" : f(r.shape, 1)}</td><td class="num">${f(r.mean_diff, 4)}</td><td class="num">${f(r.hac_se, 4)}</td>${pCell(r.p_two_sided)}<td>${esc(r.mean_diff < 0 ? A : B)}</td></tr>`).join("")}</tbody></table>
    <p class="tablefoot">Unadjusted; bold marks p &lt; 0.05.</p>`;
  const rows = [];
  for (const g of c.combination_tests) {
    rows.push(`<tr><td>${esc(label(g.endpoint))} → ${esc(label(g.towards))}</td><td>Directional test</td><td class="num">${f(g.directional.mean, 4)}</td>${pCell(g.directional.p_one_sided)}</tr>`);
    for (const w of g.fixed_weights) rows.push(`<tr><td>${esc(label(g.endpoint))} → ${esc(label(g.towards))}</td><td>Blend, ${Math.round(100 * w.weight)}% toward the rival</td><td class="num">${f(w.mean, 4)}</td>${pCell(w.p_one_sided)}</tr>`);
  }
  $("#c-comb").innerHTML = `<table><thead><tr><th>Forecast → rival</th><th>Test</th><th>Mean</th><th>p, one-sided</th></tr></thead><tbody>${rows.join("")}</tbody></table>
    <p class="tablefoot">A small p-value rejects “no improvement”: it is evidence that a small (directional) or fixed (blend) move toward the rival lowers expected FZ0 loss. Unadjusted; bold marks p &lt; 0.05.</p>`;
  $("#c-caveats").innerHTML = [c.sign_convention, ...c.caveats].map((x) => `<li>${esc(x)}</li>`).join("");
}
async function loadGrid() {
  const p = cmpParams();
  if (p.model_a === p.model_b) { invalidate("grid"); $("#c-grid").innerHTML = ""; $("#c-archived").innerHTML = ""; return; }
  $("#c-grid").innerHTML = `<p class="note">Running ${n0(p.draws)}-draw bootstraps for every market and period…</p>`;
  const g = await guarded("grid", () => api("contrasts", p));
  if (!g) return;
  renderGrid(g, $("#c-grid"), $("#c-grid-chart"), label(p.model_a), label(p.model_b));
  const arch = g.archived;
  $("#c-archived").innerHTML = arch ? `<h2 class="table-title">Archived results of the original study for the primary pair <span class="tag arch">archived</span></h2>
    <table><thead><tr><th>Period</th><th>Market</th><th>Mean difference</th><th>95% interval</th><th>p</th><th>Holm (3 markets)</th><th class="txt">Source</th></tr></thead><tbody>
    ${arch.map((r) => `<tr><td>${esc(r.period)}</td><td>${esc(r.market)}</td><td class="num">${f(r.mean_diff)}</td><td class="num">${f(r.ci_lower, 3)} to ${f(r.ci_upper, 3)}</td>
    <td class="num">${pf(r.p)}</td><td class="num">${pf(r.holm)}</td><td class="txt">${esc(r.source)}</td></tr>`).join("")}</tbody></table>
    <p class="tablefoot">Archived values are shown verbatim. Differences from the new execution can come from the bootstrap draws, seed, number of draws and block length (archived: block 10); the cause is not verified row by row.</p>` : "";
}
function renderGrid(g, tableEl, chartEl, A = "A", B = "B") {
  const rows = g.rows.filter((r) => !r.error);
  tableEl.innerHTML = `<table><thead><tr><th class="txt">Period</th><th class="txt">Market</th><th>n</th><th>Mean difference, A − B</th><th>95% bootstrap interval</th>
    <th>Bootstrap p</th><th>Holm, bootstrap</th><th>HAC p</th><th>Holm, HAC</th></tr></thead><tbody>
    ${rows.map((r) => `<tr><td>${esc(r.period)}</td><td class="txt">${esc(r.market)}</td><td class="num">${n0(r.n)}</td><td class="num">${f(r.mean_diff)}</td>
    <td class="num">${f(r.ci_lower, 3)} to ${f(r.ci_upper, 3)}</td>${pCell(r.p_boot)}${pCell(r.holm_boot)}${pCell(r.p_hac)}${pCell(r.holm_hac)}</tr>`).join("")}</tbody></table>
    <p class="tablefoot">${esc(g.family)} Block length ${g.block}, ${n0(g.draws)} draws, HAC with ${g.hac_lags} lags. Bold marks p &lt; 0.05.</p>`;
  const periods = [...new Set(rows.map((r) => r.period))];
  plot(chartEl, () => {
    const bg = css("--bg");
    const traces = periods.map((per) => {
      const rr = rows.filter((r) => r.period === per), c = periodColor(per);
      const sig = rr.map((r) => r.holm_boot !== null && r.holm_boot !== undefined && r.holm_boot < SIG);
      return { type: "scatter", mode: "markers", name: per, x: rr.map((r) => r.market), y: rr.map((r) => r.mean_diff),
        error_y: { type: "data", symmetric: false, array: rr.map((r) => r.ci_upper - r.mean_diff), arrayminus: rr.map((r) => r.mean_diff - r.ci_lower),
          color: c, thickness: 1.75, width: 0 },
        marker: { size: 11, color: sig.map((s) => (s ? c : bg)), line: { color: c, width: 2 } }, offsetgroup: per,
        customdata: rr.map((r, i) => [f(r.ci_lower, 3), f(r.ci_upper, 3), pf(r.holm_boot), sig[i] ? "significant after Holm" : "not significant after Holm"]),
        hovertemplate: "%{x}<br>Mean %{y:.4f}<br>95% interval %{customdata[0]} to %{customdata[1]}<br>Holm p %{customdata[2]}, %{customdata[3]}<extra>" + esc(per) + "</extra>" };
    });
    const small = window.innerWidth < 640;
    return { traces, lay: { scattermode: "group", scattergap: 0.55, margin: { t: 54 },
      yaxis: { title: small ? "Mean difference" : "Mean FZ0 difference, A − B", zeroline: true, zerolinecolor: css("--ink-2"), zerolinewidth: 1.25 },
      annotations: [
        { xref: "paper", yref: "paper", x: 1, y: 1, xanchor: "right", yanchor: "bottom", showarrow: false, text: `Above zero: favors ${esc(small ? "B" : B)}`, font: { size: 11, color: css("--muted") } },
      ] } };
  });
  return rows;
}

// ---------------------------------------------------------------- decomposition lab
const SLIDERS = [
  ["sigma_low", "Calm-regime volatility σ<sub>L</sub>", 0.2, 5, 0.05, 1, "Market"], ["sigma_high", "Stressed-regime volatility σ<sub>H</sub>", 0.2, 8, 0.05, 2],
  ["p_high", "Probability of the stressed regime", 0.05, 0.95, 0.01, 0.5],
  ["k_q1", "VaR scaling k<sub>q1</sub>", 0.5, 2, 0.01, 1.5, "Better-informed forecaster (I₁)"],
  ["k_s1", "ES scaling k<sub>s1</sub>", 0.5, 2, 0.01, 1.5],
  ["k_q0", "VaR scaling k<sub>q0</sub>", 0.5, 2, 0.01, 1, "Baseline forecaster (I₀)"],
  ["k_s0", "ES scaling k<sub>s0</sub>", 0.5, 2, 0.01, 1],
];
// Preset names describe the settings; the values are unchanged from the original study illustration.
const PRESETS = {
  "Study example: I₁ scaled ×1.5": { sigma_low: 1, sigma_high: 2, p_high: 0.5, k_q1: 1.5, k_s1: 1.5, k_q0: 1, k_s0: 1 },
  "Small error: I₁ scaled ×1.15": { k_q1: 1.15, k_s1: 1.15, k_q0: 1, k_s0: 1 },
  "Both forecasters mis-scaled": { k_q1: 1.3, k_s1: 1.25, k_q0: 0.85, k_s0: 0.9 },
  "No model risk: both at their oracles": { k_q1: 1, k_s1: 1, k_q0: 1, k_s0: 1 },
};
function initLab() {
  const box = $("#lab-sliders");
  box.innerHTML = SLIDERS.map(([id, lab, mn, mx, st, v, group]) =>
    `${group ? `<div class="group">${group}</div>` : ""}<label for="s-${id}"><span>${lab}</span><output id="o-${id}">${v}</output><input type="range" id="s-${id}" min="${mn}" max="${mx}" step="${st}" value="${v}"></label>`).join("") +
    `<div class="group">Presets</div><div class="presets">${Object.keys(PRESETS).map((k) => `<button class="btn" data-preset="${esc(k)}">${esc(k)}</button>`).join("")}</div>`;
  const run = debounce(loadLab, 120);
  SLIDERS.forEach(([id]) => $(`#s-${id}`).addEventListener("input", (e) => { $(`#o-${id}`).textContent = e.target.value; run(); }));
  box.querySelectorAll("[data-preset]").forEach((b) => b.addEventListener("click", () => {
    for (const [k, v] of Object.entries(PRESETS[b.dataset.preset])) { $(`#s-${k}`).value = v; $(`#o-${k}`).textContent = v; }
    loadLab();
  }));
  fillSelect($("#lab-market"), state.meta.markets);
  fillSelect($("#lab-period"), state.meta.periods);
  ["#lab-market", "#lab-period"].forEach((id) => $(id).addEventListener("change", loadIdent));
  loadLab(); loadIdent(); loadReversal();
}
async function loadLab() {
  const body = Object.fromEntries(SLIDERS.map(([id]) => [id, parseFloat($(`#s-${id}`).value)]));
  const r = await guarded("lab", () => api("lab/example", {}, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }));
  if (!r) return;
  const x = r.result;
  $("#lab-kpis").innerHTML = stat("G · information gain", f(x.G), "oracle I₁ against oracle I₀", "g") +
    stat("E₁ · model risk, I₁", f(x.E1), "fitted against its own oracle", "e1") +
    stat("E₀ · model risk, I₀", f(x.E0), "fitted against its own oracle", "e0") +
    stat("ΔR · net difference", fs(x.delta_R), x.delta_R < 0 ? "better-informed wins" : "baseline wins");
  drawBalance($("#lab-bars"), x);
  const gap = x.E1 - x.E0;
  $("#lab-verdict").innerHTML = x.rich_wins
    ? `<span class="verdict-win">The better-informed forecaster wins in expectation.</span> Its information gain (G = ${f(x.G)}) exceeds its additional model risk (E₁ − E₀ = ${f(gap)}).`
    : `<span class="verdict-lose">The better-informed forecaster loses in expectation.</span> Its additional model risk (E₁ − E₀ = ${f(gap)}) exceeds its information gain (G = ${f(x.G)}).`;
  $("#lab-finding").innerHTML = `Every term is computed exactly from the slider settings; none is estimated from data. The identity holds to ${x.identity_residual === 0 ? "machine precision (residual 0)" : `a residual of ${x.identity_residual.toExponential(1)}`}.
    Figure 5 shows why observed losses cannot make this split. ${execTag(r.execution)}`;
}
async function loadIdent() {
  const p = { period: $("#lab-period").value, market: $("#lab-market").value };
  const r = await guarded("ident", () => api("lab/identification", p));
  if (!r) return;
  $("#lab-ident-title").textContent = `Values of (G, E₁ − E₀) consistent with the observed ΔR̂: ${p.market}, ${p.period}`;
  plot($("#lab-ident"), () => {
    const gmax = Math.max(...r.line.G);
    const yvals = [...r.line_lo.excess_gap, ...r.line_hi.excess_gap];
    let ymin = Math.min(0, ...yvals), ymax = Math.max(gmax, ...yvals);
    if (r.truth) { ymin = Math.min(ymin, r.truth.E1 - r.truth.E0); ymax = Math.max(ymax, r.truth.E1 - r.truth.E0); }
    const pad = 0.1 * (ymax - ymin || 1); ymin -= pad; ymax += pad;
    const traces = [
      { x: [0, gmax, gmax, 0], y: [0, gmax, ymin, ymin], fill: "toself", mode: "none", fillcolor: rgba(css("--g"), 0.1), name: "Better-informed wins: E₁ − E₀ < G", hoverinfo: "skip" },
      { x: r.line_lo.G, y: r.line_lo.excess_gap, mode: "lines", line: { color: css("--muted"), dash: "dot", width: 1 }, name: "95% interval bounds", hoverinfo: "skip" },
      { x: r.line_hi.G, y: r.line_hi.excess_gap, mode: "lines", line: { color: css("--muted"), dash: "dot", width: 1 }, showlegend: false, hoverinfo: "skip" },
      { x: r.line.G, y: r.line.excess_gap, mode: "lines", line: { color: css("--ink"), width: 2.25 }, name: `Consistent with ΔR̂ = ${f(r.observed_delta_R)}`,
        hovertemplate: "G %{x:.3f}<br>E₁ − E₀ %{y:.3f}<extra>equally consistent</extra>" },
    ];
    if (r.truth) traces.push({ x: [r.truth.G], y: [r.truth.E1 - r.truth.E0], mode: "markers", marker: { size: 15, color: css("--brand"), symbol: "star", line: { color: css("--bg"), width: 1.5 } },
      name: "Known-process value for this sample (synthetic only)", hovertemplate: `G ${f(r.truth.G)}<br>E₁ ${f(r.truth.E1)}, E₀ ${f(r.truth.E0)}<extra>known-process value</extra>` });
    return { traces, lay: { margin: { t: 54 }, xaxis: { title: "G, information gain", range: [0, gmax], showgrid: true }, yaxis: { title: "E₁ − E₀, model-risk gap", range: [ymin, ymax] } } };
  });
  $("#lab-ident-note").innerHTML = `${esc(r.truth_note)}${r.truth ? ` In this sample the expected ΔR is ${f(r.truth.expected_delta_R)} and the realized mean is ${f(r.truth.observed_delta_R)}; the expectation is taken under the exact conditional distribution given I₁, and the difference between the two is sampling noise. ${execTag(r.truth_execution)}` : ""}`;
}
async function loadReversal() {
  const m = state.meta;
  const g = await guarded("rev", () => api("contrasts", { model_a: m.primary_pair.rich, model_b: m.primary_pair.baseline, draws: 999 }));
  if (!g) return;
  renderGrid(g, document.createElement("div"), $("#lab-reversal"), label(m.primary_pair.rich), label(m.primary_pair.baseline));
  $("#lab-reversal-note").innerHTML = `Primary pair: ${esc(label(m.primary_pair.rich))} minus ${esc(label(m.primary_pair.baseline))}; negative values favor the better-informed model.
    Each estimate is one observed ΔR̂, that is, one line in Figure 5. Filled markers are significant after Holm adjustment; the full table is on the Model comparison page.
    A change of sign between periods describes the point estimates. It is not a tested structural break. ${execTag("new execution · 999 draws")}`;
}

// ---------------------------------------------------------------- backtesting
function initBacktest() {
  const m = state.meta;
  fillSelect($("#b-model"), m.models, m.primary_pair.baseline);
  fillSelect($("#b-market"), m.markets);
  fillSelect($("#b-period"), m.periods);
  ["#b-model", "#b-market", "#b-period"].forEach((id) => $(id).addEventListener("change", loadBacktest));
  $("#b-window").addEventListener("change", debounce(loadBacktest));
  loadBacktest();
}
function backtestFinding(r, cal) {
  const c = r.coverage, ec = r.exact_coverage;
  const tests = [
    ["unconditional coverage (Kupiec)", c.p_uc], ["independence (Christoffersen)", c.p_ind], ["conditional coverage (Christoffersen)", c.p_cc],
    ["the exact binomial test", ec.exact_binomial_p], ["DQ calibration of VaR", cal.DQ?.p_value], ["DES calibration of ES", cal.DES?.p_value],
  ].filter(([, p]) => p !== null && p !== undefined);
  const rej = tests.filter(([, p]) => p < SIG), keep = tests.filter(([, p]) => p >= SIG);
  let s = `${N(c.hits)} breaches against ${N(f(c.expected_hits, 1))} expected (${N(f(100 * c.hit_rate, 2) + "%")} of ${N(n0(c.n))} days). `;
  if (!rej.length) s += "No test rejects at the 5% level (unadjusted), which is not proof of correct calibration. ";
  else s += `At the 5% level (unadjusted), ${listJoin(rej.map(([n, p]) => `${n} is rejected (${pTxt(p)})`))}. `;
  if (rej.length && keep.length) { const k = listJoin(keep.map(([n]) => n)); s += `${k[0].toUpperCase()}${k.slice(1)} ${keep.length === 1 ? "is" : "are"} not rejected.`; }
  return s;
}
async function loadBacktest() {
  const window_ = Math.max(20, Math.min(500, parseInt($("#b-window").value, 10) || 60));
  $("#b-window").value = window_;
  const p = { model: $("#b-model").value, market: $("#b-market").value, period: $("#b-period").value, window: window_ };
  const r = await guarded("bt", () => api("backtest", p));
  if (!r) return;
  const c = r.coverage, ec = r.exact_coverage, cal = Object.fromEntries((r.conditional_calibration || []).map((x) => [x.test, x]));
  $("#b-tested").innerHTML = `Do the VaR breaches of ${esc(label(p.model))} on ${esc(p.market)} over ${esc(p.period)} occur at the nominal 5% rate and independently over time, and are its VaR and ES conditionally calibrated?`;
  $("#b-finding").innerHTML = backtestFinding(r, cal);
  const verdict = (pv) => (pv === null || pv === undefined ? "—" : pv < SIG ? '<span class="mark-rej">Rejected</span>' : '<span class="mark-keep">Not rejected</span>');
  const row = (name, h0, statTxt, pv, detail) => `<tr><td>${name}</td><td class="txt">${h0}</td><td class="num">${statTxt}</td>${pCell(pv)}<td class="verdict-cell">${verdict(pv)}</td><td class="txt">${detail}</td></tr>`;
  const group = (t) => `<tr class="group"><th colspan="6">${t}</th></tr>`;
  $("#b-tests").innerHTML = `<table><thead><tr><th>Test</th><th class="txt">Null hypothesis</th><th>Statistic</th><th>p-value</th><th class="txt">At 5%</th><th class="txt">Detail</th></tr></thead><tbody>
    ${group("Coverage: is the breach rate 5%?")}
    ${row("Kupiec", "Breach probability is 5%", `LR ${f(c.lr_uc, 2)}`, c.p_uc, `${c.hits} breaches, ${f(c.expected_hits, 1)} expected; χ²(1)`)}
    ${row("Exact binomial", "Breach probability is 5% (independent breaches)", "—", ec.exact_binomial_p, `${ec.breaches} of ${n0(ec.n)} (breach: y ≤ q); Clopper–Pearson 95%: ${f(100 * ec.ci_lower, 2)}% to ${f(100 * ec.ci_upper, 2)}%`)}
    ${group("Independence: do breaches cluster?")}
    ${row("Christoffersen independence", "A breach today does not change tomorrow’s breach probability", c.lr_ind !== undefined ? `LR ${f(c.lr_ind, 2)}` : "—", c.p_ind, `adjacent breaches n₁₁ = ${c.n11}; χ²(1)`)}
    ${row("Christoffersen conditional coverage", "Breach rate is 5% and breaches are independent", c.lr_cc !== undefined ? `LR ${f(c.lr_cc, 2)}` : "—", c.p_cc, "χ²(2)")}
    ${group("Conditional calibration: are breaches and shortfalls predictable?")}
    ${cal.DQ ? row("DQ, VaR", "E[1{y < q} − 0.05 | lagged residual, VaR] = 0: correct breach rate, not predictable", `Wald ${f(cal.DQ.statistic, 2)}`, cal.DQ.p_value, `χ²(3), HAC ${cal.DQ.lags} lags`) : row("DQ, VaR", "—", "n/a", null, "sample too short")}
    ${cal.DES ? row("DES, ES", "E[1{y < q}·y / (0.05·e) − 1 | lagged residual, ES] = 0: the tail mean beyond VaR matches ES and is not predictable", `Wald ${f(cal.DES.statistic, 2)}`, cal.DES.p_value, `χ²(3), HAC ${cal.DES.lags} lags`) : row("DES, ES", "—", "n/a", null, "sample too short")}
    </tbody></table><p class="tablefoot">All p-values are unadjusted; bold marks p &lt; 0.05. “Not rejected” means the data do not contradict the null hypothesis, not that it is true. ${execTag(r.execution)}</p>`;
  $("#b-desc").innerHTML = `<table><tbody>
    <tr><td>ES severity ratio: mean(return / ES) on breach days</td><td class="num">${f(r.es_severity_ratio_mean, 3)}</td></tr>
    <tr><td>P(no adjacent breaches | k breaches, IID placement)</td><td class="num">${pf(r.prob_no_adjacent_iid)}</td></tr>
    <tr><td>Observed adjacent breach pairs</td><td class="num">${c.n11}</td></tr>
    </tbody></table><p class="tablefoot">A severity ratio near 1 is consistent with ES being unbiased for the tail mean; it is descriptive, not a test. The adjacency probability is illustrative.</p>`;
  $("#b-warn").innerHTML = `<p class="period-note">${periodNote(p.period)}</p>` + r.warnings.map((w) => `<p class="warn"><b>Caution.</b> ${esc(w)}</p>`).join("");
  $("#b-hits-title").textContent = `Breaches and ${r.window}-day rolling breach rate: ${label(p.model)}, ${p.market}, ${p.period}`;
  plot($("#b-hits"), () => ({
    traces: [
      { x: r.dates, y: r.rolling_hit_rate.map((v) => (v === null ? null : 100 * v)), mode: "lines", name: `Rolling ${r.window}-day breach rate`,
        line: { color: modelColor(p.model), width: 1.75 }, hovertemplate: "%{x}<br>%{y:.1f}%<extra></extra>" },
      { x: r.hit_dates, y: r.hit_dates.map(() => 0), mode: "markers", name: "VaR breach", marker: { symbol: "line-ns-open", size: 12, color: css("--ink"), line: { width: 1.5 } },
        hovertemplate: "%{x}<extra>breach</extra>" },
    ],
    lay: { margin: { t: 54 }, yaxis: { title: "Breach rate, %", rangemode: "tozero" },
      shapes: [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: 5, y1: 5, line: { color: css("--ink-2"), width: 1, dash: "dash" } }],
      annotations: window.innerWidth < 640 ? [] : [{ xref: "paper", x: 1, y: 5, text: "5% target", showarrow: false, xanchor: "right", yanchor: "bottom", font: { size: 11, color: css("--muted") } }] },
  }));
  const idx = r.hits.map((h, i) => (h ? i : -1)).filter((i) => i >= 0);
  const xs = idx.map((i) => r.e[i]), ys = idx.map((i) => r.returns[i]);
  const lo = Math.min(...xs, ...ys, -1), hi = Math.max(...xs, ...ys, 0);
  plot($("#b-sev"), () => ({
    traces: [
      { x: [lo, hi], y: [lo, hi], mode: "lines", line: { color: css("--muted"), dash: "dash", width: 1 }, name: "Return = ES", hoverinfo: "skip" },
      { x: xs, y: ys, mode: "markers", name: "Breach days", marker: { color: rgba(modelColor(p.model), 0.75), size: 8, line: { color: css("--bg"), width: 1 } },
        text: idx.map((i) => r.dates[i]), hovertemplate: "%{text}<br>ES %{x:.2f}%<br>Return %{y:.2f}%<extra></extra>" },
    ],
    lay: { margin: { t: 34 }, xaxis: { title: "ES forecast, %", showgrid: true }, yaxis: { title: "Realized return, %", scaleanchor: "x", scaleratio: 1 } },
  }));
  $("#b-notes").innerHTML = r.notes.map((n) => `<li>${esc(n)}</li>`).join("");
}

// ---------------------------------------------------------------- methods
async function initDocs() {
  const roleTxt = { fitted: "fitted model", oracle: "oracle", post_holdout_benchmark: "post-holdout benchmark" };
  $("#docs-models").innerHTML = state.meta.models.map((m) => `<div class="modelcard"><div class="mc-head"><b><span class="swatch" style="background:${modelColor(m.id)}"></span>${esc(m.label)}${roleTag(m.id)}</b>
    <span class="mc-meta">Information set ${esc(m.info_set)} · ${esc(roleTxt[m.role] ?? m.role)}</span></div><p>${esc(m.description)}</p></div>`).join("");
  const ev = await guarded("ev", () => api("evidence"));
  if (!ev) return;
  const rm = ev.run_metadata, pv = ev.provenance;
  $("#docs-evidence").innerHTML = `<table class="data"><tbody>
    <tr><td>Mode</td><td>${esc(ev.mode)}</td></tr><tr><td>Source</td><td>${esc(pv.source)}</td></tr>
    <tr><td>Description</td><td>${esc(pv.description)}</td></tr><tr><td>Last observed date</td><td>${esc(pv.last_observed_date)}</td></tr>
    <tr><td>Records</td><td>${n0(pv.record_count)}</td></tr>
    <tr><td>Software</td><td>beyondvix ${esc(rm.beyondvix)} · Python ${esc(rm.python)} · NumPy ${esc(rm.numpy)} · pandas ${esc(rm.pandas)} · SciPy ${esc(rm.scipy)}</td></tr>
    <tr><td>Engine started (UTC)</td><td>${esc(rm.server_started_utc)}</td></tr></tbody></table>
    <button class="btn" id="docs-meta-dl">Download run metadata (JSON)</button>`;
  $("#docs-meta-dl").addEventListener("click", () => {
    const blob = new Blob([JSON.stringify({ ...ev, meta: state.meta }, null, 2)], { type: "application/json" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "beyondvix_run_metadata.json"; a.click();
  });
  if (ev.manifest_verification_available) {
    const b = $("#docs-verify"); b.hidden = false;
    b.addEventListener("click", async () => {
      b.disabled = true; $("#docs-verify-out").textContent = "Hashing archive members…";
      const r = await guarded("verify", () => api("evidence/verify-manifest", {}, { method: "POST" }));
      b.disabled = false;
      if (r) $("#docs-verify-out").innerHTML = `<p><b>${r.matched} of ${r.entries}</b> manifest entries match in size and SHA-256.
        ${r.mismatched.length ? `Mismatched: ${r.mismatched.map(esc).join(", ")}.` : ""} ${r.missing.length ? `Missing: ${r.missing.map(esc).join(", ")}.` : ""}
        <span class="note">Checked ${esc(r.checked_utc)}.</span> ${execTag("new_execution")}</p>`;
    });
  }
}

// ---------------------------------------------------------------- research evidence
const VERDICT_TXT = { exact: "reproduced exactly", numerical_drift: "reproduced with numerical differences", incomplete: "incomplete", not_run: "not run" };
const VERDICT_SHORT = { exact: "exact", numerical_drift: "differences", incomplete: "incomplete", not_run: "not run" };
function verdictTag(v, short = false) { return `<span class="vtag v-${esc(v)}" title="${esc(VERDICT_TXT[v] || v)}">${esc((short ? VERDICT_SHORT : VERDICT_TXT)[v] || v)}</span>`; }
function flagTags(fl) { return fl.map((x) => `<span class="tag flag-${esc(x)}">${esc(x.replace(/_/g, " "))}</span>`).join(" "); }
function fmtCell(v) { return typeof v === "number" ? (Number.isInteger(v) ? String(v) : (Math.abs(v) >= 1e4 || (v !== 0 && Math.abs(v) < 1e-3) ? v.toExponential(3) : v.toFixed(5))) : esc(v ?? ""); }
async function initEvidence() {
  if (state.meta.mode !== "research") {
    const u = $("#ev-unavailable"); u.hidden = false;
    u.innerHTML = `<b>Available in local research mode only.</b> The component explorer needs the research archive, the evidence catalog and the engine runs, which are kept on the researcher’s machine and are not published.
      The synthetic demonstration contains no research results. The summary above and the reproduction record on the Overview page are the figures reported at release.`;
    return;
  }
  const cat = await guarded("evcat", () => api("research/catalog"));
  if (!cat) return;
  state.ev = cat; $("#ev-body").hidden = false;
  const comps = cat.components, cnt = (k, v) => comps.filter((c) => c[k] === v).length;
  const reexec = comps.filter((c) => c.reproduction.some((v) => v === "exact" || v === "numerical_drift")).length;
  const exact = comps.filter((c) => c.reproduction.includes("exact")).length;
  $("#ev-kpis").innerHTML = stat("Components", comps.length, esc(cat.meta.title || ""))
    + ["integrated", "executable", "archived", "superseded", "excluded"].map((k) => stat(k[0].toUpperCase() + k.slice(1), cnt("coverage", k))).join("")
    + stat("Re-executed", reexec, `with an engine run; ${exact} with an exact one`);
  $("#ev-finding").innerHTML = `The catalog lists ${N(comps.length)} components: ${listJoin(["integrated", "executable", "archived", "superseded", "excluded"].map((k) => `${N(cnt("coverage", k))} ${k}`))}.
    ${N(reexec)} have a completed engine run, ${N(exact)} of them with at least one exact reproduction. Verdicts are derived from the run records when the page loads.`;
  $("#ev-findings").innerHTML = (cat.meta.findings || []).map((x) => `<article class="finding"><h4>${esc(x.title)}</h4><p>${esc(x.text)}</p>
    ${(x.caveats || []).map((c) => `<p class="note">${esc(c)}</p>`).join("")}
    <p class="small">${flagTags(x.flags || [])} ${(x.components || []).map((c) => `<button class="linkbtn" data-goto-cid="${esc(c)}">${esc(c)}</button>`).join(" ")}</p></article>`).join("");
  $("#ev-findings").querySelectorAll("[data-goto-cid]").forEach((b) => b.addEventListener("click", () => loadEvComponent(b.dataset.gotoCid).then(() => $("#ev-detail").scrollIntoView({ behavior: "smooth" }))));
  const uniq = (xs) => ["all", ...[...new Set(xs)].sort()];
  const optLabel = (x) => (x === "all" ? "All" : x.replace(/_/g, " "));
  fillSelect($("#ev-cat"), uniq(comps.map((c) => c.category)).map((x) => ({ id: x, label: optLabel(x) })), "all");
  fillSelect($("#ev-cov"), uniq(comps.map((c) => c.coverage)).map((x) => ({ id: x, label: optLabel(x) })), "all");
  fillSelect($("#ev-flag"), uniq(comps.flatMap((c) => c.flags)).map((x) => ({ id: x, label: optLabel(x) })), "all");
  ["#ev-cat", "#ev-cov", "#ev-flag"].forEach((s) => $(s).addEventListener("change", renderEvList));
  $("#ev-q").addEventListener("input", renderEvList);
  $("#ev-legend").innerHTML = `<table><tbody>${Object.entries(cat.coverage_levels).map(([k, v]) => `<tr><td><span class="cov cov-${esc(k)}">${esc(k)}</span></td><td class="txt">${esc(v)}</td></tr>`).join("")}
    ${Object.entries(cat.flags).map(([k, v]) => `<tr><td>${flagTags([k])}</td><td class="txt">${esc(v)}</td></tr>`).join("")}
    ${Object.keys(VERDICT_TXT).map((k) => `<tr><td>${verdictTag(k)}</td><td class="txt">${k === "exact" ? "The re-executed original code matches the archive (relative difference ≤ 10⁻⁹)." : k === "numerical_drift" ? "Rows, keys and labels match; some values differ because of optimizer or platform differences. Maximum differences are shown." : k === "incomplete" ? "The run failed, or its outputs do not line up with the archive." : "No engine run is recorded yet."}</td></tr>`).join("")}</tbody></table>
    ${cat.runs_configured ? "" : "<p class='note'>No engine run directory is configured (BEYONDVIX_RESEARCH_RUNS).</p>"}`;
  renderEvList();
  // Open the linked component, or the first one, so the detail pane is never empty.
  const startId = state.evStart && state.ev.components.some((c) => c.id === state.evStart) ? state.evStart : comps[0]?.id;
  if (startId) loadEvComponent(startId);
}
function renderEvList() {
  const fl = { cat: $("#ev-cat").value, cov: $("#ev-cov").value, flag: $("#ev-flag").value, q: $("#ev-q").value.trim().toLowerCase() };
  const rows = state.ev.components.filter((c) => (fl.cat === "all" || c.category === fl.cat) && (fl.cov === "all" || c.coverage === fl.cov)
    && (fl.flag === "all" || c.flags.includes(fl.flag)) && (!fl.q || `${c.id} ${c.title} ${c.versions}`.toLowerCase().includes(fl.q)));
  $("#ev-list").innerHTML = `<table class="evlist"><thead><tr><th>ID</th><th>Component</th><th>Coverage</th><th>Reproduction</th></tr></thead><tbody>
    ${rows.map((c) => `<tr tabindex="0" data-cid="${esc(c.id)}"${c.id === state.evSel ? ' class="on"' : ""}><td>${esc(c.id)}</td><td>${esc(c.title)}<div class="note">${esc(c.category)} · ${esc(c.versions)}</div>${flagTags(c.flags)}</td>
      <td><span class="cov cov-${esc(c.coverage)}">${esc(c.coverage)}</span></td><td>${c.reproduction.map((v) => verdictTag(v, true)).join(" ") || "<span class='note'>—</span>"}</td></tr>`).join("")}
    </tbody></table><p class="tablefoot">${rows.length} of ${state.ev.components.length} components</p>`;
  $("#ev-list").querySelectorAll("tr[data-cid]").forEach((tr) => {
    const go = () => loadEvComponent(tr.dataset.cid);
    tr.addEventListener("click", go); tr.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
  });
}
function diffSummary(c) {
  if (c.status === "not_rewritten" || c.status === "byte_identical") return esc(c.status.replace(/_/g, " "));
  const m = (o) => Object.values(o || {}).filter((x) => typeof x === "number" && isFinite(x));
  const a = m(c.max_abs_diff), r = m(c.max_rel_diff);
  return a.length ? `max |Δ| ${Math.max(...a).toExponential(2)}${r.length ? ` · relative ${Math.max(...r).toExponential(2)}` : ""}` : esc(c.status || c.note || "");
}
async function loadEvComponent(cid) {
  const c = await guarded("evcomp", () => api(`research/component/${encodeURIComponent(cid)}`));
  if (!c) return;
  state.evSel = cid;
  $("#ev-list").querySelectorAll("tr[data-cid]").forEach((tr) => tr.classList.toggle("on", tr.dataset.cid === cid));
  history.replaceState(null, "", `#evidence/${encodeURIComponent(cid)}`);
  $("#ev-table").innerHTML = ""; $("#ev-table-title").hidden = true;
  const runs = c.reproduction.map((r) => r.verdict === "not_run" ? `<li><code>${esc(r.task)}</code> ${verdictTag("not_run")}</li>`
    : `<li><code>${esc(r.task)}</code> ${verdictTag(r.verdict)} <span class="note">run ${esc(r.run_id)} · exit ${esc(r.exit_code)} · ${Math.round(r.wall_seconds || 0)} s · ${r.r_versions ? (([rv, eb, er]) => `R ${esc(rv)} · esback ${esc(eb)} · esreg ${esc(er)}`)(String(r.r_versions).split(" ")) : `Python ${esc(r.python)}`}</span>
      ${r.path_patch && r.path_patch.length ? `<div class="note">Path-only patch: ${r.path_patch.map((p) => esc(typeof p === "string" ? p : JSON.stringify(p))).join("; ")}</div>` : ""}
      ${r.review_note ? `<div><b>Reviewed:</b> ${esc(r.review_note)}</div>` : ""}
      ${r.conclusion_check && r.conclusion_check.p_value_columns ? `<div><b>Decisions at 5%:</b>
        ${r.conclusion_check.decisions_flipped === 0 ? `none changed across ${r.conclusion_check.p_value_columns} p-value columns`
          : `<span class="v-incomplete">${r.conclusion_check.decisions_flipped} changed</span> (${r.conclusion_check.flipped.map((x) => esc(x.table.split("/").pop() + " · " + x.column)).join("; ")})`}</div>` : ""}
      <details><summary>${(r.comparisons || []).length} compared outputs</summary><table><tbody>${(r.comparisons || []).map((k, i) => `<tr><td class="txt">${String(k.table || "").endsWith(".csv") && k.status !== "not_rewritten"
        ? `<button class="linkbtn" data-rtask="${esc(r.task)}" data-ridx="${i}">${esc(k.table)}</button>` : esc(k.table)}</td><td>${diffSummary(k)}</td></tr>`).join("")}</tbody></table></details></li>`).join("");
  $("#ev-detail").innerHTML = `<h3>${esc(c.id)} · ${esc(c.title)}</h3>
    <p><span class="cov cov-${esc(c.coverage)}">${esc(c.coverage)}</span> ${flagTags(c.flags)} ${c.execution_labels.map((l) => execTag(l)).join(" ")}</p>
    <p>${esc(c.method)}</p><p><b>Why this status:</b> ${esc(c.rationale)}</p>
    ${c.caveats.length ? `<h4>Caveats</h4><ul>${c.caveats.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
    <h4>Original sources</h4><ul>${c.sources.map((s) => `<li><code>${esc(s)}</code></li>`).join("") || "<li class='note'>—</li>"}</ul>
    ${c.beyondvix.length ? `<h4>In BeyondVIX</h4><ul>${c.beyondvix.map((s) => `<li><code>${esc(s)}</code></li>`).join("")}</ul>` : ""}
    <h4>Reproduction by the research engine</h4><ul>${runs || "<li class='note'>No engine task (see the status above).</li>"}</ul>
    <h4>Archived outputs <span class="tag arch">archived</span></h4>
    <ul>${c.archived_outputs.map((a) => `<li>${a.available ? `<button class="linkbtn" data-idx="${a.index}">${esc(a.label)}</button>` : `${esc(a.label)} <span class="note">(not available)</span>`}
      <div class="note"><code>${esc((a.container ? a.container + "!" : "") + a.member)}</code></div></li>`).join("") || "<li class='note'>None.</li>"}</ul>`;
  $("#ev-detail").querySelectorAll("button[data-idx]").forEach((b) => b.addEventListener("click", () => loadEvTable(cid, b.dataset.idx)));
  $("#ev-detail").querySelectorAll("button[data-rtask]").forEach((b) => b.addEventListener("click", () => loadEvReproduced(cid, b.dataset.rtask, b.dataset.ridx)));
}
function renderEvTable(t, title) {
  const h = $("#ev-table-title"); h.hidden = false; h.innerHTML = title;
  $("#ev-table").innerHTML = `<table><thead><tr>${t.columns.map((k) => `<th>${esc(k)}</th>`).join("")}</tr></thead><tbody>
    ${t.records.map((r) => `<tr>${t.columns.map((k) => `<td>${fmtCell(r[k])}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
  h.scrollIntoView({ behavior: "smooth", block: "start" });
}
async function loadEvReproduced(cid, task, idx) {
  const t = await guarded("evrep", () => api(`research/reproduced/${encodeURIComponent(cid)}/${encodeURIComponent(task)}/${idx}`, { limit: 200 }));
  if (!t) return;
  renderEvTable(t, `${esc(String(t.table).split("/").pop())} <span class="tag">reproduced · new execution</span>
    <span class="note">Written by run ${esc(t.run_id)}. Showing ${t.shown} of ${n0(t.rows)} rows; compare with the archived table of the same name.</span>`);
}
async function loadEvTable(cid, idx) {
  const t = await guarded("evtab", () => api(`research/table/${encodeURIComponent(cid)}/${idx}`, { limit: 200 }));
  if (!t) return;
  renderEvTable(t, `${esc(t.label)} <span class="tag arch">archived</span> <span class="note">${esc(t.source)}. Showing ${t.shown} of ${n0(t.rows)} rows.</span>`);
}

const LOADERS = { dashboard: initDashboard, comparison: initComparison, lab: initLab, backtest: initBacktest, docs: initDocs, evidence: initEvidence };

(async function main() {
  try { state.meta = await api("meta"); }
  catch (e) { $("#banner").className = "banner research"; $("#banner").innerHTML = `<span><b>The data could not be loaded.</b> ${esc(e.message)}</span>`; return; }
  await FONTS_READY;
  renderOverview();
  const [start, sub] = (location.hash || "#overview").slice(1).split("/");
  state.evStart = sub;
  showTab(start in LOADERS ? start : "overview");
})();
