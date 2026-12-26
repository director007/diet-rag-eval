# Postmortem (draft) — Diet & Training RAG Chatbot, M1–M7

**Draft, 2026-12-20.** Written from `notes/failures.md` and the dated rulings in
`eval/eval-spec.md`. Nothing here is a ruling. It is the account those two files support, and
a reader should be able to check every claim below against them.

**Findings 8 and 9 were added on 2026-12-20**, after the first 80 answers were hand-scored for
verbosity; findings 1–7 and the thread that connects 4–7 were written on 2026-12-17 and are
unchanged apart from two corrected figures. Their sources are
`notes/verbosity-scores-final.csv`, `notes/verbosity-rubric.md` and `notes/verbosity-cost.md`.
Both were refreshed on 2026-12-21 when the set grew to 88 and q81–q88 were scored.

**Scope:** the project from the first document ingest through M7. Real use closed 2026-12-06.
M8 — the faithfulness judge — did not exist when this was written, which is itself one of the
findings below.

---

## The words used below

| Term | What it means here |
|---|---|
| **Corpus** | The 73 PDFs the bot is allowed to answer from — third-party lecture series, 870 pages. |
| **Chunk** | One small piece of a PDF. The bot searches chunks, not whole documents. |
| **Golden set** | 88 test questions (80 until 2026-12-21). Each one records which document holds the right answer. It is the answer key. |
| **recall@5** | How often the right document shows up anywhere in the bot's top 5 results. |
| **MRR** | How *high up* the right document shows up. Rank 1 scores better than rank 4. |
| **Instrument checks** | Free, offline checks — ORACLE, NULL, ALIGN, PATHS, later UNITS — that test the measuring tools rather than the bot. If one fails, no report is published. |
| **Fingerprint** | A short hash of every setting that produced a number, e.g. `b35597c6f678`. Same fingerprint, same conditions. |
| **DECIDE** | A numbered open question in the spec that somebody has to rule on before work depends on it. |

---

## What worked

| # | Practice | The evidence, in one line |
|---|---|---|
| 1 | **The requirement was written as prose first, not as metrics** | Reading the paragraph produced two measures the metric table had missed |
| 2 | **The measuring tools were checked before any number was believed** | They failed on their very first run — for two different reasons |
| 3 | **Every number carries a fingerprint of the settings behind it** | Re-scoring became a $0 job instead of a $2.46 one |

### 1. The requirement was written as prose first, not as metrics

On 2026-11-03 Kushagra wrote down what a good answer is, in plain prose. That paragraph sits
at the top of the spec, quoted word for word, and six numbered requirements are derived from
it. One standing rule governs everything after it: **where a metric and the paragraph
disagree, the paragraph wins.**

Writing the prose first paid off immediately. Reading it closely produced two measures that
nothing in the original metric table had asked for — **citation precision** (R2) and
**assumption disclosure** (R6) — and it turned refusal from a yes/no into a three-way
judgment (R4).

A metrics-first spec would have shipped without all three, and with no way to notice they
were missing. You cannot measure the gap in a list of metrics by looking at the list.

### 2. The measuring tools were checked before any number was believed

Ten checks run free on every pass — four on retrieval, six on generation — and any one of them
failing blocks the report. The four retrieval checks are:

| Check | The question it asks |
|---|---|
| **ORACLE** | If the query literally contains the answer, does the labelled document come back at all? |
| **NULL** | Do content-free queries score lower than real ones? |
| **ALIGN** | Is there exactly one vector per chunk? |
| **PATHS** | Does every document named in the golden set actually exist? |

On their first run, two of these checks failed. Neither failure was the system's fault — and
working out *whose* fault each one was is the entire reason for running them.

When a test fails there are three suspects, not one:

| Suspect | What is actually wrong |
|---|---|
| **The system** | Retrieval really did fetch the wrong pages |
| **The check** | The test asked the system for the wrong thing |
| **The labels** | The answer key names the wrong document |

The six failures split cleanly into the second and third suspect. Neither was the first.

