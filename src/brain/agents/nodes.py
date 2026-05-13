"""The three agents in the audit graph.

Each agent is a pure function (state) -> partial state update. All side effects
go through the tracer, the vector store, or the executor queue.
"""

from __future__ import annotations

import json
from datetime import date, datetime

from pydantic import ValidationError

from brain.agents.llm import parse_json_block, think
from brain.agents.state import AuditState, DraftedAction, LicenseFinding
from brain.config import settings
from brain.knowledge import KnowledgeStore
from brain.observability import trace_event

AUDITOR_SYSTEM = """You are the Auditor agent in a software-license audit workflow.
Your job: given a list of SaaS tools and a roster of employees with their last activity
in each tool, decide which seats look unused (no activity in 60+ days OR employee no
longer in roster). Be conservative — false positives waste the team's time.

Output a JSON array of objects: {tool, seat_email, employee_name, last_active, monthly_cost_usd, confidence (0-1), rationale}.
No prose outside the JSON. Leave `evidence` out — that field is populated by the next agent.
"""

INVESTIGATOR_SYSTEM = """You are the Investigator agent. You receive ONE candidate
unused-license finding plus structured signals and retrieved corpus chunks
(Slack messages, invoice PDFs). Decide:

  - KEEP: corpus + signals confirm the seat is unused.
  - DROP: corpus shows the seat IS being used (recent activity in Slack about this tool, etc).
  - HOLD: evidence is ambiguous; keep the finding but lower confidence.

Output exactly ONE JSON object:
  {"decision": "KEEP"|"DROP"|"HOLD", "confidence": 0.0-1.0, "evidence_chunk_indices": [int, ...], "rationale": str}

`evidence_chunk_indices` must be a list of integers referring to the numbered
chunks you actually relied on, by their `[i]` label. Do NOT invent IDs. If no
chunks were relevant, return an empty list.
"""

COMMUNICATOR_SYSTEM = """You are the Communicator agent. For each confirmed unused-license
finding, draft a short, professional cancellation email to the SaaS vendor's billing contact.
Tone: factual, no apologies, request seat removal effective end of current billing period.

Output a JSON array of {kind: "cancellation_email", target, subject, body, finding_ref}.
finding_ref must be `<tool>|<seat_email>`.
"""


def auditor_node(state: AuditState) -> AuditState:
    trace_event("agent_enter", agent="auditor")
    payload = {
        "tools_in_scope": state.get("tools_in_scope", []),
        "seats": state.get("raw_seats", []),
        "roster": state.get("raw_roster", []),
    }
    text = think(
        agent="auditor",
        system=AUDITOR_SYSTEM,
        user=f"Audit this data and return the JSON array of candidate findings.\n\n{json.dumps(payload, default=str)}",
        max_tokens=8192,
    )
    candidates: list[LicenseFinding] = []
    try:
        raw = parse_json_block(text)
        for item in raw:
            try:
                candidates.append(LicenseFinding(**item))
            except ValidationError as e:
                trace_event("error", agent="auditor", note="finding_validation_failed", err=str(e), item=item)
    except Exception as e:
        trace_event("error", agent="auditor", note="parse_failed", err=str(e))
    trace_event("agent_exit", agent="auditor", n_candidates=len(candidates))
    return {"candidates": candidates}


def _days_since(iso_date: str | None) -> int | None:
    if not iso_date:
        return None
    try:
        return (date.today() - datetime.fromisoformat(iso_date).date()).days
    except ValueError:
        return None


def _github_signal(c: LicenseFinding, gh: list[dict]) -> dict | None:
    row = next((g for g in gh if g.get("email") == c.seat_email), None)
    if not row:
        return None
    return {
        "github_login": row.get("login"),
        "last_commit": row.get("last_commit"),
        "days_since_last_commit": _days_since(row.get("last_commit")),
    }


