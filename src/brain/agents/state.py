"""Typed agent state. LangGraph nodes take this in and return a partial update."""

from __future__ import annotations

from typing import Annotated, TypedDict

from pydantic import BaseModel, Field


class LicenseFinding(BaseModel):
    """One unused-license finding ready for the Communicator to act on."""

    tool: str
    seat_email: str
    employee_name: str | None = None
    last_active: str | None = None
    monthly_cost_usd: float
    evidence: list[str] = Field(default_factory=list, description="Chunk IDs supporting this finding")
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str


class DraftedAction(BaseModel):
    """Output of the Communicator: a queued action awaiting HITL approval."""

    kind: str  # "cancellation_email" | "slack_dm" | "ticket"
    target: str  # email address / channel / queue
    subject: str | None = None
    body: str
    finding_ref: str  # tool|seat_email key


def _append(existing: list, new: list) -> list:
    """Reducer: extend rather than overwrite. LangGraph requires reducers for list state."""
    return (existing or []) + (new or [])


class AuditState(TypedDict, total=False):
    """Shared state threaded through every node in the audit graph.

    Pipeline: Auditor populates `candidates` from raw data. Investigator
    retrieves evidence per candidate and produces `findings` (confirmed,
    cited). Communicator drafts actions from `findings`.
    """

    workflow_goal: str
    tools_in_scope: list[str]
    raw_invoices: list[dict]
    raw_seats: list[dict]
    raw_roster: list[dict]
    raw_github: list[dict]
    candidates: Annotated[list[LicenseFinding], _append]
    findings: Annotated[list[LicenseFinding], _append]
    drafts: Annotated[list[DraftedAction], _append]
    notes: Annotated[list[str], _append]
    error: str | None
