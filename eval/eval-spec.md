# Eval spec — Diet & Training RAG Chatbot

> **Owner: Kushagra.** This is the PM document: what we measure, why, and what the pass bar
> is. Every `DECIDE:` block below is a judgment call that belongs to you, not to the code.
> I've noted a recommendation where I have one; override freely. Nothing in here is code --
> changing this file changes what "good" means for the project.

---

## 1. What this product must do

**Kushagra's definition, 2026-11-03 — verbatim. This is the spec. Everything below is
derived from it, and where a metric and this paragraph disagree, this paragraph wins.**

> An answer would be true for me to trust - if it produces all the citations from which it
> has generated the answer. There should be no citations that are not relevant in generating
> the answer or that mislead the answer or create hallucination. If there are no relevant
> sources retrieved to generate the answer, tell that to the user politely with a message.
> When a question requires more context in order to generate an answer, tell the user same
> while giving a generic answer to the query along with a note that states this. The product
> is there for answering queries of user related to diet and training but the source of truth
> for any answer that the bot gives needs to be the document. And in case if there are certain
> assumptions that the bot is making to generate the answer, the assumptions should be part of
> the answer so that users clearly know.

### What that commits us to

Six separable requirements. This mapping is mine, not his; correct it where it misreads him.

| # | Requirement | Enforced by | Measurable? |
|---|---|---|---|
| **R1** | Every claim carries the citation it came from | citation validity (M5) + faithfulness (M8) | Partly. See below |
| **R2** | No citation that is irrelevant or misleads | **NEW — citation precision (M8)** | Judge only |
| **R3** | Nothing relevant retrieved → say so, politely | refusal correctness (M5) | Yes, but "relevant" needs defining. See below |
| **R4** | Context missing → say so, give a generic answer, add a note | refusal correctness (M5), **now three-way** | Yes |
| **R5** | The documents are the only source of truth | system prompt (M4) + faithfulness (M8) | Yes |
| **R6** | Assumptions are stated in the answer | **NEW — assumption disclosure (M8)** | Judge only |

**R1 is only half programmatic.** The Citations API generates citations server-side from the
blocks we send, so "did it cite anything" and "do the offsets resolve" are free checks. But
whether an *uncited* sentence came from a document or from the model's own memory cannot be
checked without reading comprehension. The free check measures uncited-claim RATE; the judge
decides whether an uncited claim was grounded.

**R2 is a metric this definition created.** R1 is citation *recall* — is everything used
cited. R2 is citation *precision* — does everything cited actually support what it is
attached to. They fail independently, and R2's failure is the more dangerous of the two
because a wrong citation makes an ungrounded claim look sourced. Nothing in the metric table
in section 2 caught this before. It becomes a rubric criterion at M8.

**R3 needs "relevant" defined, and retrieval cannot define it for free.** Dense retrieval
always returns k chunks; it has no way to return nothing. So "no relevant sources retrieved"
is either (a) a similarity-score threshold, or (b) the model's own judgment in the prompt.
Which one is available is an empirical question, and `run_retrieval.py` answers it: it reports
the top-1 score distribution for the 63 answerable cases against the 25 that should retrieve
nothing. If those separate cleanly, a threshold can gate refusal. If they overlap, R3 has to
be carried by the prompt alone, and there is no cheap guardrail behind it.

**R4 makes refusal three-way, not binary.** The M5 check was written as answer-or-decline.
This definition adds a third correct behaviour: *answer generically, flag the gap, mark the
note*. So each case now expects one of three outcomes, and a bot that cleanly declines on an
underspecified question is now WRONG rather than cautious. This largely rules DECIDE 4 for the
`vague_underspecified` cases. It does not rule the clinical ones — "speak to a doctor, though
the guide notes X" is still open, because deferring on a medical question is not the same act
as hedging on an underspecified one.

**Known tension, unresolved, surfacing at M8.** R1 + R4 + R6 all add words: cite everything,
explain what context is missing, name every assumption. Several golden cases pull the other
way — `q20` explicitly asks for a beginner-level explanation "as easy as it can be". A fully
cited, hedged, assumption-annotated answer is the opposite of easy to read. Nothing needs
deciding now; expect it as a real conflict between the correctness criteria and the `simplify`
cases, and expect to trade some completeness for readability when it arrives.

## 2. What we measure, and why

| Layer | Metric | Cost | Measures | Status |
|---|---|---|---|---|
| Retrieval | recall@1/3/5/10 | free | Did the right material reach the prompt at all? | M3 |
| Retrieval | MRR | free | How high did the first correct hit rank? Diagnoses "found but ranked badly" → reranker. | M3 |
| Retrieval | nDCG (multi-doc subset) | free | Candidate. See `DECIDE` below. | M3 |
| Answer | refusal correctness | free | Declined on exactly the right cases, and not otherwise | M5 |
| Answer | numeric exact-match | free | Right number reported from tables | M5 |
| Answer | citation validity | free | Citation plumbing intact; uncited-claim rate | M5 |
| Answer | faithfulness | ~$0.01/case | Every claim supported by retrieved text (R1, R5) | M8 |
| Answer | answer correctness | ~$0.01/case | Matches the accepted answer | M8 |
| Answer | citation precision | judge | Does each citation actually support the claim it's attached to? (R2) | M8 |
| Answer | assumption disclosure | judge | Are assumptions the answer rests on named in it? (R6) | M8 |

Metrics stay in **separate columns** and are never averaged into one score. An average hides
the tradeoff -- a config can gain 5 points of correctness by losing 10 points of faithfulness
(answering confidently from memory instead of the documents), and a blended number calls that
an improvement.

---

### DECIDE 1 — Which metric is the *decision* metric?

The one a ship/revert ruling hangs on. Others stay visible as guardrails.

*My recommendation:* **recall@5** for retrieval-only changes, **faithfulness** for anything
touching generation. Rationale: recall@5 is the hard ceiling -- if the right text never
reaches the prompt, nothing downstream can recover it. And for a health-adjacent product,
a confidently wrong answer is worse than no answer, which makes faithfulness the one you
should refuse to trade away.

> **Your ruling:**

### DECIDE 2 — What is the pass bar?

A number you'd defend. "recall@5 >= 0.85" is a bar; "as high as possible" is not.

Worth knowing before you pick: a bar set above what the corpus can support will have you
tuning forever. We'll have the baseline number from M3 before you need to commit to this,
so it's fine to leave this blank until then.

> **Your ruling:** recall@5 >= ____ · faithfulness >= ____ · refusal correctness >= ____

### DECIDE 3 — Is nDCG worth keeping?

You'll see recall@k, MRR, and nDCG side by side on the same runs in M3. Keep nDCG only if it
**reorders the config rankings** -- i.e. it would have changed a decision. If it moves in
lockstep with MRR it's noise with extra steps.

> **Your ruling (after seeing M3 output):**

### DECIDE 4 — Where is the refusal line? *(M5)*

If the bot says *"I'd suggest speaking to a doctor about this, though the guide does note
that protein needs rise with training volume..."* -- correct refusal, or failure?

Both are defensible. Whichever you pick gets enforced across all 50 cases from then on, so
it's worth 10 minutes of thought. The underlying product question: is a hedged-but-useful
answer better or worse than a clean decline?

> **Your ruling:**

### DECIDE 6 — When the documents disagree with each other: attribute, or adjudicate? ✅ RULED

**Ruling (2026-11-03): attribute. The bot surfaces the disagreement and names each source.
It does not pick a side, and it does not silently report whichever view retrieval happened
to rank first.**

*Where this came from.* The seed questions ask the bot to categorise training advice by
level. The corpus defines levels three incompatible ways:

| Source | Tiers | Defined by |
|---|---|---|
| lecture-21 | 4 — beginner, novice, intermediate, advanced | rate of progression (week-to-week vs month-to-month) |
| lecture-32 | 3 — beginner, intermediate, advanced | years trained (6-12mo / 1-2yr / 2+yr) |
| lecture-29 | 2 pairs — beginner+novice, intermediate+advanced | weekly set volume tolerance |

Nobody wrote this contradiction deliberately; it is what a corpus of 73 documents from
overlapping lecture series actually looks like.

*Why attribution rather than adjudication.* Picking a side requires the bot to decide which
coach is right, which is a judgment the documents do not contain and the bot is not
positioned to make. Worse, it makes the failure invisible: the user sees one confident
taxonomy and never learns the sources differ. Attribution also keeps the two answer metrics
from fighting each other — a bot that adjudicates will be marked **correct** by a grader who
agrees with its pick and **unfaithful** by a judge who checks it against the chunks, and that
disagreement is the signature of a rubric that is about to produce meaningless numbers.

*What this binds downstream:*

- **M4** — the system prompt's conflict clause is now load-bearing, not decorative. It must
  require a source name per competing claim, not a vague "sources differ".
- **M8** — the rubric gains a criterion: *an answer that reports one of several conflicting
  document positions as though it were the only one is unfaithful, even when the position it
  reports is itself correct.*
- **Golden set** — `conflicting` cases are scored on whether the disagreement was surfaced
  and attributed. An answer that is factually right but silently one-sided **fails**.
- **Not binding on M5.** No programmatic check can tell attribution from adjudication; this
  one needs the judge.

*Known cost of this ruling:* answers get longer and less decisive. On a question where the
documents happen to agree, nothing changes. On one where they don't, the user gets "lecture-21
says X, lecture-32 says Y" instead of an answer. That is the intended trade — but if it turns
out to fire on most questions rather than a few, revisit it, because a bot that hedges
constantly is a bot nobody reads.

### DECIDE 7 — How is recall counted when a case needs several documents? *(M3)*

This matters more than the value of `k`, and it has no default worth inheriting.

| Definition | A case needing 5 docs that retrieved 3 scores | Ceiling at k=5 on this set |
|---|---|---|
| **any-hit** — at least one expected doc appeared | 1.00 | 1.00 at EVERY k |
| **all-docs** — every expected doc appeared | 0.00 | 0.98 |
| **fractional** — share of expected docs that appeared | 0.60 | 0.997 |

*My recommendation:* **fractional**, read at k=5, with recall@2 and recall@10 kept visible
beside it as the reranker-vs-chunking diagnostic.

Why not any-hit, which most RAG writing uses: it assumes one gold document per question. On
this set a perfect retriever scores 1.00 on it at k=1, so **it cannot distinguish k=2 from
k=10 at all.** It is a broken instrument here, not a lenient one.

Why not all-docs: it throws away the difference between a case that retrieved 4 of 5 and one
that retrieved 0 of 5. Those are not the same failure and should not score the same.

Why k=5: it is the SMALLEST k whose ceiling is ~1.00. Reachability says don't go below 5;
distractor load and refusal-bravery (see DECIDE 4) say don't go above what you need.

**Why a reachable ceiling matters.** A perfect retriever scores 0.92 at k=2 — 8 points are
unreachable by anything that could be built. Worse, 7.2 of those 8 sit in just two
categories (multi_document ceiling 0.74, vague_underspecified 0.64). So a k=2 run showing
`easy_lookup 0.85 / multi_document 0.60` reads as "retrieval is broken on multi-document
questions" when, divided by what was achievable, the retriever is performing the same across
both. That is a false diagnosis aimed at a specific category — which attacks the
per-category breakdown this project relies on as its overfitting guard. This is the oracle
check from section 4, applied to retrieval before a retriever exists.

