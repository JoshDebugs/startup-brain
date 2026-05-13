"""Trace-replay UI.

A single-file FastAPI app + embedded HTML/CSS/JS. No build step, no framework.
Two endpoints serve metadata + raw JSONL; the page renders the rest client-side.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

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


def _run_metadata(path: Path) -> dict:
    """Pull a summary of a run from its JSONL without loading the whole thing into memory."""
    workflow = "unknown"
    status = "incomplete"
    started_at: float | None = None
    ended_at: float | None = None
    agent_counts: Counter[str] = Counter()
    kind_counts: Counter[str] = Counter()
    n_events = 0
    auditor_candidates = None
    investigator_confirmed = None
    investigator_deferred = None
    communicator_drafts = None
    model: str | None = None
    try:
        with path.open() as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue
                n_events += 1
                kind = ev.get("kind", "")
                kind_counts[kind] += 1
                agent = ev.get("agent")
                if agent:
                    agent_counts[agent] += 1
                if kind == "run_start":
                    workflow = ev.get("workflow") or workflow
                    started_at = ev.get("ts") or started_at
                elif kind == "run_end":
                    status = ev.get("status") or status
                    ended_at = ev.get("ts") or ended_at
                elif kind == "agent_exit":
                    if agent == "auditor":
                        auditor_candidates = ev.get("n_candidates", auditor_candidates)
                    elif agent == "investigator":
                        investigator_confirmed = ev.get("n_confirmed", investigator_confirmed)
                        investigator_deferred = ev.get("n_deferred", investigator_deferred)
                    elif agent == "communicator":
                        communicator_drafts = ev.get("n_drafts", communicator_drafts)
                elif kind == "agent_thought" and ev.get("phase") == "completion" and not model:
                    model = ev.get("model")
    except FileNotFoundError:
        return {}
    duration = (ended_at - started_at) if (ended_at and started_at) else None
    return {
        "id": path.stem,
        "workflow": workflow,
        "status": status,
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_s": round(duration, 2) if duration else None,
        "n_events": n_events,
        "agents": dict(agent_counts),
        "kinds": dict(kind_counts),
        "pipeline": {
            "auditor_candidates": auditor_candidates,
            "investigator_confirmed": investigator_confirmed,
            "investigator_deferred": investigator_deferred,
            "communicator_drafts": communicator_drafts,
        },
        "model": model,
    }


INDEX_HTML = r"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Startup Brain — Trace Replay</title>
<style>
  :root {
    --bg: #0b0d12;
    --panel: #11141b;
    --panel-2: #161a23;
    --border: #1f2533;
    --text: #e6e9ef;
    --muted: #8b94a7;
    --accent: #818cf8;
    --accent-2: #a78bfa;
    --ok: #34d399;
    --warn: #fbbf24;
    --err: #f87171;
    --info: #38bdf8;
    --teal: #2dd4bf;
    --pink: #f472b6;
  }
  *, *::before, *::after { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body {
    font: 14px/1.55 ui-sans-serif, system-ui, -apple-system, "Segoe UI", Inter, sans-serif;
    color: var(--text);
    background: radial-gradient(1200px 600px at 20% -10%, rgba(129,140,248,0.10), transparent 60%),
                radial-gradient(900px 500px at 110% 10%, rgba(45,212,191,0.08), transparent 60%),
                var(--bg);
    min-height: 100vh;
  }
  .wrap { max-width: 1240px; margin: 0 auto; padding: 32px 24px 96px; }
  a { color: var(--accent); text-decoration: none; }
  a:hover { text-decoration: underline; }
  code, .mono { font-family: ui-monospace, SFMono-Regular, "JetBrains Mono", Menlo, monospace; }

  .header { display: flex; align-items: flex-start; justify-content: space-between; gap: 24px; margin-bottom: 8px; flex-wrap: wrap; }
  .brand { display: flex; align-items: center; gap: 14px; }
  .logo {
    width: 44px; height: 44px; border-radius: 11px;
    background: linear-gradient(135deg, var(--accent), var(--accent-2));
    display: grid; place-items: center; font-size: 22px;
    box-shadow: 0 8px 24px -8px rgba(129,140,248,.6);
  }
  h1 { font-size: 22px; margin: 0; letter-spacing: -.01em; }
  .sub { color: var(--muted); margin: 4px 0 0; font-size: 13px; }
  .nav { display: flex; gap: 16px; font-size: 13px; color: var(--muted); }

  .banner {
    margin: 20px 0 28px; padding: 14px 18px;
    background: linear-gradient(180deg, rgba(251,191,36,.10), rgba(251,191,36,.04));
    border: 1px solid rgba(251,191,36,.30); border-radius: 12px;
    color: #fde68a; font-size: 13px;
  }
  .banner strong { color: #fcd34d; }
  .banner code { background: rgba(252,211,77,.10); padding: 1px 6px; border-radius: 4px; font-size: 12.5px; }
  .banner a { color: #fcd34d; text-decoration: underline; }

  .layout { display: grid; grid-template-columns: 320px 1fr; gap: 24px; margin-top: 24px; }
  @media (max-width: 900px) { .layout { grid-template-columns: 1fr; } }

  .panel { background: var(--panel); border: 1px solid var(--border); border-radius: 14px; overflow: hidden; }
  .panel-header { padding: 14px 18px; border-bottom: 1px solid var(--border); font-weight: 600; font-size: 13px; letter-spacing: .02em; text-transform: uppercase; color: var(--muted); }

  .runs { padding: 8px; }
  .run-card { display: block; padding: 12px 14px; border-radius: 10px; cursor: pointer; transition: background .15s; border: 1px solid transparent; }
  .run-card:hover { background: var(--panel-2); }
  .run-card.active { background: var(--panel-2); border-color: rgba(129,140,248,.35); }
  .run-card .id { font-family: ui-monospace, monospace; font-size: 12px; color: var(--text); margin-bottom: 4px; word-break: break-all; }
  .run-card .meta { display: flex; gap: 8px; flex-wrap: wrap; font-size: 11px; color: var(--muted); margin-top: 6px; }
  .pill { display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 500; }
  .pill.ok { background: rgba(52,211,153,.12); color: var(--ok); }
  .pill.error, .pill.incomplete { background: rgba(248,113,113,.12); color: var(--err); }
  .pill.muted { background: var(--panel-2); color: var(--muted); border: 1px solid var(--border); }

  .detail { display: flex; flex-direction: column; gap: 18px; min-width: 0; }
  .placeholder { padding: 56px 32px; text-align: center; color: var(--muted); border: 1px dashed var(--border); border-radius: 14px; }

  .summary { padding: 22px; }
  .summary-top { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 18px; flex-wrap: wrap; }
  .summary-id { font-family: ui-monospace, monospace; font-size: 13px; color: var(--muted); }
  .summary-title { font-size: 16px; font-weight: 600; letter-spacing: -.01em; }
  .stat-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(110px, 1fr)); gap: 12px; margin: 14px 0 0; }
  .stat { background: var(--panel-2); border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; }
  .stat .label { color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: .04em; }
  .stat .value { font-size: 20px; font-weight: 600; margin-top: 2px; font-family: ui-monospace, monospace; }

  .pipeline { padding: 22px; }
  .pipeline-flow { display: grid; grid-template-columns: 1fr auto 1fr auto 1fr; gap: 10px; align-items: stretch; }
  @media (max-width: 760px) { .pipeline-flow { grid-template-columns: 1fr; } .arrow { display: none; } }
  .node { background: var(--panel-2); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; display: flex; flex-direction: column; gap: 4px; }
  .node .agent { font-size: 11px; text-transform: uppercase; letter-spacing: .06em; color: var(--muted); }
  .node .name { font-size: 16px; font-weight: 600; letter-spacing: -.01em; }
  .node .count { font-family: ui-monospace, monospace; font-size: 13px; color: var(--text); margin-top: 4px; }
  .node .count .muted { color: var(--muted); }
  .node.auditor { border-color: rgba(56,189,248,.35); }
  .node.investigator { border-color: rgba(167,139,250,.35); }
  .node.communicator { border-color: rgba(45,212,191,.35); }
  .arrow { display: grid; place-items: center; color: var(--muted); font-size: 18px; }
  .arrow-label { font-size: 11px; color: var(--muted); margin-top: 4px; text-align: center; font-family: ui-monospace, monospace; }

  .events { padding: 18px 22px 24px; }
  .filters { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; }
  .chip { display: inline-flex; align-items: center; gap: 6px; padding: 5px 11px; border-radius: 999px; border: 1px solid var(--border); background: transparent; color: var(--muted); cursor: pointer; font-size: 12px; transition: all .15s; }
  .chip:hover { color: var(--text); border-color: rgba(129,140,248,.4); }
  .chip.active { background: rgba(129,140,248,.15); border-color: rgba(129,140,248,.5); color: var(--text); }
  .chip .dot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }

  .event { padding: 12px 14px; border: 1px solid var(--border); border-radius: 10px; margin-bottom: 8px; background: var(--panel-2); }
  .event-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; cursor: pointer; user-select: none; }
  .event-head .kind { font-family: ui-monospace, monospace; font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 5px; }
  .event-head .name { color: var(--text); font-weight: 500; font-size: 13px; }
  .event-head .phase { color: var(--muted); font-size: 12px; font-family: ui-monospace, monospace; }
  .event-head .ts { color: var(--muted); font-size: 11px; margin-left: auto; font-family: ui-monospace, monospace; }
  .event-head .toggle { color: var(--muted); font-size: 11px; transition: transform .15s; }
  .event.open .event-head .toggle { transform: rotate(90deg); }

  /* color-coded event kinds */
  .k-agent_thought { background: rgba(129,140,248,.15); color: #c7d2fe; }
  .k-agent_enter, .k-agent_exit { background: rgba(167,139,250,.15); color: #ddd6fe; }
  .k-retrieval { background: rgba(45,212,191,.15); color: #99f6e4; }
  .k-tool_call, .k-tool_result { background: rgba(251,191,36,.15); color: #fde68a; }
  .k-hitl_request, .k-hitl_decision { background: rgba(244,114,182,.15); color: #fbcfe8; }
  .k-executor_action { background: rgba(56,189,248,.15); color: #bae6fd; }
  .k-error { background: rgba(248,113,113,.18); color: #fecaca; }
  .k-run_start, .k-run_end { background: var(--border); color: var(--muted); }

  .event-body { margin-top: 10px; display: none; }
  .event.open .event-body { display: block; }
  .event-body pre { margin: 0; padding: 12px 14px; background: var(--bg); border: 1px solid var(--border); border-radius: 8px; overflow: auto; font-size: 11.5px; line-height: 1.55; white-space: pre-wrap; word-break: break-word; }
  .event-body .field-row { display: flex; gap: 8px; padding: 4px 0; border-bottom: 1px dashed var(--border); font-size: 12px; }
  .event-body .field-row:last-child { border-bottom: none; }
  .event-body .field-key { color: var(--muted); min-width: 110px; font-family: ui-monospace, monospace; }
  .event-body .field-val { color: var(--text); font-family: ui-monospace, monospace; word-break: break-word; flex: 1; }

  .footer { margin-top: 28px; color: var(--muted); font-size: 12px; text-align: center; }
</style>
</head>
<body>
<div class="wrap">

  <div class="header">
    <div class="brand">
      <div class="logo">🧠</div>
      <div>
        <h1>Startup Brain — trace replay</h1>
        <p class="sub">Every agent thought, retrieval, and HITL decision, structured and replayable.</p>
      </div>
    </div>
    <div class="nav">
      <a href="__REPO_URL__">repo</a>
      <a href="__CASE_STUDY_URL__">case study</a>
      <a href="__REPO_URL__/blob/main/docs/architecture.md">architecture</a>
    </div>
  </div>

  __BANNER__

  <div class="layout">
    <aside class="panel">
      <div class="panel-header">Runs</div>
      <div class="runs" id="runs"></div>
    </aside>

    <main class="detail" id="detail">
      <div class="placeholder">Select a run from the list to replay the agent pipeline.</div>
    </main>
  </div>

  <div class="footer">
    Single-page UI · No build step · Source in <code>src/brain/ui/server.py</code>
  </div>
</div>

<script>
const KINDS = ['agent_thought','agent_enter','agent_exit','retrieval','tool_call','tool_result','hitl_request','hitl_decision','executor_action','error','run_start','run_end'];

function fmtTs(ts) {
  if (!ts) return '';
  const d = new Date(ts * 1000);
  return d.toLocaleString();
}
function fmtRel(ts, start) {
  if (!ts || !start) return '';
  const dt = ts - start;
  if (dt < 1) return `+${(dt*1000).toFixed(0)}ms`;
  return `+${dt.toFixed(1)}s`;
}
function fmtDuration(s) {
  if (s == null) return '—';
  if (s < 1) return `${(s*1000).toFixed(0)}ms`;
  if (s < 60) return `${s.toFixed(2)}s`;
  return `${Math.floor(s/60)}m ${(s%60).toFixed(0)}s`;
}
function el(tag, attrs={}, ...children) {
  const e = document.createElement(tag);
  for (const [k,v] of Object.entries(attrs)) {
    if (k === 'class') e.className = v;
    else if (k === 'onClick') e.addEventListener('click', v);
    else if (k === 'html') e.innerHTML = v;
    else e.setAttribute(k, v);
  }
  for (const c of children) {
    if (c == null) continue;
    e.append(c instanceof Node ? c : document.createTextNode(c));
  }
  return e;
}

let activeRunId = null;
let runCache = {};        // id -> raw events
let filterState = { agent: 'all', kind: 'all' };

async function loadRuns() {
  const r = await fetch('/runs');
  const runs = await r.json();
  const list = document.getElementById('runs');
  list.innerHTML = '';
  if (!runs.length) {
    list.append(el('div', { class: 'placeholder' }, 'No runs found.'));
    return;
  }
  for (const meta of runs) {
    const card = el('div', { class: 'run-card', 'data-id': meta.id, onClick: () => selectRun(meta.id) });
    card.append(el('div', { class: 'id' }, meta.id));
    const meta_row = el('div', { class: 'meta' });
    const statusClass = meta.status === 'ok' ? 'ok' : meta.status === 'incomplete' ? 'incomplete' : 'error';
    meta_row.append(el('span', { class: `pill ${statusClass}` }, meta.status));
    if (meta.workflow && meta.workflow !== 'unknown') meta_row.append(el('span', { class: 'pill muted' }, meta.workflow));
    if (meta.n_events != null) meta_row.append(el('span', { class: 'pill muted' }, `${meta.n_events} ev`));
    if (meta.duration_s != null) meta_row.append(el('span', { class: 'pill muted' }, fmtDuration(meta.duration_s)));
    card.append(meta_row);
    list.append(card);
  }
}

async function selectRun(id) {
  activeRunId = id;
  document.querySelectorAll('.run-card').forEach(c => c.classList.toggle('active', c.dataset.id === id));
  if (!runCache[id]) {
    const r = await fetch('/runs/' + encodeURIComponent(id));
    const text = await r.text();
    runCache[id] = text.trim().split('\n').filter(Boolean).map(JSON.parse);
  }
  renderDetail(id);
}

function summarize(events) {
  const summary = { workflow: 'unknown', status: 'incomplete', started_at: null, ended_at: null, model: null,
                    auditor_candidates: null, investigator_confirmed: null, investigator_deferred: null, communicator_drafts: null,
                    n_errors: 0, n_retries: 0, n_retrievals: 0 };
  for (const ev of events) {
    if (ev.kind === 'run_start') { summary.workflow = ev.workflow || summary.workflow; summary.started_at = ev.ts; }
    if (ev.kind === 'run_end') { summary.status = ev.status || summary.status; summary.ended_at = ev.ts; }
    if (ev.kind === 'agent_exit' && ev.agent === 'auditor' && ev.n_candidates != null) summary.auditor_candidates = ev.n_candidates;
    if (ev.kind === 'agent_exit' && ev.agent === 'investigator') {
      if (ev.n_confirmed != null) summary.investigator_confirmed = ev.n_confirmed;
      if (ev.n_deferred != null) summary.investigator_deferred = ev.n_deferred;
    }
    if (ev.kind === 'agent_exit' && ev.agent === 'communicator' && ev.n_drafts != null) summary.communicator_drafts = ev.n_drafts;
    if (ev.kind === 'error') summary.n_errors++;
    if (ev.kind === 'agent_thought' && ev.phase === 'retry') summary.n_retries++;
    if (ev.kind === 'agent_thought' && ev.phase === 'completion' && !summary.model) summary.model = ev.model;
    if (ev.kind === 'retrieval' && !ev.phase) summary.n_retrievals++;
  }
  summary.duration_s = (summary.started_at && summary.ended_at) ? summary.ended_at - summary.started_at : null;
  return summary;
}

function renderDetail(id) {
  const detail = document.getElementById('detail');
  detail.innerHTML = '';
  const events = runCache[id];
  const s = summarize(events);

  // Summary card
  const summary = el('section', { class: 'panel summary' });
  const top = el('div', { class: 'summary-top' });
  top.append(el('div', {},
    el('div', { class: 'summary-id' }, id),
    el('div', { class: 'summary-title' }, s.workflow)
  ));
  const statusClass = s.status === 'ok' ? 'ok' : s.status === 'incomplete' ? 'incomplete' : 'error';
  top.append(el('span', { class: `pill ${statusClass}` }, s.status));
  summary.append(top);

  const stats = el('div', { class: 'stat-row' });
  stats.append(statCard('Events', events.length));
  stats.append(statCard('Duration', fmtDuration(s.duration_s)));
  stats.append(statCard('Errors', s.n_errors));
  stats.append(statCard('Retries', s.n_retries));
  stats.append(statCard('Retrievals', s.n_retrievals));
  if (s.model) stats.append(statCard('Model', s.model.split('/').pop(), true));
  summary.append(stats);

  detail.append(summary);

  // Pipeline visualization
  const pipe = el('section', { class: 'panel pipeline' });
  pipe.append(el('div', { class: 'panel-header' }, 'Agent pipeline'));
  const flow = el('div', { class: 'pipeline-flow', style: 'padding-top:14px' });

  flow.append(pipelineNode('auditor', 'Auditor', 'heuristic candidates',
    s.auditor_candidates != null ? `${s.auditor_candidates} candidates` : '—'));
  flow.append(arrowCell(s.auditor_candidates != null ? `${s.auditor_candidates} →` : ''));
  const invCount = s.investigator_confirmed != null
    ? `${s.investigator_confirmed} confirmed${s.investigator_deferred ? ` · ${s.investigator_deferred} deferred` : ''}`
    : '—';
  flow.append(pipelineNode('investigator', 'Investigator', 'retrieval-grounded', invCount));
  flow.append(arrowCell(s.investigator_confirmed != null ? `${s.investigator_confirmed} →` : ''));
  flow.append(pipelineNode('communicator', 'Communicator', 'drafts + HITL gate',
    s.communicator_drafts != null ? `${s.communicator_drafts} drafts` : '—'));

  pipe.append(flow);
  detail.append(pipe);

  // Filters + events
  const ev = el('section', { class: 'panel events' });
  ev.append(el('div', { class: 'panel-header' }, 'Event timeline'));
  const filters = el('div', { class: 'filters', style: 'margin-top:14px' });

  // agent filter
  const agentsSeen = Array.from(new Set(events.map(e => e.agent).filter(Boolean)));
  filters.append(chip('all', filterState.agent === 'all', () => { filterState.agent = 'all'; renderDetail(id); }));
  agentsSeen.forEach(a => filters.append(chip(a, filterState.agent === a, () => { filterState.agent = a; renderDetail(id); })));
  filters.append(el('span', { class: 'mono', style: 'color:var(--border);margin:0 6px;align-self:center' }, '·'));
  // kind filter
  const kindsSeen = Array.from(new Set(events.map(e => e.kind).filter(Boolean)));
  filters.append(chip('all kinds', filterState.kind === 'all', () => { filterState.kind = 'all'; renderDetail(id); }));
  kindsSeen.forEach(k => filters.append(chip(k, filterState.kind === k, () => { filterState.kind = k; renderDetail(id); })));

  ev.append(filters);

  const list = el('div', {});
  const filtered = events.filter(e =>
    (filterState.agent === 'all' || e.agent === filterState.agent) &&
    (filterState.kind === 'all' || e.kind === filterState.kind)
  );
  if (!filtered.length) list.append(el('div', { class: 'placeholder', style: 'margin-top:8px' }, 'No events match the current filter.'));
  filtered.forEach(e => list.append(eventCard(e, s.started_at)));
  ev.append(list);
  detail.append(ev);
}

function statCard(label, value, mono=false) {
  const c = el('div', { class: 'stat' });
  c.append(el('div', { class: 'label' }, label));
  const v = el('div', { class: 'value' }, value == null ? '—' : value);
  if (mono) v.style.fontSize = '13px';
  c.append(v);
  return c;
}
function pipelineNode(cls, name, sub, count) {
  const n = el('div', { class: `node ${cls}` });
  n.append(el('div', { class: 'agent' }, sub));
  n.append(el('div', { class: 'name' }, name));
  n.append(el('div', { class: 'count' }, count));
  return n;
}
function arrowCell(label) {
  const c = el('div', { class: 'arrow' });
  c.append(el('div', {}, '→'));
  if (label) c.append(el('div', { class: 'arrow-label' }, label));
  return c;
}
function chip(label, active, onClick) {
  return el('button', { class: 'chip' + (active ? ' active' : ''), onClick }, label);
}
function eventCard(ev, startTs) {
  const wrap = el('div', { class: 'event' });
  const head = el('div', { class: 'event-head', onClick: () => wrap.classList.toggle('open') });
  head.append(el('span', { class: 'kind k-' + ev.kind }, ev.kind));
  const name = ev.name || ev.agent || ev.workflow || '';
  if (name) head.append(el('span', { class: 'name' }, name));
  if (ev.phase) head.append(el('span', { class: 'phase' }, ev.phase));
  head.append(el('span', { class: 'ts' }, fmtRel(ev.ts, startTs)));
  head.append(el('span', { class: 'toggle' }, '▸'));
  wrap.append(head);

  const body = el('div', { class: 'event-body' });
  // Pretty key-value display for shallow fields
  const skipKeys = new Set(['kind','ts','run_id','agent','phase','name','workflow']);
  const shallowFields = [];
  let bigPayload = null;
  for (const [k,v] of Object.entries(ev)) {
    if (skipKeys.has(k)) continue;
    if (typeof v === 'string' && v.length > 200) { bigPayload = bigPayload || {}; bigPayload[k] = v; continue; }
    if (Array.isArray(v) && v.length > 6) { bigPayload = bigPayload || {}; bigPayload[k] = v; continue; }
    if (typeof v === 'object' && v !== null) { bigPayload = bigPayload || {}; bigPayload[k] = v; continue; }
    shallowFields.push([k, v]);
  }
  shallowFields.forEach(([k,v]) => {
    const row = el('div', { class: 'field-row' });
    row.append(el('span', { class: 'field-key' }, k));
    row.append(el('span', { class: 'field-val' }, typeof v === 'string' ? v : JSON.stringify(v)));
    body.append(row);
  });
  if (bigPayload) body.append(el('pre', {}, JSON.stringify(bigPayload, null, 2)));
  wrap.append(body);
  return wrap;
}

loadRuns();
</script>
</body></html>
"""


