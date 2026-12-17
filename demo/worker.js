// BeyondVIX online demo: runs the BeyondVIX FastAPI app (synthetic mode) on Pyodide in a Web Worker.
import { loadPyodide } from "../pyodide/pyodide.mjs";

const BASE = new URL("../", import.meta.url).href;
const say = (text) => postMessage({ type: "status", text });
let call = null;

async function boot() {
  const manifest = await (await fetch(BASE + "engine/manifest.json")).json();
  say("loading the Python runtime…");
  const py = await loadPyodide({ indexURL: BASE + "pyodide/" });
  say("loading NumPy, SciPy, pandas and FastAPI…");
  await py.loadPackage(manifest.packages, { messageCallback: () => {} });
  await py.loadPackage(BASE + "engine/" + manifest.wheel, { messageCallback: () => {} });
  py.FS.mkdirTree("/home/pyodide/demo");
  py.FS.writeFile("/home/pyodide/demo/bvx_demo_engine.py", await (await fetch(BASE + "demo/engine.py")).text());
  say("generating the synthetic world…");
  await py.runPythonAsync(`
import sys
sys.path.insert(0, "/home/pyodide/demo")
import bvx_demo_engine as _engine
_engine.get_app()

async def _bvx_call(method, url, body):
    status, ctype, cdisp, data = await _engine.handle(method, url, body.encode())
    return [status, ctype, cdisp, data]
`);
  call = py.globals.get("_bvx_call");
  postMessage({ type: "ready", python: py.runPython("import sys; sys.version.split()[0]") });
}

const booted = boot().catch((e) => { postMessage({ type: "failed", error: String(e && e.message || e) }); throw e; });

onmessage = async (e) => {
  const m = e.data;
  if (m.type !== "request") return;
  try {
    await booted;
    const res = await call(m.method, m.url, m.body);
    const [status, ctype, cdisp, data] = res.toJs();
    res.destroy();
    const body = data.slice().buffer; // copy out of the WebAssembly heap before transferring
    postMessage({ type: "response", id: m.id, ok: true, status, ctype, cdisp, body }, [body]);
  } catch (err) {
    postMessage({ type: "response", id: m.id, ok: false, error: String(err && err.message || err) });
  }
};