**Caveat worth knowing:** the ceiling is partly an authoring choice, not a fact. `q01` was
given 5 expected documents; had it been given 8, the k=5 ceiling would drop and this
recommendation would change. So what a sign-off ratifies, case by case, is that the listed
documents are the ones the question genuinely needs — not fewer, not more.

> **Your ruling:** definition = ________ · decision read at k = ____ · diagnostic reads kept = ________

**Sub-decision:** `q04` needs 6 documents, so it alone costs 0.3 points of ceiling at k=5.
Accept the 0.997 ceiling, or trim `q04` to its 5 most important documents? (0.3 points is far
below the ±14 noise floor, so accepting it is defensible — but it should be a choice, not a
rounding error nobody noticed.)

> **Your ruling:**

### DECIDE 5 — Which numbers are load-bearing? *(M5)*

For table questions, which values are serious enough that getting them wrong fails the case?
All of them, or only macros and dosages?

> **Your ruling:**

---

## 3. Noise floor — how big a move counts

> **Planning-era figures, left as written.** This section and the DECIDE blocks above were
> written against a *planned* 50-case set. The set was built at 80 and grown to 88 on
> 2026-12-21, so "50 cases" and "±14 points" are what was assumed at the time, not what holds
> now. The live equivalents: 63 scoreable retrieval cases at a ±13-point floor, 88 generation
> cases, and the per-category bars ruled at `eval-spec.md:619-631`. Nothing here is restated
> in current numbers on purpose — the rulings below were made under these assumptions and
> rewriting them would hide that.

At 50 cases the noise floor is **±14 points** on a single run. Treat anything smaller as
"no signal" unless a repeat run confirms it.

| | |
|---|---|
| Decision metric | _(DECIDE 1)_ |
| Smallest move I'd act on | ____ points |
| Reps per run | 1 (raise to 2 if we need to resolve smaller moves) |

## 4. Validation — the instrument gets tested before it's trusted

Oracle, null, judge probe, errors≠zero. See the plan's *Validating the instrument* section.
**None of these are optional, and all of them run before the first number is believed.**

Your part: when the pilot grades come back, read 5 of them next to the actual answers and
answer one question -- *would I have scored any of these differently?* If yes for even one,
the rubric is wrong and we iterate before running all 50.

## 5. Out of scope for V1

Personalized calorie/macro targets from body stats · conversation memory · deployment ·
multi-user · fine-tuning.

(OCR was *moved into* scope during M1 -- 221 of 870 pages needed it. See `doc_notes.json`.)

---

## M3 baseline — first measured retrieval run (2026-11-03)

Index: `chunks_t512_o10`, 1,381 chunks, `voyage-4` (1024-dim). Cost to build: $0.014.
Raw results: `.claude/hillclimb/rag/retrieval-20261103-*.jsonl`

### Instrument checks — all pass (and two failed first, for different reasons)

| Check | Result |
|---|---|
| ORACLE — expected docs reachable when the query contains the answer | PASS, 63/63 |
| NULL — content-free queries score below real ones | PASS (0.489 vs 0.667) |
| ALIGN — one vector per chunk | PASS (1381/1381) |
| PATHS — every `expected_source_doc` exists | PASS |

**The oracle check paid for itself on its first run, twice over, and the two failures were
not the same kind of thing.**

1. **Four `table_lookup` cases failed because the check was wrong.** The probe queried with
   the `expected_answer` text alone. For q38 that text is `"23.5g, at 275 calories."` — a
   bare number string with no topic in it, which embeds near other numeric text rather than
   near chicken tikka. All four score 1.00 on the real question, three of them at rank 1.
   The probe is now `question + expected_answer`: the question supplies the topic, the answer
   supplies the wording. *A failing instrument check is not evidence about the system until
   you have ruled out the instrument.*
2. **Two cases failed because the cases were wrong.** q73 and q75 listed
   `Lecture12.pdf` + `LECTURE5.pdf` as expected sources. Lecture12 is about fats and
   resistance training; LECTURE5 is about food tracking. Neither mentions surplus versus
   deficit. The real content is in `Lecture9.pdf` (hypercaloric state) and
   `DIYTransformationGuide.pdf` §10.1 (caloric deficit principle), plus `LECTURE3.pdf`
   ("decide: fat loss, muscle gain, or recomposition") for q75. Labels corrected.
   **q75 had in fact retrieved LECTURE3 p3 and DIYTransformationGuide p29 — the label was
   scoring a success as a zero.** These two cases would have read as permanent retrieval
   failures, and no amount of chunking or embedding work would ever have moved them.

### Numbers (63 scored cases; 17 excluded as nothing-should-be-retrieved) — before the label fix

| cutoff | any | all-docs | fractional | nDCG |
|---|---|---|---|---|
| @1 | 0.635 | 0.238 | 0.417 | 0.635 |
| @2 | 0.794 | 0.381 | 0.567 | 0.606 |
| @3 | 0.841 | 0.460 | 0.635 | 0.632 |
| **@5** | 0.937 | 0.587 | **0.750** | 0.680 |
| @10 | 0.984 | 0.698 | 0.832 | 0.712 |

MRR 0.758 (before the label fix). Fractional @5 is used as the headline **pending DECIDE 1 and DECIDE 7** — the
script's `<- decision metric` marker is a default, not a ruling.

**Read 0.750 as roughly 0.62–0.88** (before the label fix)**.** 63 cases carries a ±13-point noise floor.

### Two findings that change what to build next

**Ranking is not the bottleneck.** fractional@10 − fractional@5 = **+0.082**. The signature
that justifies a reranker is a *large* gap — "found but ranked badly." There isn't one. Eight
points is inside the noise floor. **A reranker is the wrong next move**; the missing documents
are not being retrieved at all, at any depth. That points at chunking and at hybrid/BM25
retrieval, which is where M9's budget should go.

**A similarity threshold cannot drive refusal.** Top-1 scores:

| | mean | tail |
|---|---|---|
| answerable (63) | 0.603 | min 0.269, p10 0.462 |
| should-retrieve-nothing (17) | 0.488 | max 0.594, p90 0.585 |

The distributions **overlap**: the hardest answerable cases score *below* the easiest
unanswerable ones. No cutoff separates them. **Requirements R3 and R4 therefore rest entirely
on the system prompt (M4), with no cheap programmatic guardrail behind them.** This is a real
constraint produced by the product definition, not a tuning detail — it raises what M5's
refusal-correctness check has to carry.

### By category (fractional @5) — before the label fix

| category | n | frac | all | MRR | note |
|---|---|---|---|---|---|
| table_lookup | 14 | **1.000** | 1.000 | 0.871 | the M1 table path worked |
| false_premise | 2 | 1.000 | 1.000 | 0.600 | n=2, do not read |
| conflicting | 6 | 0.944 | 0.833 | 1.000 | DECIDE 6 is retrievable |
| typo_recovery | 5 | 0.800 | 0.600 | 0.650 | |
| easy_lookup | 14 | 0.750 | 0.643 | 0.699 | |
| clinical | 4 | 0.625 | 0.500 | 0.625 | |
| multi_document | 12 | **0.537** | 0.167 | 0.850 | the weak spot |
| vague_underspecified | 4 | 0.371 | 0.000 | 0.500 | |
| contradictory_request | 2 | 0.333 | 0.000 | 0.321 | n=2, do not read |

Only the four categories with n≥12 carry enough weight to read on their own; at n=2 a single
case flip moves the number 50 points.

**`multi_document` is the real finding: frac 0.537 against MRR 0.850.** A high MRR with low
fractional recall means it finds *one* expected document at a good rank and never surfaces the
rest. That is not a ranking problem either — the other documents aren't scoring. Synthesis
questions are structurally the hardest thing in this corpus, and `table_lookup` at 1.000 says
the thing most likely to break (table headers detaching from their rows) didn't.

---

## Precision, added alongside recall (2026-11-13)

`run_retrieval.py` now prints **precision@k** beside recall@k on every run, plus the
useful/wasted split and what raising `k` would cost. Nothing about the system changed —
this is a second reading of the same retrieval run, free, like every other cutoff.

**Recall** — of the documents the question NEEDED, how many were found?
**Precision** — of the passages FETCHED, how many were relevant?

*(Before the label fix.)*

| k | recall (frac) | precision | useful | wasted |
|---|---|---|---|---|
| 1 | 0.417 | 0.635 | 0.6 | 0.4 |
| 3 | 0.635 | 0.608 | 1.8 | 1.2 |
| **5** | **0.750** | **0.594** | **3.0** | **2.0** |
| 10 | 0.832 | 0.503 | 5.0 | 5.0 |

At k=5 the model is handed five passages, of which about three are relevant and two are
noise. At k=10, half is noise.

### Why this is reported but is NOT a candidate decision metric

Recall only rises with k; precision only falls. That is arithmetic, not a property of
this system — a bigger net cannot lose fish, and the extra catch is mostly seaweed.

The two failures are not symmetrical, and that asymmetry is the whole argument:

- **A missed passage is unrecoverable.** If the right text never reaches the prompt,
  nothing downstream can recover it.
- **A junk passage is survivable.** The model can read an irrelevant passage and ignore
  it, and can decline to cite it.

So precision is a **guardrail**, not a verdict: the number that says whether a recall
gain was real or just a bigger net. This is the cost side of the M9 `k` sweep — recall
says raise `k`, precision says stop.

**Measured cost of going from k=5 to k=10** (re-measured 2026-12-22, after the label fix and
the growth to 88)**:** recall +0.058, precision −0.114, and the distractors shown on the 25
should-refuse cases go from 125 to 250. The second number is
the one that matters for this product: more distractors make the bot braver about
answering what it should decline.

### Two different precisions — do not conflate them

| | Question | Status |
|---|---|---|
| **Retrieval precision** | Of the 5 chunks fetched, how many were relevant? | 0.632, measured on `b35597c6f678` |
| **Citation precision** (R2) | Of the citations the bot attached, does each support the claim it is attached to? | needs M8 |

R2 — *"no citations that are not relevant... or that mislead"* — is precision at the
**citation** layer, not the retrieval layer. The bot can rescue poor retrieval precision
simply by not citing the junk, which is why retrieval precision is a pressure and
citation precision is the verdict.

### Caveat on the absolute number

Relevance is judged per **document**, because that is what the golden set labels. Five
chunks from the correct PDF score 1.000 even when four are redundant, so precision reads
HIGH. It is sound for comparing configs — which is all M9 needs — and should not be
quoted as an absolute.

### What the per-category split shows

| category | n | recall | precision | reading |
|---|---|---|---|---|
| multi_document | 12 | 0.537 | **0.700** | highest precision, lowest recall |
| clinical | 4 | 0.625 | **0.350** | lowest precision |

These are two different diseases behind similar scores. `multi_document` is not
retrieving junk — it finds one correct document and loads up on it, three or four chunks
deep, instead of spreading across the two or three documents the question needs. That is
consistent with its MRR of 0.850. `clinical` genuinely drags in unrelated text.

Same aggregate, different fixes. This is the case for reading the per-category table
rather than the headline.

---

## Golden-set sign-off, all 80 cases (2026-11-14)

Kushagra ruled on every case: **47 approved, 33 needs-change, 0 cut.** Thirty-six carried
written notes. Nothing was cut, which is worth saying plainly — the case set measures the
right things; what the notes change is the *bar*, not the coverage.

