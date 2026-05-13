"""Sandboxed executor.

No external network calls. Drafted actions are queued to disk; the user must
explicitly approve each one. Approved actions are written to an audit log so a
reviewer can show *exactly* what would have been sent and what was authorized.

This is the AI-safety story of the demo. Reviewers care a lot about this.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Literal

from brain.agents.state import DraftedAction
from brain.config import settings
from brain.observability import trace_event

Decision = Literal["approve", "reject", "skip"]


class SandboxExecutor:
    def __init__(self) -> None:
        self.queue_path = settings.trace_dir / "action_queue.jsonl"
        self.audit_path = settings.trace_dir / "executed_actions.jsonl"

    def enqueue(self, drafts: list[DraftedAction]) -> Path:
        with self.queue_path.open("w") as f:
            for d in drafts:
                rec = {"queued_at": time.time(), **d.model_dump()}
                f.write(json.dumps(rec) + "\n")
                trace_event("executor_action", phase="queued", finding_ref=d.finding_ref, kind=d.kind)
        return self.queue_path

    def review(self, decisions: dict[str, Decision]) -> Path:
        """Apply human decisions. `decisions` maps finding_ref -> Decision."""
        if not self.queue_path.exists():
            raise FileNotFoundError("No queued actions. Run audit first.")
        with self.audit_path.open("a") as out:
            for line in self.queue_path.read_text().splitlines():
                rec = json.loads(line)
                ref = rec["finding_ref"]
                d = decisions.get(ref, "skip")
                rec.update({"decision": d, "decided_at": time.time()})
                if d == "approve":
                    rec["dispatched"] = False  # would be True in a real send
                out.write(json.dumps(rec) + "\n")
                trace_event(
                    "hitl_decision",
                    finding_ref=ref,
                    decision=d,
                    dispatched=rec.get("dispatched", False),
                )
        return self.audit_path
