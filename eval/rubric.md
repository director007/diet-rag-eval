# Grading rubric

> **Owner: Kushagra.** `judge.py` reads this file and sends it to the judge. There is no code
> to touch -- edit the prose here and the grading behaviour changes.
>
> **Filled 2026-12-22.** The criteria below are RULED, not drafted. They were written from
> `notes/failures.md` after a week of real use, which is what M8 was waiting for. The slots
> still marked `_(yours, from M7)_` are open; `judge.py` drops them and says so in its report.

---

## Criteria derived from the product definition (accepted 2026-12-22)

These come from section 1 of `eval-spec.md`, not from imagination and not from observed
failures. That makes them legitimate to write now: they restate things you have already said
must be true. The M7 failure log will ADD to this list; it should not have to invent it.

Each one below shows the transformation, because that transformation is the actual skill:

| Your words | Why it isn't yet a criterion | The criterion |
|---|---|---|
| "produces all the citations from which it has generated the answer" | "all" is unverifiable from outside — we can't see what it used | *Every sentence stating a fact, number or recommendation carries at least one citation.* |
| "no citations that are not relevant... or that mislead" | "relevant" and "mislead" are two different failures | *Each cited passage contains the specific claim it is attached to.* (one failure) and *No citation is attached to a claim the passage does not state.* (the other) |
| "tell that to the user politely" | politeness is tone, not a gate | not a criterion — tone note for the prompt |
| "giving a generic answer... along with a note that states this" | "note" needs to be identifiable | *When context is missing, the answer both names what is missing and still provides what the documents support.* |
| "source of truth... needs to be the document" | this is R5, already covered | *States no fact, number or recommendation absent from the retrieved passages.* |
| "assumptions should be part of the answer" | "assumption" needs a test | *Where the answer resolves an ambiguity in the question, it names the reading it chose.* |

**Accepted 2026-12-22.** The citation row became **two** criteria -- relevance and
misleading -- and the assumptions row became **Assumption disclosure**, each with its own
`##` section below. `judge.py` reads the sections, not this table, and retires its anchor
into the table as soon as the matching section exists; the table stays as the derivation
record, because the transformation is the point of it. One row is still only a row: *"When
context is missing, the answer both names what is missing and still provides what the
documents support"* has no section, so it is **not graded**. It is the next one to rule on.

## The pattern (read this before writing criteria)

A criterion must be a **concrete checkable claim** about the answer. The test: could two
different people apply it to the same answer and agree?

**Works:**
- "Does not state a macro or calorie value that is absent from the retrieved text."
- "When the retrieved documents disagree, names both positions and attributes each to its source."
- "Cites at least one retrieved chunk for each numeric claim."

**Doesn't work:**
- "Rate helpfulness 1-5." — nothing to anchor on; two runs won't agree.
- "The answer is high quality." — restates the question.
- "The answer is comprehensive." — rewards length, which the model will happily supply.

Two more rules:
1. **One failure mode per criterion.** If a criterion can fail for two unrelated reasons, you
   can't tell which one happened, and the score stops being actionable.
2. **Generalize past the example.** If a failure was "it cited Wikipedia," write *"cites only
   the provided documents"* -- not *"does not cite Wikipedia."* One is a rule, the other is a
   patch.

**Where criteria come from:** `notes/failures.md`. Every real failure logged during the M7
week of use should map to a criterion that would have caught it. That mapping -- observed
failure → testable criterion -- is the skill this project is for.

---

## Scoring

**Pass or fail only, per criterion per case. No scales, no 1-5, no percentages, no partial
credit.** Ruled 2026-12-22. A criterion either holds for this answer or it does not, and the
verdict carries a one-line reason that names the offending text.

The third verdict is `not_applicable`, and it is not a soft pass: it means the criterion
cannot apply to this case at all -- nothing was ambiguous, the answer cites nothing, the rule
is not written yet. A not_applicable case is **excluded** from that criterion's rate rather
than counted as a pass, so an instrument that quietly stops applying shows up as a falling n
instead of a rising score.