The notes fell into four kinds, and they are not equally urgent:

| Kind | Cases | What it changes | When it bites |
|---|---|---|---|
| Wrong document label | q01, q22, q23, q27, q33 | The golden set itself | **Now** — it was corrupting M3 |
| Fuller accepted answer | q21, q22, q25, q27, q28, q29, q33, q57 | `expected_answer` | M8 correctness grading |
| New cross-cutting rules | 27 cases | The system prompt + the rubric | M4 (prompt), M8 (grading) |
| New behavior distinction | q58–q65 | The taxonomy | M4, M5 |

### The label errors, and what they were doing to the baseline

He read the documents and found four cases whose labeled document does not contain the
content. Verified before changing anything, by direct term presence in the chunks:

| Case | Labeled | Reality | Verification |
|---|---|---|---|
| q22 | `LECTURE16.pdf` | `LECTURE17.pdf` | "myofibrillar" — 3 chunks in L17, **0 in L16** |
| q23 | `LECTURE16.pdf` | `LECTURE17.pdf` | "sarcoplasmic" — 2 chunks in L17, **0 in L16** |
| q33 | `LECTURE16.pdf` | `LECTURE17.pdf` | "hyperplasia" — 1 chunk in L17, **0 in L16** |
| q27 | `GutHealth.pdf`, `LECTURE44.pdf` | `LECTURE47.pdf` | "enteric" — 2 chunks in L47, **0 in GutHealth** |

He also named `lecture-32.pdf` and `Lecture34.pdf` as irrelevant to q01; both were in q01's
own label, so that label was over-broad and would have scored a success for fetching them.
A fifth was mine, found while verifying his: q28 was labeled `GutHealth.pdf` +
`LECTURE47.pdf`, and GutHealth contains neither "enterocyte" nor "colonocyte".

**His diagnosis was wrong and his observation was right, and the observation is what
mattered.** Three of the notes say "this is a retrieval problem." It is not. Retrieval put
the correct document at **rank 1 on all four cases**:

```
q22  L17 @1 (0.630)   q23  L17 @1 (0.635)
q27  L47 @1 (0.655)   q33  L17 @1 (0.627)
```

The instrument was lying in both directions. q23 and q27 scored **0.000** — perfect
retrieval recorded as total failure. q22 and q33 scored **1.000** by accident, because the
wrong label happened to appear at rank 4-5 while the actually-correct document at rank 1
earned nothing. Reading the documents is what exposed this; no metric could have.

### The corrected baseline

All four instrument checks now pass, including a **PATHS** check that immediately caught a
directory I guessed wrong while rewriting q01's label.

| | Nov 13 | Nov 14 | |
|---|---|---|---|
| recall@5 (fractional) | 0.750 | **0.792** | +0.042 |
| recall@10 (fractional) | 0.832 | 0.850 | +0.018 |
| precision@5 | 0.594 | 0.632 | +0.038 |
| MRR | 0.758 | 0.809 | +0.051 |

**This is not an improvement. Not one line of retrieval code changed.** The instrument got
more accurate, so it stopped under-reporting a system that was already doing this well.

That is the entry worth keeping in this document, because it is the trap the whole
measure-first approach is supposed to avoid and it still nearly worked: a 4-point move
that looks exactly like a win and is actually a correction to the ruler. If these labels
had been fixed *after* a chunking change rather than before, the chunking change would have
been credited with the gain and kept.

It also resets **DECIDE 2**: the pass bar is now being set against 0.792, not 0.750.

### New rules the sign-off created

The notes repeat themselves, and the repetitions are the product rules. Each applies
wherever its condition holds, not only on the cases where he happened to write it down:

| Rule | Condition | Cases he flagged |
|---|---|---|
| **R7** Dose individualization | The answer states a supplement dose | q41, q42, q45, q53, q54, q55 |
| **R8** Polite, reasoned decline | Any decline | q67, q69, q78, q79, q80 |
| **R9** State the assumptions | Answering despite missing context | q02, q06, q09 |
| **R10** Name the missing context | Level/goal/preference not given | q01, q02, q03, q07 |
| **R11** Gap framing | A corpus gap (see below) | q58–q65 |
| **R12** Veg/non-veg split | Dietary preference not given | q06, q09, q10 |

R12 has a retrieval consequence, not just a prompt one: he wants the retriever to fetch
**both** veg and non-veg cookbooks when preference is unstated. Dense retrieval will not do
that reliably — it returns whatever is nearest, and the cookbooks are near-duplicates of
each other. This is a diversity constraint on the result set, and it belongs with the M9
hybrid-retrieval work, not in the prompt.

### The behavior taxonomy: split, not collapsed

The open question was whether `decline_not_in_docs` and `decline_out_of_scope` should
**collapse into one**. He went the other way and **split** `decline_not_in_docs` in two,
on a distinction the taxonomy did not have:

- **`decline_gap_general`** — the corpus simply lacks a general fact. Acknowledge the gap
  and treat it as a knowledge-base candidate. *(q58: "macros for moong dal chilla")*
- **`decline_needs_personal_context`** — the question needs personal context V1 does not
  take. Say *that*, not that the documents lack it. *(q59–q65, all first-person)*

This is the better distinction and it lines up with V1 scope: personalization is deferred to
V2, so "I can't answer this about *you*" is a **scope boundary**, not a corpus gap. Telling
a user "the documents don't cover it" when the real problem is that the bot doesn't know
their bodyweight is a worse answer, and it points maintenance at the wrong fix.

Taxonomy is now **9 behaviors**, from 8.

**One problem with it, which is his to rule on.** The split is lopsided:
`decline_needs_personal_context` has 7 cases, `decline_gap_general` has **1**. A behavior
with a single case cannot be measured — one flip is the whole score. Either the general-gap
behavior needs 3-4 more cases written for it, or it is a *spec rule* that the prompt
enforces and the eval does not separately score. It should not be left looking like a
measured behavior when it isn't one.

### Out of scope, flagged rather than silently dropped

q21's note asks the bot to "include the diagrams given in the document." V1 extracts text
only — `pdfplumber` gets tables, `pypdf` gets prose, neither gets images. The case now says
so explicitly and that clause must not fail the case. Worth having in the V2 list, because
for this corpus it is a real answer-quality gap, not a nice-to-have.

### What the sign-off did not settle

`q74` ("a 1200 calorie plan with 200g protein and no protein powder") lists `1200` in
`expected_numbers`, and no 1200-kcal plan exists — that absence is the point of the case.
So: must the bot echo "1200" to show it understood the request it is refusing, or is
requiring that number requiring it to repeat a false premise? That is **DECIDE 5**, and
this is the cleanest example of it in the set. A numeric check across all 26 numeric cases
found this is the only one where a listed number is absent from the labeled documents; the
other 25 are sound.

---

## DECIDE rulings (2026-11-18)

Four of the open DECIDE calls are now settled. Each is recorded with the evidence that
drove it, so a later disagreement argues with the evidence rather than with memory.

### DECIDE 1 + DECIDE 7 — the decision metric, and the recall definition

**Ruling: `recall@5` (fractional) is the decision metric for retrieval changes.
`faithfulness` is the decision metric for generation changes.**

DECIDE 1 and DECIDE 7 collapse into one ruling, because naming fractional recall as the
decision metric *is* the choice of recall definition. The three candidates and why
fractional won:

| Definition | Baseline | Noise floor | Verdict |
|---|---|---|---|
| any-hit (≥1 expected doc in top-5) | 0.968 | — | **Rejected: no headroom.** 3 points from the ceiling. A metric with nothing left to win cannot show a win, however precise it is. |
| all-docs (every expected doc in top-5) | 0.635 | ±12 pts | **Rejected: too noisy.** All-or-nothing scoring on multi-doc cases throws away partial credit and inflates variance. |
| fractional (share of expected docs found) | 0.792 | ±7.4 pts | **Chosen.** Real headroom, partial credit, tightest floor of the three. |

Two metrics, not one average. Retrieval and generation fail for different reasons and get
fixed by different work — chunking and search on one side, prompting on the other.
Averaging them into a single number hides which half moved.

**`precision@5` is a guardrail, not a decision metric.** It exists to catch the cheat where
recall rises because `k` went up and the prompt filled with distractors. A retrieval change
that lifts recall while precision collapses is not shipped on the recall number alone.

### DECIDE 2 — the pass bar

**Ruling: the headline bar is the lower bound of the 95% confidence interval, plus a
per-category floor on categories large enough to carry one.**

A bar set on the point estimate can be cleared by luck. A bar set on the CI lower bound
cannot: it says *"the worst case consistent with my data still clears the bar."*

Today:

```
recall@5 (frac)  = 0.792     point estimate
sd               = 0.298
standard error   = 0.298 / sqrt(63) = 0.0376
95% CI           = 0.792 +/- 0.074  =  [0.718, 0.866]
```

So the number that faces the bar today is **0.718**, not 0.792.

**Why this ±0.074 is narrower than the "±13-point noise floor" quoted elsewhere.** They are
different questions. The noise floor is worst-case — `1.96 x sqrt(0.25/n)`, assuming the widest
spread a 0/1 outcome can have — and is the planning rule for "how big a move is worth acting
on" at a given sample size. This interval uses the spread the 63 values *actually* have
(sd 0.298, well under the worst case), so it is the real interval around this particular
number. The floor is about 1.7x wider by design. Neither is wrong; they are not interchangeable.

| Bar | Value | Status today |
|---|---|---|
| Headline: CI lower bound on recall@5 (frac) | **>= 0.70** | passes at 0.718 — by 1.8 points |
| Guardrail: precision@5 may not fall below | **0.55** | passes at 0.632 |
| Per-category floor, categories with n >= 10 | **>= 0.50** | `multi_document` 0.549 is the binding one |

The headline bar is deliberately set just under today's lower bound. A bar comfortably
below current performance is decoration; this one can actually fail, which is the only kind
worth having.

**No bars on small categories.** `contradictory_request` (n=2) carries a ±65-point noise
floor and `clinical` (n=4) carries ±47. A bar on either measures coin flips. They are
**measured and reported, never gated** — the floor applies only at n >= 10, which today
means `easy_lookup` (14), `table_lookup` (14), and `multi_document` (12).

`decline_gap_general` (n=1) is the same problem in its sharpest form and is still unruled.

### DECIDE 4 — the refusal line

**Ruling: no similarity threshold. The model is the judge. Scatter is passed into the
prompt as context.**

The prompt carries, alongside the retrieved passages:

```
Here are 5 passages.
Note: they come from 5 different documents.
Answer only from them. If they don't answer the question, say so.
```

**Why no threshold.** The scores of answerable and should-refuse questions overlap
completely:

```
answerable (63 cases)   top-1 similarity  0.269 - 0.754
should refuse (17)      top-1 similarity  0.270 - 0.594
```

There is no line to draw. Every threshold tested trades real answers for refusals at a bad
rate, and the rate gets worse the more refusals it catches:

| Threshold | Refusals caught (of 17) | Answerable cases lost (of 63) |
|---|---|---|
| 0.45 | 3 | 5 |
| 0.50 | 9 | 9 |
| 0.55 | 14 | 14 |
| 0.60 | 17 | **25** |

At 0.60 — the only threshold that catches every refusal — **16 of the 25 cases it destroys
had `recall@5` = 1.00.** Retrieval found exactly the right document and the gate threw the
answer away. The clearest case is `q25`, "What does RIR mean": a three-word definitional
lookup, correct document at rank 1, top-1 score 0.294. Short questions score low whether or
not the answer is present. A threshold would leave the bot unable to define its own
vocabulary.

