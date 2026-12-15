"""Lightweight offline semantic vector store backed by SQLite (zero external APIs)."""
from __future__ import annotations

from collections import Counter
import json
import math
import re
import sqlite3
import time


def _embed_text(text: str) -> dict[str, float]:
    tokens = re.findall(r"[a-z0-9]{2,}", (text or "").casefold())
    bigrams = [f"{a}_{b}" for a, b in zip(tokens, tokens[1:])]
    counts = Counter(tokens + bigrams)
    norm = math.sqrt(sum(v * v for v in counts.values())) or 1.0
    return {k: round(v / norm, 4) for k, v in counts.most_common(48)}


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    return sum(v * b.get(k, 0.0) for k, v in a.items())


class SemanticMemoryStore:
    """Stores and retrieves conversational/research memories semantically in SQLite."""

    def __init__(self, db: sqlite3.Connection):
        self.db = db
        with self.db:
            self.db.execute(
                """
                CREATE TABLE IF NOT EXISTS memory_vectors (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL,
                    content TEXT NOT NULL,
                    vector_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )

    def add(self, topic: str, content: str) -> None:
        clean = " ".join((content or "").split())
        if not clean:
            return
        vec = _embed_text(f"{topic} {clean}")
        with self.db:
            self.db.execute(
                "INSERT INTO memory_vectors(topic, content, vector_json, created_at) VALUES (?,?,?,?)",
                (topic, clean, json.dumps(vec), time.time()),
            )

    def search(self, query: str, limit: int = 4, min_score: float = 0.15) -> list[tuple[float, str, str]]:
        q_vec = _embed_text(query)
        rows = self.db.execute("SELECT topic, content, vector_json FROM memory_vectors ORDER BY created_at DESC LIMIT 250").fetchall()
        scored = []
        for topic, content, vjson in rows:
            try:
                vec = json.loads(vjson)
            except ValueError:
                continue
            sc = _cosine(q_vec, vec)
            if sc >= min_score:
                scored.append((round(sc, 3), topic, content))
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[:limit]

    def prune_older_than(self, days: int = 90) -> int:
        cutoff = time.time() - days * 86400
        with self.db:
            cur = self.db.execute("DELETE FROM memory_vectors WHERE created_at < ?", (cutoff,))
            return cur.rowcount
