# What verbosity costs — 88-case golden set

Scores: `notes/verbosity-scores-final.csv` (88 rows, **2 pass / 86 fail**).
**Re-marked 2026-12-23/24:** q42, q49 and q57 moved from pass to fail (q42 A, q49 A,
q57 B), and their first-extra sentences were added to the `why` column on 2026-12-24.
Every figure below is recomputed over 86 failures; the 83-failure value is shown beside it.
Runs: `q01`–`q80` from `.claude/hillclimb/rag/generation-20261217-002024.jsonl` (16–17 Dec);
`q81`–`q88` from `.claude/hillclimb/rag/generation-20261221-223235.jsonl` (21 Dec). Both on
config `b35597c6f678` — same model, same prompt, same k.
Answer text: `.claude/hillclimb/rag/answers/b35597c6f678/<id>.json`, field `text`.
Rates: `$4`/MTok in, `$20`/MTok out, **hardcoded** in `rag/generate.py` (`Answer.cost_usd`,
the `claude-opus-5-5` docstring). Not read from an API or a config, so every dollar figure
below moves with that constant and nothing in the pipeline would notice if the real price
changed.

**This note was first written over the original 80. It is now over 88** — the eight
corpus-gap cases `q81`–`q88`, added 2026-12-21 when `decline_gap_general` was promoted. Rows
`q01`–`q80` and their scores are unchanged; every figure below is recomputed, and the old
value is shown beside the new one.

## Method

Unchanged. For each failing row, the `why` column holds the first extra sentence. Locate that
sentence in the answer, take the characters from there to the end as the extra, and scale the
answer's recorded `output_tokens` by that share.

**This is an upper bound.** Where the extra sits mid-answer, everything after it is counted
too, including text that was fine. All 83 `why` snippets were located verbatim; the four
borderline rows (`q14`, `q37`, `q69`, `q76`) keep the judged spans used over 80.

## Headline

| | over 80 (old) | **over 88 (new)** |
|---|---|---|
| cases / fails | 80 / 75 | **88 / 86** |
| output tokens | 67,706 | **72,804** |
| input tokens | 233,336 | **249,964** |
| recorded cost | $2.287464 | **$2.455936** |
| extra output tokens | 31,496 | **37,403** (was 35,875) |
| extra cost | $0.6299 | **$0.7481** (was $0.7175) |
| extra as share of output tokens | 46.52% | **51.38%** (was 49.28%) |
| extra as share of total cost | 27.54% | **30.46%** (was 29.21%) |
| mean saving per answer | $0.007874 | **$0.008501** (was $0.008153) |
| p50 saving per answer (all rows) | $0.006736 (337 tok) | $0.006919 (346 tok) — **NOT recomputed** |
| p50 saving per answer (fails only) | $0.006920 (346 tok) | $0.007045 (352 tok) — **NOT recomputed** |
| at 10,000 answers/day | $78.74/day — $2,362/month | **$85.01/day — $2,550/month** |

**Two rows are NOT recomputed and are marked so above:** both p50 savings. The median needs a
span for every failing row, and the four borderline rows (`q14`, `q37`, `q69`, `q76`) carry
hand-judged spans that are not reproducible from the `why` text. The three figures that depend
on totals rather than per-row order are all recomputed. For the same reason the line below is
left at its 83-failure basis.

Excluding the four borderline rows (84 cases, 83-failure basis): 50.77% of output tokens,
30.41% of cost, $2,518/month — against 47.99% / 28.71% / $2,437 over the equivalent 76.

Every figure moved **up** again, for the same reason as before: the rows added are worse than
the set average. q57 alone is 83% extra.

## The eight new cases, on their own

| | the 8 new | the original 80 |
|---|---|---|
| cases / fails | 8 / **8** | 80 / 75 |
| output tokens | 5,098 | 67,706 |
| recorded cost | $0.1685 | $2.2875 |
| extra output tokens | 4,379 | 31,496 |
| extra cost | $0.0876 | $0.6299 |
| extra as share of output tokens | **85.89%** | 46.52% |
| extra as share of total cost | **51.98%** | 27.54% |
| mean saving per answer | $0.010947 | $0.007874 |
| at 10,000 answers/day | **$3,284/month** | $2,362/month |

**Not one of the eight passes, and on average 86% of each answer is extra.** All eight are
letter A. These are pure corpus-gap questions, where the only correct answer is a decline plus
at most one sentence — so almost everything the bot produces after its first sentence is
surplus by construction. On a question mix weighted toward gaps the way real use is, the
verbosity bill is roughly 1.4× what this set says.

## Distribution

Share of each failing answer that is extra: min 0.047, p25 0.361, p50 0.592, p75 0.792,
max 0.968 — against min 0.047, p25 0.316, p50 0.569, p75 0.768, max 0.938 over 80. The median
failing answer is nearly 60% extra. **These five percentiles are on the 83-failure basis and
are NOT recomputed**, for the reason given above; the three rows added sit at 0.728, 0.154 and
0.832, so the median would move little.