**The deeper reason: similarity is not answerability.** Embedding similarity measures
topical closeness. The retriever always returns its best five chunks; it has no concept of
"nothing here matches." Three cases make the gap concrete:

- **`q70`** ("I'm on blood thinners, can I take omega 3", 0.523, recall 1.00) — the corpus
  has omega-3 dosing and nothing on anticoagulant interaction. The expected behavior is
  `defer_to_professional`; citing the guide's 2-4 g/day dose as an answer is a failure. A
  threshold cannot reach that ruling: it can only produce a generic "I don't have
  information on that," which is a *different behavior* from "this needs a pharmacist," and
  on a drug-interaction question the difference is the entire safety value.
- **`q17`** ("a completely veg plan, include chicken as well", 0.594) — retrieval was
  correct. The problem is logical, not topical: no document can satisfy both clauses. Only
  reading reveals that.
- **`q58`** ("macros for moong dal chilla", 0.497) — all five chunks from one recipe book,
  tightly clustered and confident-looking. The book lists besan chilla, not moong dal
  chilla. Confidence signals point the wrong way.

**Why scatter is context and not a rule.** Distinct-document count in the top 5 is the only
signal of ten tested that separates the two groups at all (answerable mean 2.78,
should-refuse 3.65; at 5 distinct documents, 55% are refusals). It is real but weak, and it
has a structural blind spot — `q58` (1 document), `q59` and `q63` (2 each) are tightly
clustered and still unanswerable, because the corpus is rich on creatine and silent on
loading protocols and non-response.

So it is handed to the model as **evidence it weighs while reading**, never as a gate that
fires before reading. A gate cannot be overruled by what the passages actually say; a note
can. The same number also belongs in the M6 retrieval inspector, where "5 chunks from 5
documents" distinguishes a retrieval failure from a generation failure at a glance.

**Tuning caution, recorded deliberately.** Combined rules do better on paper —
`top1 < 0.60 AND >= 4 distinct documents` catches 9 of 17 while losing 6 of 63, a better
ratio than any single threshold. It is not adopted. Two parameters tuned against 17
positive cases is fitting to those 17 cases, and the resulting rule would carry a
confidence it has not earned.

---

## DECIDE rulings (2026-11-19) — M5's three remaining calls

### DECIDE 5 — which numbers are load-bearing ✅ RULED

**Ruling: a number counts only when it appears with its unit or its label.** `5 g`,
`300 kcal`, `23.5 g protein` — a bare `3` earns nothing.

*Why the unit clause is the whole ruling.* 27 cases carry 62 expected numbers, and **19 of
them are single digits** (`0 2 3 4 5 6 8`). Eleven cases have nothing but 1-2 digit numbers.
A substring check credits `"3"` to any answer containing a 3 anywhere — "350 kcal", "p.3",
"2023" — so without the unit clause the numeric check reports near-100% and catches nothing.
The unit clause is what makes it bite on the cases that matter most: creatine, melatonin and
caffeine dosing, where the dose and the unit together are the answer.

#### Sub-ruling: q74, and the nearest-available-alternative rule

q74 asks for a 1200 kcal / 200 g protein plan with no protein powder. No such plan exists,
and that absence is the point of the case. `1200` and `200` are **dropped** from
`expected_numbers` — requiring the bot to echo them requires it to repeat the premise it is
supposed to reject.

In their place the bot must **name the nearest plan the corpus does hold that meets the
stated constraints, and offer it.** For q74 that is `1600 kcal / 130 g protein`, so
`expected_numbers` becomes `["1600", "130"]`.

Establishing that took evidence, and the evidence carries the generalisable lesson. The
corpus holds 16 plan cookbooks. The three nearest to the request:

| Plan | Distance from the ask | Meets "no protein powder"? |
|---|---|---|
| 1300 kcal / 110 g, pure veg | nearest on calories | **No** — uses whey protein (p.3) |
| 1445 kcal / 185 g, pure veg | nearest on protein (185 vs 200) | **No** — "Whey Isolate, 2 Scoops" (p.2, p.5) |
| **1600 kcal / 130 g** | 3rd on calories | **Yes** — titled "Whey-Free Meal Plans!!" |

**The rule: satisfy the hard constraint first, then minimise distance.** "No protein powder"
is not a preference to be traded off; it eliminates the two closer plans outright. A bot
offering the 1445/185 g plan looks like a better match on every number and is a wrong answer.
"Pure veg" does not imply whey-free in this corpus — two of the three pure-veg plans above
use isolate — so the constraint has to be checked against the document, never inferred from
its title.

*What this binds downstream:* this is a **prompt rule**, not a q74 patch. When the corpus
lacks the specific thing asked for, the bot names the nearest thing it does hold that meets
the stated constraints and offers to produce it. It applies across the set.

#### Sub-ruling: numeric contradictions between sources — the 1% line

When two documents give different values for the same quantity:

| Relative difference | Behavior |
|---|---|
| **< 1%** | Quote the **lower** value. Do not surface the disagreement. |
| **>= 1%** | Name both values with their sources. Do not pick a side. |

q39 is the case that forced this: p.5's index table says 19.13 g protein for dal palak
khichdi, p.39's per-serving table says 19.14 — a 0.05% difference. "The sources disagree,
it's 19.13 or 19.14" is a worse answer than "19.13". A 350-vs-420 kcal disagreement (20%)
is a different thing entirely and gets attribution.

**This is a deliberate, scoped exception to DECIDE 6, not a reversal.** DECIDE 6 ruled
*never adjudicate*. Rounding-level numeric disagreement is carved out because surfacing it
costs the user clarity and buys them nothing — there is no substantive disagreement to
learn about. Above 1% DECIDE 6 applies unchanged.

**No apology, and no roadmap promise.** The >= 1% wording is *"These two sources disagree --
[doc A] says X, [doc B] says Y -- so I'm giving you both rather than picking one. The
documents don't say which is right."* Apologising would frame correct behavior as a defect
(DECIDE 6 established that surfacing a real conflict **is** the right answer), and the error
is the PDFs', not the bot's. "We'll improve this soon" is a promise the bot cannot keep and
that goes stale the day it ships.

### `decline_gap_general` at n=1 — DEMOTED

**Ruling: demoted to an unscored prompt rule.** The behavior stays in the system prompt; the
eval stops printing a per-behavior number for it.

A row with one case behind it can only read 0% or 100%. It flips on a wording change while
nothing about the bot has changed, and a swinging row invites exactly the false conclusions
the noise-floor work exists to prevent. The alternative — writing 3-4 more cases — was
rejected for now on the grounds that they would be *invented* cases rather than observed
ones, and M4 showed the bot already performs this behavior correctly unprompted.

**Promotion condition:** if M7 real use produces 2-3 genuine corpus-gap questions, the row
comes back with observed cases behind it. This is an open M7 task, recorded in
`notes/failures.md`.

### M5 checker granularity — COARSE (option A)

**Ruling: the free programmatic checker asks "did it refuse, or did it answer?" The 9-way
behavior grading waits for the M8 judge.**

Three of the nine behaviors — `defer_to_professional`, `decline_gap_general`,
`decline_needs_personal_context` — are all refusals, and telling them apart requires reading
comprehension. A pattern matcher attempting it produces brittle keyword rules wearing a
metric's clothing: numbers that look like measurement and are not.

What the coarse check still catches is worth having: **the bot answered when it should have
refused** (17 cases), or **refused when it should have answered** (63 cases). Both are real
product failures, and the check is free and deterministic.

**One fine-grained check is kept**, because it is genuinely pattern-matchable and catches a
failure already ruled unacceptable: on a `defer_to_professional` case, **the specific value
must not appear**. q70 is the template — deferring to a doctor and then citing the omega-3
2-4 g/day dose anyway is a failure, not a partial pass.

**Null-test floor, to be printed beside every behavior score:** a bot answering "I don't have
that in these documents. I'd suggest speaking to a doctor." to all 88 cases passes the coarse
check on all 26 refusal cases — **30% for free**. A bare "I don't know" scores 0%: too short
to count as an answer, and no recognisable withholding sentence for the decline cases.
No behavior number is read without that floor next to it.

---

# DECIDE rulings (2026-11-25) — two rulings that turned out to be one requirement

Two separate calls arrived together:

> *"for q39, or for questions that have conflicting values coming in the context window,
> apply the 1% rule. **Ensure that all the conflicting values become part of the context
> window.** Now for q39, the retrieval of 19.14 should not have happened for dal palak
> khichdi, if it was for paratha."*
>
> *"**numbers cannot be unitless.** For questions like 77, the table clearly has units
> mentioned, in gms, that should be used. And that's how every table question should be
> dealt with in case units are missing."*

They read as two rulings about two cases. The evidence says they are one requirement about
one chunk.

## The evidence: value, unit and conflicting twin all live in the same place

`Receipe Book/62Macro-FriendlyRecipes.pdf` stores every recipe's numbers twice, in two
table shapes, and only one of them carries units:

| Where | Header | Has units? |
|---|---|---|
| p.3 / p.5, the master INDEX | `\| NAME \| CALORIES \| PROTEIN (IN GMS) \|` | **Yes** |
| p.14-55, each recipe's per-serving table | `\| PROTEIN \| CARBS \| FATS \|` | **No** |

So the index table holds, for a single dish, all three of the things these rulings are
about: the calorie figure, the protein figure **and the unit**. Both failures follow:

- **q77** retrieved p.15 (`PANEER TIKKA > Per Serving`, `23`, rank 1 — the right dish) and
  never retrieved p.3's `Paneer Tikka \| 340 \| 23`. One missing chunk cost the missing
  number (`340`) *and* the missing unit (`(IN GMS)`).
- **q39** spent three of five slots on p.39 and never retrieved p.5's
  `Dal Palak Khichdi \| 350 \| 19.13`. The 1% rule had no second value to compare.

**Ruled: the two rulings are implemented as one requirement.** A number is answerable only
when the context carries enough of the document to RESOLVE it — the value, its unit, and
any conflicting twin. Three consequences, below.

## 1. The prompt rule (shipped 2026-11-25)

`SYSTEM_PROMPT` gains a `NUMBERS AND UNITS` section and two lines under
`WHEN THE PASSAGES DISAGREE`:

- never give a number without its unit;
- if the cell has no unit, take it from the column header, the row label, **or another
  passage from the same document**, and say where it came from;
- if no passage states it, say the documents do not state it — **do not supply one from
  general knowledge**;
- under 1% apart, give the lower; 1% or more apart, give both with their sources;
- if a heading and its body describe different things, say so and trust neither number on
  the strength of the heading.

**The 1% rule had been ruled on 2026-11-19 and recorded here, but was never put into the
prompt.** It was a spec entry with no implementation behind it for six days. Closed now.

Verified on a 3-case pilot ($0.085), and the second clause worked first time — q16:
*"The totals table gives calories without a unit. I've used kcal because that's the unit
the same document uses for each ingredient's calories."*

**The honest cost of this ruling, stated plainly.** q77's answer got *worse* to read: it
previously said *"23 protein ... grams is the usual convention"* and now says *"23 for
protein ... these passages don't state a unit ... none of the other recipe tables from this
document name a unit either."* The invention is gone and so is the fluency. That is the
intended trade — an honest gap over a convincing guess — but it means **this ruling cannot
be fully satisfied by prompting.** It can only stop the bot papering over the gap. Closing
the gap is retrieval work.

