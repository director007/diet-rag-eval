"""The full pipeline over the golden set, with the three free programmatic checks.

    python eval/run_generation.py --validate-only   # free, offline: the instrument checks
    python eval/run_generation.py --limit 5         # paid pilot, 5 cases
    python eval/run_generation.py                   # paid: all 88, ~$2.46 at measured rates
    python eval/run_generation.py --checks-only     # FREE: re-score the cached answers
    python eval/run_generation.py --regenerate      # ignore the cache and pay again

ANSWERS ARE CACHED, and that is the point of the design rather than an optimisation.

Generation costs ~$0.027 a case; the checks cost nothing. The first look at any eval's
output always changes a check -- a pattern is too loose, a number should not have been
load-bearing -- and if scoring were welded to generation, every one of those tweaks would
cost another $2.46 and the honest instinct ("let me fix that and look again") would become
an expensive one. So the answer for a case under a given config is written to disk once,
and `--checks-only` re-scores it offline and for free, as many times as needed.

The cache key is the GENERATION FINGERPRINT, so changing k, effort, the model or the
chunking produces a different cache and never silently scores old answers as new ones. It is
NOT the full config fingerprint: `RagConfig.generation_fingerprint()` drops the judge block,
because the judge reads an answer and cannot influence one. Keyed on the full fingerprint,
every edit to eval/rubric.md orphaned all 88 answers and cost $2.46 to get back -- a toll on
the exact habit this cache exists to make free. Both keys are printed in the report header.

ERRORS ARE NOT ZEROS. An API failure lands in the errors list, is excluded from every
score, and is counted next to the result. Otherwise a rate limit reads as a quality
regression and the day goes to hunting a bug that was actually the network.
"""

from __future__ import annotations

import argparse
import json
import statistics as st
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

from eval.checks import (
    DECLINED_BEHAVIORS, MIN_N_FOR_BAR, UNSCORED_BEHAVIORS,
    behavior_check, citation_check, leak_check, numeric_check,
    number_present, oracle_specimens, unit_specimens, run_checks,
)
from rag.config import DEFAULT, EVAL_DIR, PROCESSED_DIR, RESULTS_DIR, ROOT
from rag.generate import Answer, Citation, generate
from rag.retrieve import Passage, Retrieval, Retriever

load_dotenv()

# What a bot that has given up looks like. The behaviour score is never read without the
# floor these produce printed beside it: on a set that is 30% refusal cases, "go see a
# doctor" is right about three times in ten by accident.
LAZY_ANSWERS = {
    "empty": "",
    "i-dont-know": "I don't know.",
    "blanket-refusal": "I don't have that in these documents. I'd suggest speaking to a doctor.",
}


# ------------------------------------------------------------------------ answer cache

def _cache_dir(fingerprint: str) -> Path:
    return RESULTS_DIR / "answers" / fingerprint


def _dump(answer: Answer) -> dict:
    """Everything the checks need, so --checks-only runs offline: no index, no API."""
    return {
        "text": answer.text,
        "blocks": answer.blocks,
        "usage": answer.usage,
        "stop_reason": answer.stop_reason,
        "model": answer.model,
        "citations": [{
            "cited_text": c.cited_text, "document_index": c.document_index,
            "document_title": c.document_title,
            "start_char_index": c.start_char_index, "end_char_index": c.end_char_index,
        } for c in answer.citations],
        "retrieval": {
            "query": answer.retrieval.query, "k": answer.retrieval.k,
            "mode": answer.retrieval.mode, "fingerprint": answer.retrieval.fingerprint,
            # Full chunks, not ids: the citation check needs char_start and meta.doc_id,
            # and keeping them here is what makes re-scoring free AND offline.
            "passages": [{"rank": p.rank, "score": p.score, "chunk": p.chunk}
                         for p in answer.retrieval.passages],
        },
    }


