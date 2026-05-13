"""Thin LLM client wrapper.

Uses OpenRouter (OpenAI-compatible API) so the model is swappable via env without
code changes — set `BRAIN_MODEL` to anything OpenRouter exposes:
list available models at https://openrouter.ai/api/v1/models.
"""

from __future__ import annotations

import json
import time
from typing import Any

from openai import APIStatusError, OpenAI, RateLimitError

from brain.config import settings
from brain.observability import trace_event

MAX_RETRIES = 5
BASE_BACKOFF_S = 2.0


def _client() -> OpenAI:
    if not settings.openrouter_api_key:
        raise RuntimeError(
            "OPENROUTER_API_KEY not set. Copy .env.example to .env and fill it in. "
            "Get a key at https://openrouter.ai/keys."
        )
    return OpenAI(
        api_key=settings.openrouter_api_key,
        base_url=settings.openrouter_base_url,
        default_headers={
            "HTTP-Referer": "https://github.com/local/startup-brain",
            "X-Title": "Startup Brain",
        },
    )


def think(
    *,
    agent: str,
    system: str,
    user: str,
    max_tokens: int = 2048,
    response_format: type | None = None,  # kept for API compat; not used
) -> str:
    """Single-turn completion. Emits trace events for the prompt and response.

    Retries on 429 and transient 5xx with exponential backoff. Free-tier
    OpenRouter providers rate-limit aggressively per minute, so this is the
    difference between a 50-call run completing and crashing on call #2.
    """
    trace_event("agent_thought", agent=agent, phase="prompt", user=user[:4000])
    client = _client()
    last_exc: Exception | None = None
    for attempt in range(MAX_RETRIES):
        try:
            resp = client.chat.completions.create(
                model=settings.model,
                max_tokens=max_tokens,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            )
            break
        except RateLimitError as e:
            last_exc = e
            retry_after = BASE_BACKOFF_S * (2**attempt)
            # Honor server hint if present
            meta = getattr(e, "body", None) or {}
            try:
                hint = meta.get("error", {}).get("metadata", {}).get("retry_after_seconds")
                if hint:
                    retry_after = max(retry_after, float(hint))
            except (AttributeError, TypeError):
                pass
            trace_event("agent_thought", agent=agent, phase="retry",
                        attempt=attempt + 1, sleep_s=retry_after, reason="rate_limit")
            time.sleep(retry_after)
        except APIStatusError as e:
            if e.status_code and 500 <= e.status_code < 600 and attempt < MAX_RETRIES - 1:
                last_exc = e
                sleep_s = BASE_BACKOFF_S * (2**attempt)
                trace_event("agent_thought", agent=agent, phase="retry",
                            attempt=attempt + 1, sleep_s=sleep_s, reason=f"http_{e.status_code}")
                time.sleep(sleep_s)
            else:
                raise
    else:
        raise last_exc or RuntimeError("exhausted retries")
    text = resp.choices[0].message.content or ""
    usage = resp.usage
    trace_event(
        "agent_thought",
        agent=agent,
        phase="completion",
        text=text[:4000],
        input_tokens=getattr(usage, "prompt_tokens", None),
        output_tokens=getattr(usage, "completion_tokens", None),
        model=resp.model,
    )
    return text


def parse_json_block(text: str) -> Any:
    """Extract the first {...} or [...] JSON block from a model response.

    Tolerates ```json fences. If JSON is truncated (model hit max_tokens
    mid-array), recovers the longest prefix that parses — better a partial
    list than a hard failure.
    """
    # Strip markdown fences if present
    stripped = text.strip()
    if stripped.startswith("```"):
        first_nl = stripped.find("\n")
        if first_nl > 0:
            stripped = stripped[first_nl + 1 :]
        if stripped.rstrip().endswith("```"):
            stripped = stripped.rstrip()[:-3]

    start = min((i for i in (stripped.find("{"), stripped.find("[")) if i >= 0), default=-1)
    if start < 0:
        raise ValueError(f"No JSON object found in model output: {text[:200]}")

    open_ch = stripped[start]
    close_ch = "}" if open_ch == "{" else "]"

    # First pass: try strict balanced parse
    depth = 0
    in_str = False
    esc = False
    for i, ch in enumerate(stripped[start:], start=start):
        if esc:
            esc = False
            continue
        if ch == "\\" and in_str:
            esc = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return json.loads(stripped[start : i + 1])

    # Truncation recovery: trim back to the last complete element and close the array.
    if open_ch == "[":
        last_complete = -1
        depth = 0
        in_str = False
        esc = False
        for i, ch in enumerate(stripped[start:], start=start):
            if esc:
                esc = False; continue
            if ch == "\\" and in_str:
                esc = True; continue
            if ch == '"':
                in_str = not in_str; continue
            if in_str:
                continue
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth -= 1
                if depth == 1 and ch == "}":  # finished one top-level item
                    last_complete = i
        if last_complete > start:
            recovered = stripped[start : last_complete + 1] + "]"
            return json.loads(recovered)

    raise ValueError("Unbalanced JSON in model output (and no recoverable prefix)")