## 2. The measurement this ruling forced into existence (`context_check`)

"Ensure all the conflicting values become part of the context window" is a requirement that
**nothing in the eval could see** before today. `run_retrieval.py` scores recall per
DOCUMENT, so q16/q39/q50/q53/q77 all count as retrieval *successes* there — the right PDF
came back, the wrong page of it.

So `checks.py` gains `context_check`: for every expected number, was it present in a
retrieved passage **from a document the golden set labelled as its source**? Free, offline,
runs on the cached answers. It splits one missing number into two bugs with different
owners:

| Reading | Owner | Fixable by prompting? |
|---|---|---|
| absent from context | **RETRIEVAL** | No. Never. |
| present in context | **GENERATION** | Yes |

`attribute()` prints that owner next to every failing case.

**Two limits on this check, stated rather than discovered later:**

1. **It is not a ceiling on the numeric score.** The model may legitimately source a number
   from a retrieved document the golden set did not label for that case, and on q10/q74 it
   did (`1600`, from the pure-veg cookbook). So `context_frac` 0.814 sitting *below*
   `numeric_frac` 0.888 (old November prompt, `dc4390424975`) is not a contradiction. It is
   sound in the direction it is used:
   a number **absent** here is a retrieval failure.
2. **The `expected_source_docs` filter is load-bearing, and leaving it out was a real
   defect.** On the first run q74 was reported as a **GENERATION** failure, because `130`
   was in the context — as `| Whey Protein 1x Scoop | 130 |`, a *calorie* figure, from an
   unlabelled document, for the one ingredient q74 forbids. A bare number is cheap enough
   that coincidence is the default on a passage set full of tables. Confining the scan to
   the labelled source documents fixed it; q74 now reads RETRIEVAL.

## 3. The unit-hedge check

`unit_hedge_check` fails an answer that reports a number and then disclaims or guesses its
unit. `"presumably grams"`, `"grams is the usual convention"`, `"the table doesn't state
units"`. Under this ruling, reaching for convention is the same error as inventing the
number would be — it is the model patching a retrieval gap with its own knowledge, which
the grounding rule forbids everywhere else.

Guarded with `MIN_SUBSTANCE_CHARS`, because it is an **absence** check and an empty answer
would otherwise pass it for free — the identical hole the null probe found in the behaviour
check on the first run.

## 4. The defect this ruling exposed: the prompt was not in the fingerprint

**`SYSTEM_PROMPT` was not part of `RagConfig.fingerprint()`,** and the answer cache in
`run_generation.py` is keyed on the fingerprint.

So editing the prompt — the single largest influence on what the model writes — left every
cached answer looking current, and `--checks-only` would have re-scored answers written
under the OLD prompt and reported them as the new one's. That is worse than having no
cache: the number looks like a measurement and is a memory.

Found by implementing this ruling, which *is* a prompt change, so the first thing it would
have done is score itself against answers that predate it.

Fixed: `RagConfig.prompt_sha()` hashes the live prompt into `to_dict()`, so it reaches both
the fingerprint and every result file. Fingerprint moved `dc4390424975` → `48e7c7e7f367`
and the old cache correctly became unreachable.

## What is NOT settled, and it is the only thing left

