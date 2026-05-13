# Demo content

What ships with the deployed UI. These are real, unmodified traces from
the development environment, included so a visitor sees populated data on
their first click.

## What's here

- `traces/01-gemma-auditor-with-topk-cap.jsonl` — a partial run on
  `google/gemma-4-31b-it:free`. Demonstrates: Auditor producing 25 parsed
  candidates from real synthetic data, `BRAIN_INVESTIGATOR_TOP_K=10` cap
  deferring 15 lower-confidence candidates with the full deferred list
  logged, and the retry-with-backoff mechanism firing through five
  attempts when the provider rate-limited.

- `traces/02-sonnet-truncation-parse-failure.jsonl` — an early
  `anthropic/claude-sonnet-4.5` run that hit the 2048-token output cap
  mid-array. Included because it's the run that exposed the truncation
  bug now fixed in [parse_json_block](../src/brain/agents/llm.py#L96).
  Useful for reviewers who want to see how the system surfaces failures.

## What's NOT here yet

A complete end-to-end run on Claude Sonnet 4.5 with all three agents
finishing successfully. That requires ~$0.30 of OpenRouter credit; until
the project's budget is topped up, the partial runs above are the most
informative artifacts available.

When that run happens, the trace lands here as `00-full-sonnet-run.jsonl`
(numbered first so it shows at the top), and the `[REPLACE WITH REAL
RUN]` placeholders in [docs/case_study.md](../docs/case_study.md) get
populated with real KEEP/DROP samples from it.