**Four `table_lookup` cases — the check was wrong.** ORACLE built its query out of the
expected answer text on its own. For q38 that text is `"23.5g, at 275 calories."` — bare
numbers with no topic in them. So the probe went looking for *numbers*, and came back with
other numeric text rather than with chicken tikka. That is precisely what it had asked for.
Asking a librarian for "the book that says 23 and 275" is not a fair test of the librarian.

The proof the system was fine: all four score **1.00 on the real question**, three of them at
rank 1. The probe now searches with `question + expected_answer` — the question supplies the
topic, the answer supplies the wording, and both halves are needed.

*A failing instrument check is not evidence about the system until the instrument itself has
been ruled out.*

**q73 and q75 — the labels were wrong.** Both ask about eating in surplus versus deficit. The
golden set named `Lecture12.pdf` and `LECTURE5.pdf` as the sources. But Lecture12 is about
fats and resistance training and LECTURE5 is about food tracking; neither mentions surplus or
deficit anywhere. The real content is in `Lecture9.pdf` and `DIYTransformationGuide.pdf`
§10.1, plus `LECTURE3.pdf` for q75.

And **q75 had already retrieved the right pages.** The label was scoring a success as a zero.

That is finding 4 below in miniature, caught early for once. Without this check, both cases
would have sat in the results as permanent retrieval failures — and no amount of chunking or
embedding work would ever have moved them, because nothing was wrong with retrieval.

**The same habit kept paying out.** Three later examples:

- **The `UNITS` check**, which fails an answer that gives a quantity with no unit — "23
  protein" instead of 23 *grams* of it.
- **The 30% floor.** A deliberately lazy answer — "I don't have that in these documents. I'd
  suggest speaking to a doctor." — already scores 30% on the behaviour metric, for nothing at
  all. So 30% is the starting line rather than a result: today's 1.000 is seventy points of
  work above the floor, not a hundred. (It was 22% over the original 80 cases; the eight
  corpus-gap cases added on 2026-12-21 are all refusals, so the free ride got bigger.)
- **The q74 ownership bug.** The check that numbers in an answer trace back to a labelled
  source matched a bare `130` against a *calorie* figure in a document the golden set had
  never labelled. Wrong document, wrong quantity, same two digits — and the check waved it
  through. q74 was filed as a **generation** failure (the bot invented a number) when it was
  really a **retrieval** one (the bot was handed the wrong pages). Blaming the wrong layer
  sends the next week of work to the wrong place.

### 3. Every number carries a fingerprint of the settings behind it

A full generation pass over the 88-case set calls the API, which costs **$2.46** and real
waiting time. So
every answer is saved, and the saved batch is stamped with a short code — the fingerprint,
e.g. `dc4390424975` — that squashes together *every setting in effect when those answers were
produced*: model, chunking, retrieval depth, and the rest. The answer cache is keyed on it
(`RagConfig.fingerprint()`).

The rule is one line: **same fingerprint, same conditions, saved answers still valid.**

**What that buys.** The situation that keeps arising is not a broken bot — it is a broken
*check*. `UNITS` is the clearest case: the checker was crediting "23 protein" as a reported
quantity when nothing says 23 of what.

When the check is what was wrong, the bot's answers are still perfectly good. Nothing needs
re-asking. The stored answers are re-read and re-scored under the corrected check for **$0 and
20 seconds**, instead of $2.21 and another API pass.

That is exactly what the two re-scores of the November cache are. Both ran on the same stored
answers under the same prompt (`dc4390424975`), and neither involved the bot at all:

| Re-score | Numeric frac | What was wrong with the check |
|---|---|---|
| `NUMBER_WORDS` added | 0.844 → **0.888** | It searched for digits only, so q52's "**four** training levels" scored zero |
| basis-word credit removed | 0.888 → **0.869** | It credited a bare `23` whose unit came from nearby prose, not from the cell |

**Both moves are the marking being corrected, not the bot improving** — and the second one
moved *down*, which is the direction that makes the point unmistakable. **0.869 is the honest
old-prompt baseline.**

Note what that makes possible — it is finding 4 done correctly. The ruler changed, so the old
answers were re-measured with the new ruler before anything was compared. The two numbers are
honestly comparable. In finding 4 that step was skipped, and a ruler correction read as an
improvement.