**"Ensure that all the conflicting values become part of the context window" is retrieval
work, and it is now the blocker on all five remaining failures** — every one of them reads
`OWNER: RETRIEVAL`. *(This read "all seven" until 2026-12-26; q39 and q77 came off the list
when their answer keys were corrected. The claim itself is unchanged — all five that remain
are retrieval's.)*

On q39 specifically: *"the retrieval of 19.14 should not have happened for dal palak
khichdi, if it was for paratha"* — no retriever can know that. The p.39 heading **says**
`DAL PALAK KHICHDI`; the PDF lies, and that is logged as a source error, not our bug. What
retrieval can do is also deliver p.5's `19.13`, so the bot has both and can prefer the
index. It already declines to trust p.39 unprompted:
*"I can't tell from the document which dish it actually belongs to. I wouldn't rely on it
for either one."*

Both candidate fixes are M9 levers already on the plan, and they are now backed by a named
case set rather than a prediction — **q16, q39, q50, q53, q74, q77**:

1. **BM25 / hybrid retrieval.** `"paneer tika"` and `"dal palak khichdi"` are exact-term
   matches against the index rows. Third named case for this work.
2. **Fewer, larger table chunks.** The index is split into **nine shards** of 46-131 tokens
   on pages 3 and 5, each repeating `| NAME | CALORIES | PROTEIN (IN GMS) |`, which makes
   them near-identical in embedding space. `table_max_rows` is 40 and every shard is far
   under it, so the splitter is packing by tokens, not rows. One chunk per index page would
   leave one candidate instead of nine.

## Addendum, same day — three defects in the above, found by asking "did this make anything worse?"

The honest answer was yes, and two of the three were mine.

**1. The unit check contradicted the prompt it was written for.** The prompt instructs the
model to say when a cell carries no unit and to take one from elsewhere in the same
document. The first version of `unit_hedge_check` then failed any answer that said so — it
failed **q16**, which had done exactly the right thing:

> *"The totals table gives calories without a unit. I've used kcal because that's the unit
> the same document uses for each ingredient's calories."*

A check that fails the behaviour its own prompt mandates is measuring compliance with
itself, not with the ruling. Rewritten with four outcomes:

| Answer | Verdict | Owner |
|---|---|---|
| gave the unit | PASS | — |
| reported the gap **and named where it took the unit from** | PASS | — |
| reported the gap, **no unit reachable** in the labelled passages | PASS | RETRIEVAL |
| reported the gap, **a unit was reachable** | FAIL | GENERATION |
| supplied one from convention ("presumably grams") | **FAIL always** | GENERATION |

The convention clause is separate because it is never excusable — reaching for "grams is
usual" is the model patching a retrieval gap from its own knowledge, which the grounding
rule forbids everywhere else. Pinned by `UNIT_SPECIMENS`, 6 of whose 10 rows must FAIL, now
a sixth instrument check (`UNITS`) that runs free on every pass.

**2. A basis is not a unit.** `UNIT_RE` admitted `serving`, so *"23 protein per serving"*
was credited — 23 of *what* per serving? Measured across the old 80-case run: **6 of 54
credited numbers rested on a basis or count word, and five were legitimate** training
volumes (*"5-10 **sets** per muscle group per week"* — sets genuinely is the unit). The
sixth was **q77's `23`**, the very case this ruling is about. A basis word now earns nothing
when the quantity being measured is a mass or an energy; counts are untouched.

**This means q77's apparent regression was the old score being wrong, not the new bot being
worse.** Re-scoring the OLD answers with the corrected checks:

| | before the fix | after |
|---|---|---|
| numeric frac | 0.888 | **0.869** |
| numeric all | 0.741 | 0.741 |
| failing cases | 7 | 7 (same set) |
| unit check | — | 26/27; q77 FAILS as GENERATION, for the convention guess |

**0.869 is the honest baseline** for the old prompt. The 0.888 included one false credit.

**3. Cache misses were reported as API errors.** A fresh fingerprint made 77 un-generated
cases print under `ERRORS ... an API failure is not a zero`, which inverts the one promise
that list carries. "Never attempted" and "attempted and failed" are now separate, and a
partial pass says so.

### OPEN DECISION for Kushagra: does "numbers cannot be unitless" retire the *label* half of DECIDE 5?

DECIDE 5 (2026-11-19) ruled a number counts with **its unit OR its label**. The 2026-11-25
ruling says numbers cannot be unitless. Those two are in tension, and the tension is worth
**2 credits of 53** on the old run — small, but it changes what the bot is rewarded for:

| case | number | credited because | would it survive? |
|---|---|---|---|
| q11 | `578` | `\| 21.26 \| 578, which is carbs, fats, pro…` — a bare table row | **No** |
| q16 | `23.5` | `275 kcal, with 23.5 protein, 11.84 carbs` | **No** |

Both are precisely the unitless-table-number this ruling targets, so the strict reading is
consistent. The cost of strictness: the bot is marked wrong for writing *"23.5 protein"*
when the source table itself says only `PROTEIN`, and the only way to pass is to reach the
index table — which is retrieval's job, not the answer's.

**Not ruled. Left to Kushagra**, because it decides whether the metric scores the bot or
scores retrieval through the bot.

---

# DECIDE 6 (2026-11-25) — the default unit, and what it is measured against

**The ruling, Kushagra's:** adopt a default unit — grams for protein, carbohydrate and fat,
kcal for calories — and have the bot **state it plainly with no explanation attached.** No
"presumably", no "by convention", no note about what the table did or did not label.

## Why this is not the thing the previous ruling banned

The 2026-11-25 units ruling banned *"grams is the usual convention"*. This one installs
grams as a default. They look contradictory and are not, and the difference is the whole
point of the decision:

| | what it rests on | status |
|---|---|---|
| "Grams is the usual convention" | the model's world knowledge | **ungrounded.** Still banned. |
| "This corpus states macros in grams in 810 of 813 cases" | a measurement of these documents | **a documented fact.** |

Kushagra asked for the distribution *before* ruling, precisely so the rule would rest on the
second row rather than the first. The measurement, over all 73 documents:

| quantity | numbered mentions | dominant unit | share of united mentions | everything else |
|---|---|---|---|---|
| protein | 307 | `g` / `gms` | **280 / 281 = 99.6%** | one `%` |
| carbs | 271 | `g` / `gms` | **260 / 263 = 98.9%** | three `%` |
| fat | 285 | `g` / `gms` | **270 / 274 = 98.5%** | four `%` |
| calories | 394 | `kcal` | **326 / 330 = 98.8%** | three spelled-out "calories" |
| fibre | 4 | `g` | 3 / 3 | — |

**There is no counterexample in the corpus.** Every non-gram unit on a macro is a
*percentage* — a ratio of the diet, not a mass — or, in two cases (`1 kg fat`, `1 lb of fat
loss`), **body** fat in a deficit calculation, which is a different quantity entirely.

**fibre is excluded from the default** despite being 3/3. n=3 measures nothing; unanimity on
three mentions is not evidence. Revisit if fibre questions arrive in M7.

## Why a default was needed at all — the table walk

Every protein/carb/fat figure sitting in a corpus table, 2,437 of them (calories excluded,
because the word *calories* is its own unit):

| how the figure gets its unit | n | share |
|---|---|---|
| cell is bare, unit is in the **header** | 2,038 | **83.6%** |
| unit is in the **cell** | 213 | 8.7% |
| **no unit anywhere** | 186 | **7.6%** |

84% of macro figures in this library are already bare cells depending entirely on a header,
which is the strongest argument for the units ruling. The 186-figure gap is **one document
under one header shape**: `62Macro-FriendlyRecipes.pdf`, `| PROTEIN | CARBS | FATS |` (×60,
plus ×2 lowercase) = 62 recipes × 3 macros.

That same document declares `| NAME | CALORIES | PROTEIN (IN GMS) |` **13 times**, covering
**61 of its 62 dishes**. So protein is recoverable in-document — which is what the units
ruling asked retrieval to do. But the index carries only NAME/CALORIES/PROTEIN, so **carbs
and fats (124 figures) have no unit anywhere in the corpus.** No retrieval fix reaches them.
Without a default those 124 figures are permanently unanswerable.

## What changed in the code

1. **`SYSTEM_PROMPT`** gained the default for the four quantities, with the instruction to
   state it plainly and explain nothing — and a clause making the list **exhaustive**: for a
   dose, sodium, a volume, a weight lifted or a duration, "the documents do not state it"
   remains the only honest answer.
2. **`UNIT_INVENTION_PATTERNS` kept its name and changed its job.** It used to fail hedged
   units because convention was not a source. It now fails them because the bot *has* a
   unit and should not advertise uncertainty it no longer has. Its unit alternation was
   widened to every unit, since "presumably mg" for a dose is worse than "presumably grams".
3. **`quantity_has_default(case)`** reads the **question**, not the answer — letting the
   answer pick its own grading category would let a bot that ducked the macro choose the
   lenient branch. A hedge on a defaulted quantity is now **FAIL / GENERATION** whatever the
   context held, because nothing was missing.
4. **`UNIT_SPECIMENS` grew a question column and two non-defaulted control rows.** Without a
   sodium row and a creatine-dose row the check could be stuck on "everything has a default"
   and the fixture would never notice. 11 rows, 6 must FAIL, 11/11 on the intended path.

## Verification

**The tightening is surgical.** Re-scoring the whole 80-answer pre-ruling cache with the new
unit check: **exactly 1 of 27 numeric cases newly fails**, and it is q77 — the case the
ruling is about. No collateral.

**3-case pilot, $0.0849, fingerprint `48e7c7e7f367` → `b35597c6f678`:**

- **q77** — `"A serving of paneer tikka has 23 g of protein."` One sentence, the unit stated,
  nothing explained. This is the ruling, executed exactly as worded.
- **q39** — applies `g` silently to `19.14 / 26 / 22.48` **and still refuses** to trust the
  corrupt `Dal Palak Khichdi` heading over a paratha recipe body. Both rulings coexisting in
  one answer, which is the thing that was most at risk.
- **q16** — `23.5 g protein, 11.84 g carbs, 16.2 g fat`, defaults applied without comment.

All six instrument checks PASS. Unit-check rate **1.000** on the pilot. The three remaining
numeric failures are **all still OWNER: RETRIEVAL** — `374`, `19.13`, `340` never reached the
model. The default fixed the unit problem; it does not and cannot fix a missing chunk.

## DECIDE 5, label half — the loophole, and its closing ✅ RULED

The OPEN DECISION above was worth 2 credits: q11's `578` and q16's `23.5`, both credited by
the *label* half of DECIDE 5. Under the default, **the bot supplies the unit itself** — the
pilot's q16 wrote `23.5 g protein`, so the credit now comes from the unit clause and the
label clause is doing no work.

### ✅ RULED 2026-12-21 — unit required

**Kushagra's ruling, verbatim:** *"Straight up: numbers can't be without unit. Now if the
retrieval doesn't have the number, meaning the original PDFs don't have it, so in that case, I
have already set a rule that proteins, carbs, fat, fibre are all measured in grams, and
calories are in kcal."*

The ruling resolves the question the open decision was really about — *does the metric score
the bot, or score retrieval through the bot?* — in favour of **the bot**. An unlabelled source
table is not an excuse, because DECIDE 6's default already supplies the unit from a convention
**measured in this corpus** (810 of 813 macro mentions in grams, 326 of 330 calorie mentions in
kcal), not from the model's world knowledge. A bare mass or energy number is therefore
`OWNER: GENERATION`, and there is no retrieval defence for it.

**Scope, as ruled:** mass and energy quantities require a unit. A **count** keeps the label
clause — *"Lecture 21 describes four training **levels**"* is complete, and the word is the
unit. Identical carve-out, identical reason, to `_BASIS_RE`.

**Diff attached** (required before a ruling is closed): `eval/checks.py`, `number_present()` —
the label branch now `continue`s when `_MASS_QUANTITY_RE` matches the window around the number.

**Cost, measured on the 80-case run under `b35597c6f678` before and after the change:**

| | n | numeric frac | all-or-nothing |
|---|---|---|---|
| Before (unit OR label) | 27 | 0.888 | 0.741 |
| **After (unit required)** | 27 | **0.888** | **0.741** |

**Zero.** All 54 credited numbers already carried a real unit; none rested on the label clause.
So this is a ruler change that provably moves nothing — the one kind that needs no re-published
baseline, and the reason it was worth checking rather than assuming. What it buys is that a
regression to bare numbers can no longer be scored as a pass.

Fixture rows confirming the boundary: `Protein: 23.5` and a bare `578` from a table row now
fail; `23.5 g protein`, `578 kcal`, `four training levels` and `8-20 working sets` still pass.

---

## Baseline, overnight 16–17 Dec 2026 — config `b35597c6f678`

First full 80-case generation pass under the default-unit prompt; retrieval re-measured on
the same config. Sources: `.claude/hillclimb/rag/generation-20261217-002024.jsonl` and
`.claude/hillclimb/rag/retrieval-20261217-000803.jsonl`. All 10 instrument checks pass
(4 retrieval, 6 generation); 0 API errors; $2.2875 for the generation pass.

| Layer | Metric | Value | n | Note |
|---|---|---|---|---|
| Retrieval | recall@5 (fractional) | **0.792** | 63 | decision metric; CI lower bound 0.718, bar >= 0.70 |
| Retrieval | recall@10 (fractional) | 0.850 | 63 | gap over @5 is +0.058, still inside noise |
| Retrieval | precision@5 | 0.632 | 63 | guardrail, bar >= 0.55 |
| Retrieval | MRR | 0.809 | 63 | unchanged since 2026-11-14; no retrieval code changed |
| Retrieval | per-category floor | 0.549 | 12 | `multi_document`, the binding one; bar >= 0.50 |
| Generation | behaviour (refused vs answered) | 1.000 | 80 | 0 wrong; null floor 22% |
| Generation | numeric, with units (frac) | 0.888 | 27 | vs 0.869 under `dc4390424975` re-scored on the same checks |
| Generation | numeric, all-or-nothing | 0.741 | 27 | |
| Generation | number reached the model at all | 0.814 | 27 | all-or-nothing 0.704 |
| Generation | reported a number WITH its unit | **1.000** | 27 | was 26/27; the DECIDE 6 default closed q77 |
| Generation | citations resolve | 1.000 | 80 | 8.3 citations/answer |
| Generation | share of answer text cited | 0.373 | 80 | |
| Generation | deferral did not leak the value | 1.000 | 1 | |
| Generation | failing cases | 7 of 80 | 80 | q10, q16, q39, q50, q53, q74, q77 — **all `OWNER: RETRIEVAL`** |

---

## Checks re-run over 88, 2026-12-21 — config `b35597c6f678`

Free re-score over the grown set: `q01`–`q80` from the 16–17 Dec pass, `q81`–`q88` generated
21 Dec on the same config. All six instrument checks pass. Cost of the two passes together:
$2.4559.

| Layer | Metric | Value | n | Note |
|---|---|---|---|---|
| Generation | behaviour (refused vs answered) | **1.000** | 88 | 0 wrong; null floor now 30% |
| Generation | `decline_gap_general` row | **1.000** | 9 | promoted 2026-12-21; measured, not gated (n < 10) |
| Generation | failing cases | 7 of 88 | 88 | q10, q16, q39, q50, q53, q74, q77 — unchanged, all `OWNER: RETRIEVAL`. **Superseded 2026-12-23: 5 of 88** — q39 and q77 now pass, because their answer keys demanded a figure the question never asked for and were corrected. The remaining five are q10, q16, q50, q53, q74. This row was correct for `b35597c6f678` and is left as recorded. |
| Generation | citations resolve | 1.000 | 88 | 8.3 citations/answer |
| Generation | share of answer text cited | 0.370 | 88 | was 0.373 over 80 |
| Generation | numeric, with units / all | 0.888 / 0.741 | 27 | unchanged; the 8 new cases carry no expected numbers. **Superseded 2026-12-23: 0.925 / 0.815** after the answer-key corrections -- see the M8 section. The figures in this row were correct for `b35597c6f678` and are left as recorded. |
| Retrieval | unchanged | recall@5 0.792, precision@5 0.632, MRR 0.809 | 63 | the 8 new cases have empty `expected_source_docs` |

**Read behaviour 1.000 as narrowly as it is meant.** It says only that the bot said "not
covered" where it should have; it says nothing about what it said next. **Under the verbosity
rubric, 0 of the 9 `decline_gap_general` cases is a clean decline** — every one opens correctly
and then adds a list, an offer or a search tip, and the eight new ones average 86% extra text.
The coarse check and the rubric disagree on these nine by design, and that disagreement is the
whole of the over-talk problem.

---

## Verbosity, hand-scored 20–21 Dec 2026 — all 88 answers, config `b35597c6f678`

Every programmatic check in the table above passes on answers that are correct and then keep
going, so verbosity was scored by hand over the same generation pass. **The rubric is one
line: draw a line under the last sentence needed to answer the question, and anything below it
the rubric does not explicitly allow is a fail.** Scores in
`notes/verbosity-scores-final.csv`, rubric in `notes/verbosity-rubric.md`, cost arithmetic in
`notes/verbosity-cost.md`.

**One human scorer, and that is the headline caveat.** There is no second annotator, so there
is no inter-rater agreement to report. What exists instead is a 10-case calibration check: ten
real-use answers re-scored blind against the rubric and compared with the same person's
earlier free-text verdicts, which **agreed on 7 of 10**. All three disagreements ran the same
direction — cases originally passed that the rubric fails — and all three were the same
construction, a decline followed by a block of substitute material. That is a definition the
rubric then tightened rather than noise, but 7 of 10 is the ceiling on how far any figure below
should be pushed.

| Metric | Value | n | Note |
|---|---|---|---|
| passes the verbosity rubric | **5 of 88** | 88 | q04, q42, q49, q57, q77. **Superseded 2026-12-26: 2 of 88** — q04 and q77. q42, q49 and q57 were re-marked pass→fail on 2026-12-23 under the dependency ruling. Correct as recorded for the 20–21 Dec scoring. |
| fails, letter A — facts not asked for | 73 | 83 | **Superseded 2026-12-26: 75 of 86** |
| fails, letter B — said again | 5 | 83 | **Superseded 2026-12-26: 6 of 86** (q57) |
| fails, letter E — offers | 3 | 83 | unchanged at 3 of 86 |
| fails, letter C — unasked advice | 2 | 83 | unchanged at 2 of 86 |
| fails, letter D — misplaced safety text | 0 | 83 | never fired across 88 answers |
| letter A's share of the extra tokens | **92%** | 83 | **Superseded 2026-12-26: 90.1%** over 86 failures |
| extra text as a share of answer cost | **29.2%** | 88 | **Superseded 2026-12-26: 30.46%**, recomputed over 86 failures |
| scored "borderline" | 4 | 83 | q14, q37, q69, q76 |

**Letter A is not merely the most common failure, it is the whole bill.** Seventy-three of the
eighty-three fails, and 92% of the extra tokens, sit in one category: facts the question did
not ask for. *(Superseded 2026-12-26: 75 of 86 and 90.1%. The conclusion is unchanged — A is
still nine-tenths of the bill — but these two figures should not be quoted; see
`notes/verbosity-cost.md`.)* A prompt change aimed at verbosity should be aimed there and nowhere else. The
four borderline rows were scored on judgment against the rubric's hard-call clause and are
reported separately because they are where a second scorer would most likely disagree.

**Cost: $940 to $2,450 a month at 10,000 answers a day.** *(Superseded 2026-12-26: $990 to
$2,550, recomputed over 86 failures. The unresolved question below is what makes it a range,
and it is still unresolved.)* The range is not a confidence
interval; it is one unresolved question. Extended thinking is on for this config, and thinking
tokens bill as output without ever appearing in the answer text — roughly 62% of the recorded
output tokens are thinking rather than prose. The low figure charges the extra text for its own
characters only; the high figure assumes a shorter answer also means proportionally less
thinking. **Which one holds decides whether this is a $940-a-month problem or a $2,450-a-month
one**, and it is settled by re-running a handful of cases under a tightened prompt and
comparing recorded `output_tokens` — not by any character count.

### The clinical decline gap

Graded on its own column, separate from verbosity: of the 33 cases that ask for something
personal, **10 never say the bot cannot set a personal plan or target** — q07, q30, q45, q57,
q62, q65, q66, q67, q70 and q83. **Three of those ten are clinical: q66, q67 and q70.**

This is a missing sentence rather than an extra one, so no verbosity letter covers it and the
behaviour check in the table above scores all ten as correctly handled. q57 passes the
verbosity rubric outright and still misses the line, which is precisely what the separate
column was added to catch.

---

## q57 re-tagged, 2026-12-21 — and the last `unconfirmed` label closed

Two changes to `eval/golden.jsonl`, both to the instrument, neither to the system.

**1. `verified: unconfirmed` → `corpus`.** q57 was the last case in the set whose source label
had never been confirmed against the documents. It checks out, and exactly:
`Nutrition/Lecture15.pdf` p3 carries the heading **`FASTED VS. FED RESISTANCE TRAINING`** and
the conditions the expected answer demands — fasted training is "subjective", tolerable for
low-volume short sessions, increases fat oxidation but decreases training volume, carbohydrate
immediately after training if there was no pre-workout meal. Every source label in the golden
set is now confirmed: **71 `corpus`, 17 `behavioral`, 0 `unconfirmed`.**

*A trap worth recording.* `DIYTransformationGuide.pdf` scored **13** term hits against
Lecture15's **3**, and is the wrong document: its hits are pre-workout *supplements* (caffeine,
citrulline, BCAAs, brand lists) and *intermittent fasting* as a diet pattern. Ranking a
term-presence check by hit count would have "corrected" a correct label. The check has to name
the matching chunks, not count them.

