"""The vector store, stage 1: a numpy matrix and a dot product.

This file exists to make one thing unmistakable -- there is no magic in a vector database.
An embedding is a list of 1024 floats. "Semantic search" is multiplying one such list
against a matrix of them and taking the largest results. The whole search function is four
lines, and ChromaDB (M2 stage 2) adds persistence and metadata filtering on top of exactly
this, not a different idea.

Because every stored vector is unit-length (see embed._normalize), the cosine similarity
between a query and a chunk IS their dot product. cos(a,b) = a.b / (|a||b|), and both
magnitudes are 1. That is why `search` has no division in it.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from .config import PROCESSED_DIR


def _file_hash(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:16]


class VectorStore:
    """Chunks plus their vectors, in the same order. That alignment is the whole index."""

    def __init__(self, chunks: list[dict], vecs: np.ndarray, meta: dict | None = None):
        if len(chunks) != len(vecs):
            raise ValueError(f"{len(chunks)} chunks but {len(vecs)} vectors -- "
                             "the index is misaligned and every result would be wrong")
        self.chunks = chunks
        self.vecs = vecs.astype(np.float32)
        self.meta = meta or {}

    # ---------- the actual search ----------

    def search(self, qvec: np.ndarray, k: int = 5) -> list[tuple[float, dict]]:
        """Top-k by cosine similarity. Returns [(score, chunk), ...], best first."""
        scores = self.vecs @ qvec                       # (N,) -- one dot product per chunk
        if k >= len(scores):
            order = np.argsort(-scores)
        else:
            # argpartition finds the top k without sorting all 1,381 -- then sort just those.
            top = np.argpartition(-scores, k)[:k]
            order = top[np.argsort(-scores[top])]
        return [(float(scores[i]), self.chunks[i]) for i in order]

    def search_text(self, query: str, k: int = 5, *, cfg=None):
        """Convenience for the REPL: embeds the query, then searches."""
        from .config import DEFAULT
        from .embed import embed_query
        cfg = cfg or DEFAULT.embed
        return self.search(embed_query(query, cfg=cfg), k=k)

    # ---------- persistence ----------

    def save(self, name: str) -> Path:
        d = PROCESSED_DIR / "index"
        d.mkdir(parents=True, exist_ok=True)
        np.save(d / f"{name}.vecs.npy", self.vecs)
        (d / f"{name}.meta.json").write_text(json.dumps(self.meta, indent=2))
        with open(d / f"{name}.chunks.jsonl", "w") as fh:
            for c in self.chunks:
                fh.write(json.dumps(c, ensure_ascii=False) + "\n")
        return d / f"{name}.vecs.npy"

    @classmethod
    def load(cls, name: str, *, warn_stale: bool = True) -> "VectorStore":
        d = PROCESSED_DIR / "index"
        vecs = np.load(d / f"{name}.vecs.npy")
        chunks = [json.loads(l) for l in open(d / f"{name}.chunks.jsonl")]
        meta = json.loads((d / f"{name}.meta.json").read_text())
        if warn_stale and (src := meta.get("source_file")):
            p = PROCESSED_DIR / src
            # A silently stale index is the worst failure mode here: every eval number
            # would describe a corpus that no longer exists, and nothing would look wrong.
            if p.exists() and _file_hash(p) != meta.get("source_hash"):
                print(f"  WARNING: {src} has changed since this index was built. "
                      f"Re-run scripts/build_index.py or every result describes old chunks.")
        return cls(chunks, vecs, meta)

    def __len__(self) -> int:
        return len(self.chunks)

    def __repr__(self) -> str:
        return (f"VectorStore({len(self.chunks)} chunks, dim={self.vecs.shape[1]}, "
                f"{self.vecs.nbytes / 1e6:.1f} MB)")


__all__ = ["VectorStore"]
