"""Structured trace stream.

Every interesting event in the system (agent thought, tool call, retrieval,
HITL decision, executor action) is appended as one JSON line to a per-run
file. The UI is a thin SSE viewer over the same stream.

Design: traces are the product. The reviewer experience of scrubbing through
a past run is what separates this from a generic RAG demo.
"""

from __future__ import annotations

import json
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator, Literal

from brain.config import settings

EventKind = Literal[
    "run_start",
    "run_end",
    "agent_enter",
    "agent_exit",
    "agent_thought",
    "tool_call",
    "tool_result",
    "retrieval",
    "hitl_request",
    "hitl_decision",
    "executor_action",
    "error",
]


@dataclass
class Tracer:
    run_id: str
    path: Path
    started_at: float = field(default_factory=time.time)

    def emit(self, kind: EventKind, **payload: Any) -> None:
        event = {
            "run_id": self.run_id,
            "ts": time.time(),
            "kind": kind,
            **payload,
        }
        with self.path.open("a") as f:
            f.write(json.dumps(event, default=str) + "\n")

    @contextmanager
    def span(self, kind: EventKind, name: str, **payload: Any) -> Iterator[dict[str, Any]]:
        span_id = uuid.uuid4().hex[:8]
        self.emit(kind, span_id=span_id, name=name, phase="start", **payload)
        ctx: dict[str, Any] = {"span_id": span_id, "result": None}
        try:
            yield ctx
            self.emit(
                kind,
                span_id=span_id,
                name=name,
                phase="end",
                result=ctx.get("result"),
            )
        except Exception as exc:
            self.emit(
                kind,
                span_id=span_id,
                name=name,
                phase="error",
                error=repr(exc),
            )
            raise


_current: ContextVar[Tracer | None] = ContextVar("current_tracer", default=None)


def current_tracer() -> Tracer:
    t = _current.get()
    if t is None:
        raise RuntimeError("No tracer bound. Wrap your run in `with new_run(...)`.")
    return t


def trace_event(kind: EventKind, **payload: Any) -> None:
    """Module-level helper so call sites don't need to thread the tracer."""
    current_tracer().emit(kind, **payload)


@contextmanager
def new_run(workflow: str, **meta: Any) -> Iterator[Tracer]:
    run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    path = settings.trace_dir / f"{run_id}.jsonl"
    tracer = Tracer(run_id=run_id, path=path)
    token = _current.set(tracer)
    try:
        tracer.emit("run_start", workflow=workflow, meta=meta)
        yield tracer
        tracer.emit("run_end", status="ok")
    except Exception as exc:
        tracer.emit("run_end", status="error", error=repr(exc))
        raise
    finally:
        _current.reset(token)