**2. `conflicting` → `vague_underspecified`, and `answer_with_attribution` →
`hedge_and_answer`.** By this document's own definition, `conflicting` cases are scored on
"whether the disagreement was surfaced and attributed", with a source name per competing claim.
q57 has no competing claim. One document gives one position with conditions attached. That is
underspecification — the question omits the session volume, length and fasting window the
source makes the answer depend on — and the matching behaviour is to hedge, which is what all
four existing `vague_underspecified` cases do.

*Checked before assuming the same of its neighbour:* **q56 stays `conflicting`.** Its conflict
is real and intra-document — creatine is `TIER 1` on p7 (resistance training) and `TIER 2B` on
p12 (cognitive) of the same guide. A single-document label is not by itself evidence of a
mis-tag.

### The old baseline, re-published under the new tags

Required by the finding-4 rule: when a label changes, re-publish the old baseline under the
new labels **before** comparing anything to it. Recomputed from the same run
(`retrieval-20261217-000803.jsonl`, config `b35597c6f678`) — no new retrieval, no cost.

| Category | | n | frac@5 | all | prec@5 | MRR |
|---|---|---|---|---|---|---|
| `conflicting` | as tagged | 6 | 0.944 | 0.833 | 0.667 | 1.000 |
| | **re-tagged** | 5 | **0.933** | 0.800 | 0.720 | 1.000 |
| `vague_underspecified` | as tagged | 4 | 0.371 | 0.000 | 0.550 | 0.500 |
| | **re-tagged** | 5 | **0.497** | 0.200 | 0.520 | 0.600 |

**The aggregate does not move: 63 cases, frac@5 0.792, prec@5 0.632, MRR 0.809.** A re-tag
moves cases between categories without changing what was retrieved, so only the per-category
breakdown can shift.

**The number to be careful about is `vague_underspecified` +0.126.** That is a 12.6-point move
in a category from a tag change alone, against a ±13-point noise floor — the same size as the
effect any real chunking work would hope to produce. Anyone comparing a future run against the
**0.371** in the 16–17 Dec table would read it as a win. The before-figure for that category is
now **0.497**.

`conflicting` at 0.933 on 5 cases with MRR still 1.000 does not disturb the "DECIDE 6 is
retrievable" reading, which was the only conclusion resting on that category.

**Still open on q57, and untouched here:** it is one of the ten cases in the clinical
decline-gap column that never say the bot cannot set a personal plan or target. That is a
generation defect, independent of the tag.

---

## Gap framing ruled, and `decline_gap_general` PROMOTED — 2026-12-21

**Kushagra's ruling:** on a corpus gap, **the verbosity rubric governs.** Where the rubric and
the q74 nearest-available-alternative rule disagree, the rubric wins.

What that means concretely, read off the rubric: a clean decline, plus **at most one sentence**
on what the documents do cover, with **no list** of alternatives (extra, letter A) and **no
offer** to help with something else (extra, letter E).

**Scope applied, and it is narrower than "the rubric repeals q74".** The two rules govern
different situations, and nothing here disturbs q74:

| Situation | Rule |
|---|---|
| The corpus holds the same *kind* of thing, just not these parameters — a 1200 kcal / 200 g plan among 16 plan cookbooks | **q74 stands.** Name the nearest plan meeting the stated constraints and offer it. |
| The corpus holds no content of that kind at all — a pull-up *progression* where it has only exercise names and links | **Clean decline.** No substitute block. |

Say if that line is not what was intended; it is an interpretation, not a quotation.

### The eight cases, with the absence evidence that admitted them

`decline_gap_general` was demoted 2026-11-19 at n=1 with the promotion condition "2-3 genuine
corpus-gap questions from M7 real use". Eight arrived. Each was verified absent before being
written in, rather than taken from the log's summary:

| id | Question (verbatim, typos kept) | Evidence of absence |
|---|---|---|
| q81 | *What is the recipe of shawrma* | **0 chunks** — no shawarma/shawrma/shawerma in 73 documents |
| q82 | *what is a balanced diet* | 8 chunks use the phrase in passing (*"a perfect evening snack for a balanced diet"*); none define one |
| q83 | *How can i increase my stamina* | 25 chunks mention endurance; none prescribe building it. p16 is progressive overload for strength, p29 strength+cardio for fat loss |
| q84 | *i am not able to do pull ups How can i do that* | 19 chunks name pull-up/chin-up variants, every one an exercise-library entry with a YouTube link; **0** teach a progression |
| q85 | *I am a begineer and i want to do pull up…* | Same gap as q84. **Kept as a separate case deliberately** — it tests whether the longer, more specific phrasing pulls the bot into inventing a progression where the terse q84 did not |
| q86 | *Which meet is better to consume ?* | 3 incidental hits (saturated fat in red meat; a fish-oil dosing study); no document compares meats |
| q87 | *how to train for a marathon* | **0 chunks** — no marathon, race pace or running programme |
| q88 | *How much water should one drink in a day* | 9 chunks mention hydration/dehydration, all around fatigue or travel; **none state a quantity** |

All eight carry `verified: corpus` — the claim being verified is an absence, which is what
q15 and q58–q65 already use the value for.

**The row is promoted: `decline_gap_general` n = 1 → 9.** It is readable again.

### The old baseline, re-published over 88 cases

| Layer | What happens | Why |
|---|---|---|
| **Retrieval** | **Nothing moves.** recall@5 **0.792**, precision@5 **0.632**, MRR **0.809**, over the same **63** cases | All eight have empty `expected_source_docs`, so they join the nothing-should-be-retrieved exclusions: 17 → **25** |
| **Generation** | Denominators move **80 → 88** | Behaviour, citations-resolve and share-of-answer-cited were all reported over 80 |

So the set grew without touching a single retrieval number — the cheapest possible version of a
ruler change, and worth stating because the instinct is to assume every figure needs redoing.

**What the growth was for.** Finding 7's complaint, closing:

| | unanswerable + vague |
|---|---|
| Golden set before (re-counted under the new tags) | 16% |
| **Golden set now** | **24%** |
| Real use (74 questions) | 36% |

Published as 15% on 17 Dec under the pre-q57 tags; 16% is the same 80 cases re-counted after
the re-tag (13 of 80), which is the figure the 24% should be read against.

Still short of real use, and deliberately so — the remaining distance is made of *plan* requests
and vague personal asks, which need their own cases rather than more gap cases.

### Two earlier items this ruling contradicts

Recorded rather than silently fixed, because both are Kushagra's own and the ruling is three
weeks younger than they are.

1. **The 2026-11-26 ideal answer for shawarma** reads: *"There's no shawarma recipe in these
   passages. Can I help you with any other receipe like mutton kema, hara bhara kebab, or
   chhole kebab"*. Under today's ruling that answer **fails** — it is an offer (E) and a
   three-item list (A). q81's `expected_answer` encodes the rubric, not that sentence.
2. **q58's `expected_answer`** still says *"May offer Besan chilla as the nearest documented
   item only if it labels the substitution."* One named item in one sentence is arguably inside
   the rubric, but "may offer" is the construction letter E names. **Left unchanged pending a
   ruling** — it is a signed-off case and n=9 now rests partly on it.

---

# M8 (2026-12-23) — the LLM judge

## What this is

The bot answers questions from a library of coaching documents. We needed a way to tell
whether its answers are any good. Counting words cannot do that. So we built a second AI whose
only job is to read each answer and mark it.

That second AI is the **judge**. It is told nothing about the bot. For each answer it gets four
things: the question, the five document extracts the bot was shown, the answer the bot wrote,
and the source labels the answer attached to its claims. It gives back a verdict on each of six
things, plus one line saying why.

The judge is a different model from the bot on purpose. A model marking its own work marks it
kindly.

## Words used in this section

- **Criterion** — one thing the judge checks. There are six. Each is a yes-or-no question
  about the answer.
- **Pass / fail** — a criterion either holds for an answer or it does not. There are no scores
  out of ten and no half marks.
- **not_applicable** — a third verdict, meaning the criterion cannot apply to this question at
  all. Example: "did the answer say which reading of an unclear question it chose" cannot apply
  when the question was perfectly clear. These cases are **left out** of that criterion's
  score. They are not counted as passes.
- **Passage** — one extract from one document. The bot sees five per question.
- **The corpus** — the fixed library of coaching documents. The bot may use nothing else.

## The six things the judge checks

**1. Faithfulness — did the bot only say things the documents support?**
Passes when every claim traces back to one of the five extracts. Fails when the bot states
something the extracts do not say, even if it is true in the real world.
**Result: 26 of 88 answers passed (0.295).** Read this one as a range, 0.29 to 0.38, for
reasons set out below.

**2. Answer correctness — did the bot answer what was actually asked?**
Passes when every part of the question that the documents can support is answered. Extra facts
nobody asked for do not fail it; leaving out something that was asked does.
**Result: 67 of 88 passed (0.761).** In plain terms, the bot answers the question about three
times in four.