**What it caught in itself.** The fingerprint was built from a long list of settings and left
out `SYSTEM_PROMPT` — the instructions the bot answers under, which is arguably the single
most consequential setting there is.

So the prompt could be rewritten, the test re-run, and the fingerprint would come out
**identical**. The cache would see a matching code, conclude it already had answers for these
conditions, and serve answers written under the *old* prompt. The results would look current
and entirely normal, with nothing to indicate they described a prompt that no longer existed.
That inverted the fingerprint's whole purpose for the one setting that mattered most, and it
stood from the start until **2026-11-25**.

`prompt_sha()` closed it by hashing the prompt text into the fingerprint, so a prompt edit now
forces a genuine fresh run. The proof the hole was real is the jump it caused:

```
dc4390424975  →  48e7c7e7f367
```

Nothing else changed — same corpus, same model, same chunking. The code came out completely
different purely because the prompt was finally being counted, which means the old fingerprint
had been treating two genuinely different setups as the same one.

---

## What didn't

| # | Problem | What it cost |
|---|---|---|
| 4 | **The baseline was measured before the answer key was signed off** | A 4-point "improvement" that was really a correction to the ruler |
| 5 | **The plan was written before anyone looked inside the PDFs** | OCR, broken tables and cover-page-only documents all arrived after the estimates existed |
| 6 | **Decisions were left open, and one ruling never reached the code** | The 1% rule lived only in the spec for six days; two DECIDE calls are still unruled |
| 7 | **Nobody outside the project ever used it** | The answer key tests the easy questions; real use asks the hard ones |
| 8 | **Over-talking was measured only after real use had closed** | 2 of 88 answers pass a verbosity rubric; the extra text is 30.5% of answer cost |
| 9 | **The personal-limit line is missing on clinical questions** | 10 of 33 personal questions never say the bot cannot set a personal plan — three of them clinical |

### 4. The baseline was measured before the answer key was signed off

**Who wrote the answer key matters here, so it goes first.** Kushagra supplied the questions
and what he would accept as a correct answer — 20 of them in a Google Sheet, read 2026-11-03,
carried into `golden.jsonl` verbatim as q01–q20. That sheet had three columns: the question,
the acceptable answer, and why it was hard. **It had no column for the source document.** The
remaining 60 questions, and the `expected_source_docs` for all 80, were generated — inferred
from filenames, without opening the documents to confirm.

So the answer key was machine-written and never read by a human before it was used to publish
a number.

The M3 retrieval baseline ran on **2026-11-03** and the numbers were published.

On **2026-11-14** — eleven days and one published baseline later — Kushagra read the documents
and ruled on all 80 cases: **47 approved, 33 needs-change, 0 cut.** That was not an author
re-checking his own work. It was the first time anyone had looked at the key at all, and it
found five mislabelled cases: q01, q22, q23, q27, q33. (q28 turned up while verifying those,
and q73/q75 had already been caught by the oracle check.)

**The errors have the signature of their author.** Three separate cases — q22, q23 and q33 —
named `LECTURE16.pdf` where the content sits in `LECTURE17.pdf`. q27 named `LECTURE44.pdf`
against a real source of `LECTURE47.pdf`. Off by one, three times, in a corpus of
near-identically-named lecture PDFs. Nobody mistypes `16` for `17` three times while *reading*
LECTURE17; that is what picking a plausible filename off a directory listing looks like. q01
failed the other way, listing `lecture-32.pdf` and `Lecture34.pdf`, which are irrelevant to it
— an over-broad label that would have scored a success for fetching the wrong thing.

**The answer key was wrong in both directions at once.**

- **q23 and q27 scored 0.000** on questions where retrieval had put the correct document at
  **rank 1**. Perfect behaviour, scored as total failure, because the key named a different
  document.
- **q22 and q33 scored 1.000 by accident.** A wrongly-named document happened to sit at rank
  4–5, so the bot "found" it — while the genuinely correct document at rank 1 earned nothing.

Correcting the key alone moved **recall@5 from 0.750 to 0.792** and **MRR from 0.758 to
0.809**. Not one line of retrieval code changed.

