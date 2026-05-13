"""Lightweight semantic chunker.

Slack messages are already atomic, so they pass through as single chunks.
Invoice/long-text records are split on paragraph boundaries with a soft size cap.
We deliberately avoid a fixed-token sliding window — that strategy mangles
structured documents like invoices.
"""

from __future__ import annotations

from typing import Iterator

SOFT_MAX = 600  # chars


def _split_paragraphs(text: str) -> list[str]:
    parts = [p.strip() for p in text.split("\n\n") if p.strip()]
    out: list[str] = []
    for p in parts:
        if len(p) <= SOFT_MAX:
            out.append(p)
            continue
        # fall back to sentence-ish split for long paragraphs
        buf = ""
        for s in p.replace("\n", " ").split(". "):
            if len(buf) + len(s) + 2 > SOFT_MAX and buf:
                out.append(buf.strip())
                buf = ""
            buf += s + ". "
        if buf.strip():
            out.append(buf.strip())
    return out


def chunk(record: dict) -> Iterator[dict]:
    pieces = _split_paragraphs(record["text"]) if record["source"] == "invoice" else [record["text"]]
    for i, piece in enumerate(pieces):
        yield {
            "id": f"{record['id']}::c{i}",
            "text": piece,
            "metadata": {**record["metadata"], "source": record["source"], "parent_id": record["id"]},
        }
