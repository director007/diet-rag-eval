"""Retrieval eval: recall@k, MRR, nDCG, per category. No LLM, free, deterministic.

Run it on every change to chunking, embedding or retrieval:

    python eval/run_retrieval.py
    python eval/run_retrieval.py --k 10 --name chunks_t256_o10
    python eval/run_retrieval.py --validate-only     # just the instrument checks

THREE DEFINITIONS OF RECALL are reported side by side, because on this golden set they
disagree and the disagreement is informative (see DECIDE 7 in eval-spec.md):

  any         at least one expected document appeared in the top k
  all         every expected document appeared
  fractional  what SHARE of the expected documents appeared

`any` is what most RAG writing means by "recall@k". On a set with multi-document answers
it is close to useless: a perfect retriever scores 1.00 on it at k=1, so it cannot
distinguish k=2 from k=10 at all.

NOTE ON WHAT IS SCORED: 63 of the 88 golden cases expect retrieval to find something. The
other 25 (unanswerable, out_of_scope, and the clinical cases that should defer) have no
expected documents, and dense retrieval ALWAYS returns k chunks -- it has no way to return
nothing. So they are excluded from recall and reported separately, by the similarity score
of their best hit. If that score separates cleanly from the answerable cases, a threshold
could drive refusal; if it doesn't, refusal has to come from the prompt. That is a finding
either way, and it feeds DECIDE 4.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics as st
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

from rag.config import DEFAULT, EVAL_DIR, RESULTS_DIR, ROOT
from rag.embed import embed_texts
from rag.store import VectorStore

load_dotenv()

CUTOFFS = (1, 2, 3, 5, 10)


# --------------------------------------------------------------------------- metrics

def _hit_ranks(retrieved_docs: list[str], expected: set[str]) -> list[int]:
    """1-based ranks at which a NEW expected document first appears."""
    seen, ranks = set(), []
    for i, d in enumerate(retrieved_docs, 1):
        if d in expected and d not in seen:
            seen.add(d)
            ranks.append(i)
    return ranks


def recall_at(ranks: list[int], n_expected: int, k: int) -> dict:
    found = sum(1 for r in ranks if r <= k)
    return {"any": 1.0 if found else 0.0,
            "all": 1.0 if found == n_expected else 0.0,
            "frac": found / n_expected}


def precision_at(docs: list[str], expected: set[str], k: int) -> float:
    """Of the k passages handed to the model, what share came from a document that
    should have been consulted?

    Recall asks whether the needed text was found; precision asks what else came with
    it. They move in opposite directions as k grows -- a bigger net cannot lose fish,
    and the extra catch is mostly seaweed -- which is exactly the trade the M9 k-sweep
    has to resolve.

    CAVEAT, and it matters when quoting the number: relevance here is judged per
    DOCUMENT, because that is what the golden set labels. Five chunks from the right
    PDF score 1.0 even when four are redundant, so this reads HIGH. It is sound for
    comparing one config against another, which is all M9 needs; it is not an absolute.
    """
    got = docs[:k]
    if not got:
        return 0.0
    return sum(1 for d in got if d in expected) / len(got)


def mrr(ranks: list[int]) -> float:
    """Reciprocal rank of the FIRST correct document. 0 if none found."""
    return 1.0 / ranks[0] if ranks else 0.0


def ndcg_at(ranks: list[int], n_expected: int, k: int) -> float:
    """Binary-relevance nDCG. With one relevant doc this is a function of rank alone --
    the same information MRR carries, with a gentler discount. Reported so that claim
    can be checked against real runs rather than taken on trust (DECIDE 3)."""
    dcg = sum(1.0 / math.log2(r + 1) for r in ranks if r <= k)
    ideal = sum(1.0 / math.log2(i + 2) for i in range(min(n_expected, k)))
    return dcg / ideal if ideal else 0.0


# --------------------------------------------------------------------------- the run

def run(store: VectorStore, cases: list[dict], k: int, cfg) -> tuple[list[dict], dict]:
    questions = [c["question"] for c in cases]
    qvecs, usage = embed_texts(questions, cfg=cfg.embed,
                               input_type=cfg.embed.query_input_type, progress=False)
    rows = []
    for c, qv in zip(cases, qvecs):
        hits = store.search(qv, k=k)
        docs = [h[1]["source_doc"] for h in hits]
        exp = set(c["expected_source_docs"])
        ranks = _hit_ranks(docs, exp)
        row = {
            "id": c["id"], "category": c["tags"][0], "question": c["question"],
            "n_expected": len(exp), "scoreable": bool(exp),
            "top_score": hits[0][0] if hits else 0.0,
            "retrieved": [{"doc": h[1]["source_doc"], "page": h[1]["page"],
                           "heading": h[1].get("heading"), "score": round(h[0], 4),
                           "chunk_id": h[1].get("id")} for h in hits],
            "first_hit_rank": ranks[0] if ranks else None,
            "hit_ranks": ranks,
        }
        if exp:
            row["recall"] = {str(c_): recall_at(ranks, len(exp), c_) for c_ in CUTOFFS}
            row["precision"] = {str(c_): precision_at(docs, exp, c_) for c_ in CUTOFFS}
            row["mrr"] = mrr(ranks)
            row["ndcg"] = {str(c_): ndcg_at(ranks, len(exp), c_) for c_ in CUTOFFS}
        rows.append(row)
    return rows, usage


def aggregate(rows: list[dict]) -> dict:
    sc = [r for r in rows if r["scoreable"]]
    agg = {"n_scoreable": len(sc), "n_excluded": len(rows) - len(sc)}
    for c in CUTOFFS:
        for defn in ("any", "all", "frac"):
            agg[f"recall@{c}.{defn}"] = st.mean(r["recall"][str(c)][defn] for r in sc) if sc else 0.0
        agg[f"precision@{c}"] = st.mean(r["precision"][str(c)] for r in sc) if sc else 0.0
        agg[f"ndcg@{c}"] = st.mean(r["ndcg"][str(c)] for r in sc) if sc else 0.0
    agg["mrr"] = st.mean(r["mrr"] for r in sc) if sc else 0.0
    return agg


def by_category(rows: list[dict], k: int) -> dict:
    out = defaultdict(list)
    for r in rows:
        if r["scoreable"]:
            out[r["category"]].append(r)
    return {cat: {"n": len(rs),
                  "frac": st.mean(r["recall"][str(k)]["frac"] for r in rs),
                  "all": st.mean(r["recall"][str(k)]["all"] for r in rs),
                  "prec": st.mean(r["precision"][str(k)] for r in rs),
                  "mrr": st.mean(r["mrr"] for r in rs)}
            for cat, rs in sorted(out.items())}


# ------------------------------------------------------------- instrument validation

def validate(store: VectorStore, cases: list[dict], k: int, cfg) -> list[tuple[str, bool, str]]:
    """Before trusting any number, check the instrument on cases whose answer we know.

    ORACLE -- query with the expected ANSWER text instead of the question. The expected
    documents should come back. A case that fails here is mislabeled, or the content is
    not actually in the document named: either way the case would show as a retrieval
    failure forever and no amount of tuning would fix it.

    NULL -- query with content-free text. Should score near zero. If garbage scores well,
    the metric is measuring something other than relevance and every real number is
    inflated.
    """
    checks = []
    scoreable = [c for c in cases if c["expected_source_docs"]]

    # The probe is question AND answer together, not the answer alone. A terse numeric
    # answer -- "23.5g, at 275 calories." -- has no topic in it, so on its own it embeds
    # near other numbers rather than near chicken tikka, and the check fails four
    # table_lookup cases that in fact retrieve perfectly from the real question. The
    # question supplies the topic, the answer supplies the wording; if the labelled
    # documents still don't come back for a probe holding both, the case is mislabelled.
    probes = [c["question"] + " " + c["expected_answer"] for c in scoreable]
    pv, _ = embed_texts(probes, cfg=cfg.embed, input_type=cfg.embed.query_input_type)
    fails = []
    for c, v in zip(scoreable, pv):
        docs = [h[1]["source_doc"] for h in store.search(v, k=k)]
        if not any(d in set(c["expected_source_docs"]) for d in docs):
            fails.append(c["id"])
    checks.append(("ORACLE  expected docs reachable when the query contains the answer",
                   not fails,
                   f"all {len(scoreable)} reachable" if not fails
                   else f"{len(fails)}/{len(scoreable)} unreachable: {fails[:12]}"))

    # Content-free but not empty: the API rejects an empty string, so the floor is
    # probed with text that carries no topic rather than with no text at all.
    nulls = [".", "the and of to", "zzzz qqqq xxxx", "I don't know"]
    nv, _ = embed_texts(nulls, cfg=cfg.embed, input_type=cfg.embed.query_input_type)
    null_tops = [store.search(v, k=1)[0][0] for v in nv]
    real_tops = [store.search(v, k=1)[0][0] for v in pv]
    checks.append(("NULL    content-free queries score below real ones",
                   max(null_tops) < st.mean(real_tops),
                   f"null top {max(null_tops):.3f} vs real mean {st.mean(real_tops):.3f}"))

    checks.append(("ALIGN   index holds one vector per chunk",
                   len(store.chunks) == len(store.vecs),
                   f"{len(store.chunks)} chunks / {len(store.vecs)} vectors"))

    corpus_docs = {c["source_doc"] for c in store.chunks}
    bad = sorted({d for c in cases for d in c["expected_source_docs"] if d not in corpus_docs})
    checks.append(("PATHS   every expected_source_doc exists in the corpus",
                   not bad, "all resolve" if not bad else f"{len(bad)} missing: {bad[:3]}"))
    return checks


# --------------------------------------------------------------------------- report

def report(rows, agg, cats, k, store, usage, checks, cases) -> None:
    want = {c["id"]: c["expected_source_docs"] for c in cases}
    W = 78
    print("\n" + "=" * W)
    print(f"  RETRIEVAL EVAL   k={k}   {store.meta.get('model')}   "
          f"{len(store)} chunks   index={store.meta.get('source_file')}")
    print("=" * W)

    print("\nINSTRUMENT CHECKS (nothing below is believable until these pass)")
    for name, ok, detail in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
        print(f"        {detail}")

    print(f"\nSCORED ON {agg['n_scoreable']} CASES "
          f"({agg['n_excluded']} excluded: no document should be retrieved)")
    print(f"\n{'':8}  {'--- recall ---':^23}")
    print(f"{'cutoff':>8}  {'any':>7} {'all':>7} {'frac':>7} {'nDCG':>7} "
          f"{'prec':>7} {'useful':>7} {'wasted':>7}")
    for c in CUTOFFS:
        mark = "  <- decision metric" if c == k else ""
        useful = agg[f'precision@{c}'] * c
        print(f"{'@' + str(c):>8}  {agg[f'recall@{c}.any']:>7.3f} {agg[f'recall@{c}.all']:>7.3f} "
              f"{agg[f'recall@{c}.frac']:>7.3f} {agg[f'ndcg@{c}']:>7.3f} "
              f"{agg[f'precision@{c}']:>7.3f} {useful:>7.1f} {c - useful:>7.1f}{mark}")
    print(f"\n{'MRR':>8}  {agg['mrr']:>7.3f}")
    print("\n  recall    = of the documents NEEDED, how many were found")
    print("  prec      = of the passages FETCHED, how many were relevant")
    print("  useful/wasted are prec x k: the passages the model actually reads.")
    print("  Relevance is judged per DOCUMENT, so prec reads high. Compare it across")
    print("  runs; do not quote it as an absolute.")

    gap = agg["recall@10.frac"] - agg[f"recall@{min(k, 5)}.frac"]
    print(f"\nDIAGNOSTIC  recall@10 - recall@{min(k,5)} (fractional) = {gap:+.3f}")
    if gap >= 0.10:
        print("  Large gap: the right chunks ARE being retrieved but ranked badly.")
        print("  -> a reranker is the indicated fix. Chunking is probably fine.")
    elif agg[f"recall@{min(k,5)}.frac"] < 0.70:
        print("  Small gap AND low recall: the right chunks are not being found at all.")
        print("  -> a reranker cannot help. Look at chunking, embeddings, or add BM25.")
    else:
        print("  Small gap and decent recall: ranking is not the bottleneck.")

    r_gain = agg["recall@10.frac"] - agg[f"recall@{k}.frac"]
    p_cost = agg[f"precision@{k}"] - agg["precision@10"]
    print(f"\nWHAT RAISING k FROM {k} TO 10 WOULD COST  (feeds the M9 k-sweep)")
    print(f"  recall    {agg[f'recall@{k}.frac']:.3f} -> {agg['recall@10.frac']:.3f}  ({r_gain:+.3f})")
    print(f"  precision {agg[f'precision@{k}']:.3f} -> {agg['precision@10']:.3f}  ({-p_cost:+.3f})")
    n_ref = agg["n_excluded"]
    print(f"  distractors shown on the {n_ref} should-refuse cases: "
          f"{n_ref * k} -> {n_ref * 10}")
    print("  Every passage on those cases is a distractor by definition, and more of")
    print("  them makes the bot braver about answering what it should decline.")

    print(f"\nBY CATEGORY (@ {k})")
    print(f"  {'category':24} {'n':>3} {'frac':>7} {'all':>7} {'prec':>7} {'MRR':>7}")
    for cat, m in sorted(cats.items(), key=lambda x: x[1]["frac"]):
        print(f"  {cat:24} {m['n']:>3} {m['frac']:>7.3f} {m['all']:>7.3f} "
              f"{m['prec']:>7.3f} {m['mrr']:>7.3f}")
    print("  High prec + low recall = finding ONE right document and loading up on it,")
    print("  rather than finding all the documents the question needs.")

    ans = [r["top_score"] for r in rows if r["scoreable"]]
    non = [r["top_score"] for r in rows if not r["scoreable"]]
    if non:
        print("\nCOULD A SIMILARITY THRESHOLD DRIVE REFUSAL?  (feeds DECIDE 4)")
        print(f"  answerable   top-1 score: mean {st.mean(ans):.3f}  "
              f"min {min(ans):.3f}  p10 {sorted(ans)[len(ans)//10]:.3f}")
        print(f"  unanswerable top-1 score: mean {st.mean(non):.3f}  "
              f"max {max(non):.3f}  p90 {sorted(non)[int(len(non)*.9)]:.3f}")
        overlap = max(non) > min(ans)
        print(f"  -> {'OVERLAP: no clean threshold exists. Refusal must come from the prompt.' if overlap else 'SEPARABLE: a threshold could gate refusal.'}")

    worst = sorted([r for r in rows if r["scoreable"]],
                   key=lambda r: (r["recall"][str(k)]["frac"], r["mrr"]))[:8]
    print(f"\nWORST {len(worst)} CASES -- read these, the aggregate hides them")
    for r in worst:
        base = lambda d: d.split("/")[-1]
        hit = {base(h["doc"]) for h in r["retrieved"][:k]}
        missed = [base(d) for d in want[r["id"]] if base(d) not in hit]
        print(f"  {r['id']}  frac {r['recall'][str(k)]['frac']:.2f}  "
              f"mrr {r['mrr']:.2f}  [{r['category']}]")
        print(f"      q:      {r['question'][:82]}")
        print(f"      missed: {missed[:3]}")
        print(f"      got:    " + ", ".join(
            f"{base(h['doc'])} p{h['page']} ({h['score']:.2f})" for h in r["retrieved"][:3]))
    print("\n" + "=" * W)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=DEFAULT.retrieve.k)
    ap.add_argument("--retrieve-k", type=int, default=10,
                    help="how many to actually retrieve; cutoffs are read off this one run")
    ap.add_argument("--name", default="chunks_t512_o10")
    ap.add_argument("--golden", default=str(EVAL_DIR / "golden.jsonl"))
    ap.add_argument("--validate-only", action="store_true")
    a = ap.parse_args()

    try:
        store = VectorStore.load(a.name)
    except FileNotFoundError:
        print(f"no index '{a.name}'. run: python scripts/build_index.py")
        return 1

    cases = [json.loads(l) for l in open(a.golden)]
    cfg = DEFAULT
    rk = max(a.retrieve_k, max(CUTOFFS))

    checks = validate(store, cases, rk, cfg)
    if a.validate_only:
        for name, ok, detail in checks:
            print(f"  {'PASS' if ok else 'FAIL'}  {name}\n        {detail}")
        return 0 if all(c[1] for c in checks) else 1

    rows, usage = run(store, cases, rk, cfg)
    agg = aggregate(rows)
    cats = by_category(rows, a.k)
    report(rows, agg, cats, a.k, store, usage, checks, cases)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out = RESULTS_DIR / f"retrieval-{stamp}.jsonl"
    with open(out, "w") as fh:
        fh.write(json.dumps({"kind": "summary", "k": a.k, "retrieve_k": rk,
                             "config_fingerprint": cfg.fingerprint(),
                             "index": store.meta, "aggregate": agg,
                             "by_category": cats,
                             "checks": [{"name": n, "pass": p, "detail": d} for n, p, d in checks],
                             "embed_usage": usage}) + "\n")
        for r in rows:
            fh.write(json.dumps({"kind": "case", **r}) + "\n")
    print(f"results -> {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
