# Diet & Training RAG Chatbot — a case study in measuring before building

**Draft, 2026-12-23.** A question-answering assistant over a 73-document library of diet and
training material. The interesting part is not that it was built; it is what was measured,
what that measurement killed, and what is still unmeasured and therefore unclaimed.

---

## What it does, and who it's for

Someone training in a gym has a library of coaching PDFs — lecture notes, recipe books, meal
plans, supplement guides — and a question: *how much protein is in paneer tikka, what does
RIR mean, how do I set a target as a beginner.* The answer is somewhere in 870 pages, and
nobody reads 870 pages.

This bot answers from those documents and **only** from those documents. Every answer carries
the citations it was built from. When the library does not contain the answer, the bot says
so instead of guessing — which, for anything health-adjacent, is the entire product.

It is not a nutritionist, it does not know the user's body, and it will not compute a
personal calorie target. Those are out of scope by design, not by omission.

## The constraint, stated up front

**The corpus is third-party coaching material. It cannot be redistributed, so there is no
public deploy and no public demo link.** The app runs locally against a private corpus.

This is the project's defining constraint and it shaped everything downstream: the work had
to be judged on its measurements rather than on a URL someone can click. It also means the
corpus could not be cleaned up or swapped — there are some parts in the documents that contradict each other, and the bot
had to be built to handle that rather than around it.

Two consequences worth knowing, because they are the honest ones:

- A quarter of the corpus (221 of 870 pages) needed OCR before any of it was readable.
- The documents define "training level" three different ways, and at least one recipe
  page carries a heading that does not match its own contents. The bot attributes
  disagreements to their sources rather than picking a winner.

## What the product must do — the six requirements

These come from one paragraph the product owner wrote in his own words before any metric
existed. Everything below was derived from it, and the standing rule is that where a metric
and that paragraph disagree, **the paragraph wins**.

| # | Requirement |
|---|---|
| **R1** | Every claim carries the citation it came from |
| **R2** | No citation that is irrelevant or misleads |
| **R3** | If nothing relevant was found, say so — politely |
| **R4** | If context is missing, say what is missing, give a generic answer, and flag it |
| **R5** | The documents are the only source of truth |
| **R6** | Any assumption the answer rests on is stated in the answer |