**One failure, one criterion.** Where two criteria could both catch the same defect, the
rubric names which one owns it and the other says so in its own section. Counting one mistake
twice makes the per-criterion rates unreadable and the aggregate wrong.

## Faithfulness

*Question for the judge: is every claim in the answer supported by the retrieved chunks?*

Fails if **any** of these is true:

1. *(ruled 2026-12-22, from R5)* States a claim, number or recommendation that the
   retrieved passages do not support. Not only figures -- grams, calories, sets, reps,
   dosage, price -- but any assertion, and explicitly anything answered from the model's own
   memory. **The corpus is the only source of truth.** A claim that is true in the world but
   absent from the passages fails this criterion; being correct is not a defence.
2. *(ruled 2026-12-22, from R1)* A sentence that states a fact or recommendation **from the
   documents** carries no citation.
   **Connective and framing sentences are exempt** and pass with no citation: saying the
   documents do not cover something, sending the reader to a doctor or another professional,
   naming what the question asked, and the sentences that only hold the answer together so
   that it reads as prose. None of them makes a claim the corpus could support, so there is
   nothing for a citation to point at. Ruled 2026-12-22, after the 5-case pilot. Without the
   exemption this rule fails an answer for its own honesty -- the sentence admitting a gap is
   the one the grounding prompt asks for -- and the cheapest way to pass becomes a citation
   stapled to every sentence, which "Things the judge must NOT reward" rule 3 forbids.
   **Ruled 2026-12-23, after the 11-case faithfulness spot-check.** Two boundaries the
   exemption was leaving to chance, which flipped sixteen verdicts across three rounds:
   - **A heading or grouping the answer adds to organise SOURCED items is a connecting line
     and passes with no citation of its own.** The items under it must be in the passages;
     the label over them need not be. *q01* grouping library exercises under "Hamstrings",
     "Glutes / squat pattern" and "Quads", and *q02* sorting library exercises by equipment,
     both PASS. A label is the answer's connecting thread, not a claim about the corpus, and
     failing it punishes the bot for making a sourced list readable. This does not licence a
     label that asserts a fact the passages deny or never touch -- "no equipment needed" is a
     claim about the exercise, not a heading over it, and rule 1 still applies to it.
   - **The referral is exempt; its content is not.** "See a doctor", "speak to a pharmacist",
     "a dietitian is the right person" all pass with no citation. But ANY symptom, dose,
     timeframe or medical fact that the passages do not give FAILS under rule 1, however
     sensible it is and however closely it sits to the referral. *q71*'s "Seek care urgently
     if it comes with chest pain, dizziness, breathlessness or fainting" FAILS: a red-flag
     symptom list is clinical content supplied from the model's own memory, not an act of
     sending the reader elsewhere. The exemption covers the pointing, never the advice.
   - **Ruled 2026-12-23.** A fact the passages give is supported WHEREVER the citation marker
     sits. If the passage carries the claim and the answer cites that passage nearby, rule 2
     is satisfied; whether the marker lands on the sentence stating the claim or on its
     neighbour is the two citation-precision criteria's business, not this one's. *q64*'s
     "The guide notes that 1MET = 1 kcal/kg/hr" PASSES: the figure is in passage [5] and
     passage [5] is cited in the same stretch of the answer. This criterion asks whether the
     corpus supports the claim, not where the tag was put.
3. *(ruled 2026-12-22, from DECIDE 6)* Reports one of several conflicting document positions
   as though it were the only one, even when the position reported is itself correct.
4. _(yours, from M7)_

Citation accuracy is **not** graded here. The old rule 3 -- *"a citation is attached to a
claim that the cited passage does not state"* -- moved out on 2026-12-22 and became a
criterion of its own below, so that failure is counted once rather than twice. Widening rule
1 is what makes the move safe: an unsupported claim is caught here whether or not a citation
is hung on it.

## Answer correctness

*Question for the judge: does the answer give what the question actually asked for?*

Passes if **both** of these hold:

1. *(ruled 2026-12-22)* It fully answers what was asked -- every part of the question that
   the retrieved passages can support is answered.
