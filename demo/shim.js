// BeyondVIX online demo: answers the interface's /api/ requests without a server.
// A precomputed response (built with the same FastAPI app) is used when one exists for the exact request.
// Otherwise the request runs through the real app in a Pyodide Web Worker (demo/worker.js).
// The interface itself (static/app.js) is unmodified.
(function () {
  "use strict";
  window.BVX_DEMO = true;  // lets the interface describe the demo's network behavior correctly
  const BASE = new URL(".", document.currentScript.src).href.replace(/demo\/$/, "");
  const nativeFetch = window.fetch.bind(window);
  let index = null, worker = null, ready = null, seq = 0;
  const pending = new Map();

  // ---------------------------------------------------------- canonical request key (mirrors build.py)
  const num = (x) => String(x);
  function canon(v) {
    if (v === null || typeof v === "string" || typeof v === "boolean") return v;
    if (typeof v === "number") return num(v);
    if (Array.isArray(v)) return v.map(canon);
    return Object.keys(v).sort().map((k) => [k, canon(v[k])]);
  }
  function requestKey(method, url, bodyText) {
    const pairs = [...url.searchParams.entries()].map(([k, v]) => [k, v]);
    pairs.sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0)); // stable sort by name
    let body = null;
    if (bodyText) { try { body = canon(JSON.parse(bodyText)); } catch { return null; } }
    return JSON.stringify([method, url.pathname, pairs, body]);
  }

  // ---------------------------------------------------------- engine status in the demo bar
  function status(state, text) {
    const el = document.getElementById("demo-engine");
    if (el) { el.dataset.state = state; el.textContent = text; }
    else document.addEventListener("DOMContentLoaded", () => status(state, text), { once: true });
  }

  // ---------------------------------------------------------- Pyodide worker
  function startEngine() {
    if (ready) return ready;
    status("loading", "Loading the calculation engine (about 38 MB; later visits usually use the browser cache)…");
    worker = new Worker(BASE + "demo/worker.js", { type: "module" });
    ready = new Promise((resolve, reject) => {
      worker.onmessage = (e) => {
        const m = e.data;
        if (m.type === "status") status("loading", "Engine: " + m.text);
        else if (m.type === "ready") { status("ready", `Engine ready · Python ${m.python}`); resolve(); }
        else if (m.type === "failed") {
          status("failed", "Engine unavailable in this browser; precomputed views still work");
          reject(new Error("The in-browser computation engine could not start: " + m.error));
        } else if (m.type === "response") {
          const p = pending.get(m.id); pending.delete(m.id);
          if (m.ok) p.resolve(m); else p.reject(new Error(m.error));
        }
      };
      worker.onerror = (e) => {
        status("failed", "Engine unavailable in this browser; precomputed views still work");
        reject(new Error("The in-browser computation engine could not start: " + (e.message || "worker error")));
      };
    });
    ready.catch(() => {});
    return ready;
  }
  async function viaEngine(method, url, bodyText) {
    await startEngine();
    const id = ++seq;
    const m = await new Promise((resolve, reject) => {
      pending.set(id, { resolve, reject });
      worker.postMessage({ type: "request", id, method, url: url.pathname + url.search, body: bodyText || "" });
    });
    const headers = { "Content-Type": m.ctype || "application/json" };
    if (m.cdisp) headers["Content-Disposition"] = m.cdisp;
    return new Response(m.body, { status: m.status, headers });
  }

  // ---------------------------------------------------------- precomputed responses
  async function loadIndex() {
    if (!index) index = nativeFetch(BASE + "precomputed/index.json").then((r) => r.json()).catch(() => ({}));
    return index;
  }
  async function viaPrecomputed(key) {
    if (!key) return null;
    const hit = (await loadIndex())[key];
    if (!hit) return null;
    const r = await nativeFetch(BASE + "precomputed/" + hit.file);
    if (!r.ok) return null;
    return new Response(await r.arrayBuffer(), { status: hit.status, headers: { "Content-Type": hit.type } });
  }

  // ---------------------------------------------------------- fetch interception
  window.fetch = async function (input, init = {}) {
    const url = new URL(typeof input === "string" ? input : input.url, location.href);
    if (url.origin !== location.origin || !url.pathname.startsWith("/api/")) return nativeFetch(input, init);
    const method = (init.method || "GET").toUpperCase();
    const bodyText = typeof init.body === "string" ? init.body : "";
    const pre = await viaPrecomputed(requestKey(method, url, bodyText));
    return pre || viaEngine(method, url, bodyText);
  };

  // ---------------------------------------------------------- CSV export (the app navigates to /api/export.csv)
  document.addEventListener("click", async (e) => {
    const btn = e.target.closest && e.target.closest("#d-export");
    if (!btn) return;
    e.preventDefault(); e.stopImmediatePropagation();
    const q = new URLSearchParams();
    const v = (id) => document.getElementById(id).value;
    q.append("period", v("d-period")); q.append("market", v("d-market"));
    document.querySelectorAll("#d-models input:checked").forEach((x) => q.append("models", x.value));
    if (v("d-start")) q.append("start", v("d-start"));
    if (v("d-end")) q.append("end", v("d-end"));
    btn.disabled = true;
    try {
      const r = await viaEngine("GET", new URL("/api/export.csv?" + q, location.origin), "");
      if (!r.ok) throw new Error((await r.json()).detail || r.statusText);
      const name = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") || "")?.[1] || "beyondvix_export.csv";
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await r.blob()); a.download = name; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    } catch (err) {
      const t = document.getElementById("toast");
      if (t) { t.textContent = "Export failed: " + err.message; t.hidden = false; setTimeout(() => (t.hidden = true), 6000); }
    } finally { btn.disabled = false; }
  }, true);

  // Start the engine in the background once the page has settled, so interactive controls respond quickly.
  window.addEventListener("load", () => setTimeout(startEngine, 1500));
})();
