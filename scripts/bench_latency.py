"""Latency and cost per request, measured on the real path a user takes.

    python scripts/bench_latency.py --n 25            # paid: ~$0.03 a question
    python scripts/bench_latency.py --n 5 --dry-run   # retrieval only, free

Why this exists: every other number in this project is measured, and latency was the one
claim that would have gone into the README from intuition. The eval runner records cost
per case but not time, because `--checks-only` re-scores cached answers and a cached
answer has no latency -- so timing had to be its own instrument.

WHAT IS TIMED, and why the split matters more than the total:

  embed    the query -> one 1024-dim vector, a Voyage API round trip. Cache DELIBERATELY
           BYPASSED (`use_cache=False`). A real user's question has never been asked
           before, so the cached path (~0 ms) is not the path they are on. Measuring with
           the cache on would report a number no user ever experiences.
  search   the dot product against 1,381 vectors. Local, no network.
  ttft     generate() call -> first streamed token. This is what the user perceives as
           "did it hear me", and it is the only number a UI change can move.
  total    generate() call -> final message. Scales with output length, so it is reported
           beside output_tokens and never alone.
  e2e      embed + search + total. What someone with a stopwatch would measure.

Questions come from `notes/usage.json` -- the M7 week of real use -- not from the golden
set. The golden set over-weights lookups (37% vs 14% in real use, see notes/failures.md),
and lookups are short, so benchmarking on it would report a latency the product does not
have.
"""

from __future__ import annotations

import argparse
import json
import statistics as st
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

from rag.config import DEFAULT, RESULTS_DIR, ROOT
from rag.embed import embed_query
from rag.generate import generate
from rag.retrieve import Retrieval, Passage, Retriever

load_dotenv()

USAGE = ROOT / "notes" / "usage.json"


def real_questions() -> list[dict]:
    """Every question real use produced, newest day first, de-duplicated by text."""
    if not USAGE.exists():
        return []
    usage = json.loads(USAGE.read_text())
    seen, out = set(), []
    for day in sorted(usage, reverse=True):
        for row in usage[day]:
            q = row["question"].strip()
            if len(q) < 8 or q in seen:      # "." was logged once; it is not a question
                continue
            seen.add(q)
            out.append({"day": day, "question": q,
                        "category": row.get("category", "untagged")})
    return out


def pct(values: list[float], p: float) -> float:
    """Nearest-rank percentile. At n=25, p95 is the 24th of 25 -- say so when reporting it,
    because one slow call moves it and nothing else does."""
    if not values:
        return float("nan")
    v = sorted(values)
    import math
    i = min(len(v) - 1, max(0, math.ceil(p / 100 * len(v)) - 1))
    return v[i]


def bench_one(retriever: Retriever, question: str, cfg, *, dry_run: bool) -> dict:
    t0 = time.perf_counter()
    qv = embed_query(question, cfg=cfg.embed, use_cache=False)
    t_embed = time.perf_counter() - t0

    t0 = time.perf_counter()
    hits = retriever.store.search(qv, k=cfg.retrieve.k)
    t_search = time.perf_counter() - t0

    retrieval = Retrieval(
        query=question,
        passages=[Passage(rank=i, score=s, chunk=c) for i, (s, c) in enumerate(hits, 1)],
        k=cfg.retrieve.k, mode=cfg.retrieve.mode, fingerprint=cfg.fingerprint(),
    )

    row = {"question": question, "embed_s": t_embed, "search_s": t_search,
           "top_score": retrieval.top_score, "scatter": retrieval.scatter}
    if dry_run:
        return row

    first: list[float] = []
    t0 = time.perf_counter()

    def on_text(_delta: str) -> None:
        if not first:
            first.append(time.perf_counter() - t0)

    answer = generate(retrieval, cfg=cfg, on_text=on_text)
    t_total = time.perf_counter() - t0

    row.update({
        "ttft_s": first[0] if first else None,
        "generate_s": t_total,
        "e2e_s": t_embed + t_search + t_total,
        "output_tokens": answer.usage["output_tokens"],
        "input_tokens": answer.usage["input_tokens"],
        "cache_read": answer.usage.get("cache_read_input_tokens", 0),
        "cost_usd": answer.cost_usd,
        "answer_chars": len(answer.text),
        "n_citations": len(answer.citations),
    })
    return row


