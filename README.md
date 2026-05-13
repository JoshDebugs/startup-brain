---
title: Startup Brain
emoji: 🧠
colorFrom: blue
colorTo: purple
sdk: docker
app_port: 8000
pinned: false
---

# Startup Brain

An agentic operating system that turns fragmented corporate data — invoices, Slack threads, GitHub seats, HR rosters — into auditable, executable workflows.

The first shipped workflow is a **SaaS license auditor**: it cross-references invoice PDFs, GitHub user activity, and HR rosters to find unused seats, flags them with an explanation, drafts cancellation emails, and routes everything through a human-approval gate before any external action.

**On the seeded 50-person synthetic company: $659.50/mo ($7,914/yr) of waste identified across 52 unused seats — 28.8% of total SaaS spend.** Full numbers and methodology in [docs/case_study.md](./docs/case_study.md). Architectural deep dive in [docs/architecture.md](./docs/architecture.md). Replay instructions in [docs/REPRODUCE.md](./docs/REPRODUCE.md). Deploy instructions in [docs/DEPLOY.md](./docs/DEPLOY.md).

## Why this exists

Most "AI for business" demos stop at chat-with-your-PDF. The interesting problem is one layer up: a system that **reasons across heterogeneous data, decides on actions, and executes them safely**. This repo is a focused implementation of that pattern around a use case where the dollar impact is measurable.

## Architecture

```
                     ┌──────────────────────────────────────────┐
                     │            Trace Stream (JSONL)          │
                     │  every thought · tool call · retrieval   │
                     └────────────────────▲─────────────────────┘
                                          │
   ┌──────────────┐    ┌──────────────────┴──────────────────┐    ┌─────────────────┐
   │  Ingestion   │───▶│        LangGraph Agent Graph        │───▶│ Sandbox Executor│
   │              │    │                                      │    │                 │
   │  • Invoices  │    │  Auditor ── Investigator ──┐         │    │  • dry-run      │
   │  • Slack     │    │      │           │         ▼         │    │  • HITL gate    │
   │  • GitHub    │    │      └──────────▶ Communicator       │    │  • audit log    │
   │  • HR roster │    │                                      │    │                 │
   └──────┬───────┘    └──────────────────┬──────────────────┘    └─────────────────┘
          │                                │
          ▼                                ▼
   ┌──────────────┐                ┌──────────────────┐
   │ Chroma store │◀───retrieval───┤  Tool layer       │
   │  (chunks +   │                │  search · diff ·  │
   │   metadata)  │                │  draft · approve  │
   └──────────────┘                └──────────────────┘
```

## Quick start

```bash
# 1. Setup
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env  # add your ANTHROPIC_API_KEY

# 2. Generate a realistic synthetic company
python -m brain.cli seed --employees 50 --tools 12

# 3. Ingest + embed
python -m brain.cli ingest

# 4. Run the license audit
python -m brain.cli audit

# 5. Replay the trace in the UI
python -m brain.cli ui  # opens http://localhost:8000
```

## What's interesting under the hood

- **Stateful agent graph** — each agent is a node in a LangGraph state machine, not an unbounded `agent.run()` loop. State is typed (`AuditState`) and every transition is logged.
- **Retrieval is grounded** — every claim the Investigator agent makes carries the chunk IDs it came from. The trace shows the citation chain.
- **Sandboxed execution** — actions (email drafts, ticket creates) go to a queue, not the network. A `--apply` flag with HITL approval is required to actually fire anything.
- **Replayable traces** — the trace stream is structured JSONL; the UI is a thin SSE viewer. A reviewer can scrub through any past run.

## Status

| Layer            | State          |
|------------------|----------------|
| Project scaffold     | ✅              |
| Observability        | ✅              |
| Agent graph          | ✅              |
| Investigator (RAG)   | ✅              |
| Synthetic data       | ✅              |
| Knowledge layer      | ✅              |
| Sandbox executor     | ✅              |
| Trace UI             | ✅ (minimal)    |
| Case study           | ✅              |
| Architecture doc     | ✅              |
| Reproducibility doc  | ✅              |
| Deployment           | ✅ (HF Spaces / Fly) |
| Second workflow      | ⏳              |

## Notes on choices

- **Chroma over Pinecone**: same interface, no API key, $0. Swap for Pinecone in one file when you want managed.
- **LangGraph over LangChain agents**: explicit graph state. Reviewers can read it.
- **Anthropic Claude Sonnet 4.6**: best tool-use + reasoning at this price point as of writing.
- **Rust dropped from the original spec**: zero value-add for this workload, adds setup friction.