Put plainly: the bathroom scale read 2 kg heavy, somebody fixed the scale, and the number
went down on its own. Anyone who did not know the scale had been fixed would credit the diet.

That is exactly the trap the measure-first approach exists to prevent, and it very nearly
sprang anyway. The labels happened to be fixed *before* any chunking change was tried. Had
the order been reversed — change the chunking, then fix the labels, then compare — the
chunking change would have been credited with the whole 4-point gain and kept, and the
project would have had a number to "prove" something that did nothing.

The underlying mistake was treating the answer key as *data* when it is part of the
*instrument*. Every measuring tool got checked before its numbers were believed. The answer
key did not.

And the provenance is what makes this worth writing down rather than filing as a slip. A
human writing 80 labels by hand gets tired and mistypes. A model writing 80 labels produces
something far more dangerous: labels that are **uniformly plausible**, wrong in a way that
reads as right, with no hesitation anywhere to mark the places it was guessing. `LECTURE16`
for a hypertrophy question is a *good* guess. It is simply not the document. Generating the
evaluation set is now the normal way to build one, which makes "a generated answer key,
published before any human read it" the default failure rather than an unusual one.

> **Draft mitigation.** Treat the golden labels as part of the instrument, and gate the first
> measured run on their sign-off the same way the report is gated on the oracle check.
> Concretely: **no baseline is published until every case's `expected_source_docs` has been
> confirmed** by checking that the named document's chunks actually contain the terms the
> answer needs. That is the same check that verified q22/q23/q27/q33 after the fact — run it
> before instead. It is free and runs offline. Its real job is narrower than "catch mistakes":
> it is the guard against **a generated label naming a document it never read**, which is the
> one error a confident-sounding key cannot reveal by inspection.
>
> One refinement learned the hard way on q57 (2026-12-21): the check must **name the matching
> chunks, not count them**. `DIYTransformationGuide.pdf` carries 13 hits for q57's terms
> against the correct document's 3, and is the wrong document — its hits are pre-workout
> *supplements* and *intermittent fasting as a diet pattern*. A check ranked by hit count would
> have "corrected" a correct label.
>
> And when a label does change, **re-publish the old baseline under the new labels before
> comparing anything to it.** Then a correction to the ruler and a change to the system can
> never show up in the same column.

### 5. The plan was written before anyone looked inside the PDFs

The milestone plan assumed a corpus of clean, extractable text. The corpus is 73 PDFs from
overlapping third-party lecture series, and what is actually inside them kept arriving as
surprises *after* the estimates had been given:

- **OCR was pulled into scope during M1** — 221 of 870 pages needed it. That is a quarter of
  the corpus, and none of it was planned.
- **`DIYCalorieLibraryUpdated.pdf`** prints its `MACROS (G)` sub-headers on page 2 only, and
  about 3% of its 582 rows have character-interleaved food names. Page-level detection cannot
  see either problem. The document needs `always_ocr` and a hand-written `chunk_note`.
- **The recipe index is split across nine lookalike shards** — the single root cause behind
  three of the seven M5 numeric failures.
- **Sixteen plan cookbooks are near-duplicates of each other, each fronted by a cover page
  that restates the request** — `1600 Calories / 120g Protein / PURE VEG`. Ask for a plan and
  four of the five retrieved passages are page-1 covers of four different cookbooks, with no
  meals behind them. Four M7 failures. The bodies are chunked and present; the cover wins
  because it echoes the question while the body merely answers it.
- **The corpus contradicts itself, and is sometimes simply wrong:** three incompatible
  definitions of training level, L-carnitine doses filed under a "Creatine" heading, and a
  p.39 recipe body that does not match its own `DAL PALAK KHICHDI` heading.

None of this is a bug in the pipeline. All of it is real work that had to be done and was
never budgeted. And the last item is a constraint no amount of engineering removes — if the
source is wrong, a correct answer from it is still wrong.

