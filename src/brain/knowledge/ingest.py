"""Ingestion: walk the synthetic data directory and produce typed records.

Each loader yields dicts with at least: id, source, text, metadata.
Downstream the chunker normalizes these into embeddable chunks.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

from pypdf import PdfReader

from brain.config import settings


def _generated_root() -> Path:
    return settings.data_dir / "synthetic" / "generated"


def load_invoices() -> Iterator[dict]:
    for pdf in sorted((_generated_root() / "invoices").glob("*.pdf")):
        text = "\n".join(p.extract_text() or "" for p in PdfReader(str(pdf)).pages)
        yield {
            "id": f"invoice::{pdf.stem}",
            "source": "invoice",
            "tool": pdf.stem,
            "text": text,
            "metadata": {"tool": pdf.stem, "path": str(pdf)},
        }


def load_slack() -> Iterator[dict]:
    for jf in sorted((_generated_root() / "slack").glob("*.json")):
        channel = f"#{jf.stem}"
        for i, msg in enumerate(json.loads(jf.read_text())):
            yield {
                "id": f"slack::{jf.stem}::{i}",
                "source": "slack",
                "text": f"{channel} [{msg['ts']}] {msg['user']}: {msg['text']}",
                "metadata": {"channel": channel, "ts": msg["ts"], "user": msg["user"]},
            }


def load_seats() -> list[dict]:
    out: list[dict] = []
    for jf in sorted((_generated_root() / "seats").glob("*.json")):
        out.extend(json.loads(jf.read_text()))
    return out


def load_roster() -> list[dict]:
    return json.loads((_generated_root() / "roster.json").read_text())


def load_github_seats() -> list[dict]:
    return json.loads((_generated_root() / "github" / "seats.json").read_text())


def iter_text_records() -> Iterator[dict]:
    """All records destined for the vector store."""
    yield from load_invoices()
    yield from load_slack()