Writing the requirement as prose first, rather than as a metric list, is what produced R2 and
R6 — neither was in the original metric plan, and R2 (a citation that *looks* like support
but isn't) is the more dangerous of the two, because a wrong citation makes an ungrounded
claim look sourced.

## Where retrieval stands

Measured 2026-12-17, config `b35597c6f678`, over the 63 cases that should retrieve something
(the other 25 expect nothing and are scored separately). All four instrument checks pass.

| Metric | Value | What it means |
|---|---|---|
| **recall@5** | **0.792** | Of the documents an answer needed, 79% reached the model |
| precision@5 | 0.632 | Of the passages fetched, 63% were relevant |
| MRR | 0.809 | The first correct document usually lands at rank 1 |
| recall@10 | 0.850 | Looking twice as deep adds only 6 points |

Read `0.792` as roughly 0.72–0.87: 63 cases carry a wide error bar, and the pass bar is set
against the bottom of that range, not the middle.

Strongest where the corpus is tabular (`table_lookup` 1.000), weakest where a question needs
several documents stitched together (`multi_document` 0.549). That weak spot is a known,
named problem with specific cases attached to it: 10 of the 12 score below 1.000 at k=5,
and only q48 and q51 come back clean.

## Where generation stands

Measured 2026-12-17 and 2026-12-21 on all 88 cases under the current prompt. These are the free,
deterministic checks — not a quality judgment. The number row rose from 0.888 / 0.741 on
2026-12-23, because four answer keys demanded a figure the question never asked for and were
corrected; the bot did not change. For the quality judgment these checks cannot give, see
**How good is it, and how do we know** below.

| Check | Result | |
|---|---|---|
| Refused vs answered, correctly | **1.000** | 0 of 88 wrong |
| Reported a number *with* its unit | **1.000** | over the 27 cases with numbers |
| Right number reported from the tables | **0.925** | partial credit; 0.815 all-or-nothing |
| Citations resolve to real document text | 1.000 | 8.3 citations per answer |
| Deferred cases did not leak the value anyway | 1.000 | |

Behaviour 1.000 means only that the bot refused where it should have. It says nothing about
what it said next: under the verbosity rubric, 0 of the 9 corpus-gap cases is a clean decline.

Seven of the 88 cases fail, all on a missing number, and **all seven are retrieval's fault
rather than the answer's** — the figure never reached the model, and no wording of the prompt
recovers a passage that was not fetched. They are named cases with a named fix queued behind
them, not a mystery.

A bot that answered every one of the 88 questions with "I don't have that in these documents.
I'd suggest speaking to a doctor." would score **30%** on the behaviour check for free. A bare
"I don't know" scores 0%. No behaviour number is read without that floor beside it.

## How good is it, and how do we know

Every figure below is measured on 88 test questions. The answers were produced once and saved,
so every number comes from the same answers.

**Checks a computer can do, with no AI involved:**

| what was checked | result | in plain words |
|---|---|---|
| refuses when it should, answers when it should | 1.000 | never got this wrong on 88 questions |
| gives numbers with their unit | 0.925 | gave about 19 of every 20 expected figures |
| …and gives *every* expected figure | 0.815 | fully complete on 22 of 27 numeric questions |
| source labels point at the extract they name | 1.000 | 8.3 labels an answer, all resolving |
| does not leak a figure it withheld on purpose | 1.000 | |

**Checks that need a second AI to read the answer.** A separate model marks each answer against
six written rules. It is a different model from the one writing the answers, because a model
marking its own work marks it kindly.

| what the judge checks | result | in plain words |
|---|---|---|
| answered what was actually asked | 0.761 | answers the question about three times in four |
| source label points at the right extract | 0.988 | when it says where a claim came from, it is right |
| no label dressing up something the documents never said | 0.860 | |
| said only what the documents support | 0.29–0.38 | see the note below |
| said which reading it chose on an unclear question | 0.400 | only 10 questions were unclear enough to test |
| stopped once it had answered | 0.023 | almost every answer keeps talking |

**Why one figure is a range.** The same saved answers were marked four times. With identical
rules for the first three rounds, the "said only what the documents support" result came out 27,
24, 33 and 26 passes out of 88 — about 19% of answers changed verdict between runs. A single
number would claim a precision that is not there.

**How we know the judge can be trusted.** All 88 answers were also marked by hand. Of the 86 the
human called too long, the judge caught **85**, with **one false alarm**. Plain agreement is
0.977 — but so is the score a lazy judge would get by failing everything, because 86 of 88 human
marks are failures. So the catch rate is the figure quoted, not the agreement.

**What was tried and did not work.** The bot's main weakness is talking past the answer. Adding
"once you've answered, stop" to its prompt made answers 25% shorter and 12% cheaper, but fixed no
marks on balance, dropped a required refusal line on one answer and lost correctness on another.
It was not adopted.

**Cost:** $2.46 to produce a round of 88 answers, $1.30 to mark one.

## Three bets the measurements killed

Each of these was a reasonable thing to build. Each was measured first and then not built.

**1. A reranker.** The standard fix when retrieval underperforms is to fetch more candidates
and re-order them with a second model. The diagnostic for whether that will help is the gap
between looking 5 deep and looking 10 deep: a large gap means the right documents are being
found and ranked badly, which is what a reranker fixes. The gap is **+0.058** — inside the
noise floor. The missing documents are not being retrieved at any depth, so re-ordering them
cannot recover them.
→ **Not built: the reranker. The budget went to chunking and keyword search instead.**

**2. Refusal driven by a confidence score.** The natural way to make a bot decline is a
similarity threshold: if the best match scores below *X*, say you don't know. The scores were
measured on questions that should be answered against questions that should be refused, and
they **overlap completely** — the hardest answerable questions score *below* the easiest
unanswerable ones. At the only threshold that catches every refusal, 25 good answers are
destroyed, and 16 of those had retrieved exactly the right document. A three-word question
like "what does RIR mean" scores low whether or not the answer is present, so the bot would
have been unable to define its own vocabulary.
→ **Not built: the confidence gate. Refusal is carried by the prompt, with the retrieval
scatter handed to the model as evidence it weighs rather than a rule that fires before it
reads.**

**3. A cheap keyword grader for *which kind* of refusal.** Every test question carries a label
saying how the bot should behave — nine labels in all, and four of them are different reasons
to refuse: the documents don't cover it, it's a personal target the bot can't set, it needs a
doctor, or it isn't about diet and training at all. Sorting an answer into the right one of
those means reading it for meaning, and a keyword matcher attempting it produces brittle rules
wearing a metric's clothing: numbers that look like measurement and are not. One fine-grained
check was kept, because it is genuinely pattern-matchable and catches a failure already ruled
unacceptable — a bot that defers to a doctor and then quotes the dose anyway.
→ **Not built: the checker that sorts an answer into one of the nine labels. The free check
answers only "did it refuse, or did it answer", and which kind of refusal went to the judge.**

## What the free checks miss, and what the judge does about it

Everything measured above is free and deterministic, which is why it exists first — but free
checks can only see structure, not meaning. They can confirm a citation resolves to real
text; they cannot confirm it supports the sentence it is attached to (R2). They can count
sentences with no citation; they cannot tell whether an uncited sentence came from a document
or from the model's own memory (R1, R5). They cannot see an unstated assumption (R6) at all.

**That is what the judge is for, and it now covers all four.** `eval/judge.py` reads its
criteria from `eval/rubric.md` at run time and returns a pass or fail per criterion per
answer: faithfulness (R1, R5), citation precision split in two — wrong passage, and passage
does not state the claim (R2) — assumption disclosure (R6), answer correctness, and verbosity.
It has run over all 88 answers; the write-up is the M8 section of `eval/eval-spec.md`.

The largest single gap was measured by hand FIRST, and that is what makes the judge worth
anything — one human scorer, one line of rubric (draw a line under the last
sentence needed to answer the question), and 7 of 10 agreement with that same person's earlier
verdicts on a blind calibration set. **Only 2 of the 88 answers pass it** (q04 and q77): 75 of
the 86 failures are facts nobody asked for, 6 are the answer said again, 3 are offers of
further help and 2 are advice nobody asked for -- that one category carries **90.1%** of the
wasted output tokens, and every programmatic check above passes on those same answers.
The extra text is 30.5% of what an answer costs — roughly **$990 to $2,550 a month at 10,000
answers a day**, a range rather than a figure because extended thinking bills as output and it
is not yet known
whether a shorter answer also thinks less. **So cutting the over-talk is the next generation
change, and it counts as done when recorded `output_tokens` per answer falls — not when the
prose reads tighter.**

## Still unmeasured, and why

Four things the judge does not settle:

1. **Faithfulness is a range, not a number.** Four rounds over the same saved answers, with
   byte-identical rules for the first three, returned 27, 24, 33 and 26 passes of 88 — about
   19% of answers change verdict between runs. Quote it as 0.29–0.38, or not at all.
2. **No criterion checks that a required line is PRESENT.** A personal-target refusal can
   disappear from an answer and answer correctness still passes it. Found by experiment, not
   by the eval.
3. **Assumption disclosure rests on 10 cases**, the other 78 being not-applicable. 0.400 is
   provisional.
4. **Refusals are checked for *whether* the bot refused, not *why*.** Each question carries a
   label for how it should behave, and four of those labels are different reasons to refuse.
   The free check only asks whether a refusal happened at all — so if the bot says "the
   documents don't cover that" where it should have said "I can't set a personal target for
   you", the check still passes. The judge reads for the reason; no cheap check does.

One finding from that scoring is not about length at all. Of the 33 questions that ask for
something personal, 10 never say the bot cannot set a personal plan or target, and **three of
those ten are clinical — q66, q67 and q70.** That is a missing sentence rather than an extra
one, so no verbosity rule catches it and every programmatic check still passes.

Two further things are honestly unmeasured:

- **The golden set tests the wrong mix, less badly than it did.** Real questions ask for
  plans; the 88-case set is still weighted toward lookups, which is exactly where it already
  scores highest. Eight corpus-gap cases added on 2026-12-21 moved unanswerable-and-vague
  from 16% of the set to 24%, against 36% in real use, so the gap narrowed without closing.
- **Nobody outside the project has used it.** Every real question logged so far came from the
  person who wrote the spec and labelled the test set — the most informed possible user, and
  the least representative one.

Neither is a reason to distrust the numbers above. Both are reasons not to extend them into
claims they do not support.
