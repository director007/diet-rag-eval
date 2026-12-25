"""Chunks and queries -> vectors, with an on-disk cache.

Why the cache matters: the M9 chunk-size sweep re-chunks the corpus repeatedly, and most
chunks come out byte-identical between runs. Keying the cache on a hash of the TEXT rather
than on a chunk id means an unchanged chunk is never paid for twice, however many times the
chunker is re-run. The cache is append-only and safe to delete -- deleting it only costs
money, never correctness.

Voyage distinguishes `input_type="document"` from `input_type="query"`: the same text
embedded both ways gives different vectors, and mixing them up measurably hurts retrieval
without raising any error. That is why the two live in separate cache namespaces here.
"""

from __future__ import annotations

import hashlib
import time
from collections import deque
from pathlib import Path

import numpy as np
import tiktoken
import voyageai

from .config import PROCESSED_DIR, EmbedConfig

CACHE_DIR = PROCESSED_DIR / "embed_cache"

# voyage-4 list price. Only used to print what a run cost; nothing depends on it.
USD_PER_MTOK = 0.06


def _key(text: str, model: str, input_type: str) -> str:
    h = hashlib.sha256()
    h.update(f"{model}\x00{input_type}\x00".encode())
    h.update(text.encode())
    return h.hexdigest()[:32]


class EmbedCache:
    """hash -> vector, persisted as one .npz per (model, input_type)."""

    def __init__(self, model: str, input_type: str, dim: int):
        self.model, self.input_type, self.dim = model, input_type, dim
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self.path = CACHE_DIR / f"{model}__{input_type}.npz"
        self.keys: list[str] = []
        self.vecs: list[np.ndarray] = []
        self._idx: dict[str, int] = {}
        self._dirty = False
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            z = np.load(self.path, allow_pickle=False)
            self.keys = [str(k) for k in z["keys"]]
            self.vecs = list(z["vecs"])
        except Exception:
            # A truncated or half-written cache is a cost problem, not a correctness
            # problem. Start clean rather than failing the run.
            self.keys, self.vecs = [], []
            return
        self._idx = {k: i for i, k in enumerate(self.keys)}

    def get(self, text: str) -> np.ndarray | None:
        i = self._idx.get(_key(text, self.model, self.input_type))
        return None if i is None else self.vecs[i]

    def put(self, text: str, vec: np.ndarray) -> None:
        k = _key(text, self.model, self.input_type)
        if k in self._idx:
            return
        self._idx[k] = len(self.keys)
        self.keys.append(k)
        self.vecs.append(vec.astype(np.float32))
        self._dirty = True

    def save(self) -> None:
        if not self._dirty:
            return
        # The tmp name MUST end in .npz: np.savez silently appends ".npz" to any path
        # that doesn't, so a ".npz.tmp" target gets written as ".npz.tmp.npz" and the
        # rename below then fails on a file that was never created.
        tmp = self.path.with_name(self.path.name + ".tmp.npz")
        np.savez(tmp, keys=np.array(self.keys), vecs=np.stack(self.vecs))
        tmp.replace(self.path)       # atomic, so an interrupted save can't corrupt the cache
        self._dirty = False

    def __len__(self) -> int:
        return len(self.keys)

    def __bool__(self) -> bool:
        # Without this, `if cache:` falls back to __len__ and a FRESH, EMPTY cache is
        # falsy -- so nothing is ever stored, so it stays empty, so it stays falsy. The
        # bug hides itself: the cache simply never works and never errors. Call sites
        # should still say `cache is not None`, but an object whose emptiness is normal
        # has no business being falsy.
        return True


def _normalize(m: np.ndarray) -> np.ndarray:
    """Unit-length rows, so cosine similarity is a plain dot product.

    voyage-4 already returns normalized vectors; this makes that an invariant we hold
    rather than a property we assume of someone else's API.
    """
    n = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.maximum(n, 1e-12)


_ENC = tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    """Approximate -- Voyage's tokenizer is not cl100k. Used only to stay UNDER a rate
    limit and to size batches, never to report billed usage (that comes from the API
    response), so a few percent of error is harmless in the safe direction."""
    return len(_ENC.encode(text))