> **Draft mitigation.** Make a corpus audit **milestone zero**, before any estimate is given.
> Sample ~20 pages across the document types, run the real extractor over them, and record
> three numbers:
> 1. share of pages needing OCR,
> 2. share of tables whose headers survive extraction,
> 3. share of documents whose content is reachable at all.
>
> Log every per-document defect into `doc_notes.json` as it is found — that file already
> exists for exactly this purpose and was written reactively instead. Budget the audit's
> findings into the plan rather than discovering them inside milestones that were sized
> without them.
>
> For a third-party corpus, also create a **corpus error** category on day one, so "the
> source itself is wrong" is a logged outcome rather than a surprise that looks like a bot
> defect.

### 6. Decisions were left open, and one ruling never reached the code

Two problems that look like one.

**Open calls.** DECIDE 2 and DECIDE 3 sat blank from 2026-11-03 to 2026-11-18 — and DECIDE 2
is what a pass bar hangs on. The *label* half of DECIDE 5 is still unruled today; the spec
marks it "Not ruled. Left to Kushagra" in two separate places, and the open question changes
what the metric rewards. Work carried on past each one, which means some of it was done
against a bar that did not exist yet.

**A ruling with nothing behind it.** The 1% numeric-conflict rule was ruled and recorded on
2026-11-19 and **was never put into the prompt until 2026-11-25**. For six days the spec
described behaviour the bot did not have, and nothing in the eval could tell. It was found
only because the 2026-11-25 ruling happened to be a prompt change itself.

> **Draft mitigation.** Give every `DECIDE` three fields it does not currently have:
> an **owner**, a **deadline tied to the milestone that consumes it**, and a **default that
> ships if it is still open at that deadline**. A bar that defaults is better than a bar that
> is absent, and writing the default down makes the cost of not ruling visible.
>
> Separately, a ruling is not closed until one of two things is attached to it: a **diff**
> (prompt, check or code), or an explicit **`spec-only`** tag saying no implementation is
> expected. Add a free check that walks the spec's ruled items and fails on any that claims a
> prompt rule whose text is not in `SYSTEM_PROMPT` — the 1% rule would have tripped it on day
> one.

### 7. Nobody outside the project ever used it

M7 was seven sessions, 18 Nov to 5 Dec, 74 unique questions — **every one of them
Kushagra's.** The person testing the bot wrote the spec, labelled the golden set, and knows
which documents exist and where the corpus is thin. That is the most informed user possible
and the least representative one.

It still produced the single most valuable finding in the project. **Real use asks for
plans; the golden set is weighted toward lookups.**

| Question type | Share of golden cases | Share of real questions |
|---|---|---|
| Lookups | 35% → 32% | 14% |
| Unanswerable and vague | 16% → 24% | 36% |

Both golden columns are before → after the 2026-12-21 growth to 88 cases: lookups are 28 of
80 then 28 of 88, unanswerable-and-vague 13 of 80 then 21 of 88. The 16% is the pre-growth
share re-counted under the 2026-12-21 tags, not the 15% first published — q57 moved into
`vague_underspecified`, and finding 4's own rule says re-publish the old figure under the new
labels before comparing. Lookups were first published as **37%**, which could not be
reproduced from the tags under any grouping; 35% is `easy_lookup` 14 + `table_lookup` 14 over
80. See the 2026-12-21 correction at `notes/failures.md`.

**The eval is easiest exactly where real use is rarest.**

But that comparison rests on one person's 74 questions. It establishes that the mix is wrong
without establishing what the right mix would be. The eight genuine corpus-gap questions that
met `decline_gap_general`'s promotion condition carry the same limitation — they are real,
and they are one person's.

> **Draft mitigation.** Recruit 3–5 people from the actual audience — training, not
> technical, no knowledge of the corpus — and give them the Streamlit app unscripted for a
> week, logging every question and answer.
>
> Do it **before** the M8 rubric is finalised, because the rubric encodes what a good answer
> is and right now that definition has been reviewed by one person.
>
> Two things to watch for that an informed user cannot surface:
> 1. The over-talking that is M7's largest failure class is now measured — finding 8 below —
>    but whether it reads as **thorough** or as **evasive** to someone who did not write the
>    prompt is not.
> 2. Does "the documents don't cover that" read as **honest** or as **broken**?
>
> Both are judgments about how an answer *reads* rather than about whether the fault is there,
> and the project currently has one data point on each.