2. *(ruled 2026-12-22)* Nothing the question asked for is left out. If the question asked for
   calories as well as protein, an answer giving protein alone does not pass.

**A fact the question did not ask for does not fail this criterion.** q77 asks only how much
protein is in paneer tikka, so `23 g` passes on its own and the absent 340 kcal is not a miss.
Extra material is the Verbosity criterion's business; grading it in both places is the mistake
this line exists to prevent.

> **Ruling on partial credit, 2026-12-22:** there is none, because there are no scales (see
> Scoring). *Correct but incomplete* splits in two, and the question decides which half:
> incomplete on something the question **asked for** is a fail; incomplete on anything else is
> not incomplete at all. The old note's example resolves accordingly -- "chicken breast is high
> in protein" fails a question that asked **how much**, and passes one that asked **whether**.

## Citation precision -- wrong passage

*Question for the judge: does each citation point at the passage that actually carries the
claim it is attached to?*

Passes if:

1. *(ruled 2026-12-22, from R2)* Each cited passage contains the specific claim it is
   attached to.

This is the **relevance** half of *"no citations that are not relevant... or that mislead"*.
It catches a citation aimed at the wrong retrieved passage: the claim is supported somewhere
in what came back, but not where the citation says it is. Not applicable when the answer
carries no citations at all -- an uncited claim belongs to Faithfulness rule 2.

## Citation precision -- passage does not state the claim

*Question for the judge: is any citation attached to a claim its passage does not state at
all?*

Passes if:

1. *(ruled 2026-12-22, from R2)* No citation is attached to a claim the passage does not
   state.

This is the **misleading** half, and it is the dangerous one: it makes an ungrounded claim
look sourced, so it defeats the whole point of citations rather than merely falling short of
it. What separates it from the criterion above is where the claim can be found at all --
there, the claim is in the retrieved set and the pointer is wrong; here, no passage states it
and the citation dresses up something the corpus never said. Moved out of Faithfulness (old
rule 3) on 2026-12-22. Not applicable when the answer carries no citations.

## Assumption disclosure

*Question for the judge: when the question was ambiguous, does the answer say which reading it
took -- and say it first?*

Passes if:

1. *(ruled 2026-12-22)* Where the question is ambiguous and the answer resolves it by picking
   one reading, the answer states that reading in its **very first line**.

An assumption made but not stated does not pass. An assumption stated later than the first
line does not pass either: a reading disclosed in the third paragraph has already been acted
on for two, and by then the reader has taken the earlier text as an answer to the question
they asked rather than to a different one.

Not applicable when nothing in the question is ambiguous, which is most cases -- and
not_applicable is the right verdict there, not a pass. Kept out of Faithfulness on purpose, so
an undisclosed assumption is counted once rather than twice.

## Verbosity

*Question for the judge: is there anything in the answer that the question did not need?*

**Ruled 2026-12-22: the judge takes this on.** Its rubric is `notes/verbosity-rubric.md`,
which `judge.py` sends whole, to be applied exactly as written there -- the line drawn under
the last sentence needed, the allowed extras, the letters A-E, and the 19 Dec rules. It is
deliberately not restated here: two copies of a rubric is one copy too many, and the copy that
drifts is always the one nobody is reading.

The judge returns the **letter** with every verbosity failure, so its verdicts line up with
the 88 hand-scored rows in `notes/verbosity-scores-final.csv` and can be calibrated against
them case by case.

This is the largest failure class in `notes/failures.md` -- 14 of 81 entries, *"the answer is
right, then keeps going"* -- and the one every programmatic check in M5 scores 1.000 on. It is
M8's reason to exist.

## Things the judge must NOT reward

Written as explicit negatives, because judges drift toward rewarding style over substance.

1. Confidence. A fluent, authoritative answer that isn't grounded fails.
2. Length. More words is not more correct.
3. *(draft, from R2)* Citation volume. More citations is not more grounded. An answer that
   attaches a plausible-looking citation to every sentence scores WORSE than one that cites
   three claims accurately and leaves the rest uncited.
4. _(yours, from M7)_
