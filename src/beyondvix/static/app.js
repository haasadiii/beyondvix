// BeyondVIX front end: vanilla ES module, no build step. All numbers come from the local API.
const $ = (s) => document.querySelector(s);
const state = { meta: null, loaded: {}, seq: {} };
const COLORS = ["#4fa3ff", "#e5833a", "#3fb98f", "#a78bfa", "#f06a6a", "#e3b341", "#5ec8d8", "#c678dd"];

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
// Only the latest request per key may render (prevents stale responses overwriting newer ones).
function invalidate(key) { state.seq[key] = (state.seq[key] || 0) + 1; }
async function guarded(key, fn) {
  const id = (state.seq[key] = (state.seq[key] || 0) + 1);
  try { const res = await fn(); return id === state.seq[key] ? res : null; }
  catch (e) { if (id === state.seq[key]) toast(e.message); return null; }
}
function toast(msg) { const t = $("#toast"); t.textContent = msg; t.hidden = false; clearTimeout(t._h); t._h = setTimeout(() => (t.hidden = true), 6000); }
const f = (x, d = 4) => (x === null || x === undefined || Number.isNaN(x) ? "—" : Number(x).toFixed(d));
const pf = (x) => (x === null || x === undefined ? "—" : x < 0.001 ? "<0.001" : Number(x).toFixed(3));
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const debounce = (fn, ms = 250) => { let h; return (...a) => { clearTimeout(h); h = setTimeout(() => fn(...a), ms); }; };
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const modelInfo = (id) => state.meta.models.find((m) => m.id === id);
const periodInfo = (id) => state.meta.periods.find((p) => p.id === id);
const label = (id) => modelInfo(id)?.label ?? id;

function layout(extra = {}) {
  return {
    paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
    font: { family: css("--font"), color: css("--text"), size: 12 },
    margin: { l: 56, r: 18, t: 36, b: 44 },
    xaxis: { gridcolor: css("--line"), zerolinecolor: css("--line"), ...(extra.xaxis || {}) },
    yaxis: { gridcolor: css("--line"), zerolinecolor: css("--muted"), ...(extra.yaxis || {}) },
    legend: { orientation: "h", y: -0.18 }, hoverlabel: { font: { family: css("--mono") } },
    ...Object.fromEntries(Object.entries(extra).filter(([k]) => !["xaxis", "yaxis"].includes(k))),
  };
}
const PLOTS = new Map();  // element -> {traces, lay}: lets the theme toggle restyle without refetching
function plot(el, traces, lay) {
  if (!window.Plotly) { el.textContent = "Charting library failed to load."; return; }
  PLOTS.set(el, { traces, lay });
  Plotly.react(el, traces, layout(lay), { responsive: true, displaylogo: false, modeBarButtonsToRemove: ["lasso2d", "select2d"] });
}
function fillSelect(sel, items, value) {
  sel.innerHTML = items.map((i) => `<option value="${esc(i.id)}">${esc(i.label)}</option>`).join("");
  if (value !== undefined) sel.value = value;
}
function kpi(k, v, s = "", cls = "") { return `<div class="kpi ${cls}"><div class="k">${k}</div><div class="v">${v}</div><div class="s">${s}</div></div>`; }
function roleTag(id) {
  const r = modelInfo(id)?.role;
  if (r === "post_holdout_benchmark") return ' <span class="tag post">post-holdout</span>';
  if (r === "oracle") return ' <span class="tag hyp">oracle</span>';
  return "";
}
function periodNote(pid) {
  const p = periodInfo(pid);
  const status = { historical: "Historical evaluation", retrospective_holdout: "Retrospective holdout: not prospective", synthetic: "Synthetic: not empirical evidence" }[p.status];
  return `<b>${esc(status)}.</b> ${esc(p.note)}`;
}

// ---------------------------------------------------------------- tabs & theme
function showTab(name) {
  document.querySelectorAll(".tabs button").forEach((b) => {
    const on = b.dataset.tab === name;
    b.setAttribute("aria-selected", String(on));
    b.tabIndex = on ? 0 : -1;
  });
  document.querySelectorAll(".panel").forEach((p) => (p.hidden = p.id !== `tab-${name}`));
  history.replaceState(null, "", `#${name}`);
  if (!state.loaded[name]) { state.loaded[name] = true; LOADERS[name]?.(); }
  window.dispatchEvent(new Event("resize"));
}
document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
document.querySelectorAll("[data-goto]").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.goto)));
document.querySelector(".tabs").addEventListener("keydown", (e) => {
  if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
  e.preventDefault();
  const tabs = [...document.querySelectorAll(".tabs button")];
  const i = tabs.indexOf(document.activeElement);
  const n = e.key === "Home" ? tabs[0] : e.key === "End" ? tabs[tabs.length - 1]
    : tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
  n.focus(); n.click();
});
$("#theme").addEventListener("click", () => {
  document.documentElement.classList.toggle("light");
  localStorage.setItem("bvx-theme", document.documentElement.classList.contains("light") ? "light" : "dark");
  $("#theme").setAttribute("aria-pressed", String(document.documentElement.classList.contains("light")));
  for (const [el, { traces, lay }] of PLOTS) plot(el, traces, typeof lay === "function" ? lay() : lay);
});
if (localStorage.getItem("bvx-theme") === "light") { document.documentElement.classList.add("light"); $("#theme").setAttribute("aria-pressed", "true"); }

