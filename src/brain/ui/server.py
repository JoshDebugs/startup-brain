"""Minimal trace-replay UI.

`GET /` lists past runs and renders the timeline of any selected one.
`GET /runs/{id}` returns the JSONL trace.
`GET /healthz` for the platform health check.

A tiny embedded HTML page is intentionally one file so a reviewer can
read the whole UI source in 30 seconds.
"""

from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse

from brain.config import settings

app = FastAPI(title="Startup Brain — Trace Replay")

DEMO_MODE = os.environ.get("BRAIN_DEMO_MODE", "").lower() in ("1", "true", "yes")
REPO_URL = os.environ.get("BRAIN_REPO_URL", "https://huggingface.co/spaces/feelingjosh/startup-brain")
CASE_STUDY_URL = os.environ.get(
    "BRAIN_CASE_STUDY_URL",
    "https://huggingface.co/spaces/feelingjosh/startup-brain/blob/main/docs/case_study.md",
)
DEMO_BANNER_HTML = f"""<div style="background:#fef3c7;border-left:4px solid #f59e0b;padding:12px 16px;margin:0 0 16px;border-radius:6px">
<strong>Demo mode.</strong> These are curated traces baked into the deployed image. Clone
<a href="{REPO_URL}" style="color:#1d4ed8;text-decoration:underline">the repo</a>
and add your OpenRouter key to <code>.env</code> to run audits live. See
<a href="{CASE_STUDY_URL}" style="color:#1d4ed8;text-decoration:underline">docs/case_study.md</a>
for methodology and numbers.
</div>"""


INDEX_HTML_TEMPLATE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Startup Brain Traces</title>
<style>
 body{font:14px/1.5 system-ui,sans-serif;margin:24px;max-width:1100px;color:#222}
 h1{margin:0 0 4px}
 .sub{color:#6b7280;margin:0 0 16px}
 ul{padding-left:18px}
 a{color:#1d4ed8;text-decoration:none}
 a:hover{text-decoration:underline}
 .kind{display:inline-block;min-width:120px;color:#6b7280;font-family:ui-monospace,monospace;font-size:12px}
 pre{background:#f6f6f7;padding:10px;border-radius:6px;overflow:auto;white-space:pre-wrap;font-size:12px;margin:4px 0 0}
 .event{border-bottom:1px solid #eee;padding:8px 0}
 .event small{color:#9ca3af}
 .layout{display:grid;grid-template-columns:280px 1fr;gap:24px}
 .runs li{margin:4px 0}
</style></head><body>
__BANNER__
<h1>Startup Brain — trace replay</h1>
<p class="sub">Every agent thought, retrieval, and HITL decision, structured and replayable.</p>
<div class="layout">
  <div><h3>Runs</h3><ul id="runs" class="runs"></ul></div>
  <div id="detail"><p class="sub">Select a run on the left.</p></div>
</div>
<script>
async function load(){
  const r = await fetch('/runs');
  const runs = await r.json();
  document.getElementById('runs').innerHTML = runs.map(r =>
    `<li><a href="#" data-id="${r}">${r}</a></li>`).join('');
  document.querySelectorAll('#runs a').forEach(a => a.onclick = async (e) => {
    e.preventDefault();
    const id = a.dataset.id;
    const res = await fetch('/runs/' + encodeURIComponent(id));
    const text = await res.text();
    const events = text.trim().split('\\n').map(JSON.parse);
    document.getElementById('detail').innerHTML = '<h2>' + id + '</h2>' +
      events.map(ev => {
        const heading = (ev.name || ev.agent || ev.workflow || '');
        return `<div class="event"><span class="kind">${ev.kind}</span>
          <code>${heading}</code> <small>${(ev.phase||'')}</small>
          <pre>${escapeHtml(JSON.stringify(ev, null, 2))}</pre></div>`;
      }).join('');
  });
}
function escapeHtml(s){return s.replace(/[&<>]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]));}
load();
</script></body></html>"""


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    banner = DEMO_BANNER_HTML if DEMO_MODE else ""
    return INDEX_HTML_TEMPLATE.replace("__BANNER__", banner)


@app.get("/healthz", response_class=PlainTextResponse)
def healthz() -> str:
    return "ok"


@app.get("/runs")
def list_runs() -> JSONResponse:
    files = sorted(settings.trace_dir.glob("*.jsonl"))
    return JSONResponse([f.stem for f in files])


@app.get("/runs/{run_id}", response_class=PlainTextResponse)
def get_run(run_id: str) -> str:
    if "/" in run_id or ".." in run_id:
        raise HTTPException(400, "invalid run id")
    path = settings.trace_dir / f"{run_id}.jsonl"
    if not path.exists():
        raise HTTPException(404, "run not found")
    return path.read_text()
