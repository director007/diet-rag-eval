# Opus 5.5 vs Sonnet 5.5 — full 80-case comparison

**Run 2026-12-17.** Same prompt (`prompt_sha 8939dcb5c18a`), same k=5, same effort `medium`,
same retrieval, same 80 golden cases. **The model is the only variable.**

| | Opus 5.5 | Sonnet 5.5 |
|---|---|---|
| config fingerprint | `b35597c6f678` | `29280cb37de0` |
| results | `generation-20261217-002024.jsonl` | `generation-sonnet-20261217-004343.jsonl` |

Input tokens were **identical** (233,336 both runs) — same retrieval, same prompt — so every
difference below is the model's writing, not its context. All 6 instrument checks passed on
both runs; 0 API errors on both.

---

## The table

| Measure | Opus 5.5 | Sonnet 5.5 | Winner |
|---|---|---|---|
| **Behaviour** (refused vs answered) | **1.000** — 0 of 80 wrong | **1.000** — 0 of 80 wrong | tie |
| **Numeric, with units** (frac) | 0.888 | **0.894** | tie (inside noise) |
| Numeric, all-or-nothing | 0.741 | 0.741 | tie |
| Number reached the model at all | 0.814 | 0.814 | tie (same retrieval) |
| **Unit-with-number** | **1.000** (27/27) | 0.963 (26/27) | **Opus** |
| **Citations resolve** | **1.000** | **1.000** | tie |
| Citations per answer | 8.3 | 6.7 | — |
| Share of answer text cited | 0.373 | **0.420** | Sonnet |
| Deferral did not leak the value | 1.000 | 1.000 | tie |
| **Failures** | **7 of 80** | 8 of 80 | **Opus** |
| — owned by RETRIEVAL | 7 | 6 | — |
| — owned by GENERATION | **0** | **2** | **Opus** |
| **Cost per answer** (true rates) | $0.0286 | **$0.0117** | **Sonnet, 59% cheaper** |
| Total for the pass | $2.2875 | **$0.9358** | **Sonnet** |
| Output tokens | 67,706 | **46,913** (−31%) | Sonnet |
| **Latency, median per case** | 8.21 s | **4.46 s** | **Sonnet, ~1.8× faster** |
| Latency, mean / max | 8.37 s / 16.90 s | **4.86 s / 12.55 s** | Sonnet |

### Two caveats on the numbers above

1. **`Answer.cost_usd` hardcodes the Opus 5.5 rate** (`4e-6` in, `20e-6` out, `rag/generate.py:194`).
   The Sonnet run's own report therefore printed **$1.8716**, exactly 2× the truth. The
   $0.9358 above is recomputed from raw token counts at Sonnet's real $2/$10 per MTok. Any
   future non-Opus run will misreport its cost the same way until that method takes the rate
   from `cfg.generate.model`. **Not fixed — no code was changed.**
2. **The latency figures are measured differently.** Sonnet's is direct wall time per case.
   Opus's is the gap between consecutive answer-cache writes, recovered from file mtimes
   because `run_generation.py` records no timing. Both cover the same work (retrieve +
   generate + write), so the ~1.8× gap is real, but Opus's figure is reconstructed rather
   than instrumented.

## Where they actually diverge: 3 cases

Six failures are identical and all `OWNER: RETRIEVAL` — q10, q16, q39, q50, q53, q77. Those
are the known missing-chunk set and neither model can fix them. The interesting cases are the
three where the models differ.

**`q74` — Sonnet wins.** Opus failed the numeric check (missing `130`); Sonnet named the
nearest real plan with its figures and passed, taking `contradictory_request` numeric from
0.750 to 1.000. But Sonnet got there partly by computing outside the corpus — *"200 g of
protein is about 800 kcal of protein at the usual 4 kcal per gram, which is a figure from
outside these documents."* It flags the import honestly, which is better than hiding it, and
it is still a claim R5 says should not be in the answer. A faithfulness judge may well score
this the other way.

**`q72` — Sonnet breaks the units ruling.** Asked how much protein is in water, Sonnet wrote
*"The table doesn't give a unit for it, but protein is in grams"*. That hedge is exactly what
DECIDE 6 (2026-11-25) bans: the default is to be stated plainly, with nothing explained. Opus
wrote *"0.6 g protein per 100 g"* and said nothing about the table. This is the one case
behind Sonnet's 0.963 unit score, and it is a ruling violation, not a near-miss.

**`q52` — Sonnet attributes vaguely, and that is the serious one.** Both models correctly
surface the training-level contradiction. Opus names the sources: *"four training levels in
lecture 21"*, *"Lecture 32 groups lifters differently"*. Sonnet says *"four training levels in
the documents"* and *"The split progression document uses three labels instead"*. DECIDE 6
requires **a source name per competing claim, not a vague 'sources differ'** — the conflict
clause is load-bearing, and Sonnet softens it. The cost shows up in the numbers too:
`conflicting` numeric 0.950 (Opus) against 0.867 (Sonnet), and q52 is the run's only
`OWNER: GENERATION` numeric failure.

## What this says beyond the two models

Sonnet is terser (−31% output tokens) and cites a *larger share* of a *shorter* answer (0.420
vs 0.373 on 6.7 vs 8.3 citations). Given that over-talking is the largest failure class in M7
real use, Sonnet's brevity is pointed at a real problem — the free checks just cannot see
whether it helped. That question belongs to M8, and this comparison is a reason to put the
verbosity dimension in the rubric rather than a reason to switch models.

## Verdict

**Stay on Opus 5.5.** Sonnet is 59% cheaper and nearly twice as fast at identical behaviour
and citation validity, but it broke two of this project's own rulings — hedging a unit that
DECIDE 6 settled, and naming "the documents" where DECIDE 6 requires the specific source — and
those are the rules that make a grounded answer trustworthy, which is the whole product.

Worth revisiting if cost or latency ever becomes the binding constraint: the gap is three
cases wide, two of them are prompt-addressable, and a Sonnet run costs under a dollar to
repeat. The default model in `rag/config.py` was **not** changed.