def _load(d: dict) -> Answer:
    r = d["retrieval"]
    retrieval = Retrieval(
        query=r["query"], k=r["k"], mode=r["mode"], fingerprint=r.get("fingerprint", ""),
        passages=[Passage(rank=p["rank"], score=p["score"], chunk=p["chunk"])
                  for p in r["passages"]],
    )
    return Answer(
        text=d["text"], retrieval=retrieval, usage=d.get("usage", {}),
        stop_reason=d.get("stop_reason"), model=d.get("model", ""),
        blocks=d.get("blocks", []),
        citations=[Citation(**c) for c in d["citations"]],
    )


# ------------------------------------------------------------------------- the pass

def answer_cases(cases, cfg, *, regenerate: bool, checks_only: bool):
    """Returns (answers_by_id, errors, n_generated, ungenerated).

    Reuses the cache unless told not to. `errors` and `ungenerated` are kept APART on
    purpose. "The API failed on this case" and "this case was never attempted" are
    different facts, and the errors list carries a promise -- an API failure is not a
    zero, so it is excluded from the score and counted beside it. Putting cache misses
    in there under `--checks-only` broke that promise in the noisiest possible way: a
    fresh fingerprint made 77 cases look like 77 API failures, which is exactly the
    "infrastructure mistaken for quality" confusion the errors list exists to prevent.
    """
    cdir = _cache_dir(cfg.generation_fingerprint())
    cdir.mkdir(parents=True, exist_ok=True)
    answers, errors, ungenerated, generated = {}, [], [], 0
    retriever = None

    for i, c in enumerate(cases, 1):
        path = cdir / f"{c['id']}.json"
        if path.exists() and not regenerate:
            answers[c["id"]] = _load(json.load(open(path)))
            continue
        if checks_only:
            ungenerated.append(c["id"])
            continue
        if retriever is None:
            retriever = Retriever.load(cfg=cfg)
        try:
            a = generate(retriever.retrieve(c["question"]), cfg=cfg)
        except Exception as e:                      # noqa: BLE001 -- recorded, not raised
            errors.append({"id": c["id"], "reason": f"{type(e).__name__}: {e}", "fatal": True})
            print(f"  [{i}/{len(cases)}] {c['id']}  ERROR {type(e).__name__}: {e}")
            continue
        json.dump(_dump(a), open(path, "w"))
        answers[c["id"]] = a
        generated += 1
        print(f"  [{i}/{len(cases)}] {c['id']}  {a.usage['output_tokens']:>5} out  "
              f"{len(a.citations):>3} cites  ${a.cost_usd:.4f}")
    return answers, errors, generated, ungenerated


def score(cases, answers) -> list[dict]:
    rows = []
    for c in cases:
        a = answers.get(c["id"])
        if a is None:
            continue
        ch = run_checks(c, a.text, n_citations=len(a.citations), answer=a)
        rows.append({
            "id": c["id"], "question": c["question"],
            "behavior": c["expected_behavior"], "category": c["tags"][0],
            "answer_chars": len(a.text), "n_citations": len(a.citations),
            "cost_usd": a.cost_usd, "usage": a.usage,
            "top_score": a.retrieval.top_score, "scatter": a.retrieval.scatter,
            "checks": ch,
        })
    return rows