| letter | n (old → new) | extra tokens | extra cost | share of all extra |
|---|---|---|---|---|
| A — facts not asked for | 73 → **75** | 33,713 | $0.6743 | **90.1%** (was 92.0%) |
| E — offers | 3 → 3 | 1,462 | $0.0292 | **3.9%** (was 4.1%) |
| B — said again | 5 → **6** | **1,621** | **$0.0324** | **4.3%** (was 2.2%) |
| C — unasked advice | 2 → 2 | 607 | $0.0121 | **1.6%** (was 1.7%) |
| D — safety boilerplate | 0 → 0 | — | — | — |

**A's grip loosened slightly on the re-mark, and this is the one figure that moved DOWN.** It
is now 75 of 86 failures and **90.1%** of the bill, against 92.0% over 83. The reason is q57:
it is the largest of the three rows added (837 extra tokens, 83% of its answer) and it is a
**B**, which nearly doubles B's share from 2.2% to 4.3%. A is still nine-tenths of the bill and
the conclusion is unchanged — but "92%" is now a stale number and should not be quoted.
D has still never fired, across 88 answers.

Ten most expensive answers: q59 ($0.0259), q17 ($0.0232), q10 ($0.0202), q50 ($0.0197),
q39 ($0.0195), q63 ($0.0195), **q82 ($0.0193, new — 97% extra, the highest share in the set)**,
q75 ($0.0192), q07 ($0.0157), q73 ($0.0157).

The passes are now **2**: q04 and q77. q42, q49 and q57 were re-marked as failures on
2026-12-23.

## The number that is most likely wrong

Unchanged in kind, slightly larger in size. The 88 answers hold 111,759 characters against
72,804 recorded output tokens — **1.54 characters per output token**, where English runs about
4. The config has `thinking: true`, and thinking tokens bill as output but never appear in the
saved answer text, so roughly **62% of output tokens are thinking rather than prose**.

The method above spreads each answer's output tokens evenly across its characters, which
charges the extra text for a share of thinking it did not produce.

| same spans, costed at ~4 chars/token | over 80 (old) | **over 88 (new)** |
|---|---|---|
| extra characters | 47,433 | **58,039** (was 55,231) |
| extra answer-text tokens | ~11,858 | **~14,510** (was ~13,807) |
| extra cost | ~$0.2372 | **~$0.2902** (was ~$0.2762) |
| share of output tokens | 17.51% | **19.93%** (was 18.97%) |
| share of total cost | 10.37% | **11.82%** (was 11.24%) |
| at 10,000 answers/day | ~$889/month | **~$989/month** (was ~$941) |

So the honest range for the monthly figure at 10k/day is now **roughly $990 to $2,550**, up
from $940 to $2,450 over 83 failures and from $890 to $2,360 over 80. The upper end still
assumes trimming the answer also trims thinking
proportionally, and that remains unsettled — measurable by re-running a handful of cases under
a tightened prompt and comparing recorded `output_tokens`, not characters.

## Snippets not found

None. All 83 `why` snippets resolved — 79 matched verbatim in the answer text, 4 by the
borderline judgment carried over from the 80-case pass. No row was dropped.

## Other caveats

- `cost_usd` counts only `input_tokens` and `output_tokens`. Across the 88 the runs also
  recorded **157,845 `cache_read_input_tokens` and 5,571 `cache_creation_input_tokens`**
  (12,999 and 1,857 of those from the 21 Dec pass), which are priced differently and are **not
  in the recorded total at all**. Real spend was higher than $2.455936; the extra-cost
  percentages are shares of an undercounted denominator.
- Per-answer cost is still dominated by input: 249,964 input tokens at $4/MTok is $1.000 of
  the $2.456. Verbosity work cannot touch it.
- Five of the 88 fail the accuracy eval as retrieval misses (q10, q16, q50, q53, q74).
  Verbosity on an answer that was already missing a number is a different finding from
  verbosity on a correct answer; q10 and q50 are among the ten most expensive here, so
  the two problems overlap and should be reported separately. *(Corrected 2026-12-26: this
  read seven, naming q39 and q77 as well. Both now pass the accuracy eval after their answer
  keys were corrected. q39 is still fifth most expensive, but as a correct answer that keeps
  going, not as a retrieval miss.)*
- `q58` is costed on its 16–17 Dec answer, the one in the scored sheet. It was regenerated on
  2026-12-21 after its `expected_answer` was rewritten; that answer is kept separately at
  `.claude/hillclimb/rag/rerun-20261221/q58.json` and is **not** used here.
- The 10,000/day projection assumes this question mix, this retrieval depth (k=5) and this
  prompt. It is a scaling of two short benchmarks, not a forecast — and the eight new cases
  show how much the mix alone moves it.