class RateLimiter:
    """Rolling-window limiter for requests/min and tokens/min.

    Needed because a Voyage account without a payment method allows 3 RPM / 10k TPM.
    Without this the client throws RateLimitError, and the obvious reflex -- split the
    batch and retry -- makes it strictly worse, since splitting a batch produces MORE
    requests against a per-request limit. Pace first, split never.
    """

    def __init__(self, tokens_per_min: int, requests_per_min: int):
        self.tpm, self.rpm = tokens_per_min, requests_per_min
        self.events: deque[tuple[float, int]] = deque()   # (timestamp, tokens)
        self.slowdown = 1.0                                # grows if the server says no
        # Start as if half the window were already spent. The server's view of the last
        # 60 seconds includes whatever ran before this process did, and a fresh limiter
        # that assumes a clean window overspends on its very first request -- which is
        # exactly how the first full index build failed.
        self.events.append((time.monotonic(), tokens_per_min // 2))

    def _prune(self, now: float) -> None:
        while self.events and now - self.events[0][0] >= 60.0:
            self.events.popleft()

    def acquire(self, tokens: int) -> float:
        """Block until this request fits inside both windows. Returns seconds waited."""
        waited = 0.0
        while True:
            now = time.monotonic()
            self._prune(now)
            used_tok = sum(t for _, t in self.events)
            over_tok = used_tok + tokens > self.tpm * (1 / self.slowdown)
            over_req = len(self.events) >= max(1, int(self.rpm / self.slowdown))
            if not (over_tok or over_req):
                self.events.append((now, tokens))
                return waited
            sleep = max(0.5, 60.0 - (now - self.events[0][0]) + 0.25)
            time.sleep(sleep)
            waited += sleep

    def penalize(self) -> None:
        """The server rate-limited us anyway: our view of the budget is too optimistic."""
        self.slowdown = min(self.slowdown * 1.6, 8.0)


def _token_batches(idxs: list[int], texts: list[str], cfg: EmbedConfig) -> list[list[int]]:
    """Group indices into requests bounded by BOTH count and tokens.

    Batching on count alone is what broke the first run: 64 table chunks can be 30k
    tokens, three times a throttled account's entire per-minute budget.
    """
    out, cur, cur_tok = [], [], 0
    for i in idxs:
        n = count_tokens(texts[i])
        if cur and (len(cur) >= cfg.batch_size or cur_tok + n > cfg.max_tokens_per_request):
            out.append(cur)
            cur, cur_tok = [], 0
        cur.append(i)
        cur_tok += n
    if cur:
        out.append(cur)
    return out


def embed_texts(
    texts: list[str],
    *,
    cfg: EmbedConfig,
    input_type: str,
    use_cache: bool = True,
    progress: bool = False,
) -> tuple[np.ndarray, dict]:
    """-> (N x dim float32, unit rows), plus a usage dict.

    Only cache misses hit the API. Order of the returned rows matches `texts`.
    """
    # The API rejects an empty or whitespace-only string with a 400. Caught here rather
    # than there, because a 400 is permanent and the retry path below would spend eight
    # requests halving the batch down to the one bad text before giving up -- expensive
    # against a 3-requests-per-minute budget, and the traceback would blame the API.
    blank = [i for i, t in enumerate(texts) if not t or not t.strip()]
    if blank:
        raise ValueError(f"cannot embed empty text at index {blank[:5]} of {len(texts)}")

    cache = EmbedCache(cfg.model, input_type, cfg.dim) if use_cache else None
    out: list[np.ndarray | None] = [None] * len(texts)

    todo: list[int] = []
    for i, t in enumerate(texts):
        hit = cache.get(t) if cache is not None else None
        if hit is None:
            todo.append(i)
        else:
            out[i] = hit

    usage = {"cached": len(texts) - len(todo), "embedded": 0, "tokens": 0,
             "calls": 0, "usd": 0.0, "waited_s": 0.0}

    if todo:
        client = voyageai.Client()
        limiter = RateLimiter(cfg.tokens_per_min, cfg.requests_per_min)
        batches = _token_batches(todo, texts, cfg)
        t_start = time.monotonic()
        for bn, batch in enumerate(batches, 1):
            est = sum(count_tokens(texts[i]) for i in batch)
            usage["waited_s"] += limiter.acquire(est)
            vecs, tok = _embed_batch(client, [texts[i] for i in batch], cfg,
                                     input_type, limiter=limiter)
            for i, v in zip(batch, vecs):
                out[i] = v
                if cache is not None:
                    cache.put(texts[i], v)
            usage["embedded"] += len(batch)
            usage["tokens"] += tok
            usage["calls"] += 1
            if progress:
                done, el = usage["embedded"], time.monotonic() - t_start
                eta = (el / done) * (len(todo) - done) if done else 0
                print(f"    request {bn}/{len(batches)}  {done}/{len(todo)} chunks  "
                      f"{usage['tokens']:,} tok  elapsed {el/60:.1f}m  eta {eta/60:.1f}m",
                      flush=True)
            if cache is not None and bn % 3 == 0:
                cache.save()      # checkpoint: a 22-minute run must not lose work on Ctrl-C
        if cache is not None:
            cache.save()

    usage["usd"] = usage["tokens"] / 1e6 * USD_PER_MTOK
    return _normalize(np.stack(out).astype(np.float32)), usage


def _embed_batch(client, texts: list[str], cfg: EmbedConfig, input_type: str,
                 depth: int = 0, limiter: "RateLimiter | None" = None
                 ) -> tuple[list[np.ndarray], int]:
    """One API call.

    Two failure classes, handled oppositely, because conflating them is what broke the
    first full run:

    RATE LIMIT -- wait longer and send the SAME batch again. Splitting would double the
    request count against a 3-requests-per-minute budget, so the "obvious" fix is the
    wrong one here.

    EVERYTHING ELSE (an oversized payload, one unencodable text) -- halve the batch, so
    one bad chunk cannot fail the other 63 with it.
    """
    try:
        r = client.embed(texts, model=cfg.model, input_type=input_type, truncation=True)
        return [np.asarray(e, dtype=np.float32) for e in r.embeddings], r.total_tokens
    except Exception as e:
        msg = str(e).lower()
        rate_limited = "rate limit" in msg or "429" in msg or "rpm" in msg or "tpm" in msg
        transient = any(s in msg for s in ("timeout", "timed out", "502", "503", "504",
                                           "connection", "overload"))
        # A malformed request will fail identically however small the batch gets, so
        # splitting it just burns requests. Fail loudly instead.
        if "not valid json" in msg or "empty string" in msg:
            raise
        if rate_limited and depth < 10:
            if limiter:
                limiter.penalize()
            wait = min(60 * (depth + 1), 180)
            print(f"      rate limited -- waiting {wait}s (attempt {depth + 1})", flush=True)
            time.sleep(wait)
            return _embed_batch(client, texts, cfg, input_type, depth + 1, limiter)
        if transient and depth < 5:
            time.sleep(2 ** depth)
            return _embed_batch(client, texts, cfg, input_type, depth + 1, limiter)
        if len(texts) > 1 and depth < 8:
            mid = len(texts) // 2
            a, ta = _embed_batch(client, texts[:mid], cfg, input_type, depth + 1, limiter)
            b, tb = _embed_batch(client, texts[mid:], cfg, input_type, depth + 1, limiter)
            return a + b, ta + tb
        raise


def chunk_embed_text(chunk: dict) -> str:
    """The string a chunk is EMBEDDED as, which is not the string it displays.

    `embed_text` carries the heading breadcrumb ("BESAN CHEELA > Per Serving > ..."),
    which is what makes a bare table row findable by the name of the section it sits
    under. `text` is what a citation shows the user.

    This lives here, in one place, because the choice has to be identical everywhere.
    When it was inlined in build_index.py, a separate script that embedded `text`
    instead produced a cache the index builder could never hit, and a comparison that
    appeared to prove the index corrupt. The two strings differ for 1,377 of 1,381
    chunks, and nothing errors when they are swapped -- the vectors are simply wrong.
    """
    return chunk.get("embed_text") or chunk["text"]


def embed_query(text: str, *, cfg: EmbedConfig, use_cache: bool = True) -> np.ndarray:
    """One query -> one unit vector. Cached, because eval runs ask the same 80 questions
    over and over across config sweeps and the questions never change."""
    m, _ = embed_texts([text], cfg=cfg, input_type=cfg.query_input_type, use_cache=use_cache)
    return m[0]


__all__ = ["embed_texts", "embed_query", "chunk_embed_text", "EmbedCache", "RateLimiter",
           "count_tokens", "CACHE_DIR", "USD_PER_MTOK"]