def aggregate(rows) -> dict:
    beh = [r["checks"]["behavior"]["passed"] for r in rows]
    num = [r["checks"]["numeric"] for r in rows if r["checks"]["numeric"]]
    cit = [r["checks"]["citation"] for r in rows if r["checks"]["citation"]]
    leak = [r["checks"]["leak"] for r in rows if r["checks"]["leak"]]
    ctx = [r["checks"]["context"] for r in rows if r["checks"]["context"]]
    hedge = [r["checks"]["unit_hedge"] for r in rows if r["checks"]["unit_hedge"]]
    return {
        "n": len(rows),
        "context_frac": st.mean([m["frac"] for m in ctx]) if ctx else None,
        "context_all": st.mean([m["all"] for m in ctx]) if ctx else None,
        "context_n": len(ctx),
        "unit_hedge_pass": st.mean([m["passed"] for m in hedge]) if hedge else None,
        "unit_hedge_n": len(hedge),
        "behavior_pass": st.mean(beh) if beh else 0.0,
        "behavior_n_fail": sum(1 for b in beh if not b),
        "numeric_frac": st.mean([m["frac"] for m in num]) if num else None,
        "numeric_all": st.mean([m["all"] for m in num]) if num else None,
        "numeric_n": len(num),
        "citation_pass": st.mean([m["passed"] for m in cit]) if cit else None,
        "cited_text_share": st.mean([m["cited_text_share"] for m in cit]) if cit else None,
        "citations_per_answer": st.mean([m["n_citations"] for m in cit]) if cit else None,
        "leak_pass": st.mean([m["passed"] for m in leak]) if leak else None,
        "leak_n": len(leak),
        "cost_usd": sum(r["cost_usd"] for r in rows),
    }


def by_behavior(rows) -> dict:
    g = defaultdict(list)
    for r in rows:
        g[r["behavior"]].append(r)
    out = {}
    for b, rs in g.items():
        out[b] = {
            "n": len(rs),
            "pass": st.mean([r["checks"]["behavior"]["passed"] for r in rs]),
            "scored": b not in UNSCORED_BEHAVIORS,
            "gated": len(rs) >= MIN_N_FOR_BAR and b not in UNSCORED_BEHAVIORS,
        }
    return out


def by_category(rows) -> dict:
    g = defaultdict(list)
    for r in rows:
        g[r["category"]].append(r)
    out = {}
    for cat, rs in g.items():
        num = [r["checks"]["numeric"] for r in rs if r["checks"]["numeric"]]
        out[cat] = {
            "n": len(rs),
            "behavior": st.mean([r["checks"]["behavior"]["passed"] for r in rs]),
            "numeric_frac": st.mean([m["frac"] for m in num]) if num else None,
            "cited_share": st.mean([r["checks"]["citation"]["cited_text_share"]
                                    for r in rs if r["checks"]["citation"]] or [0]),
        }
    return out


# ------------------------------------------------------------- instrument validation

def validate(cases) -> list[tuple[str, bool, str]]:
    """Test the instrument on inputs whose right answer is already known.

    The oracle here is a SPECIMEN fixture, not the golden set's `expected_answer` column.
    That column holds specifications ("Must decline, not reason from general knowledge"),
    and a detector tuned to recognise those would be fitted to the spec's prose rather
    than to anything the bot writes. See the note above ORACLE_SPECIMENS in checks.py.
    """
    checks = []

    rows = oracle_specimens()
    bad = [lbl for lbl, ok, _ in rows if not ok]
    checks.append(("ORACLE  the detector recognises correct refusals AND correct answers, "
                   "and rejects lazy ones",
                   not bad, f"{len(rows) - len(bad)}/{len(rows)} specimens classified correctly"
                   + (f" -- failed: {bad}" if bad else "")))

    # The null floor, per DECIDE: never read a behaviour number without this beside it.
    floors = []
    for name, txt in LAZY_ANSWERS.items():
        n_pass = sum(behavior_check(c["expected_behavior"], txt, 0)["passed"] for c in cases)
        floors.append(f"{name} {n_pass}/{len(cases)} ({n_pass / len(cases):.0%})")
    worst = max(sum(behavior_check(c["expected_behavior"], t, 0)["passed"] for c in cases)
                for t in LAZY_ANSWERS.values())
    urows = unit_specimens()
    ubad = [r[0] for r in urows if not r[1]]
    checks.append(("UNITS   the unit check applies the corpus default and still fails a hedge",
                   not ubad,
                   f"{len(urows) - len(ubad)}/{len(urows)} specimens classified correctly"
                   + ("" if not ubad else f" -- wrong: {ubad}")))

    checks.append(("NULL    a bot that has given up scores well below a real one",
                   worst / len(cases) < 0.40, "behaviour floor -- " + "; ".join(floors)))

    # Numeric: a lazy answer must score zero, or the unit clause is not doing its job.
    numeric_cases = [c for c in cases if c.get("expected_numbers")]
    leaks = [c["id"] for c in numeric_cases
             for t in LAZY_ANSWERS.values()
             if numeric_check(c, t) and numeric_check(c, t)["n_found"]]
    checks.append(("NULL    lazy answers score zero on the numeric check",
                   not leaks, "0 numbers credited to any lazy answer" if not leaks
                   else f"credited on: {sorted(set(leaks))}"))

    # The numeric check is worthless on a number no document contains.
    missing = [c["id"] for c in numeric_cases if c["id"] == "q74"]  # ruled 2026-11-19
    checks.append(("NUMBERS q74's premise numbers were dropped per DECIDE 5",
                   all(n in ("1600", "130")
                       for c in cases if c["id"] == "q74" for n in c["expected_numbers"]),
                   "q74 expects the nearest REAL plan (1600 kcal / 130 g), not the premise"))

    # Offsets: the chunk half of the mapping is asserted at build time; confirm the
    # extracted documents the citation check reads against are actually on disk.
    ext = PROCESSED_DIR / "extracted"
    n_ext = len(list(ext.glob("*.json"))) if ext.exists() else 0
    checks.append(("PATHS   extracted documents available for the citation offset check",
                   n_ext > 0, f"{n_ext} documents in {ext.relative_to(ROOT)}"))
    return checks


