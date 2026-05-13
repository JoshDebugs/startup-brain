# Reproducing the case study

This doc tells a reviewer (and future-you) how to replay the case-study run and verify the numbers.

## Prereqs

- Python 3.11+
- An Anthropic API key (for the agent steps only — seeding works offline)

## Steps

```bash
# 1. Environment
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
# edit .env and set ANTHROPIC_API_KEY=sk-ant-...

# 2. Generate the synthetic company (deterministic, no API key needed)
python -m brain.cli seed --employees 50 --tools 8

# 3. Verify the dataset matches the case study
python scripts/ground_truth.py
# expected output: 178 seats across 8 tools, $659.50/mo waste,
#                  52 unused seats, 28.8% of $2,287.00 total spend.

# 4. Build the vector index
python -m brain.cli ingest
# expected: "Indexed N chunks into Chroma" with N in the low thousands

# 5. Run the agent pipeline
python -m brain.cli audit
# expected: Auditor flags ~X candidates → Investigator confirms Y → drafts Y emails
# (X and Y depend on Sonnet 4.6 calibration; ground truth says 52 are actually unused)

# 6. Review the queued cancellation drafts
python -m brain.cli review
# walks the queue interactively. Choose approve / reject / skip.
# Use --approve-all in CI; nothing is actually dispatched.

# 7. Inspect the trace
python -m brain.cli ui
# open http://localhost:8000 and click into the latest run
```

## What to look for in the trace

- A `retrieval` event per candidate, with the query text and the 6 chunk IDs returned.
- An `agent_thought` event per Investigator decision with the parsed `{decision, confidence, evidence_chunk_indices}` payload.
- An `executor_action` event with `phase: "queued"` for each draft.
- An `hitl_decision` event after `brain review` for each draft.

## If the numbers don't match

- **Different seat counts**: confirm `SEED = 42` in [src/brain/synthetic/generate.py](../src/brain/synthetic/generate.py) and that you passed `--employees 50 --tools 8` to `seed`. Any other args change the data.
- **No Chroma chunks indexed**: the synthetic generator must run *before* ingest. Check `data/synthetic/generated/` exists.
- **Investigator drops everything**: usually means the model isn't returning JSON. Check the latest trace for `agent="investigator"` events with `phase: "completion"` and inspect the `text` field. Adjust the system prompt in [nodes.py](../src/brain/agents/nodes.py) if needed.

## Ground-truth script

A one-shot helper that prints the seed-deterministic numbers without running any agents — useful for catching dataset drift.