def _investigate_one(c: LicenseFinding, store: KnowledgeStore, gh: list[dict]) -> LicenseFinding | None:
    """Run retrieval + LLM judgment for a single candidate. Returns None for DROP."""
    name_part = (c.employee_name or c.seat_email.split("@")[0].replace(".", " "))
    query = f"{name_part} {c.tool}"
    hits = store.retrieve(query, k=6)
    gh_signal = _github_signal(c, gh)

    numbered = "\n".join(f"[{i}] ({h['metadata'].get('source')}) {h['text'][:280]}" for i, h in enumerate(hits))
    user_msg = (
        f"Candidate finding:\n{c.model_dump_json(indent=2)}\n\n"
        f"GitHub signal (None if user has no GH seat):\n{json.dumps(gh_signal, default=str)}\n\n"
        f"Retrieved chunks:\n{numbered or '(no hits)'}"
    )

    text = think(agent="investigator", system=INVESTIGATOR_SYSTEM, user=user_msg, max_tokens=600)
    try:
        verdict = parse_json_block(text)
    except Exception as e:
        trace_event("error", agent="investigator", note="parse_failed", err=str(e), seat=c.seat_email)
        return c  # conservative: keep candidate as-is

    decision = (verdict.get("decision") or "HOLD").upper()
    if decision == "DROP":
        trace_event("agent_thought", agent="investigator", seat=c.seat_email, decision="DROP",
                    rationale=verdict.get("rationale"))
        return None

    valid_indices = {i for i in verdict.get("evidence_chunk_indices", []) if isinstance(i, int) and 0 <= i < len(hits)}
    evidence_ids = [hits[i]["id"] for i in valid_indices]

    confidence = float(verdict.get("confidence", c.confidence))
    confidence = max(0.0, min(1.0, confidence))

    updated = c.model_copy(update={
        "confidence": confidence,
        "evidence": evidence_ids,
        "rationale": f"{c.rationale} | investigator({decision}): {verdict.get('rationale', '')[:240]}",
    })
    trace_event(
        "agent_thought",
        agent="investigator",
        seat=c.seat_email,
        decision=decision,
        evidence=evidence_ids,
        confidence=confidence,
    )
    return updated


def investigator_node(state: AuditState) -> AuditState:
    trace_event("agent_enter", agent="investigator")
    all_candidates = state.get("candidates", [])
    gh = state.get("raw_github", [])
    store = KnowledgeStore()

    # Top-K by Auditor confidence to keep free-tier runs feasible.
    # The remainder are deferred (visible in the trace), not lost — a paid run
    # with no cap will pick them up.
    top_k = settings.investigator_top_k
    ranked = sorted(all_candidates, key=lambda c: c.confidence, reverse=True)
    candidates = ranked[:top_k] if top_k > 0 else ranked
    deferred = ranked[top_k:] if top_k > 0 else []
    if deferred:
        trace_event(
            "agent_thought", agent="investigator", phase="deferred",
            n_deferred=len(deferred),
            note=f"top_k={top_k} cap applied; lowest-confidence candidates skipped",
            deferred_refs=[f"{c.tool}|{c.seat_email}" for c in deferred],
        )

    confirmed: list[LicenseFinding] = []
    dropped = 0
    for c in candidates:
        result = _investigate_one(c, store, gh)
        if result is None:
            dropped += 1
        else:
            confirmed.append(result)

    trace_event(
        "agent_exit", agent="investigator",
        n_input_total=len(all_candidates), n_investigated=len(candidates),
        n_confirmed=len(confirmed), n_dropped=dropped, n_deferred=len(deferred),
    )
    return {
        "findings": confirmed,
        "notes": [
            f"investigator: {len(confirmed)} confirmed / {dropped} dropped / "
            f"{len(deferred)} deferred from {len(all_candidates)} candidates (top_k={top_k})"
        ],
    }


def communicator_node(state: AuditState) -> AuditState:
    trace_event("agent_enter", agent="communicator")
    findings = state.get("findings", [])
    if not findings:
        trace_event("agent_exit", agent="communicator", n_drafts=0)
        return {"drafts": []}
    text = think(
        agent="communicator",
        system=COMMUNICATOR_SYSTEM,
        user=json.dumps([f.model_dump() for f in findings], default=str),
        max_tokens=8192,
    )
    drafts: list[DraftedAction] = []
    try:
        raw = parse_json_block(text)
        for item in raw:
            try:
                drafts.append(DraftedAction(**item))
            except ValidationError as e:
                trace_event("error", agent="communicator", note="draft_validation_failed", err=str(e))
    except Exception as e:
        trace_event("error", agent="communicator", note="parse_failed", err=str(e))
    trace_event("agent_exit", agent="communicator", n_drafts=len(drafts))
    return {"drafts": drafts}