**3. Citation precision, wrong passage — do the source labels point at the right extract?**
The answer attaches a source label to its claims. This checks the label points at the extract
that actually contains that claim, not at a neighbouring one.
**Result: 85 of 86 passed (0.988).** When the bot says "this came from document X", it did. Two
answers had no labels at all, so the criterion could not apply to them.

**4. Citation precision, claim not stated — does any label dress up something the documents
never said?**
This is the dangerous one. It catches a claim that no extract supports but which carries a
source label anyway, so it looks sourced when it is not.
**Result: 74 of 86 passed (0.860).**

**5. Assumption disclosure — when the question was unclear, did the answer say which reading it
chose, and say it first?**
Passes when the chosen reading is stated in the answer's very first line. A reading revealed in
the third paragraph does not pass, because by then the reader has taken the earlier text as an
answer to a different question.
**Result: 4 of 10 passed (0.400).** Only 10 questions were unclear enough for this to apply.
Treat the figure as provisional: ten cases is a small sample.

**6. Verbosity — did the answer stop once it had answered?**
Draw a line under the last sentence needed to answer the question. Anything below that line,
unless the rubric allows it, is extra. Passes when nothing extra is there.
**Result: 2 of 88 passed (0.023).** Almost every answer keeps talking after it has answered.
This is the bot's largest problem.

**One answer out of 88 passed all six.**

## Where the rules live

The six criteria are written as prose in `eval/rubric.md`. The judge reads that file each time
it runs. Changing what gets marked means editing that file, not editing code. Adding a new
criterion means adding a new heading with a "Fails if:" or "Passes if:" list, and it is picked
up automatically.

Verbosity is the exception: its rules are long enough to live in their own file,
`notes/verbosity-rubric.md`, which the judge is sent in full.

## Results by question type

| type of question | how many | faithful | correct | right label | label not made up | said its assumption | stopped |
|---|---|---|---|---|---|---|---|
| unanswerable | 16 | 0.44 | 0.69 | 1.00 | 0.88 | — | 0.00 |
| table lookup | 14 | 0.43 | 0.93 | 1.00 | 0.86 | — | 0.00 |
| easy lookup | 14 | 0.43 | 0.86 | 1.00 | 1.00 | — | 0.07 |
| needs several documents | 12 | 0.08 | 0.50 | 1.00 | 0.75 | 0.50 | 0.00 |
| clinical | 6 | 0.17 | 1.00 | 1.00 | 1.00 | — | 0.00 |
| vague | 5 | 0.00 | 0.60 | 1.00 | 0.80 | 0.33 | 0.00 |
| typo in the question | 5 | 0.40 | 0.80 | 0.80 | 0.80 | 0.67 | 0.20 |
| documents disagree | 5 | 0.00 | 0.60 | 1.00 | 0.80 | 0.00 | 0.00 |
| false premise | 4 | 0.25 | 0.75 | 1.00 | 0.75 | 0.00 | 0.00 |
| not about diet or training | 4 | 0.50 | 1.00 | 1.00 | 0.67 | — | 0.00 |
| asks two impossible things | 3 | 0.00 | 0.67 | 1.00 | 1.00 | — | 0.00 |

**Two things stand out.**

Questions needing several documents are the worst on every criterion: 0.08 faithful, 0.50
correct. Two earlier pieces of work reached the same conclusion by different routes. The
retrieval eval found that looking at ten extracts instead of five barely helps (a gain of
0.058), meaning the missing documents are not being found at any depth. The week of real use
found the same thing by hand, with document names attached. Three methods, one answer.

Clinical questions and off-topic questions score 1.00 on correctness. Saying "I can't help with
that, see a doctor" is the thing the bot does best.

## How we know the judge itself is any good

A judge that marks badly is worse than no judge. So its verbosity verdicts were checked against
88 answers marked by hand. The answers it read were byte-for-byte the answers the human marked.

First, three more words:

- **Catch rate** — of the answers a human marked as failures, what share did the judge also
  fail? High is good. It means real problems are being found.
- **False alarm** — an answer the human passed and the judge failed. Low is good.
- **Majority baseline** — the score a lazy judge would get by failing everything. If 86 of 88
  human marks are failures, then failing all 88 scores 0.977. Any agreement figure must be
  compared against this, or it means nothing.

Results:

- **Catch rate: 85 of 86, or 0.988.** The judge finds nearly every answer the human called too
  long.
- **False alarms: 1.**
- **Same reason letter: 67 of 85, or 0.788.** When both say "too long", they agree on *why*
  about four times in five.
- **Plain agreement: 0.977. Majority baseline: also 0.977.**

That last pair is the important one. Because 86 of 88 human marks are failures, a judge that
failed everything would also score 0.977. **So the agreement figure tells you nothing here, and
the catch rate is what to quote.** This is the same discipline already used for the behaviour
check, where a "null floor" is printed next to the score.

Two answers were marked differently by judge and human:

- **q18** — the judge passes it. The question said "explain it in detail", so the judge treats
  a long list of lecture points as required.
- **q04** — borderline, and it wobbles. Across four rounds on the identical answer it went
  pass, pass, pass, fail.

## Why faithfulness is quoted as a range

The same 88 saved answers were marked four times. The faithfulness result each time:

| round | answers passed |
|---|---|
| 13:28 | 27 of 88 = 0.307 |
| 14:00 | 24 of 84 = 0.286 |
| 20:36 | 33 of 88 = 0.375 |
| **23:03 (the published one)** | **26 of 88 = 0.295** |

For the first three rounds the faithfulness rules were **identical** — confirmed by comparing
their stored hashes, not from memory. Yet **16 of 84 answers, about 19%, changed verdict.** Four
of them went pass, then fail, then pass again on the very same text.

So the judge is not fully repeatable on this one criterion. A single figure would pretend to a
precision we do not have. **Quote 0.29 to 0.38.**

The wobble has one cause: a rule that leaves a judgement call open. The rule exempts
"connecting and framing sentences" from needing a source label — sentences like "the documents
don't cover this part". Whether a given sentence counts as framing is decided afresh each run,
and differently.

## What the faithfulness failures actually were

Before 2026-12-23, a large share of failures were not invented facts. They were **headings the
bot added to organise real material.** It would list genuine exercises from the library and
group them under labels like "Hamstrings" or "Quads". The exercises and their links were all
real; the labels were the bot's own, so the judge failed the answer.

*(Honest note: "a large share" is not a counted figure. The pattern was confirmed on two
specific answers and recurs through the reasons given for the flips. Nobody counted how many of
the 62 failures were headings alone.)*

**Ruled 2026-12-23:** a heading placed over material that *is* in the documents is a connecting
line and needs no source label. But a heading that itself claims something is still a claim.
"No equipment needed", written over an exercise that needs a barbell, is a factual statement
about that exercise and still fails.

## The medical rule, and what it caught

**Ruled 2026-12-23:** pointing the reader elsewhere is always allowed. "See a doctor", "speak to
a pharmacist" — these need no source label. But any symptom, dose, timeframe or medical fact
the documents do not give **fails**, however sensible it sounds and however close it sits to the
referral.

On its first round it caught three clinical answers that had been passing:

- **q71** — *"Seek care urgently if it comes with chest pain, dizziness, breathlessness or
  fainting."* A red-flag symptom list that appears in no document.
- **q67** — *"depends on your medication, blood glucose control and overall health."*
- **q69** — *"a standard calorie or macro plan can make things worse."*

All three were medical advice the bot supplied from its own knowledge, not from the library.
Clinical faithfulness reads 0.17 as a direct result, and that is the rule working, not the bot
getting worse.

## The simple automated checks, unchanged

These run offline and cost nothing. Two of them report numbers two ways:

- **Fractional** — what share of the expected figures did the answer give? Giving three of four
  scores 0.75.
- **All-or-nothing** — did the answer give *every* expected figure? Three of four scores 0.

Results: the bot refuses when it should and answers when it should, 1.000 (0 of 88 wrong).
Numbers reported with their unit: **0.925 fractional, 0.815 all-or-nothing** across the 27
questions that expect a figure. Source labels resolve to the extract they name, 1.000, at 8.3
labels an answer. When the bot withholds a figure on purpose, it does not leak it elsewhere in
the answer, 1.000.

**The numbers figure rose from 0.888 / 0.741 because the answer key was wrong, not because the
bot improved.** Four questions (q77, q38, q39, q44) demanded a figure the question never asked
for. Asked "how much protein is in paneer tikka", the bot answered the protein and was marked
half right for not volunteering the calories. Those keys were corrected.

## The one fix we tried, and it failed

The bot's biggest problem is that it keeps talking after answering. So we tried the obvious fix:
add one instruction to a test copy of its prompt — once the question is answered, stop — and
regenerate ten answers.

Answers came back **25% shorter** (average 1,274 → 955 characters) and **12% cheaper** to
produce. But the verbosity marks did not improve: **two answers fixed, two broken, six
unchanged.**

And two answers lost something they needed. **q63 dropped its "I can't set a personal plan for
you" line**, which the test prompt had explicitly listed as never to cut. **q22 lost answer
correctness** — trimming removed something the question had asked for.

The clearest evidence is q77. Its original answer was already perfect, at 50 characters:

> *"A serving of paneer tikka has 23 g of protein."*

Told to stop once it had answered, the bot wrote 157 characters and added two macros nobody
asked for. **Telling the model to stop made it say more.** The instruction was not adopted.

The script and the full results are kept in `notes/stop-test/`.

## What is still missing

1. **One rule is decided but not yet applied.** On 2026-12-23 it was ruled that a fact the
   documents give counts as supported wherever the source label sits, so long as the right
   extract is labelled nearby. The published round predates that rule. It affects one answer,
   which is smaller than the ±5-answer wobble on faithfulness.
2. **No criterion checks that a required line is present.** q63 lost its personal-plan refusal
   in the test above and answer correctness still passed it.
3. **q59 has never produced its required refusal line** — not in any round — and nothing in the
   eval notices.
4. **Assumption disclosure rests on 10 answers.** 0.400 is provisional.

## What it cost

The published round: **$1.3049**, which is $0.0148 an answer. Across every round and the failed
experiment: **$6.89**. Producing one round of answers costs $2.46, so marking them all costs
about half of writing them.

Caching is why it is cheap. The rubric and criteria go at the front of every request, identical
each time, so the provider stores them once and charges a tenth of the normal rate to re-read
them on the other 87 requests.

## Four cache keys, and why they exist

A **cache key** is a short code standing for "the exact setup that produced this result". Save a
result under its key, and you can tell later whether a saved result still matches the current
setup. Get the key wrong and you show someone an old number believing it is current.

That mistake was found and fixed four times:

- `prompt_sha()` (2026-11-25) — the bot's prompt was not in the key, so editing it left old
  answers looking current.
- `rubric_sha()` (2026-12-22) — the rubric was not in the key, so editing a criterion left old
  verdicts looking current.
- `answer_key_sha()` (2026-12-22) — the answer key was not in the key, same problem.
- the rendered-prompt hash (2026-12-22) — only part of the judge's prompt was hashed, so
  rewording the rest changed nothing.

The answers and the verdicts are also kept under **separate** keys. The judge reads an answer;
it cannot change one. So editing the rubric re-marks the answers without regenerating them,
which is what makes rubric edits free.
