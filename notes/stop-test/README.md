# Stop-at-the-answer test — 2026-12-23

A negative result, kept because it is the only thing anyone tried in order to FIX the bot's
largest measured problem rather than measure it again.

## What was tried

The bot answers the question and then keeps talking: 86 of 88 answers are marked too long by
hand, and the judge agrees on 85 of them. The obvious fix is to tell it to stop. So one
paragraph was added to a TEST COPY of the generation prompt -- once the question is answered,
stop; do not add context, repeats or advice nobody asked for; never cut the personal-target
refusal, the clinical referral, a number's unit, both figures when sources disagree, or the
citations.

Ten questions were then answered again with that prompt and marked by the current judge.

## What happened

- answers 25% shorter (mean 1,274 -> 955 characters), 12% cheaper to generate
- verbosity marks: 2 fixed, 2 broken, 6 unchanged -- no net gain
- q63 LOST its "I can't set a personal plan for you" line, which the prompt said never to cut
- q22 LOST answer correctness
- q77 got THREE TIMES LONGER: its 50-character answer ("A serving of paneer tikka has 23 g of
  protein.") became 157 characters with two macros nobody asked for

The instruction was not adopted. The write-up is in `eval/eval-spec.md`, M8 section.

## The files

- `stop_test.py` -- the script. Run from the repo root with the venv active.
- `results-first-4.json` -- q04, q77, q59, q63. The run stopped here when API credit ran out.
- `results-remaining-6.json` -- q68, q01, q11, q19, q22, q81.

Each row holds the question's id, the answer before and after, both sets of judge verdicts with
reasons, character counts and per-answer cost. The stop prompt itself is stored in the
`stop_prompt` field of each file.

## To re-run it

The script depends on the optional `system=` argument of `rag.generate.generate()`, added
2026-12-23 for exactly this. It does NOT change the bot's real prompt: `SYSTEM_PROMPT` is
untouched and its hash is unchanged, so every cached answer still comes from the real prompt.

The script deliberately writes NOTHING into `.claude/hillclimb`. Its answers must stay out of
the answer cache, which is keyed on the config and cannot see a per-call prompt override, and
its verdicts must stay out of the judge cache or they would overwrite a published round.
