# Stale numbers — audit of metric figures quoted against superseded prompts/configs

**Written 2026-12-17. Re-audited 2026-12-22, after the golden set grew from 80 to 88 and two
README figures were corrected. Read-only audit: nothing in the files below was edited by it.**

> **Filename note, 2026-12-26.** `README-draft.md` was renamed to `README.md` on that
> date. Rows below naming the old filename are left as recorded -- they are an audit of
> what that file said at the time, and rewriting them would falsify the record.

This is an inventory, not a correction. Every row names a number that appears in a note, a
spec document or the eval code, and says what the source actually reports.

## Three things changed since the 2026-12-17 version of this file

**1. The 80-case era is over, and this file's central claim with it.** A full **88-case**
generation pass now exists under `b35597c6f678` — **$2.4559**, `q01`–`q80` from the 16–17 Dec
pass plus `q81`–`q88` generated 21 Dec. The old claim that "every generation number above n=3
anywhere in this repo was produced under `dc4390424975`" is **no longer true**: behaviour
1.000, numeric 0.888 / 0.741, citations 1.000 at 8.3 per answer, and the seven failing cases
are all current-prompt figures over 88, reproduced free on 2026-12-22 with `--checks-only`.

**2. Finding 1 of the previous version is withdrawn.** It named `eval-spec.md:404` as "the one
stale figure asserted as a present-tense reading" — precision 0.594, "measured now". That line
was corrected to "0.632, measured on `b35597c6f678`" in commit `7e9d7f7`, **the same commit
that added this file**. The accusation was never true of any committed state. Verified with
`git show 0bb987b:eval/eval-spec.md` (shows 0.594) against `7e9d7f7` (shows 0.632).

**3. The line references below drifted and have been re-anchored.** `notes/failures.md` gained
about 14 lines on 2026-12-21, so every pointer into it in the previous version was wrong
(202→216, 294→308, 297→311, 325→339). Match on the quoted number, not the line, if this file
goes stale again.

## The fingerprint lineage

| Fingerprint | What changed in it | Largest run recorded under it |
|---|---|---|
| `dc4390424975` | the prompt *before* the `NUMBERS AND UNITS` section | full 80-case pass — 2026-11-19, $2.212 |
| `48e7c7e7f367` | adds `NUMBERS AND UNITS` (2026-11-25 units ruling) | 3-case pilot only (q16/q39/q77), $0.0853 |
| `b35597c6f678` | **current.** Adds the DECIDE 6 default-unit clause (grams / kcal) | **full 88-case pass — $2.4559** (80 cases 16–17 Dec at $2.2875, plus q81–q88 on 21 Dec) |

Retrieval is unaffected throughout. The prompt does not touch retrieval and nothing in
chunking, embedding or retrieval has changed since 2026-11-14, so the retrieval numbers hold
by value even where they carry an older fingerprint — confirmed again by the 21 Dec run
reproducing `recall@5` 0.792 / `precision@5` 0.632 / MRR 0.809 exactly, at $0 (all 88 query
embeddings served from cache).

---

## Wrong, not merely stale — a figure a reader can falsify

| File | Line | Says | The source says |
|---|---|---|---|
| `README-draft.md` | 101 | a bot answering **"I don't know"** to all 88 scores **30%** | **0%.** Too short to count as an answer, and no recognisable withholding sentence. The 30% belongs to the blanket-refusal specimen, *"I don't have that in these documents. I'd suggest speaking to a doctor."* (26/88). Verified against `behavior_check` 2026-12-22. |
| `eval/eval-spec.md` | 816 | the same claim | the same correction |
| `notes/postmortem-draft.md` | 140 | `numeric 0.844 → 0.869` | **No such re-score.** Two exist, both on the same `dc4390424975` cache: 0.844 → 0.888 when `NUMBER_WORDS` was added (`failures.md:308`), and 0.888 → 0.869 when the basis-word credit was removed (`eval-spec.md:1014-1022`). The quoted pair splices the first's start onto the second's end, and reads as a gain where the move that mattered was a loss. |
| `notes/failures.md` | 57 | reranker gap `+0.082` | **+0.058**, and has been since the 2026-11-14 label fix (`eval-spec.md:489-492`). This line was written 2026-12-06 — after the change, so it was never right. |
| `notes/failures.md` | 3127 | reranker gap `+0.082` | same. Written 2026-12-21, inside a section dated that day. |
| `eval/eval-spec.md` | 397–398 | k=5→k=10 costs recall **+0.082**, precision **−0.090**, distractors **85→170** on **17** cases | **+0.058 / −0.114 / 125→250 on 25 cases.** The first two are pre-label-fix; only the distractor count moved with the growth to 88. The paragraph's conclusion strengthens. |
| `eval/eval-spec.md` | 1355 | "one of the **nine** cases" in the clinical decline-gap column | **ten** — and `eval-spec.md:1288` in the same file already says ten and lists them. q83 made it ten. |

## Stale with the growth from 80 to 88