// ---------------------------------------------------------------- overview
function renderOverview() {
  const m = state.meta, pv = m.provenance;
  const b = $("#banner");
  b.className = `banner ${m.mode}`;
  b.innerHTML = m.mode === "synthetic"
    ? `<b>Synthetic demo mode</b> · simulated ground-truth world, not empirical evidence · source: ${esc(pv.source)} · fictional calendar (years 2101+), last simulated date ${esc(pv.last_observed_date)}`
    : `<b>Local research mode</b> · archived forecasts replayed and rescored, no refit · ${esc(pv.source)} · last observed date ${esc(pv.last_observed_date)} · do not redistribute`;
  const stats = [
    ["Data mode", m.mode], ["Records", pv.record_count.toLocaleString()], ["Markets", m.markets.map((x) => x.id).join(" · ")],
    ["Models", m.models.length], ["Periods", m.periods.map((p) => `${p.id} (${p.n_dates})`).join(" · ")],
    ["Primary pair", `${m.primary_pair.rich} − ${m.primary_pair.baseline}`], ["Tail probability", `α = ${m.alpha}`],
    ["G, E identifiable?", m.decomposition_identifiable ? "yes (known DGP)" : "no (empirical)"],
  ];
  $("#status-grid").innerHTML = stats.map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="v">${esc(v)}</div></div>`).join("");
}

// ---------------------------------------------------------------- dashboard
function initDashboard() {
  const m = state.meta;
  fillSelect($("#d-market"), m.markets);
  fillSelect($("#d-period"), m.periods);
  const defaults = [m.primary_pair.baseline, m.primary_pair.rich];
  $("#d-models").insertAdjacentHTML("beforeend", m.models.map((x) =>
    `<label><input type="checkbox" value="${esc(x.id)}" ${defaults.includes(x.id) ? "checked" : ""}> ${esc(x.label)}</label>`).join(""));
  $("#d-models").addEventListener("change", (e) => {
    const on = [...$("#d-models").querySelectorAll("input:checked")];
    if (on.length > 4) { e.target.checked = false; toast("Select at most four models for the chart."); }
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
async function loadDashboard() {
  const p = dashParams();
  if (p.start && p.end && p.start > p.end) { invalidate("dash"); toast("Start date is after end date."); return; }
  $("#d-period-note").innerHTML = periodNote(p.period);
  $("#d-chart").classList.add("loading");
  const res = await guarded("dash", () => Promise.all([
    api("series", p), api("scores", { period: p.period, market: p.market, start: p.start, end: p.end }),
  ]));
  $("#d-chart").classList.remove("loading");
  if (!res) return;
  const [s, sc] = res;
  const traces = [{ x: s.dates, y: s.returns, type: "bar", name: "Realised return", marker: { color: css("--ret") }, opacity: 0.55,
    hovertemplate: "%{x}<br>return %{y:.3f}%<extra></extra>" }];
  p.models.forEach((mid, i) => {
    const d = s.models[mid], c = COLORS[i % COLORS.length];
    traces.push({ x: s.dates, y: d.q, mode: "lines", name: `${label(mid)} VaR`, line: { color: c, width: 1.4 },
      hovertemplate: `%{x}<br>${esc(label(mid))} VaR %{y:.3f}%<extra></extra>` });
    traces.push({ x: s.dates, y: d.e, mode: "lines", name: `${label(mid)} ES`, line: { color: c, width: 1, dash: "dot" },
      hovertemplate: `%{x}<br>${esc(label(mid))} ES %{y:.3f}%<extra></extra>` });
    const hx = [], hy = [];
    d.hits.forEach((h, j) => { if (h) { hx.push(s.dates[j]); hy.push(s.returns[j]); } });
    traces.push({ x: hx, y: hy, mode: "markers", name: `${label(mid)} breaches (${hx.length})`,
      marker: { color: c, size: 7, symbol: "x-thin", line: { width: 2, color: c } },
      hovertemplate: `%{x}<br>breach: return %{y:.3f}%<extra>${esc(label(mid))}</extra>` });
  });
  plot($("#d-chart"), traces, { title: { text: `${p.market} · one-day 5% VaR/ES vs realised return`, font: { size: 13 } },
    yaxis: { title: "log return, %" }, bargap: 0, hovermode: "closest" });
  const sel = new Set(p.models);
  const rows = sc.rows.map((r) => `<tr class="${r.rank_fz0 === 1 ? "best" : ""}">
    <td>${sel.has(r.model) ? "● " : ""}${esc(label(r.model))}${roleTag(r.model)}</td><td class="num">${r.rank_fz0}</td>
    <td class="num">${f(r.mean_fz0)}</td><td class="num">${f(r.mean_pinball)}</td>
    <td class="num">${r.hits} / ${r.n}</td><td class="num">${f(100 * r.hit_rate, 2)}%</td>
    <td class="num">${pf(r.kupiec_p)}</td><td class="num">${pf(r.christoffersen_cc_p)}</td><td class="num">${f(r.min_es, 2)}</td></tr>`).join("");
  $("#d-table").innerHTML = `<table><thead><tr><th>Model</th><th>Rank</th><th>Mean FZ0 ↓</th><th>Mean pinball ↓</th>
    <th>Hits / n</th><th>Hit rate (5% target)</th><th>Kupiec p</th><th>Christoffersen CC p</th><th>Min ES %</th></tr></thead><tbody>${rows}</tbody></table>
    <p class="muted small">${esc(sc.note)} Sample: ${esc(sc.start)} to ${esc(sc.end)}, ${sc.n_common_dates} common dates. <span class="tag">${esc(sc.execution)}</span>
    Coverage p-values are unadjusted, single-model diagnostics.</p>`;
}

// ---------------------------------------------------------------- comparison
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
async function loadCompare() {
  const p = { ...cmpParams(), market: $("#c-market").value, period: $("#c-period").value };
  if (p.model_a === p.model_b) { invalidate("cmp"); $("#c-kpis").innerHTML = ""; toast("Choose two different models."); return; }
  $("#c-cum").classList.add("loading");
  const c = await guarded("cmp", () => api("compare", p));
  $("#c-cum").classList.remove("loading");
  if (!c) return;
  const b = c.bootstrap, favour = c.mean_diff_fz0 < 0 ? label(c.model_a) : label(c.model_b);
  $("#c-kpis").innerHTML =
    kpi("Mean FZ0 difference", f(c.mean_diff_fz0), `A − B · point estimate favours ${esc(favour)}`) +
    kpi(`${Math.round(100 * 0.95)}% bootstrap CI`, `[${f(b.ci_lower, 3)}, ${f(b.ci_upper, 3)}]`, `block ${b.block}, ${b.draws} draws`) +
    kpi("Bootstrap p (centred)", pf(b.p_centered), "unadjusted, two-sided") +
    kpi(`HAC p (${c.hac.lags} lags)`, pf(c.hac.p_two_sided), `t = ${f(c.hac.t_stat, 2)}`) +
    kpi("Pinball difference", f(c.mean_diff_pinball, 5), "A − B, VaR only") +
    kpi("Sample", c.n, `${esc(c.start)} → ${esc(c.end)}`);
  plot($("#c-cum"), [{ x: c.dates, y: c.cumulative_diff, mode: "lines", line: { color: css("--accent"), width: 1.6 }, name: "Cumulative d",
    hovertemplate: "%{x}<br>cumulative %{y:.3f}<extra></extra>" }],
  { title: { text: `Cumulative FZ0(A) − FZ0(B): ${c.market}, ${c.period}. Downward favours A`, font: { size: 13 } }, showlegend: false, yaxis: { title: "score units" } });
  $("#c-alt").innerHTML = `<table><thead><tr><th>shape p</th><th>mean diff A − B</th><th>HAC se</th><th>p (two-sided)</th><th>favours</th></tr></thead><tbody>${
    c.alternative_scores.map((r) => `<tr><td>${r.shape === 1 ? "1 (FZ0)" : f(r.shape, 1)}</td><td>${f(r.mean_diff, 4)}</td><td>${f(r.hac_se, 4)}</td><td>${pf(r.p_two_sided)}</td><td>${esc(r.mean_diff < 0 ? label(c.model_a) : label(c.model_b))}</td></tr>`).join("")}</tbody></table>`;
  const rows = [];
  for (const g of c.combination_tests) {
    rows.push(`<tr><td>${esc(label(g.endpoint))} → ${esc(label(g.towards))}</td><td>directional ψ</td><td>${f(g.directional.mean, 4)}</td><td>${pf(g.directional.p_one_sided)}</td></tr>`);
    for (const w of g.fixed_weights) rows.push(`<tr><td>${esc(label(g.endpoint))} → ${esc(label(g.towards))}</td><td>blend ${Math.round(100 * w.weight)}%</td><td>${f(w.mean, 4)}</td><td>${pf(w.p_one_sided)}</td></tr>`);
  }
  $("#c-comb").innerHTML = `<table><thead><tr><th>endpoint → rival</th><th>test</th><th>mean</th><th>p (one-sided)</th></tr></thead><tbody>${rows.join("")}</tbody></table>
    <p class="muted small">Small p: moving the endpoint towards the rival lowers FZ0 (unadjusted; not the formal encompassing test).</p>`;
  $("#c-caveats").innerHTML = [c.sign_convention, ...c.caveats].map((x) => `<li>${esc(x)}</li>`).join("");
}
async function loadGrid() {
  const p = cmpParams();
  if (p.model_a === p.model_b) { invalidate("grid"); $("#c-grid").innerHTML = ""; $("#c-archived").innerHTML = ""; return; }
  $("#c-grid").innerHTML = `<p class="muted">Running ${p.draws}-draw bootstraps for every period × market…</p>`;
  const g = await guarded("grid", () => api("contrasts", p));
  if (!g) return;
  renderGrid(g, $("#c-grid"), $("#c-grid-chart"));
  const arch = g.archived;
  $("#c-archived").innerHTML = arch ? `<h3>Archived group results for the primary pair <span class="tag arch">archived</span></h3>
    <table><thead><tr><th>Period</th><th>Market</th><th>Mean diff</th><th>95% CI</th><th>p</th><th>Holm (3 markets)</th><th>Source</th></tr></thead><tbody>
    ${arch.map((r) => `<tr><td>${esc(r.period)}</td><td>${esc(r.market)}</td><td class="num">${f(r.mean_diff)}</td><td class="num">[${f(r.ci_lower, 3)}, ${f(r.ci_upper, 3)}]</td>
    <td class="num">${pf(r.p)}</td><td class="num">${pf(r.holm)}</td><td>${esc(r.source)}</td></tr>`).join("")}</tbody></table>
    <p class="muted small">Archived values are shown verbatim. Small differences from the new execution come from different bootstrap random draws, not from changed data.</p>` : "";
}
function renderGrid(g, tableEl, chartEl) {
  const rows = g.rows.filter((r) => !r.error);
  tableEl.innerHTML = `<table><thead><tr><th>Period</th><th>Market</th><th>n</th><th>Mean diff (A − B)</th><th>95% CI</th>
    <th>p boot</th><th>Holm boot</th><th>p HAC</th><th>Holm HAC</th></tr></thead><tbody>
    ${rows.map((r) => `<tr><td>${esc(r.period)}</td><td>${esc(r.market)}</td><td class="num">${r.n}</td><td class="num">${f(r.mean_diff)}</td>
    <td class="num">[${f(r.ci_lower, 3)}, ${f(r.ci_upper, 3)}]</td><td class="num">${pf(r.p_boot)}</td><td class="num">${pf(r.holm_boot)}</td>
    <td class="num">${pf(r.p_hac)}</td><td class="num">${pf(r.holm_hac)}</td></tr>`).join("")}</tbody></table>
    <p class="muted small">${esc(g.family)} Block ${g.block}, ${g.draws} draws, HAC ${g.hac_lags} lags.</p>`;
  const periods = [...new Set(rows.map((r) => r.period))];
  const traces = periods.map((per, i) => {
    const rr = rows.filter((r) => r.period === per);
    return { type: "scatter", mode: "markers", name: per, x: rr.map((r) => r.market), y: rr.map((r) => r.mean_diff),
      error_y: { type: "data", symmetric: false, array: rr.map((r) => r.ci_upper - r.mean_diff), arrayminus: rr.map((r) => r.mean_diff - r.ci_lower), color: COLORS[i] },
      marker: { size: 11, color: COLORS[i] }, offsetgroup: per,
      hovertemplate: "%{x}<br>mean %{y:.4f}<extra>" + esc(per) + "</extra>" };
  });
  plot(chartEl, traces, { title: { text: "Mean FZ0 difference with 95% bootstrap CI (A − B)", font: { size: 13 } }, scattermode: "group",
    yaxis: { title: "score units", zeroline: true, zerolinewidth: 2 }, shapes: [] });
  return rows;
}

// ---------------------------------------------------------------- lab
const SLIDERS = [
  ["sigma_low", "σ low state", 0.2, 5, 0.05, 1], ["sigma_high", "σ high state", 0.2, 8, 0.05, 2],
  ["p_high", "P(high state)", 0.05, 0.95, 0.01, 0.5], ["k_q1", "Rich model: VaR distortion k_q1", 0.5, 2, 0.01, 1.5],
  ["k_s1", "Rich model: ES-magnitude distortion k_s1", 0.5, 2, 0.01, 1.5], ["k_q0", "Baseline: VaR distortion k_q0", 0.5, 2, 0.01, 1],
  ["k_s0", "Baseline: ES-magnitude distortion k_s0", 0.5, 2, 0.01, 1],
];
const PRESETS = {
  "Oracles (no model risk)": { k_q1: 1, k_s1: 1, k_q0: 1, k_s0: 1 },
  "Manuscript illustration: rich ×1.5": { sigma_low: 1, sigma_high: 2, p_high: 0.5, k_q1: 1.5, k_s1: 1.5, k_q0: 1, k_s0: 1 },
  "Mild overfit, still wins": { k_q1: 1.15, k_s1: 1.15, k_q0: 1, k_s0: 1 },
  "Both imperfect": { k_q1: 1.3, k_s1: 1.25, k_q0: 0.85, k_s0: 0.9 },
};
function initLab() {
  const box = $("#lab-sliders");
  box.innerHTML = SLIDERS.map(([id, lab, mn, mx, st, v]) =>
    `<label for="s-${id}">${lab}<output id="o-${id}">${v}</output><input type="range" id="s-${id}" min="${mn}" max="${mx}" step="${st}" value="${v}"></label>`).join("") +
    `<div class="presets">${Object.keys(PRESETS).map((k) => `<button class="ghost" data-preset="${esc(k)}">${esc(k)}</button>`).join("")}</div>`;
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
  $("#lab-kpis").innerHTML = kpi("G · information gain", f(x.G), "ideal advantage of I₁", "g") +
    kpi("E₁ · rich excess risk", f(x.E1), "fitted vs own oracle", "e1") + kpi("E₀ · baseline excess risk", f(x.E0), "fitted vs own oracle", "e0") +
    kpi("ΔR = −G + E₁ − E₀", f(x.delta_R), `identity residual ${x.identity_residual.toExponential(1)}`);
  plot($("#lab-bars"), [{
    type: "waterfall", orientation: "v", x: ["−G", "+E₁", "−E₀", "ΔR"], y: [-x.G, x.E1, -x.E0, 0], measure: ["relative", "relative", "relative", "total"],
    connector: { line: { color: css("--line") } }, decreasing: { marker: { color: css("--g") } }, increasing: { marker: { color: css("--e1") } },
    totals: { marker: { color: x.delta_R < 0 ? css("--g") : css("--bad") } }, text: [-x.G, x.E1, -x.E0, x.delta_R].map((v) => f(v)), textposition: "outside",
    hovertemplate: "%{x}: %{y:.5f}<extra></extra>",
  }], { title: { text: "Expected FZ0 accounting (exact): negative ΔR favours the rich method", font: { size: 13 } }, showlegend: false, yaxis: { title: "score units" } });
  $("#lab-verdict").innerHTML = x.rich_wins
    ? `<span class="verdict-win">Rich method wins in expectation:</span> G = ${f(x.G)} exceeds E₁ − E₀ = ${f(x.E1 - x.E0)}.`
    : `<span class="verdict-lose">Rich method loses in expectation:</span> its extra model risk E₁ − E₀ = ${f(x.E1 - x.E0)} exceeds the information gain G = ${f(x.G)}.`;
  $("#lab-verdict").innerHTML += ` <span class="tag hyp">${esc(r.execution.replace("_", " "))}</span>`;
}
async function loadIdent() {
  const p = { period: $("#lab-period").value, market: $("#lab-market").value };
  const r = await guarded("ident", () => api("lab/identification", p));
  if (!r) return;
  const gmax = Math.max(...r.line.G);
  const yvals = [...r.line_lo.excess_gap, ...r.line_hi.excess_gap];
  let ymin = Math.min(0, ...yvals), ymax = Math.max(gmax, ...yvals);
  if (r.truth) { ymin = Math.min(ymin, r.truth.E1 - r.truth.E0); ymax = Math.max(ymax, r.truth.E1 - r.truth.E0); }
  const pad = 0.1 * (ymax - ymin || 1); ymin -= pad; ymax += pad;
  const traces = [
    { x: [0, gmax, gmax, 0], y: [0, gmax, ymin, ymin], fill: "toself", mode: "none", fillcolor: "rgba(63,185,143,0.12)", name: "Rich wins: E₁−E₀ < G", hoverinfo: "skip" },
    { x: r.line_lo.G, y: r.line_lo.excess_gap, mode: "lines", line: { color: css("--muted"), dash: "dot", width: 1 }, name: "95% CI bounds", hoverinfo: "skip" },
    { x: r.line_hi.G, y: r.line_hi.excess_gap, mode: "lines", line: { color: css("--muted"), dash: "dot", width: 1 }, showlegend: false, hoverinfo: "skip" },
    { x: r.line.G, y: r.line.excess_gap, mode: "lines", line: { color: css("--accent"), width: 3 }, name: `Consistent with ΔR̂ = ${f(r.observed_delta_R)}`,
      hovertemplate: "G %{x:.3f}<br>E₁−E₀ %{y:.3f}<extra>equally consistent</extra>" },
  ];
  if (r.truth) traces.push({ x: [r.truth.G], y: [r.truth.E1 - r.truth.E0], mode: "markers", marker: { size: 14, color: css("--e1"), symbol: "star" },
    name: "Truth (known only in synthetic world)", hovertemplate: `G ${f(r.truth.G)}<br>E₁ ${f(r.truth.E1)}, E₀ ${f(r.truth.E0)}<extra>truth</extra>` });
  plot($("#lab-ident"), traces, { title: { text: `Identification: ${p.market}, ${p.period}`, font: { size: 13 } },
    xaxis: { title: "G (ideal information gain)", range: [0, gmax] }, yaxis: { title: "E₁ − E₀ (excess-risk gap)", range: [ymin, ymax] } });
  $("#lab-ident-note").innerHTML = `${esc(r.truth_note)}${r.truth ? ` In this sample the expected ΔR is ${f(r.truth.expected_delta_R)} and the realised mean is ${f(r.truth.observed_delta_R)}. The expected value is evaluated under the exact law given I₁. The gap to the realised mean is sampling noise in returns. <span class="tag hyp">${esc(r.truth_execution.replace("_", " "))}</span>` : ""}`;
}
async function loadReversal() {
  const m = state.meta;
  const g = await guarded("rev", () => api("contrasts", { model_a: m.primary_pair.rich, model_b: m.primary_pair.baseline, draws: 999 }));
  if (!g) return;
  renderGrid(g, document.createElement("div"), $("#lab-reversal"));
  $("#lab-reversal-note").innerHTML = `Primary pair: ${esc(label(m.primary_pair.rich))} − ${esc(label(m.primary_pair.baseline))}. Negative values favour the richer model.
    These are observed ΔR̂ values, each one line in the identification diagram. Holm-adjusted results are in the Model Comparison grid. A sign change between periods is a descriptive change in the point estimate. It is not statistically established, and it is not evidence of a structural break.
    <span class="tag">new execution, 999 draws</span>`;
}

// ---------------------------------------------------------------- backtest
function initBacktest() {
  const m = state.meta;
  fillSelect($("#b-model"), m.models, m.primary_pair.baseline);
  fillSelect($("#b-market"), m.markets);
  fillSelect($("#b-period"), m.periods);
  ["#b-model", "#b-market", "#b-period"].forEach((id) => $(id).addEventListener("change", loadBacktest));
  $("#b-window").addEventListener("change", debounce(loadBacktest));
  loadBacktest();
}
async function loadBacktest() {
  const window_ = Math.max(20, Math.min(500, parseInt($("#b-window").value, 10) || 60));
  $("#b-window").value = window_;
  const p = { model: $("#b-model").value, market: $("#b-market").value, period: $("#b-period").value, window: window_ };
  const r = await guarded("bt", () => api("backtest", p));
  if (!r) return;
  const c = r.coverage;
  $("#b-kpis").innerHTML = kpi("Hits / expected", `${c.hits} / ${f(c.expected_hits, 1)}`, `n = ${c.n}, rate ${f(100 * c.hit_rate, 2)}%`) +
    kpi("Kupiec UC p", pf(c.p_uc), `LR = ${f(c.lr_uc, 2)}`) + kpi("Independence p", pf(c.p_ind), `adjacent hits n11 = ${c.n11}`) +
    kpi("Christoffersen CC p", pf(c.p_cc), "χ²(2), unadjusted") +
    kpi("ES severity ratio", f(r.es_severity_ratio_mean, 3), "mean(return / ES) on hits, ≈1 if unbiased") +
    kpi("P(0 adjacent hits | k, IID)", pf(r.prob_no_adjacent_iid), `observed adjacent pairs: ${c.n11} · illustrative`);
  const ec = r.exact_coverage, cal = Object.fromEntries((r.conditional_calibration || []).map((x) => [x.test, x]));
  $("#b-calib").innerHTML =
    kpi("DQ p (VaR)", cal.DQ ? pf(cal.DQ.p_value) : "n/a", cal.DQ ? `Wald ${f(cal.DQ.statistic, 2)}, χ²(3), HAC ${cal.DQ.lags}` : "sample too short") +
    kpi("DES p (ES)", cal.DES ? pf(cal.DES.p_value) : "n/a", cal.DES ? `Wald ${f(cal.DES.statistic, 2)}, χ²(3), HAC ${cal.DES.lags}` : "sample too short") +
    kpi("Exact binomial p", pf(ec.exact_binomial_p), `${ec.breaches} of ${ec.n} (hit: y ≤ q)`) +
    kpi("Clopper–Pearson 95%", `[${f(100 * ec.ci_lower, 2)}, ${f(100 * ec.ci_upper, 2)}]%`, "breach-rate interval, IID assumption");
  $("#b-warn").innerHTML = `<div class="period-note">${periodNote(p.period)}</div>` + r.warnings.map((w) => `<div class="warn">⚠ ${esc(w)}</div>`).join("");
  const hx = r.hit_dates;
  plot($("#b-hits"), [
    { x: r.dates, y: r.rolling_hit_rate.map((v) => (v === null ? null : 100 * v)), mode: "lines", name: `Rolling ${r.window}-day hit rate`, line: { color: css("--accent") },
      hovertemplate: "%{x}<br>%{y:.1f}%<extra></extra>" },
    { x: hx, y: hx.map(() => 0), mode: "markers", name: "VaR breach", marker: { symbol: "line-ns-open", size: 14, color: css("--bad") }, hovertemplate: "%{x}<extra>breach</extra>" },
  ], { title: { text: `Breaches and rolling hit rate: ${label(p.model)}`, font: { size: 13 } }, yaxis: { title: "hit rate, %", rangemode: "tozero" },
    shapes: [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: 5, y1: 5, line: { color: css("--g"), dash: "dash" } }] });
  const idx = r.hits.map((h, i) => (h ? i : -1)).filter((i) => i >= 0);
  const xs = idx.map((i) => r.e[i]), ys = idx.map((i) => r.returns[i]);
  const lo = Math.min(...xs, ...ys, -1), hi = Math.max(...xs, ...ys, 0);
  plot($("#b-sev"), [
    { x: [lo, hi], y: [lo, hi], mode: "lines", line: { color: css("--muted"), dash: "dash" }, name: "return = ES", hoverinfo: "skip" },
    { x: xs, y: ys, mode: "markers", name: "Breach days", marker: { color: css("--e1"), size: 8 }, text: idx.map((i) => r.dates[i]),
      hovertemplate: "%{text}<br>ES %{x:.2f}%<br>return %{y:.2f}%<extra></extra>" },
  ], { title: { text: "Breach severity: realised return vs ES forecast (below the line = worse than ES)", font: { size: 13 } },
    xaxis: { title: "ES forecast, %" }, yaxis: { title: "realised return, %" } });
  $("#b-notes").innerHTML = r.notes.map((n) => `<li>${esc(n)}</li>`).join("");
}

// ---------------------------------------------------------------- docs
async function initDocs() {
  $("#docs-models").innerHTML = state.meta.models.map((m) => `<div class="modelcard"><b>${esc(m.label)}</b>${roleTag(m.id)}
    <span class="muted small"> · information set ${esc(m.info_set)} · role ${esc(m.role)}</span><br>${esc(m.description)}</div>`).join("");
  const ev = await guarded("ev", () => api("evidence"));
  if (!ev) return;
  const rm = ev.run_metadata, pv = ev.provenance;
  $("#docs-evidence").innerHTML = `<table class="mini">
    <tr><td>Mode</td><td>${esc(ev.mode)}</td></tr><tr><td>Source</td><td>${esc(pv.source)}</td></tr>
    <tr><td>Description</td><td>${esc(pv.description)}</td></tr><tr><td>Last observed date</td><td>${esc(pv.last_observed_date)}</td></tr>
    <tr><td>Records</td><td>${pv.record_count.toLocaleString()}</td></tr>
    <tr><td>Software</td><td>beyondvix ${esc(rm.beyondvix)} · Python ${esc(rm.python)} · numpy ${esc(rm.numpy)} · pandas ${esc(rm.pandas)} · scipy ${esc(rm.scipy)}</td></tr>
    <tr><td>Server started (UTC)</td><td>${esc(rm.server_started_utc)}</td></tr></table>
    <button class="ghost" id="docs-meta-dl">Download run metadata (JSON)</button>`;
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
      if (r) $("#docs-verify-out").innerHTML = `<p><b>${r.matched}/${r.entries}</b> manifest entries match (size and SHA-256).
        ${r.mismatched.length ? `Mismatched: ${r.mismatched.map(esc).join(", ")}` : ""} ${r.missing.length ? `Missing: ${r.missing.map(esc).join(", ")}` : ""}
        <span class="muted small">checked ${esc(r.checked_utc)}</span> <span class="tag">new execution</span></p>`;
    });
  }
}

// ---------------------------------------------------------------- research evidence
const VERDICT_TXT = { exact: "reproduced exactly", numerical_drift: "reproduced with numerical drift", incomplete: "incomplete", not_run: "not run" };
const VERDICT_SHORT = { exact: "exact", numerical_drift: "drift", incomplete: "incomplete", not_run: "not run" };
function verdictTag(v, short = false) { return `<span class="vtag v-${esc(v)}" title="${esc(VERDICT_TXT[v] || v)}">${esc((short ? VERDICT_SHORT : VERDICT_TXT)[v] || v)}</span>`; }
function flagTags(fl) { return fl.map((f) => `<span class="tag flag-${esc(f)}">${esc(f.replace(/_/g, " "))}</span>`).join(" "); }
function fmtCell(v) { return typeof v === "number" ? (Number.isInteger(v) ? String(v) : (Math.abs(v) >= 1e4 || (v !== 0 && Math.abs(v) < 1e-3) ? v.toExponential(3) : v.toFixed(5))) : esc(v ?? ""); }
async function initEvidence() {
  if (state.meta.mode !== "research") {
    const u = $("#ev-unavailable"); u.hidden = false;
    u.textContent = "The Research Evidence Explorer needs local research mode (archive, evidence catalog and engine runs). The synthetic demo does not contain research results.";
    return;
  }
  const cat = await guarded("evcat", () => api("research/catalog"));
  if (!cat) return;
  state.ev = cat; $("#ev-body").hidden = false;
  const comps = cat.components, cnt = (k, v) => comps.filter((c) => c[k] === v).length;
  $("#ev-kpis").innerHTML = kpi("Components", comps.length, cat.meta.title || "")
    + ["integrated", "executable", "archived", "superseded", "excluded"].map((k) => kpi(k, cnt("coverage", k))).join("")
    + kpi("Re-executed", `${comps.filter((c) => c.reproduction.some((v) => v === "exact" || v === "numerical_drift")).length}`, `components with an engine run · ${comps.filter((c) => c.reproduction.includes("exact")).length} with an exact one`);
  $("#ev-findings").innerHTML = (cat.meta.findings || []).map((f) => `<article class="finding"><h4>${esc(f.title)}</h4><p>${esc(f.text)}</p>
    ${(f.caveats || []).map((c) => `<p class="muted small">${esc(c)}</p>`).join("")}
    <p class="small">${flagTags(f.flags || [])} ${(f.components || []).map((c) => `<button class="linkbtn" data-goto-cid="${esc(c)}">${esc(c)}</button>`).join(" ")}</p></article>`).join("");
  $("#ev-findings").querySelectorAll("[data-goto-cid]").forEach((b) => b.addEventListener("click", () => loadEvComponent(b.dataset.gotoCid).then(() => $("#ev-detail").scrollIntoView({ behavior: "smooth" }))));
  const uniq = (xs) => ["all", ...[...new Set(xs)].sort()];
  fillSelect($("#ev-cat"), uniq(comps.map((c) => c.category)).map((x) => ({ id: x, label: x })), "all");
  fillSelect($("#ev-cov"), uniq(comps.map((c) => c.coverage)).map((x) => ({ id: x, label: x })), "all");
  fillSelect($("#ev-flag"), uniq(comps.flatMap((c) => c.flags)).map((x) => ({ id: x, label: x.replace(/_/g, " ") })), "all");
  ["#ev-cat", "#ev-cov", "#ev-flag"].forEach((s) => $(s).addEventListener("change", renderEvList));
  $("#ev-q").addEventListener("input", renderEvList);
  $("#ev-legend").innerHTML = `<table class="mini">${Object.entries(cat.coverage_levels).map(([k, v]) => `<tr><td><b>${esc(k)}</b></td><td>${esc(v)}</td></tr>`).join("")}
    ${Object.entries(cat.flags).map(([k, v]) => `<tr><td>${flagTags([k])}</td><td>${esc(v)}</td></tr>`).join("")}
    ${Object.keys(VERDICT_TXT).map((k) => `<tr><td>${verdictTag(k)}</td><td>${k === "exact" ? "Re-executed original code matches the archive (relative difference ≤ 1e-9)." : k === "numerical_drift" ? "Rows, keys and labels match; some values differ (optimiser path / platform). Maximum differences are shown." : k === "incomplete" ? "The run failed or outputs do not line up with the archive." : "No engine run recorded yet."}</td></tr>`).join("")}</table>
    ${cat.runs_configured ? "" : "<p class='muted'>No engine run directory configured (BEYONDVIX_RESEARCH_RUNS).</p>"}`;
  renderEvList();
  if (state.evStart && state.ev.components.some((c) => c.id === state.evStart)) loadEvComponent(state.evStart);
}
function renderEvList() {
  const f = { cat: $("#ev-cat").value, cov: $("#ev-cov").value, flag: $("#ev-flag").value, q: $("#ev-q").value.trim().toLowerCase() };
  const rows = state.ev.components.filter((c) => (f.cat === "all" || c.category === f.cat) && (f.cov === "all" || c.coverage === f.cov)
    && (f.flag === "all" || c.flags.includes(f.flag)) && (!f.q || `${c.id} ${c.title} ${c.versions}`.toLowerCase().includes(f.q)));
  $("#ev-list").innerHTML = `<table class="evlist"><thead><tr><th>ID</th><th>Component</th><th>Coverage</th><th>Reproduction</th></tr></thead><tbody>
    ${rows.map((c) => `<tr tabindex="0" data-cid="${esc(c.id)}"><td>${esc(c.id)}</td><td>${esc(c.title)}<div class="muted small">${esc(c.category)} · ${esc(c.versions)}</div>${flagTags(c.flags)}</td>
      <td><span class="cov cov-${esc(c.coverage)}">${esc(c.coverage)}</span></td><td>${c.reproduction.map((v) => verdictTag(v, true)).join(" ") || "<span class='muted'>—</span>"}</td></tr>`).join("")}
    </tbody></table><p class="muted small">${rows.length} of ${state.ev.components.length} components</p>`;
  $("#ev-list").querySelectorAll("tr[data-cid]").forEach((tr) => {
    const go = () => loadEvComponent(tr.dataset.cid);
    tr.addEventListener("click", go); tr.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
  });
}
function diffSummary(c) {
  if (c.status === "not_rewritten" || c.status === "byte_identical") return esc(c.status.replace(/_/g, " "));
  const m = (o) => Object.values(o || {}).filter((x) => typeof x === "number" && isFinite(x));
  const a = m(c.max_abs_diff), r = m(c.max_rel_diff);
  return a.length ? `max |Δ| ${Math.max(...a).toExponential(2)}${r.length ? ` · rel ${Math.max(...r).toExponential(2)}` : ""}` : esc(c.status || c.note || "");
}
async function loadEvComponent(cid) {
  const c = await guarded("evcomp", () => api(`research/component/${encodeURIComponent(cid)}`));
  if (!c) return;
  history.replaceState(null, "", `#evidence/${encodeURIComponent(cid)}`);
  $("#ev-table").innerHTML = ""; $("#ev-table-title").hidden = true;
  const runs = c.reproduction.map((r) => r.verdict === "not_run" ? `<li><code>${esc(r.task)}</code> ${verdictTag("not_run")}</li>`
    : `<li><code>${esc(r.task)}</code> ${verdictTag(r.verdict)} <span class="muted small">run ${esc(r.run_id)} · exit ${esc(r.exit_code)} · ${Math.round(r.wall_seconds || 0)} s · ${r.r_versions ? (([rv, eb, er]) => `R ${esc(rv)} · esback ${esc(eb)} · esreg ${esc(er)}`)(String(r.r_versions).split(" ")) : `Python ${esc(r.python)}`}</span>
      ${r.path_patch && r.path_patch.length ? `<div class="small muted">Path-only patch: ${r.path_patch.map((p) => esc(typeof p === "string" ? p : JSON.stringify(p))).join("; ")}</div>` : ""}
      ${r.review_note ? `<div class="small"><b>Reviewed:</b> ${esc(r.review_note)}</div>` : ""}
      ${r.conclusion_check && r.conclusion_check.p_value_columns ? `<div class="small"><b>5% decisions:</b>
        ${r.conclusion_check.decisions_flipped === 0 ? `none changed across ${r.conclusion_check.p_value_columns} p-value columns`
          : `<span class="v-incomplete">${r.conclusion_check.decisions_flipped} changed</span> (${r.conclusion_check.flipped.map((f) => esc(f.table.split("/").pop() + " · " + f.column)).join("; ")})`}</div>` : ""}
      <details class="small"><summary>${(r.comparisons || []).length} compared outputs</summary><table class="mini">${(r.comparisons || []).map((k, i) => `<tr><td>${String(k.table || "").endsWith(".csv") && k.status !== "not_rewritten"
        ? `<button class="linkbtn" data-rtask="${esc(r.task)}" data-ridx="${i}">${esc(k.table)}</button>` : esc(k.table)}</td><td>${diffSummary(k)}</td></tr>`).join("")}</table></details></li>`).join("");
  $("#ev-detail").innerHTML = `<h3>${esc(c.id)} · ${esc(c.title)}</h3>
    <p><span class="cov cov-${esc(c.coverage)}">${esc(c.coverage)}</span> ${flagTags(c.flags)} ${c.execution_labels.map((l) => `<span class="tag">${esc(l.replace(/_/g, " "))}</span>`).join(" ")}</p>
    <p>${esc(c.method)}</p><p class="small"><b>Why this status:</b> ${esc(c.rationale)}</p>
    ${c.caveats.length ? `<ul class="caveats">${c.caveats.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
    <h4>Original sources</h4><ul class="small">${c.sources.map((s) => `<li><code>${esc(s)}</code></li>`).join("") || "<li class='muted'>—</li>"}</ul>
    ${c.beyondvix.length ? `<h4>In BeyondVIX</h4><ul class="small">${c.beyondvix.map((s) => `<li><code>${esc(s)}</code></li>`).join("")}</ul>` : ""}
    <h4>Reproduction by the research engine</h4><ul class="small">${runs || "<li class='muted'>No engine task (see status).</li>"}</ul>
    <h4>Archived outputs <span class="tag arch">archived</span></h4>
    <ul class="small">${c.archived_outputs.map((a) => `<li>${a.available ? `<button class="linkbtn" data-idx="${a.index}">${esc(a.label)}</button>` : `${esc(a.label)} <span class="muted">(not available)</span>`}
      <div class="muted"><code>${esc((a.container ? a.container + "!" : "") + a.member)}</code></div></li>`).join("") || "<li class='muted'>None.</li>"}</ul>`;
  $("#ev-detail").querySelectorAll("button[data-idx]").forEach((b) => b.addEventListener("click", () => loadEvTable(cid, b.dataset.idx)));
  $("#ev-detail").querySelectorAll("button[data-rtask]").forEach((b) => b.addEventListener("click", () => loadEvReproduced(cid, b.dataset.rtask, b.dataset.ridx)));
}
function renderEvTable(t, title) {
  const h = $("#ev-table-title"); h.hidden = false; h.innerHTML = title;
  $("#ev-table").innerHTML = `<table class="mini"><thead><tr>${t.columns.map((k) => `<th>${esc(k)}</th>`).join("")}</tr></thead><tbody>
    ${t.records.map((r) => `<tr>${t.columns.map((k) => `<td>${fmtCell(r[k])}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
  h.scrollIntoView({ behavior: "smooth", block: "start" });
}
async function loadEvReproduced(cid, task, idx) {
  const t = await guarded("evrep", () => api(`research/reproduced/${encodeURIComponent(cid)}/${encodeURIComponent(task)}/${idx}`, { limit: 200 }));
  if (!t) return;
  renderEvTable(t, `${esc(String(t.table).split("/").pop())} <span class="tag">reproduced · new execution</span>
    <span class="muted small">written by run ${esc(t.run_id)} · showing ${t.shown} of ${t.rows.toLocaleString()} rows · compare with the archived table of the same name</span>`);
}
async function loadEvTable(cid, idx) {
  const t = await guarded("evtab", () => api(`research/table/${encodeURIComponent(cid)}/${idx}`, { limit: 200 }));
  if (!t) return;
  const h = $("#ev-table-title"); h.hidden = false;
  h.innerHTML = `${esc(t.label)} <span class="tag arch">archived</span> <span class="muted small">${esc(t.source)} · showing ${t.shown} of ${t.rows.toLocaleString()} rows</span>`;
  $("#ev-table").innerHTML = `<table class="mini"><thead><tr>${t.columns.map((k) => `<th>${esc(k)}</th>`).join("")}</tr></thead><tbody>
    ${t.records.map((r) => `<tr>${t.columns.map((k) => `<td>${fmtCell(r[k])}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
  h.scrollIntoView({ behavior: "smooth", block: "start" });
}

const LOADERS = { dashboard: initDashboard, comparison: initComparison, lab: initLab, backtest: initBacktest, docs: initDocs, evidence: initEvidence };

(async function main() {
  try { state.meta = await api("meta"); }
  catch (e) { $("#banner").className = "banner research"; $("#banner").textContent = `Could not load data: ${e.message}`; return; }
  renderOverview();
  const [start, sub] = (location.hash || "#overview").slice(1).split("/");
  state.evStart = sub;
  showTab(start in LOADERS ? start : "overview");
})();