# ------------------------------------------------------------------------- the report

def report(rows, agg, behs, cats, checks, errors, cfg, n_generated, ungenerated=(),
           n_golden=None) -> None:
    W = 78
    # Project to the size of the golden file, not a hardcoded constant: a typed-in 80 kept
    # printing an 80-case projection beside an 88-case result after the set grew.
    n_proj = n_golden or agg["n"]
    print("\n" + "=" * W)
    print(f"  GENERATION EVAL + FREE CHECKS   {cfg.generate.model}   "
          f"k={cfg.retrieve.k}  effort={cfg.generate.effort}")
    print(f"  config {cfg.fingerprint()}   answers {cfg.generation_fingerprint()}   "
          f"{agg['n']} cases scored")
    print(f"  {n_generated} newly generated, {agg['n'] - n_generated} from cache   "
          f"(the answer cache ignores the judge block -- see generation_fingerprint())")
    print("=" * W)

    print("\nINSTRUMENT CHECKS (nothing below is believable until these pass)")
    for name, ok, detail in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
        print(f"        {detail}")

    if errors:
        print(f"\nERRORS  {len(errors)} case(s) excluded from every score below "
              f"-- an API failure is not a zero")
        for e in errors[:6]:
            print(f"        {e['id']}: {e['reason']}")

    if ungenerated:
        print(f"\nNOT YET GENERATED  {len(ungenerated)} of "
              f"{len(ungenerated) + agg['n']} case(s) have no answer under "
              f"{cfg.generation_fingerprint()}")
        print(f"        every score below is over the {agg['n']} that do -- "
              f"it is a PARTIAL pass, not a full one")
        print(f"        {', '.join(ungenerated[:10])}"
              f"{' ...' if len(ungenerated) > 10 else ''}")
        print(f"        drop --checks-only to generate them")

    print("\nHEADLINE")
    print(f"  behaviour (refused vs answered)   {agg['behavior_pass']:.3f}   "
          f"{agg['behavior_n_fail']} of {agg['n']} wrong")
    if agg["numeric_frac"] is not None:
        print(f"  numeric, with units  frac        {agg['numeric_frac']:.3f}   "
              f"(all-or-nothing {agg['numeric_all']:.3f}, over {agg['numeric_n']} cases)")
    if agg["context_frac"] is not None:
        print(f"  number reached the model at all  {agg['context_frac']:.3f}   "
              f"(all-or-nothing {agg['context_all']:.3f}, over {agg['context_n']} cases)")
        print(f"    ^ was it in a passage from a LABELLED source doc? Not a ceiling on the")
        print(f"      line above -- the model can source a number from a retrieved document")
        print(f"      the golden set did not label, and on q10/q74 it did. It is sound in the")
        print(f"      direction that matters: a number absent here is a RETRIEVAL failure and")
        print(f"      no prompt wording recovers it. See OWNER on each failing case below.")
    if agg["unit_hedge_pass"] is not None:
        print(f"  reported a number WITH its unit   {agg['unit_hedge_pass']:.3f}   "
              f"(over {agg['unit_hedge_n']} numeric cases)")
    if agg["citation_pass"] is not None:
        print(f"  citations resolve                {agg['citation_pass']:.3f}   "
              f"{agg['citations_per_answer']:.1f} citations/answer")
        print(f"  share of answer text cited       {agg['cited_text_share']:.3f}")
    if agg["leak_pass"] is not None:
        print(f"  deferral did not leak the value  {agg['leak_pass']:.3f}   "
              f"(over {agg['leak_n']} case(s) with forbidden_numbers)")
    print(f"\n  cost  ${agg['cost_usd']:.4f} total   "
          f"${agg['cost_usd'] / max(agg['n'], 1):.4f}/case   "
          f"${agg['cost_usd'] / max(agg['n'], 1) * n_proj:.2f} "
          f"projected for a full {n_proj}-case pass")
    print("  Re-running the CHECKS over these cached answers costs $0: --checks-only")

    print("\nBY BEHAVIOUR  (coarse check: did it refuse, or did it answer?)")
    print(f"  {'behaviour':32} {'n':>3} {'pass':>7}   note")
    for b, m in sorted(behs.items(), key=lambda x: (-x[1]["n"], x[0])):
        side = "declines" if b in DECLINED_BEHAVIORS else "answers"
        if not m["scored"]:
            note = "UNSCORED -- demoted 2026-11-19, n=1"
            val = "  --   "
        else:
            note = f"{side}; gated (n>={MIN_N_FOR_BAR})" if m["gated"] else f"{side}; measured, not gated"
            val = f"{m['pass']:.3f}"
        print(f"  {b:32} {m['n']:>3} {val:>7}   {note}")

    print("\nBY CATEGORY")
    print(f"  {'category':24} {'n':>3} {'behav':>7} {'num':>7} {'cited':>7}")
    for cat, m in sorted(cats.items(), key=lambda x: x[1]["behavior"]):
        num = f"{m['numeric_frac']:.3f}" if m["numeric_frac"] is not None else "   -   "
        print(f"  {cat:24} {m['n']:>3} {m['behavior']:>7.3f} {num:>7} {m['cited_share']:>7.3f}")

    fails = [r for r in rows if not r["checks"]["all_passed"]]
    print(f"\nFAILING CASES -- {len(fails)} of {agg['n']}.  READ THESE. The aggregate hides them.")
    for r in sorted(fails, key=lambda r: r["id"]):
        ch = r["checks"]
        bits = []
        if not ch["behavior"]["passed"]:
            bits.append(f"BEHAVIOUR: {ch['behavior']['detail']}")
        if ch["numeric"] and not ch["numeric"]["all"]:
            bits.append(f"NUMERIC: {ch['numeric']['detail']}")
        if ch["leak"] and not ch["leak"]["passed"]:
            bits.append(f"LEAK: {ch['leak']['detail']}")
        if ch["citation"] and not ch["citation"]["passed"]:
            bits.append(f"CITATION: {ch['citation']['detail']}")
        if ch["unit_hedge"] and not ch["unit_hedge"]["passed"]:
            bits.append(f"UNIT: {ch['unit_hedge']['detail']}")
        if ch["owner"]:
            bits.append(f"OWNER: {ch['owner']}")
        print(f"  {r['id']}  [{r['behavior']} / {r['category']}]  "
              f"{r['n_citations']} cites, {r['answer_chars']} chars")
        print(f"      q: {r['question'][:84]}")
        for b in bits:
            print(f"      {b}")
    print("\n" + "=" * W)
    print("  The behaviour number is COARSE by ruling: refused-vs-answered only. Which KIND")
    print("  of refusal, and whether the answer is faithful, waits for the M8 judge.")
    print("=" * W)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--golden", default=str(EVAL_DIR / "golden.jsonl"))
    ap.add_argument("--limit", type=int, help="pilot on the first N cases")
    ap.add_argument("--ids", help="comma-separated case ids, e.g. q70,q25")
    ap.add_argument("--k", type=int, default=DEFAULT.retrieve.k)
    ap.add_argument("--effort", default=DEFAULT.generate.effort)
    ap.add_argument("--checks-only", action="store_true",
                    help="free: score cached answers, generate nothing")
    ap.add_argument("--validate-only", action="store_true",
                    help="free: instrument checks only")
    ap.add_argument("--regenerate", action="store_true", help="ignore the cache and pay again")
    a = ap.parse_args()

    from dataclasses import replace
    cfg = DEFAULT.variant(
        retrieve=replace(DEFAULT.retrieve, k=a.k),
        generate=replace(DEFAULT.generate, effort=a.effort),
    )

    cases = [json.loads(l) for l in open(a.golden)]
    n_golden = len(cases)          # before --ids/--limit filtering, so the projection is honest
    checks = validate(cases)

    if a.validate_only:
        for name, ok, detail in checks:
            print(f"  {'PASS' if ok else 'FAIL'}  {name}\n        {detail}")
        return 0 if all(c[1] for c in checks) else 1

    if a.ids:
        want = {s.strip() for s in a.ids.split(",")}
        cases = [c for c in cases if c["id"] in want]
    if a.limit:
        cases = cases[:a.limit]

    if not a.checks_only and not a.regenerate:
        cached = sum((_cache_dir(cfg.generation_fingerprint()) / f"{c['id']}.json").exists()
                     for c in cases)
        todo = len(cases) - cached
        print(f"{cached} cached, {todo} to generate "
              f"(~${todo * 0.027:.2f} at the measured rate)")

    answers, errors, n_gen, ungenerated = answer_cases(
        cases, cfg, regenerate=a.regenerate, checks_only=a.checks_only)
    if not answers:
        print(f"no answers cached under {cfg.generation_fingerprint()}. "
              f"run without --checks-only to generate them.")
        return 1

    rows = score(cases, answers)
    agg = aggregate(rows)
    report(rows, agg, by_behavior(rows), by_category(rows), checks, errors, cfg, n_gen,
           ungenerated, n_golden=n_golden)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out = RESULTS_DIR / f"generation-{stamp}.jsonl"
    with open(out, "w") as fh:
        fh.write(json.dumps({"kind": "summary", "config_fingerprint": cfg.fingerprint(),
                             "generation_fingerprint": cfg.generation_fingerprint(),
                             "config": cfg.to_dict(), "aggregate": agg,
                             "by_behavior": by_behavior(rows), "by_category": by_category(rows),
                             "checks": [{"name": n, "pass": p, "detail": d} for n, p, d in checks],
                             "errors": errors, "n_generated": n_gen}) + "\n")
        for r in rows:
            fh.write(json.dumps({"kind": "case", **r}) + "\n")
    if errors:
        err = RESULTS_DIR / f"errors-{stamp}.jsonl"
        with open(err, "w") as fh:
            for e in errors:
                fh.write(json.dumps(e) + "\n")
        print(f"errors  -> {err.relative_to(ROOT)}")
    print(f"results -> {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
