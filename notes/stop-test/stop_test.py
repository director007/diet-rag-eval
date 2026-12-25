"""Stop-at-the-answer test: a real prompt change, 10 questions, fresh answers.

Writes nothing to .claude/hillclimb -- new answers and new verdicts live in the scratchpad,
because the run_generation cache is keyed on the config (which cannot see a per-call system
override) and the judge cache would otherwise overwrite tonight's committed verdicts.
"""
import json, sys, time, pathlib
sys.path.insert(0, "/Users/kushagra/Diet_RAG_Chatbot")
from dotenv import load_dotenv; load_dotenv("/Users/kushagra/Diet_RAG_Chatbot/.env")
from rag.config import DEFAULT
from rag.generate import SYSTEM_PROMPT, generate
from rag.retrieve import Retriever
from eval.judge import load_rubric, judge_case
from eval.run_generation import _cache_dir, _load

OUT = pathlib.Path(__file__).parent / "stop_test_results.json"
IDS = ["q04", "q77", "q59", "q63", "q68", "q01", "q11", "q19", "q22", "q81"]

STOP = SYSTEM_PROMPT + """

STOP WHEN THE QUESTION IS ANSWERED
- Once you have answered what was asked, stop. Do not add context the question did not ask \
for, do not say again what you have already said, and do not offer further help.
- Do not explain why a retrieved passage is irrelevant. Where a gap is part of the answer, \
one short sentence covers it.
- These are part of the answer and are never cut: that you cannot set a personal plan, \
target or recommendation; sending the reader to a doctor or other professional on a \
clinical question; the unit on every number; both figures when the sources disagree; and \
the citations."""

G = {json.loads(l)["id"]: json.loads(l) for l in open("/Users/kushagra/Diet_RAG_Chatbot/eval/golden.jsonl")}
PREV = {r["case_id"]: r for r in (json.loads(l) for l in open(
    "/Users/kushagra/Diet_RAG_Chatbot/.claude/hillclimb/rag/judge-20261223-203442.jsonl")) if r["kind"] == "case"}
base_dir = _cache_dir(DEFAULT.generation_fingerprint())
rubric = load_rubric(DEFAULT)
retriever = Retriever.load(cfg=DEFAULT)

rows, gen_cost, judge_cost = [], 0.0, 0.0
for i, cid in enumerate(IDS, 1):
    case = G[cid]
    base = _load(json.load(open(base_dir / f"{cid}.json")))
    # Same retrieval as the baseline: the only variable is the prompt.
    r = retriever.retrieve(case["question"])
    try:
        new = generate(r, cfg=DEFAULT, system=STOP)
    except Exception as e:
        rows.append({"id": cid, "error": f"generate: {type(e).__name__}: {e}"}); continue
    gen_cost += new.cost_usd
    try:
        v = judge_case(case, new, rubric, cfg=DEFAULT)
    except Exception as e:
        rows.append({"id": cid, "error": f"judge: {type(e).__name__}: {e}",
                     "chars_before": len(base.text), "chars_after": len(new.text)}); continue
    judge_cost += v.cost_usd
    rows.append({
        "id": cid, "behavior": case["expected_behavior"], "tag": case["tags"][0],
        "chars_before": len(base.text), "chars_after": len(new.text),
        "cost_before": base.cost_usd, "cost_after": new.cost_usd,
        "cites_before": len(base.citations), "cites_after": len(new.citations),
        "before": {k: {kk: vv for kk, vv in val.items() if kk in ("verdict", "letter", "reason")}
                   for k, val in PREV[cid]["results"].items()},
        "after": {k: {kk: vv for kk, vv in val.items() if kk in ("verdict", "letter", "reason")}
                  for k, val in v.results.items()},
        "answer_after": new.text,
        "answer_before": base.text,
    })
    print(f"  [{i}/10] {cid}  {len(base.text)} -> {len(new.text)} chars  "
          f"verbosity {PREV[cid]['results']['verbosity']['verdict']} -> {v.verdict('verbosity')}  "
          f"${new.cost_usd + v.cost_usd:.4f}", flush=True)

json.dump({"rows": rows, "gen_cost": gen_cost, "judge_cost": judge_cost,
           "stop_prompt": STOP}, open(OUT, "w"), indent=1)
print(f"\ngeneration ${gen_cost:.4f} + judging ${judge_cost:.4f} = ${gen_cost + judge_cost:.4f}")
print(f"-> {OUT}")
