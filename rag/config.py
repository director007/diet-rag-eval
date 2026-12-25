"""Every tunable knob in one place.

Why one dataclass: a config sweep becomes a loop over instances rather than a hunt
through the codebase, and every eval result can record exactly which config produced
it. `RagConfig.fingerprint()` is what gets written into eval results.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
EVAL_DIR = ROOT / "eval"
RESULTS_DIR = ROOT / ".claude" / "hillclimb" / "rag"


@dataclass(frozen=True)
class ChunkConfig:
    """How documents get split. The M9 chunk-size sweep varies these."""

    target_tokens: int = 512
    overlap_pct: float = 0.10
    min_tokens: int = 64          # chunks smaller than this get merged forward
    extract_tables: bool = True   # route tables through pdfplumber, never split them
    table_max_rows: int = 40      # bigger tables split by row, header repeated
    heading_prefix: bool = True   # prepend nearest heading to each chunk


@dataclass(frozen=True)
class EmbedConfig:
    model: str = "voyage-4"
    dim: int = 1024
    batch_size: int = 64
    # Voyage distinguishes these; using the wrong one measurably hurts retrieval.
    doc_input_type: str = "document"
    query_input_type: str = "query"

    # --- account rate limits ---
    # Usage Tier 1 (a payment method is on file). Measured live 2026-11-13: one request
    # of 26,150 tokens succeeded in 2.2s. Documented Tier 1 ceiling for voyage-4 is
    # 8,000,000 TPM / 2,000 RPM, so these are conservative against it.
    #
    # History worth keeping, because it explains the limiter's design: with NO payment
    # method the account was capped at 3 requests/min and 10,000 tokens/min, where the
    # token budget is a ROLLING window counted across requests. A 9,800-token request
    # was rejected outright while 4,700 succeeded -- one request must never try to spend
    # the whole minute. That build took 79 minutes. It now takes well under one.
    tokens_per_min: int = 4_000_000       # half the documented ceiling, as margin
    requests_per_min: int = 1_000
    max_tokens_per_request: int = 100_000


@dataclass(frozen=True)
class RetrieveConfig:
    """The M9 levers. `k` is the one that trades recall against answer quality."""

    k: int = 5
    candidate_k: int = 20         # pre-rerank pool; only used when rerank=True
    mode: str = "dense"           # dense | hybrid
    rrf_k: int = 60               # Reciprocal Rank Fusion constant (hybrid only)
    bm25_weight: float = 0.5      # hybrid only
    rerank: bool = False
    rerank_model: str = "rerank-3"   # verified current; $0.05/M tokens


@dataclass(frozen=True)
class GenerateConfig:
    """Answer-call settings.

    Note: temperature/top_p/top_k are NOT here on purpose -- they return a 400 on
    every current Claude model. Effort is the control surface instead.
    """

    model: str = "claude-opus-5-5"
    max_tokens: int = 2000
    effort: str = "medium"        # low|medium|high|xhigh|max -- set explicitly, not defaulted
    thinking: bool = True         # True -> {"type": "adaptive"}
    citations: bool = True


@dataclass(frozen=True)
class JudgeConfig:
    """M8. Deliberately a different model from GenerateConfig.model -- a model
    judging its own output rates it more favorably."""

    model: str = "claude-sonnet-5-5"
    # Raised 1500 -> 3000 on 2026-12-22. At 1500, q07's verdict overran and judge.py threw
    # it away rather than half-read it -- 1 loss in 17 real attempts, while the largest
    # verdict that DID fit was 672 tokens. Thinking cannot be disabled on this model and
    # bills as output, so the cap is what an outlier hits, not what a normal case costs:
    # output is billed per token used, so this change costs nothing on the other 87 cases.
    max_tokens: int = 3000
    effort: str = "medium"
    rubric_path: Path = EVAL_DIR / "rubric.md"


@dataclass(frozen=True)
class RagConfig:
    chunk: ChunkConfig = field(default_factory=ChunkConfig)
    embed: EmbedConfig = field(default_factory=EmbedConfig)
    retrieve: RetrieveConfig = field(default_factory=RetrieveConfig)
    generate: GenerateConfig = field(default_factory=GenerateConfig)
    judge: JudgeConfig = field(default_factory=JudgeConfig)

    def fingerprint(self) -> str:
        """Short stable id for this config. Goes into result rows so a number can
        always be traced back to the settings that produced it."""
        import hashlib

        blob = json.dumps(self.to_dict(), sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()[:12]

    @staticmethod
    def prompt_sha() -> str:
        """Hash of the live system prompt, so it is part of the fingerprint.

        It was NOT, until 2026-11-25, and that was a quiet hole in the whole eval. The
        answer cache in run_generation.py is keyed on the fingerprint, so editing the
        prompt -- the single largest influence on what the model writes -- left every
        cached answer looking current. `--checks-only` would then re-score answers from
        the OLD prompt and report them as the new one's, which is worse than having no
        cache: the number looks like a measurement and is a memory.

        Found while implementing the 2026-11-25 units ruling, which is a prompt change,
        so the first thing it would have done is score itself against answers written
        before it existed.

        Imported lazily because generate.py imports this module; at call time it is
        fully loaded, and fingerprint() is never called during import.
        """
        import hashlib

        from .generate import SYSTEM_PROMPT

        return hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest()[:12]

    def rubric_sha(self) -> str:
        """Hash of the rubric FILE'S CONTENTS, so editing the rubric changes this config.

        `JudgeConfig.rubric_path` records a PATH, and a path is not a rubric. Without this,
        rewriting a criterion in eval/rubric.md -- which is the entire control surface of
        the M8 judge, deliberately ("there is no code to touch -- edit the prose here and
        the grading behaviour changes") -- left the fingerprint byte-identical. The judge
        cache is keyed on the fingerprint, so it would have handed back verdicts scored
        under the OLD wording and reported them as the new rubric's.

        That is exactly the hole prompt_sha() closed for the system prompt on 2026-11-25,
        in the same file, for the same reason, and the rubric is the judge's prompt.

        An instance method, not a staticmethod like prompt_sha(): the path is a config
        field, so a variant can point at a different rubric and must fingerprint apart.

        A MISSING file is not an error. It is a config whose rubric does not exist yet,
        and it still has to fingerprint as something; it fingerprints as "absent", which
        no real rubric collides with and which changes the moment the file appears.
        """
        import hashlib

        p = Path(self.judge.rubric_path)
        if not p.exists():
            return "absent"
        return hashlib.sha256(p.read_bytes()).hexdigest()[:12]

    def generation_fingerprint(self) -> str:
        """Cache key for GENERATED ANSWERS. Not the same thing as fingerprint().

        fingerprint() is the record of a whole run and carries everything, the judge
        included; it is what gets written into a result row so a number can be traced back.
        This is narrower on purpose: it is what the ANSWER depends on -- chunking,
        embedding, retrieval, the generation settings and prompt_sha() -- and the judge
        block is dropped, because the judge has no influence over an answer. It reads one
        that already exists.

        Why it exists (ruled 2026-12-22): the answer cache was keyed on fingerprint(), so
        anything in JudgeConfig orphaned all 88 cached answers -- $2.46 to regenerate.
        Adding rubric_sha() made that fire on every rubric EDIT, and in M8 the rubric is
        edited several times a day. The cache exists to keep "let me fix that and look
        again" free; a key that charges $2.46 for a prose change defeats it. Changing the
        judge model or its effort did the same thing before the rubric was ever hashed.

        One-time cost, paid on 2026-12-22: the answers directory moved from the old
        judge-inclusive key to this one. It does not move again for a judge change.
        """
        import hashlib

        d = self.to_dict()
        d.pop("judge", None)
        return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:12]

    def to_dict(self) -> dict:
        def _clean(o):
            if isinstance(o, dict):
                return {k: _clean(v) for k, v in o.items()}
            if isinstance(o, Path):
                return str(o)
            return o

        d = _clean(asdict(self))
        d["generate"]["prompt_sha"] = self.prompt_sha()
        d["judge"]["rubric_sha"] = self.rubric_sha()
        return d

    def variant(self, **kw) -> "RagConfig":
        """Shallow override for sweeps: cfg.variant(chunk=replace(cfg.chunk, target_tokens=256))"""
        return replace(self, **kw)

    # --- derived ---
    @property
    def chunk_cache_name(self) -> str:
        c = self.chunk
        return f"chunks_t{c.target_tokens}_o{int(c.overlap_pct * 100)}_tbl{int(c.extract_tables)}"


DEFAULT = RagConfig()

__all__ = [
    "RagConfig", "ChunkConfig", "EmbedConfig", "RetrieveConfig",
    "GenerateConfig", "JudgeConfig", "DEFAULT",
    "ROOT", "RAW_DIR", "PROCESSED_DIR", "EVAL_DIR", "RESULTS_DIR",
]
