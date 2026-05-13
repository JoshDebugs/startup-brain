"""Chroma-backed vector store.

We use Chroma's default sentence-transformer embedding fn so the demo runs
fully offline once dependencies are installed. The collection schema is flat:
one document per chunk, metadata carries source/tool/channel/etc.
"""

from __future__ import annotations

from typing import Iterable

import chromadb
from chromadb.config import Settings as ChromaSettings

from brain.config import settings
from brain.knowledge.chunker import chunk
from brain.knowledge.ingest import iter_text_records
from brain.observability import trace_event

COLLECTION = "company_brain"


class KnowledgeStore:
    def __init__(self) -> None:
        self._client = chromadb.PersistentClient(
            path=str(settings.vector_dir),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._col = self._client.get_or_create_collection(COLLECTION)

    def rebuild(self) -> int:
        # nuke and recreate for deterministic demo runs
        try:
            self._client.delete_collection(COLLECTION)
        except Exception:
            pass
        self._col = self._client.get_or_create_collection(COLLECTION)
        n = self.add_records(iter_text_records())
        trace_event("retrieval", phase="index_rebuilt", n_chunks=n)
        return n

    def add_records(self, records: Iterable[dict]) -> int:
        ids: list[str] = []
        docs: list[str] = []
        metas: list[dict] = []
        for rec in records:
            for ch in chunk(rec):
                ids.append(ch["id"])
                docs.append(ch["text"])
                metas.append(ch["metadata"])
        if not ids:
            return 0
        # chunked add to keep memory bounded
        BATCH = 256
        for i in range(0, len(ids), BATCH):
            self._col.add(ids=ids[i : i + BATCH], documents=docs[i : i + BATCH], metadatas=metas[i : i + BATCH])
        return len(ids)

    def retrieve(self, query: str, k: int = 6, where: dict | None = None) -> list[dict]:
        res = self._col.query(query_texts=[query], n_results=k, where=where)
        hits: list[dict] = []
        for i in range(len(res["ids"][0])):
            hits.append({
                "id": res["ids"][0][i],
                "text": res["documents"][0][i],
                "metadata": res["metadatas"][0][i],
                "distance": res["distances"][0][i] if res.get("distances") else None,
            })
        trace_event("retrieval", query=query[:200], k=k, n_hits=len(hits), hit_ids=[h["id"] for h in hits])
        return hits