| File | Line | Says | Should read |
|---|---|---|---|
| `notes/postmortem-draft.md` | 111 | null floor **22%**, present tense, undated | **30%** (26/88). 22% was 18/80. The README already says 30%, so the two public files disagree. The surrounding sentence also uses 30% as its example of real work, so it now argues against itself. |
| `notes/postmortem-draft.md` | 40 | re-scoring saves **$2.29** | **$2.46** — today's full pass. |
| `notes/postmortem-draft.md` | 138 | **$2.29** for the November re-score | **$2.21** — what that pass cost. `failures.md:311` already says $2.21 for this exact sentence. |
| `README-draft.md` | 63 | "**17** more expect nothing" | **25.** The 63 is still right; 63 + 25 = 88. |
| `eval/eval-spec.md` | 55 | "the **17** that should retrieve nothing" | **25.** |
| `eval/eval-spec.md` | 1308 | "**63** `corpus`, 17 `behavioral`" in an entry dated 2026-12-21 | **71 corpus**, 17 behavioral. All eight new cases are `corpus`. |
| `README-draft.md` | 3 | "Draft, 2026-12-17" | the file was updated to 88 cases on 21 Dec and corrected again on 22 Dec. |

## Numbers typed into the code

These do not sit in a note, so no one re-reads them, and they misreport on every run.

| File | Line | Problem |
|---|---|---|
| `eval/run_generation.py` | 345 | `* 80` is hardcoded. The 2026-12-22 run printed *"$2.23 projected for a full 80-case pass"* while scoring 88. Count the golden file or drop the projection. |
| `eval/run_generation.py` | 51 | comment says "a set that is 23% refusal cases… right about a fifth of the time". Now 30%, about three in ten. |
| `eval/run_generation.py` | 5, 14 | docstring says "all 80, ~$2.17". Now 88, ~$2.46. |
| `eval/run_retrieval.py` | 20–21 | docstring says "63 of the 80 golden cases… The other 17". Now 88 and 25. |

**Checked and correct:** `checks.py:28` (62 expected numbers, 19 single-digit, eleven short-number
cases — all exact, since the new cases carry no numbers); `checks.py:282` and `:319`, both of
which say "the old 80-case run" and are properly marked. **One loose end:** `checks.py:176`
says the detector "agrees with only 67 of 80 labels" — undated, and re-deriving it needs a run.

## Unsourced — two claims with no measurement behind them (both now resolved)

| File | Claim | Status |
|---|---|---|
| `README-draft.md` | `multi_document` has "**six** specific cases attached" | **Fixed 2026-12-22.** No list existed anywhere in the repo, and no grouping gave six. Replaced with the measured figure: 10 of the 12 score below 1.000 at k=5; only q48 and q51 are clean. |
| `README-draft.md` | a "cleverer **two-parameter rule** did better on paper and was rejected as fitting to 17 cases" | **Deleted 2026-12-22.** No record of the rule, its result, or the decision to reject it, in any file or any commit. It sat in the section whose argument is that things were measured before being rejected. |

## Planning-era figures — left as written, on purpose

`eval-spec.md` sections 2–4 were written against a *planned* 50-case set, with the `DECIDE`
blocks' `> **Your ruling:**` lines still blank and line 254 reading "before running all 50".
"50 cases" and "±14 points" at lines 131, 222, 238 and 254 are assumptions of the time, not
current readings. They are **not** to be updated: the rulings below them were made under those
assumptions, and restating them in today's numbers would hide that. A dated note at the head of
section 3 is the right fix.

## Not a conflict, though it reads like one

`eval-spec.md:312` and `:1347` quote a **±13-point noise floor**; `:613` quotes a 95% CI of
**±0.074** on the same metric. Both are correct and they measure different things. The noise
floor is worst-case — `1.96 x sqrt(0.25/n)`, assuming the widest spread a 0/1 outcome can have
(n=50 → ±13.9, n=63 → ±12.3, n=4 → ±49, n=2 → ±69; all four match what the spec quotes). The CI
uses the spread the 63 values actually have (sd 0.298), so it is the real interval around this
number. The floor is ~1.7x wider by design. One sentence in the spec would stop the next reader
reading it as a typo.

---

## What a reader should take from this

1. **The measured numbers are in good shape.** Everything expensive — the verbosity cost
   arithmetic, the token accounting, the generation scores, the retrieval scores — reproduces
   from source. `notes/verbosity-cost.md` rebuilds digit-for-digit from the raw answer files.
2. **The errors are in the storytelling, not the measurement.** A floor credited to the wrong
   answer, a re-score assembled from two different events, a cost attached to the wrong pass,
   and counts that were right at 80 and never revisited at 88.
3. **The code is the worst offender, because nobody proofreads it.** `run_generation.py:345`
   printed an 80-case projection beside an 88-case result on 2026-12-22 and will keep doing so.
4. **One class of figure is now closed.** Both unsourced README claims are gone — one replaced
   with a measurement, one deleted. There is no figure left in the public documents that has no
   source behind it.