def report(rows: list[dict], cold_load_s: float, cfg, *, dry_run: bool) -> None:
    n = len(rows)
    print(f"\n  n = {n} real questions · config `{cfg.fingerprint()}` · "
          f"k={cfg.retrieve.k} · effort={cfg.generate.effort}")
    print(f"  index cold load: {cold_load_s:.2f}s (once per server, not per request)\n")

    def line(label: str, key: str, unit: str = "s", scale: float = 1.0) -> None:
        v = [r[key] * scale for r in rows if r.get(key) is not None]
        if not v:
            return
        print(f"  {label:<26} p50 {pct(v,50):7.2f}{unit}   p95 {pct(v,95):7.2f}{unit}   "
              f"mean {st.mean(v):7.2f}{unit}   max {max(v):7.2f}{unit}")

    print("  RETRIEVAL (what the user waits for before a single token)")
    line("query embed (uncached)", "embed_s")
    line("vector search", "search_s", "ms", 1000)
    if dry_run:
        return
    print("\n  GENERATION")
    line("time to first token", "ttft_s")
    line("generate, total", "generate_s")
    print("\n  END TO END")
    line("e2e", "e2e_s")
    print("\n  SIZE AND COST")
    line("output tokens", "output_tokens", " tok")
    line("cost per request", "cost_usd", "", 1)
    total = sum(r.get("cost_usd", 0) for r in rows)
    print(f"\n  run cost: ${total:.4f} over {n} questions")

    slow = sorted((r for r in rows if r.get("e2e_s")), key=lambda r: -r["e2e_s"])[:3]
    print("\n  SLOWEST THREE (latency here is output length, not retrieval)")
    for r in slow:
        print(f"    {r['e2e_s']:5.1f}s  {r['output_tokens']:>4} tok  "
              f"ttft {r['ttft_s']:.1f}s  {r['question'][:58]}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=25, help="how many real questions to run")
    ap.add_argument("--dry-run", action="store_true",
                    help="retrieval only: no answer call, no generation spend")
    ap.add_argument("--k", type=int, default=None)
    args = ap.parse_args()

    cfg = DEFAULT
    if args.k:
        from dataclasses import replace
        cfg = cfg.variant(retrieve=replace(cfg.retrieve, k=args.k))

    questions = real_questions()
    if not questions:
        print("No questions in notes/usage.json -- nothing to benchmark on.")
        return 1
    sample = questions[:args.n]
    print(f"Benchmarking {len(sample)} of {len(questions)} real questions"
          + ("  (dry run -- retrieval only)" if args.dry_run else
             f"  (~${0.03 * len(sample):.2f} of generation)"))

    t0 = time.perf_counter()
    retriever = Retriever.load(cfg=cfg)
    cold_load_s = time.perf_counter() - t0

    rows = []
    for i, q in enumerate(sample, 1):
        try:
            row = bench_one(retriever, q["question"], cfg, dry_run=args.dry_run)
        except Exception as e:                      # noqa: BLE001 -- recorded, not raised
            print(f"  [{i}/{len(sample)}] ERROR {type(e).__name__}: {e}")
            continue
        row["category"] = q["category"]
        rows.append(row)
        if args.dry_run:
            print(f"  [{i}/{len(sample)}] embed {row['embed_s']:.2f}s  "
                  f"search {row['search_s']*1000:.1f}ms  {q['question'][:50]}")
        else:
            print(f"  [{i}/{len(sample)}] ttft {row['ttft_s']:.1f}s  "
                  f"e2e {row['e2e_s']:5.1f}s  {row['output_tokens']:>4} tok  "
                  f"${row['cost_usd']:.4f}  {q['question'][:42]}")

    report(rows, cold_load_s, cfg, dry_run=args.dry_run)

    out = RESULTS_DIR / f"latency-{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as fh:
        fh.write(json.dumps({"kind": "summary", "n": len(rows),
                             "config_fingerprint": cfg.fingerprint(),
                             "config": cfg.to_dict(),
                             "cold_load_s": cold_load_s,
                             "dry_run": args.dry_run,
                             "source": "notes/usage.json (real use)"}) + "\n")
        for r in rows:
            fh.write(json.dumps({"kind": "case", **r}) + "\n")
    print(f"\n  raw: {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