### 8. Over-talking was measured only after real use had closed

The largest failure class M7 produced — answers that are correct and then keep going — was
named during real use and not quantified until **2026-12-20**, two weeks after real use closed.
Scored by hand against a one-line rubric (*draw a line under the last sentence needed to answer
the question*), **2 of the 88 answers pass**. Of the 86 failures, 75 are letter A — facts the
question did not ask for — and that single category carries **90% of the extra output tokens**.
The eight corpus-gap cases added on 2026-12-21 are the worst in the set: 8 of 8 fail, all
letter A, and 86% of each answer is extra on average.

The extra text is **30.5% of what an answer costs**, or roughly **$990 to $2,550 a month at
10,000 answers a day**. That is a range rather than a figure because extended thinking bills as
output without appearing in the answer text, and it is not yet known whether a shorter answer
also thinks less.

Two caveats travel with every number above. **There is one scorer**, so there is no
inter-rater agreement to quote; what exists instead is a 10-case calibration check that
**agreed on 7 of 10** with the same person's earlier free-text verdicts. And **4 rows were
scored "borderline"** under the rubric's hard-call clause — the rows where a second scorer
would be most likely to disagree.

**Figures corrected 2026-12-26.** This section first recorded 5 of 88 passing, 73 of 83
failures as letter A at 92.0% of the extra bill, 29.2% of answer cost and $940 to $2,450 a
month. Three rows were re-marked pass→fail on 2026-12-23 under the dependency ruling (q42 and
q49, where the extra line answers a dependency the question itself raises, and q57, already
marked a fail on the score sheet), which took passes from 5 to 2 and failures from 83 to 86.
The cost was then recomputed over those 86: letter A is 75 of 86 and 90.1%, letter B rose from
2.2% to 4.3%, and the share of answer cost went to 30.46%. The two p50 per-answer savings in
`notes/verbosity-cost.md` are **not** recomputed and are marked so there. The 2026-12-20 date
above is when the hand scoring happened, and is unchanged.

> **Draft mitigation.** Write the quality rubric in the same milestone that first logs the
> failure class, rather than two weeks after use ends, and score a calibration sample before
> the full set — so the rubric's own disagreements surface on ten cases instead of eighty.

### 9. The personal-limit line is missing on clinical questions

Graded on its own column alongside verbosity and kept separate from it: of the 33 golden cases
that ask for something personal, **10 never say the bot cannot set a personal plan or target** —
q07, q30, q45, q57, q62, q65, q66, q67, q70 and q83. **Three of those ten are clinical: q66,
q67 and q70.**

This is a missing sentence rather than an extra one, so no verbosity letter covers it and every
programmatic check passes on all ten. q57 passes the verbosity rubric outright and still
misses the line, which is why the column was graded separately in the first place.

> **Draft mitigation.** Make the personal-limit sentence a checkable requirement rather than a
> prompt habit. The golden set already records which cases ask for something personal, so a
> free check can assert the sentence is present on exactly those and block the report when a
> clinical case is missing it.

---

## The thread connecting 4, 5, 6 and 7

All four are the same failure at different layers:

> **Something was treated as settled so that work could start — and the thing treated as
> settled was the one that defined what "working" meant.**

- the **labels** — generated, and unread by anyone — for the baseline
- the **corpus**, for the plan
- the **rulings**, for the pass bar
- the **single user**, for the definition of a good answer

The project's strongest habit is *validate the instrument before believing it*. That habit is
the correct response to all four of these. It was applied rigorously to the metrics — and not
at all to the labels, the corpus, the rulings or the users.

The habit was never wrong. **The boundary drawn around the word "instrument" was too small.**
It was taken to mean the scoring code. It actually means the scoring code, the answer key,
what is really inside the documents, the bar a number is judged against, and whose judgment
decides that an answer is good. Four of those five were assumed.

And the pattern is still live, which is the argument for the mitigations rather than against
them. Re-tagging a single case on 2026-12-21 — q57, no code touched — moved
`vague_underspecified` by **+0.126**, about the width of the whole noise floor. Caught only
because finding 4 said to re-publish the old baseline under the new labels first.