DEMO_BANNER_HTML = f"""<div class="banner">
<strong>Demo mode.</strong> These traces are baked into the deployed image. Clone
<a href="{REPO_URL}">the repo</a>
and add your OpenRouter key to <code>.env</code> to run audits live. See the
<a href="{CASE_STUDY_URL}">case study</a> for methodology and numbers.
</div>"""


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    banner = DEMO_BANNER_HTML if DEMO_MODE else ""
    return (
        INDEX_HTML
        .replace("__REPO_URL__", REPO_URL)
        .replace("__CASE_STUDY_URL__", CASE_STUDY_URL)
        .replace("__BANNER__", banner)
    )


@app.get("/healthz", response_class=PlainTextResponse)
def healthz() -> str:
    return "ok"


@app.get("/runs")
def list_runs() -> JSONResponse:
    files = sorted(settings.trace_dir.glob("*.jsonl"))
    return JSONResponse([_run_metadata(f) for f in files])


@app.get("/runs/{run_id}", response_class=PlainTextResponse)
def get_run(run_id: str) -> str:
    if "/" in run_id or ".." in run_id:
        raise HTTPException(400, "invalid run id")
    path = settings.trace_dir / f"{run_id}.jsonl"
    if not path.exists():
        raise HTTPException(404, "run not found")
    return path.read_text()
