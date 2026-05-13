# Architecture

A one-page tour of how the pieces fit. Read this with the source open — every section ends with a file pointer.

## The big picture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              Trace stream (JSONL)                            │
│   run_start · agent_enter · retrieval · agent_thought · tool_call · ...      │
└────────────────────────────────▲────────────────────────────────────────────┘
                                 │ every interesting event
                                 │
   ┌──────────────────┐    ┌─────┴───────────────────────┐    ┌──────────────┐
   │   Ingestion      │    │       LangGraph audit       │    │   Sandbox    │
   │                  │    │                              │    │              │
   │  invoices (PDF)──┼──┐ │    ┌──────────┐              │    │  queue.jsonl │
   │  slack (JSON) ───┼─┐│ │    │ Auditor  │ candidates   │    │      │       │
   │  roster (JSON)───┼┐││ │    └────┬─────┘              │    │      ▼       │
   │  github seats ───┼┐││ │         ▼                    │    │   HITL CLI   │
   └──────────────────┘│││ │    ┌──────────┐  retrieval   │    │      │       │
                       │││ │    │Investigator───────────┐ │    │      ▼       │
   ┌──────────────────┐│││ │    └────┬─────┘            │ │    │   audit.log  │
   │  Chroma store    │◀┼┘│ │         ▼                  │ │    └──────────────┘
   │  (chunks +       │◀┘  │ │   findings (cited)         │ │
   │   metadata)      │◀───┼─┼────────────────────────────┘ │
   └──────────────────┘    │ │         ▼                    │
                           │ │    ┌──────────┐              │
                           │ │    │Communicator─→ drafts ───┼──→ queue
                           │ │    └──────────┘              │
                           │ └──────────────────────────────┘
                           │
                           └─ structured data (seats/roster/github) flows
                              directly via state, not the vector store
```

## Why these specific choices

### LangGraph over LangChain agents

Plain `agent.run()` loops are an unbounded ReAct interpreter — great for exploration, bad for demos. A reviewer reading [graph.py](../src/brain/agents/graph.py) sees the exact node set and edge set in 10 lines. State is `TypedDict` ([state.py](../src/brain/agents/state.py)), so the contract between agents is verifiable.

The reducer pattern matters: `findings: Annotated[list[LicenseFinding], _append]` means a node returning `{"findings": [...]}` *appends*, not overwrites. That's why the Auditor writes to `candidates` and the Investigator writes to `findings` — clean ownership.

### Chroma over Pinecone

Pinecone is excellent for production. For a portfolio demo, an API key + tier limits is friction. Chroma's persistent client gives identical retrieval semantics in zero setup ([store.py:24-29](../src/brain/knowledge/store.py#L24-L29)). A one-line swap moves to Pinecone when traffic demands it.

### Anthropic Claude Sonnet 4.6

Best tool-use + structured-output reliability at this price tier as of writing. The system prompts ([nodes.py:21-46](../src/brain/agents/nodes.py#L21-L46)) demand JSON-only output; Sonnet 4.6 follows that reliably without needing a tool-use schema, which keeps the demo simple. Model is configurable via `BRAIN_MODEL`.

### Traces as the product

Every interesting event is a JSONL line in `traces/<run-id>.jsonl`. The trace UI ([server.py](../src/brain/ui/server.py)) is a 60-line FastAPI + 30-line HTML viewer that lists runs and renders the timeline. The point isn't a beautiful frontend — it's that **a reviewer can read the entire UI source and see there's no magic**.

## The three agents

| Agent          | Reads from state             | Writes to state | LLM calls per run |
| -------------- | ---------------------------- | --------------- | ----------------- |
| Auditor        | `raw_seats`, `raw_roster`    | `candidates`    | 1                 |
| Investigator   | `candidates`, `raw_github`, Chroma | `findings`      | N = len(candidates) |
| Communicator   | `findings`                   | `drafts`        | 1                 |

One LLM call per candidate in the Investigator is deliberately expensive. The trace-per-decision payoff justifies it for a demo. Batching is a one-day optimization when needed.

## The retrieval contract

The Investigator's prompt ([nodes.py:111-133](../src/brain/agents/nodes.py#L111-L133)) numbers each retrieved chunk `[i]` and asks for `evidence_chunk_indices` as a list of integers. After parsing, [nodes.py:140-141](../src/brain/agents/nodes.py#L140-L141) filters those indices against the actual hits before mapping to chunk IDs. The model literally cannot cite something it didn't see — hallucinations are silently dropped, not propagated.

This is the small choice that does the heavy lifting on trust.

## The HITL gate

Drafts go to `traces/action_queue.jsonl`. The Communicator does not have a network client. `brain review` walks the queue and writes an audit-logged decision per draft ([sandbox.py:35-54](../src/brain/executor/sandbox.py#L35-L54)). Approval marks `dispatched: false` — actual dispatch is left as a wired-in side effect for the real deployment.

For a production system this becomes: queue to Slack DM → reviewer clicks approve → webhook flips `dispatched: true` and fires the outgoing email. The audit log shape is already API-friendly.

## What's intentionally not here

- **Tool-use schemas.** The agents emit JSON via text completion, not Anthropic's tool-use API. Trade-off: simpler prompts, slightly less robust parsing. Worth the trade for a demo where the prompt is the story.
- **Streaming responses.** Each `think()` call blocks. Streaming complicates trace ordering and doesn't change the demo.
- **Persistent agent memory.** Each run is a fresh graph invocation. No conversation history, no learned preferences. That's a different problem.
- **A second workflow.** The state graph is reusable, but only one is built.
