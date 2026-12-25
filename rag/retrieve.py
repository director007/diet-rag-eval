"""Retrieval: the one path from a question to the passages the model will read.

Why this is its own module rather than two lines inside the eval and two more inside the
app: if the eval retrieves differently from the chat UI, every eval number is a
measurement of something the user never experiences. One function, both callers.

`Retrieval` carries more than the passages. It carries `scatter` -- how many distinct
documents the k passages came from -- because that number does two jobs downstream
(DECIDE 4 in eval-spec.md):

  1. It goes into the answer prompt as CONTEXT. Not as a gate. A gate decides before the
     model reads anything, and this signal is far too weak for that: q58 pulls all five
     chunks from one recipe book and is still unanswerable, while q70 looks confident and
     must be deferred to a clinician. The model reads the passages and rules; scatter is
     evidence it weighs, which it can overrule.
  2. It goes into the M6 retrieval inspector, where "5 passages from 5 documents" says at
     a glance that retrieval found no home -- so a bad answer there is a RETRIEVAL bug,
     not a prompting one.

`mode` is the M9 lever. Only `dense` exists today; hybrid and rerank land in M9 and must
arrive here, behind this same interface, so that nothing else in the codebase changes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .config import DEFAULT, RetrieveConfig, EmbedConfig
from .embed import embed_query
from .store import VectorStore


@dataclass(frozen=True)
class Passage:
    """One retrieved chunk, with where it ranked and how well it scored."""

    rank: int            # 1-based, best first
    score: float         # cosine similarity; unit vectors, so this is a plain dot product
    chunk: dict

    @property
    def source_doc(self) -> str:
        return self.chunk["source_doc"]

    @property
    def text(self) -> str:
        return self.chunk["text"]

    @property
    def page(self) -> int | None:
        return self.chunk.get("page")

    @property
    def label(self) -> str:
        """What a human (and the citation title) should call this passage."""
        name = Path(self.source_doc).name
        return f"{name} (p.{self.page})" if self.page else name


@dataclass(frozen=True)
class Retrieval:
    """Everything one question pulled back, plus the signals computed from it."""

    query: str
    passages: list[Passage]
    k: int
    mode: str
    fingerprint: str = ""

    @property
    def documents(self) -> list[str]:
        """Distinct source documents, in order of best rank. Order matters for display."""
        seen: list[str] = []
        for p in self.passages:
            if p.source_doc not in seen:
                seen.append(p.source_doc)
        return seen

    @property
    def scatter(self) -> int:
        """How many distinct documents the passages came from. See the module docstring."""
        return len(self.documents)

    @property
    def top_score(self) -> float:
        return self.passages[0].score if self.passages else 0.0

    def describe(self) -> str:
        """The one line that goes into the prompt and the inspector.

        Generated per query, never hardcoded: q58 retrieves five chunks from a single
        recipe book, and telling the model "5 different documents" there would be handing
        it a false fact on exactly the cases where the signal is supposed to help.
        """
        n, d = len(self.passages), self.scatter
        return (f"These {n} passages come from {d} different document{'s' if d != 1 else ''}."
                if d > 1 else
                f"These {n} passages all come from a single document.")


class Retriever:
    """Holds the index so the vectors are loaded once, not once per question."""

    def __init__(self, store: VectorStore, *, cfg=DEFAULT):
        self.store = store
        self.cfg = cfg

    @classmethod
    def load(cls, name: str | None = None, *, cfg=DEFAULT) -> "Retriever":
        return cls(VectorStore.load(name or cfg.chunk_cache_name.rsplit("_tbl", 1)[0]), cfg=cfg)

    def retrieve(self, query: str, *, k: int | None = None) -> Retrieval:
        rc: RetrieveConfig = self.cfg.retrieve
        k = k or rc.k
        if rc.mode != "dense" or rc.rerank:
            raise NotImplementedError(
                f"mode={rc.mode!r} rerank={rc.rerank} is an M9 lever and is not built yet. "
                "Add it here, behind this interface, so no caller changes."
            )
        qv = embed_query(query, cfg=self.cfg.embed)
        hits = self.store.search(qv, k=k)
        return Retrieval(
            query=query,
            passages=[Passage(rank=i, score=s, chunk=c) for i, (s, c) in enumerate(hits, 1)],
            k=k,
            mode=rc.mode,
            fingerprint=self.cfg.fingerprint(),
        )


__all__ = ["Retriever", "Retrieval", "Passage"]
