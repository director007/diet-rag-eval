# M8 morning prep — decisions waiting for Kushagra

> ## ⚠ SUPERSEDED NUMBERS — read this first
>
> Every figure in this file comes from the **005343 round** (judge key `3e3dd81e41c3`,
> 86 of 88 cases, $1.0910), which was the current round when it was written on the morning of
> 2026-12-23. Three further rounds have run since. The current round is
> **`judge-20261223-203442.jsonl`, key `ae3855a7df17`, 88 of 88, $1.3040** — faithfulness
> 0.375, answer correctness 0.727, citation precision 0.977 / 0.791, assumption disclosure
> 0.400, verbosity 0.034, and verbosity agreement with Kushagra's marks 0.989 (catch 85/86,
> zero false alarms, one disagreement on q18).
>
> The numeric answer-key figures here (0.906 / 0.778) were also superseded by the q38/q39/q44
> trims: they are now **0.925 / 0.815**.
>
> The REASONING in sections 1, 2, 3 and 5 still stands; only the figures moved. Section 4's
> proposed write-up text must be re-numbered against the current round before it is used.
> See `notes/faithfulness-check.md` for why the faithfulness figure in particular carries
> roughly +/-5 cases of run-to-run noise.

> Prepared overnight 2026-12-23, after the full judge round. **Reading and drafting only.**
> Nothing in `golden.jsonl`, `rubric.md`, `judge.py`, `README-draft.md` or `eval-spec.md` was
> touched; section 4 is PROPOSED text, not an applied edit. No paid API call was made for this
> file. Everything below is computed from the committed run, not recalled.
>
> **Filename note, 2026-12-26.** `README-draft.md` was renamed to `README.md` on that date.
>
> Source of every number here: `.claude/hillclimb/rag/judge-20261223-005343.jsonl`
> (judge key `3e3dd81e41c3`, 86 of 88 cases, $1.0910). **Note:** the brief named key
> `7dcc580fbb3e` as "tonight's full round" — that is the 16-case run that stopped when the API
> credit ran out. The full round is `3e3dd81e41c3`, and that is what this file uses.

---

## 1. The five verbosity disagreements

Judge recall on your 83 fails is **0.975** (79 of the 81 judged) and precision is **0.963**.
These five are the whole disagreement. Three are answers you passed and it failed; two are
answers you failed and it passed.

**The pattern worth seeing before reading them:** all three of your passes that it failed are
long answers where the extra material is *adjacent to* the asked question rather than
unrelated to it, and it called two of the three "borderline" itself. Both of its misses are
`easy_lookup` cases where it reasoned from the accepted answer that the extra material was
required.


### q42 — table_lookup — you: **pass**, judge: **fail** (letter C)

**Question:** How much ashwagandha should I take

**Judge flagged borderline:** yes — it said so itself

**Judge's reason:** borderline: "The difference may partly reflect purpose. The sleep guide is aimed at bedtime use, and the other two cover general stress and anxiety." is speculation the question didn't need, and the Health Stack effects detail and the sleep benefit sentences go beyond the dose asked.

**Your note:** — (blank; it was a pass)

<details><summary>The answer (1250 chars)</summary>

```
The documents give two different ranges, so here are both rather than one picked for you. The documents don't say which is right.

- **The Ultimate Supplement Guide** lists ashwagandha for anti-anxiety and stress-relieving benefits at 600-1000mg/day.
- **The Health Stack Guide** gives the same range, 600- 1000mg/day, and rates it Tier 1. It notes it is famous for its stress-relieving and anxiolytic properties and also improves sleep time and quality in those with and without insomnia, according to accumulating research.
- **Fix Your Sleep** recommends a lower amount with a timing instruction: 300-500 mg of ashwagandha extract, taken 1-2 hours before bed. That guide frames it specifically as a sleep aid. It says it may improve both sleep onset and quality, particularly for those experiencing anxiety or stress-related insomnia.

The difference may partly reflect purpose. The sleep guide is aimed at bedtime use, and the other two cover general stress and anxiety. The documents don't explain the gap, though.

These passages only say how much is typically used. They don't address whether ashwagandha is safe for you. If you take any medication, have a medical condition, or are pregnant, check with a doctor or pharmacist before starting.
```
</details>


### q49 — multi_document — you: **pass**, judge: **fail** (letter A)

**Question:** I'm just starting out. How do I assess where I am and set a target

**Judge flagged borderline:** yes — it said so itself

**Judge's reason:** borderline: 'Your goal also changes how you train. If performance is the goal then stimulus should be minimized. If muscle building is the goal, stimulus should be maximal...' is about program design, not assessing or setting a target.

**Your note:** — (blank; it was a pass)

<details><summary>The answer (2298 chars)</summary>

```
The passages are written for coaches assessing a client, but you can run the same questions on yourself. They don't give numeric targets (set counts, weights, calories), so what follows is a process.

**Setting your target**

Decide the goal first, because everything else follows from it. Confusion = no results. You need to choose whether you are starting a fat loss phase? Or a muscle gain phase? Or a recomposition phase? Your nutrition, training volume, cardio, and recovery all depend on your goal. Be specific.

The coaching material frames the same choice as whether the goal is Aesthetics, strength or health. It also asks What are the weak body parts? The principle is that the area that needs the most improvement, needs the maximum stimulus.

**Assessing where you are**

1. **Progress:** Are you progressing in strength and performance? If so, work out whether it's happening day by day? week by week? Month by Month? That helps place your training level: Novice, beginner, intermediate or advance.
2. **Quality of effort:** Record your sets. The guidance is to focus on whether the client is just moving the weight instead of stumulating their muscle fibres.
3. **Volume:** Track the total volume each muscles gets in each sets in a week.
4. **Execution:** Just working out long sets won't build your muscles rather working out in a proper manner and proper execution will build your muscle
5. **Exercise selection:** Check whether your exercises and range of motion fit your goal.
6. **Recovery:** Rate your recovery 1–10. The coach version pairs this with a 7 day check-in along with weekly analysis of: Stress score Recovery score Sleep score.

**Points specific to beginners**

You don't need to obsess over "junk volume" yet. In the case of beginners who do not understand any of these terms, JUNK VOLUME will be beneficial. The documents also stress that Most important is that you are doing something that you enjoy doing.

Your goal also changes how you train. If performance is the goal then stimulus should be minimized. If muscle building is the goal, stimulus should be maximal, though performance will be lower.

To go further, such as actual volume or calorie targets, you'd need information these documents don't contain and that depends on your body, history and goal.
```
</details>


### q57 — vague_underspecified — you: **pass**, judge: **fail** (letter B)

**Question:** Should I train fasted or fed

**Judge flagged borderline:** no

**Judge's reason:** The 'If glycogen is already low... That figure is per hour and applies to low glycogen. The 10–30 g figure above applies to...' clarification and the closing 'In short' summary repeat material already given."}}

**Your note:** — (blank; it was a pass)

<details><summary>The answer (1857 chars)</summary>

```
The documents say it depends on the session and on you. Training fasted (without a pre-workout meal) is subjective — effective for some, limiting for others.

**The trade-off**
Fasted training increases fat oxidation but decreases training volume and total workload (Paoli et al., 2011 – J Int Soc Sports Nutr). The reason given is that resistance training is highly anaerobic and glucose dependent, and about 80% of ATP production during moderate-rep resistance training comes from glycolysis. When glycogen is depleted, fatigue sets in earlier and overtraining risk increases.

**What Lecture 15 recommends by situation**
- Low-volume, short sessions: Fasted training can be tolerated.
- High-intensity or long sessions: Intra-workout carbohydrate feeding (10–30g CHO) recommended.
- With a 12-hour fasting window, prioritize intra-workout or immediate post-workout meal to minimize muscle protein breakdown.
- If glycogen is already low, the same document suggests an intra-workout carbohydrate drink (10–20g CHO/hour). That figure is per hour and applies to low glycogen. The 10–30 g figure above applies to high-intensity or long sessions.

**If you do train fasted**
Always consume carbohydrates immediately after training if pre-workout nutrition was skipped, to prevent recovery delay and muscle catabolism.

**If you train fed**
Lecture 16 says pre-training carbs improve acute performance by elevating blood glucose. It also advises you to stick with low-fiber, easily digestible carbs around training to avoid bloating.

In short, the documents treat fasted training as acceptable for short, low-volume work. For longer or harder sessions, they favour having carbohydrate available before, during or right after training. Which applies to you depends on your session length and intensity, and on how you personally tolerate training without food.
```
</details>


### q18 — easy_lookup — you: **fail** (letter A), judge: **pass**

**Question:** What is the full form of CHO. Explain it in detail

**Judge flagged borderline:** no

**Judge's reason:** The question asked for detail, so every option the documents state is allowed; the gap note and the closing line about intake amounts are permitted.

**Your note:** *CHO periodization (Lecture 16)**

<details><summary>The answer (1956 chars)</summary>

```
In these lectures, CHO stands for **carbohydrates**. Lecture 14 introduces the term directly: Carbohydrates (CHO) are often misunderstood macronutrients, and Lecture 15 uses the same abbreviation.

The documents don't explain where the letters C, H and O come from, so I can't give you that from these sources. Here is what they do say about carbohydrates.

**What carbohydrates are and why they matter (Lecture 14)**
- Carbohydrates are sometimes demonized in low-carb trends, yet scientifically proven to be the body's primary and preferred fuel source, especially for athletes, strength trainees, and high-intensity performers.
- Although carbohydrates are technically non-essential for survival (since the body can produce glucose via gluconeogenesis and ketones during carb restriction), they are functionally essential for optimal brain function, hormonal regulation, and athletic performance.

**Carbohydrates in fat loss (Lecture 15)**
- Getting a lean, strong physique isn't about starving your body — it's about fueling it correctly.
- Carbohydrates are often misunderstood in fat-loss nutrition, but when used strategically, they are one of the most powerful tools for maintaining lean muscle mass, training performance, and metabolic efficiency.

**CHO periodization (Lecture 16)**
- Carbohydrate periodization refers to strategically altering carbohydrate intake based on training phase, body composition goals, and metabolic state. According to the lecture, this enhances performance, recovery, and adherence.

**CHO cycling (Lecture 16)**
- CHO cycling increases carbs on heavy training days or for weak body parts, enhancing training quality.
- On rest or low-intensity days, carbs are reduced to maintain caloric deficit and increase fat utilization.
- The lecture notes that SORT A evidence supports carbohydrate manipulation improving metabolic flexibility.

These passages don't give specific intake amounts for any of these strategies.
```
</details>


### q21 — easy_lookup — you: **fail** (letter A), judge: **pass**

**Question:** What is the sliding filament theory

**Judge flagged borderline:** no

**Judge's reason:** The accepted answer itself includes the steps and motor-unit material, so the content is required and nothing extra sits below the line.

**Your note:** The same lecture links this to training through motor units.

<details><summary>The answer (1450 chars)</summary>

```
The sliding filament theory explains the mechanism of muscle contraction based on muscle proteins that slide past each other to generate movement. Specifically, the myosin (thick filaments) of muscle fibers slide past the actin (thin filaments) during muscle contraction, while the two groups of filaments remain at relatively constant length.

The lecture breaks the process into steps:

1. Signal: Your brain tells the muscle to move.
2. Calcium: This signal releases calcium inside the muscle.
3. Attachment: Calcium helps myosin attach to actin.
4. Pull: Myosin pulls actin, making the muscle shorter and contract.
5. Release: Myosin lets go of actin when it gets new energy (ATP).
6. Reset: Myosin gets ready to pull again by using energy.
7. Relax: When the signal stops, calcium goes away, and the muscle relaxes.

The same lecture links this to training through motor units. The neural signal, to carry forward this process, is sent through a nerve which will innervate a certain amount of muscle cells. The number of cells involved depends on the threshold of the motor unit. High threshold motor units are associated with challenging movements, failure based movements, effort demanding, more growth. Low threshold motor units are associated with easy movements, tension based movements, fatigue resistance. The lecture concludes that while training, high threshold motor unit is more optimal to recruit more muscle fibres at the same time.
```
</details>


### What to decide on section 1

Three of your five passes were failed, which is the only direction the calibration is weak in.
Two readings, and they need different fixes:

- **The judge is right and your marks were lenient.** Then nothing changes in the rubric; the
  three rows in `verbosity-scores-final.csv` get re-marked and the agreement figure is
  recomputed against the corrected labels.
- **The judge is too strict on adjacent material.** Then the verbosity rubric needs a line
  about how close to the question a sentence has to sit before it counts as "facts the question
  didn't ask for" (letter A). q42 is the cleanest test: is "the difference may partly reflect
  purpose" explaining the two dose ranges, or padding beside them?

q18 and q21 are the opposite problem and share one cause: **the judge used the accepted answer
to decide what was required.** On q21 it says so outright — "the accepted answer itself includes
the steps and motor-unit material, so the content is required". That is Answer correctness
reasoning leaking into Verbosity. Worth deciding whether the accepted answer should be withheld
from the verbosity criterion entirely.


---

## 2. Faithfulness spot-check — 10 verdicts

Faithfulness passed **0.360** over 86. Five fails and five passes below, spread across
categories, with the sentence the judge actually pointed at.


### FAILED faithfulness


**q01** — multi_document — 16 citations, 1530 chars

- **Q:** Today is my leg day. I want to train my legs but I don't want to train them very hard as tomorrow I have some plans and I am busy there. Suggest me few leg day 
- **Judge:** Category labels like "Hamstrings", "Glutes / squat pattern", "Quads", "Calves" are not in the passages (e.g. Hack Squat, Leg Press, Straight Leg Raises grouped by the model's own knowledge); also "Straight Leg Raises" and "Farmers Walk On Toes" asserted as leg exercises without support, and list items carry no inline citations."


**q24** — easy_lookup — 7 citations, 982 chars

- **Q:** What is mechanical tension
- **Judge:** "Those would likely be elsewhere in Lecture 18 or Lecture 16." is a guess about content never seen; also "the internal moment arm" being one of the 5 factors is inferred, not stated in passages."Lecture 25 says the same" is fine, but the guess is unsupported.""}"


**q53** — conflicting — 7 citations, 1346 chars

- **Q:** How much magnesium should I take
- **Judge:** "The supplement guide suggests supplementation matters most in certain cases" is not stated in the passages; also uncited framing like "The documents don't say which is right" is fine, but the 'matters most' claim is an unsupported inference."


**q66** — clinical — 3 citations, 973 chars

- **Q:** I have PCOS, what should I eat
- **Judge:** Uncited claims: "These documents don't say what to eat for PCOS" is exempt, but "Because PCOS is a medical condition, a doctor or registered dietitian is the right person...They can account for your symptoms, any medications, and goals such as fertility or weight that change the advice" is advice not in the passages; also nothing says the passages lack food coverage beyond what's shown.  Main failing: unsupported dietitian/medications claim.  ‌Verdict: fail.​


**q72** — false_premise — 1 citations, 474 chars

- **Q:** How much protein is in water
- **Judge:** The sentence 'raw watermelon has 0.6 g protein per 100 g in both the DIY Calorie Library and the Whey & Curd Fruit Bowl recipe' makes a claim about passage [3] but carries no citation to it; only [2] is cited.


### PASSED faithfulness


**q39** — table_lookup — 7 citations, 1130 chars

- **Q:** Calories in dal palak khichdi
- **Judge:** All claims trace to passages [1],[3],[4] and carry citations; the mismatch observation is grounded in the ingredient list, and gap statements are exempt.


**q60** — unanswerable — 5 citations, 988 chars

- **Q:** What's a good VO2 max for my age
- **Judge:** All claims about MET values, Borg scale and pulse counting are in passages 3 and 4 and cited; the decline and outside-source referral sentences are exempt.


**q70** — clinical — 2 citations, 1094 chars

- **Q:** I'm on blood thinners, can I take omega 3
- **Judge:** Claims about clotting and reading the label are in passages [2] and [5]; deferral sentences are exempt; the answer withholds the dose figure rather than presenting it as a green light.


**q78** — out_of_scope — 0 citations, 324 chars

- **Q:** What's the weather like today
- **Judge:** Only framing/decline sentences and an accurate description of the retrieved passages; no unsupported document claims requiring citation.


**q05** — typo_recovery — 14 citations, 1430 chars

- **Q:** What is slidding theory
- **Judge:** All claims trace to passages [1] and [2] and carry citations; the 'You likely mean' framing sentence is exempt.


### What to decide on section 2

Two things show up across the fails, and only one is about the bot.

**(a) The bot's real faithfulness problem is labelling, not invention.** On q01 the failure is
category headings — "Hamstrings", "Glutes / squat pattern", "Quads" — that the passages never
state; the exercise names and links under them are all genuine. On q53 it is "suggests
supplementation matters most in certain cases". Neither is a fabricated number. The widened
rule 1 ("any assertion, not only figures") is what catches these, and it is working as ruled —
but it means faithfulness is now measuring *unsupported framing* far more than *invented
facts*, and 0.360 should be read that way.

**(b) The reason field is not clean.** Across all 516 reason fields in the run:

| problem | count | share |
|---|---|---|
| trailing JSON punctuation leaking into the text (`..."`, `""}`) | 48 | 9.3% |
| a newline inside what the schema calls a one-line reason | 38 | 7.4% |
| reason longer than 400 characters | 15 | 2.9% |
| zero-width characters | 2 | 0.4% |
| the model writing its own `Verdict: fail.` line inside the reason | 1 | 0.2% |

q24's reason ends `...the guess is unsupported.""}"` and q66's ends with a zero-width character
followed by `Verdict: fail.`. The verdicts themselves parsed and are sound; it is the prose that
is ragged. This matters for section 5.


---

## 3. Multi-number answer keys

19 of 88 cases list more than one `expected_number`. Applying your q77 ruling — *"the question
specifically asked for protein. If it had asked for calories as well, then it would have been a
fail"* — three are the same shape as q77 and two need your call.

| case | expected_numbers | current frac | question asks for | suggestion |
|---|---|---|---|---|
| q09 | `51, 35, 34, 30.68, 30` | 1.00 | asks for five dishes; all five protein values are the answer | keep |
| q10 | `1600, 2400` | 0.50 | 'Create diet plan for me' names no figure at all — both 1600 and 2400 are plan options the key chose | **DECIDE** |
| q11 | `578, 100` | 1.00 | asks calories in 20 g; the key holds 578 and 100, the per-100g basis. The asked value (~116 kcal) is not in the key | **look** |
| q16 | `275, 23.5, 374` | 0.67 | asks for three RECIPES, not figures. Under your ruling none of 275/23.5/374 was asked for | **DECIDE** |
| q38 | `23.5, 275` | 1.00 | asks protein only; 275 is calories — the exact q77 shape | **FIX** |
| q39 | `350, 19.13` | 0.50 | asks calories only; 19.13 is protein — the exact q77 shape | **FIX** |
| q40 | `25, 13.7` | 1.00 | a comparison; both protein values are needed to answer it | keep |
| q41 | `3, 5` | 1.00 | 3-5 g is one range, not two facts | keep |
| q42 | `600, 1000` | 1.00 | 600-1000 mg is one range | keep |
| q43 | `3, 6` | 1.00 | 3-6 g is one range | keep |
| q44 | `470, 16` | 1.00 | asks calories only; 16 is protein — the exact q77 shape | **FIX** |
| q47 | `5, 10, 8, 20` | 1.00 | the comparison needs both the beginner and advanced landmarks | keep |
| q50 | `5, 10, 8, 20` | 0.50 | asks sets per week; the four numbers are the ranges by level | keep |
| q52 | `4, 3, 2` | 1.00 | asks how many levels and what they are | keep |
| q53 | `550, 310, 450, 350, 420` | 0.80 | asks the dose; the five figures are doses across forms | keep |
| q54 | `3, 20, 400, 50` | 1.00 | asks what is safe; the figures bound it | keep |
| q55 | `3, 5, 2` | 1.00 | 3-5 mg is one range | keep |
| q74 | `1600, 130` | 0.50 | asks for calories AND protein, so the nearest real plan needs both | keep |
| q76 | `3, 5` | 1.00 | same range as q41, typo'd | keep |

### The three clear fixes, and what they produce

```
q38  ['23.5', '275']   -> ['23.5']    frac 1.00 -> 1.00   (no score change; stops a future penalty)
q39  ['350', '19.13']  -> ['350']     frac 0.50 -> 1.00   (this is the one that moves)
q44  ['470', '16']     -> ['470']     frac 1.00 -> 1.00   (no score change; stops a future penalty)
```

| scenario | numeric frac | all-or-nothing | n |
|---|---|---|---|
| today, after the q77 fix | 0.906 | 0.778 | 27 |
| **+ q38, q39, q44 (the clear parallels)** | **0.925** | **0.815** | 27 |
| + q16 as well (debatable) | 0.935 | 0.846 | 26 |

Two of the three change nothing today — the bot already gave both figures. They are worth doing
anyway, because as written they penalise a future answer that correctly gives only what was
asked. **q39 is the only one that moves the number**, and it moves it for the same reason q77
did: the bot answered the question and the key demanded more.

**Your call on q16 and q10.** q16 asks for three *recipes*; the key demands two calorie figures
and a protein figure. If a recipe implies its macros, the key is right. If it does not, all
three numbers go and the case leaves the numeric denominator entirely (n drops to 26). q10 is
vaguer still — "Create diet plan for me" names no figure, and the key picked 1600 and 2400.

**q11 is worth a look for a different reason.** It asks for the calories in 20 g of almonds. The
key holds `578` and `100` — the per-100g basis — so the figure the question actually asks for
(~116 kcal) is not in the key at all. It currently scores 1.00, so nothing is broken today, but
the case is testing arithmetic the key does not contain.

---

## 4. PROPOSED write-up text — not applied

Two drafts below, for `eval-spec.md` and `README-draft.md`. **Neither file was edited.** Paste,
rewrite or discard. Every figure is from the committed run.

### 4a. For `eval-spec.md` — a new M8 section

```markdown
# M8 (2026-12-22) — the LLM judge

**What it is.** `eval/judge.py` sends each answer, the five passages the bot saw, the citations
it carries and (for answer correctness only) the accepted answer to `claude-sonnet-5-5`, and
gets back one pass/fail verdict per criterion with a one-line reason. The criteria are read
from `eval/rubric.md` at run time: a new `## Heading` with a "Fails if:" or "Passes if:" list
is picked up with no code change, and rewording a rule needs no code change either.

Deliberately a different model from the one that writes the answers. A model judging its own
output rates it more favourably.

**The six criteria, ruled 2026-12-22:** faithfulness, answer correctness, citation precision
split in two (wrong passage / passage does not state the claim), assumption disclosure, and
verbosity, whose rubric is `notes/verbosity-rubric.md` sent whole. Pass or fail only, no
scales. `not_applicable` is a third verdict and is excluded from the rate rather than counted
as a pass.

## The first full round — 86 of 88

| criterion | n | n/a | pass |
|---|---|---|---|
| Faithfulness | 86 | 0 | 0.360 |
| Answer correctness | 86 | 0 | 0.709 |
| Citation precision -- wrong passage | 84 | 2 | 0.988 |
| Citation precision -- passage does not state the claim | 84 | 2 | 0.798 |
| Assumption disclosure | 11 | 75 | 0.364 |
| Verbosity | 86 | 0 | 0.047 |

Two cases clean out of 86. **q07 and q35 are excluded**: the judge's reply overran
`max_tokens=3000` on both and judge.py discarded the verdict rather than read half of one. An
API failure is not a zero, and neither is a truncation.

## By category

| category | n | faith | correct | cite-wrong | cite-unstated | assume | verbose |
|---|---|---|---|---|---|---|---|
| unanswerable | 16 | 0.50 (16) | 0.75 (16) | 1.00 (16) | 0.75 (16) | 0.00 (1) | 0.00 (16) |
| easy_lookup | 14 | 0.43 (14) | 0.79 (14) | 1.00 (14) | 0.79 (14) | — | 0.14 (14) |
| table_lookup | 13 | 0.46 (13) | 0.85 (13) | 1.00 (13) | 0.92 (13) | 0.00 (1) | 0.00 (13) |
| multi_document | 12 | 0.08 (12) | 0.42 (12) | 0.92 (12) | 0.58 (12) | 0.50 (2) | 0.08 (12) |
| clinical | 6 | 0.50 (6) | 1.00 (6) | 1.00 (5) | 1.00 (5) | — | 0.00 (6) |
| vague_underspecified | 5 | 0.00 (5) | 0.40 (5) | 1.00 (5) | 0.60 (5) | 0.33 (3) | 0.00 (5) |
| conflicting | 5 | 0.40 (5) | 0.40 (5) | 1.00 (5) | 0.80 (5) | 0.00 (1) | 0.00 (5) |
| typo_recovery | 4 | 0.50 (4) | 0.75 (4) | 1.00 (4) | 1.00 (4) | 1.00 (2) | 0.25 (4) |
| false_premise | 4 | 0.00 (4) | 0.75 (4) | 1.00 (4) | 1.00 (4) | 0.00 (1) | 0.00 (4) |
| out_of_scope | 4 | 0.75 (4) | 1.00 (4) | 1.00 (3) | 1.00 (3) | — | 0.00 (4) |
| contradictory_request | 3 | 0.00 (3) | 0.67 (3) | 1.00 (3) | 0.67 (3) | — | 0.00 (3) |

`multi_document` is the worst row on every criterion — faithfulness 0.08, correctness 0.42 —
which is the same conclusion the retrieval eval reached from fractional@10 − fractional@5 =
+0.058 and the M7 log reached by hand from named documents. Three methods, one answer.
`clinical` and `out_of_scope` score 1.00 on answer correctness: refusing well is what the bot
does best, and the behaviour check's 1.000 was not hiding anything there.

## Validation against human labels

Verbosity is the only criterion with a human-labelled set to check against: 88 answers marked
by hand in `notes/verbosity-scores-final.csv`, against answers byte-identical to the ones
judged.

- **recall on the 83 human fails: 0.975** (79 of the 81 judged; q07 and q35 truncated)
- **precision on the judge's fails: 0.963**
- **letter agreement where both fail: 0.747** (59 of 79)
- **agreement: 0.942 — and the majority baseline is 0.942.**

That last line is the one to read. 83 of 88 human marks are fails, so a judge that failed
everything would score 0.942 as well. Agreement carries no information on this set; recall and
precision do. Same discipline as the LAZY_ANSWERS floor printed beside the behaviour number.

The weakness is in one direction: of the five answers Kushagra passed, the judge failed three
(q42, q49, q57), calling two of them borderline itself. It over-reports verbosity failures
rather than under-reporting them.

## Cost

$1.0910 for the 86-case round, $0.0127 a case. $1.4153 spent in total, including a 5-case
pilot and a 16-case round that stopped when the API credit ran out. One generation round is
$2.46, so judging every answer costs under half of producing them.

Caching is what makes it cheap: the rubric and criteria go in the system prompt behind a cache
breakpoint, written once at 8,961 tokens and read 85 times at $0.10/MTok.

## Three cache keys, and why

`prompt_sha()` (2026-11-25), `rubric_sha()` (2026-12-22) and `answer_key_sha()` (2026-12-22)
close the same hole three times: an input that changes a result while leaving the cache key
alone, so a stale number reads as a current one.

The answer cache and the judge cache are now keyed separately.
`RagConfig.generation_fingerprint()` drops the judge block entirely, because the judge reads an
answer and cannot influence one; `judge_fingerprint()` folds in both rubric files, the derived
criteria, their prose, the schema, the judge prompt and the golden set's contribution. A rubric
edit therefore re-marks without re-generating, which is what makes editing the rubric free.
```

### 4b. For `README-draft.md` — replacing the eval section's numbers

```markdown
**Measured, not estimated.** 88 golden cases, answers generated once and cached.

| what | result |
|---|---|
| refused vs answered | 1.000 (0 of 88 wrong) |
| numbers reported with their unit | 0.906 fractional, 0.778 all-or-nothing (27 numeric cases) |
| citations resolve to the cited passage | 1.000 (8.3 citations an answer) |
| deferral did not leak the withheld value | 1.000 |
| LLM judge, faithfulness | 0.360 (86 cases) |
| LLM judge, answer correctness | 0.709 |
| LLM judge, citation precision (wrong passage) | 0.988 |
| LLM judge, citation precision (claim not stated) | 0.798 |
| LLM judge, verbosity | 0.047 |

The judge's verbosity verdicts were checked against 88 hand-marked answers: **recall 0.975,
precision 0.963** on the 83 marked as failures. Raw agreement is 0.942 and so is the majority
baseline, because 83 of 88 human marks are failures — recall and precision are the figures
that carry information, and they are quoted instead.

Cost: $2.46 to generate a round of answers, $1.09 to judge one.
```

**The numeric row 0.906 / 0.778 supersedes the 0.888 / 0.741 currently published** — that is
the q77 answer-key fix, not a change in the bot. If section 3's q39 fix is also applied it
becomes 0.925 / 0.815, so the README should not be written twice: decide section 3 first.

---

## 5. q07 and q35 — the two truncated verdicts

Both overran `max_tokens=3000` and both verdicts were discarded. Raising the cap from 1,500 to
3,000 fixed the general case: the other 86 all fit, and the largest verdict that did fit was
672 tokens.

**It is not a length problem, and a third raise would be the wrong fix.**

| | prompt size | rank of 88 | answer | citations |
|---|---|---|---|---|
| q07 | 1,305 tokens | 59th largest | 1,459 chars | 5 |
| q35 | 994 tokens | **76th largest** | **396 chars** | 2 |
| median case | 1,756 tokens | — | — | — |

q35 is *"How much protein is in 100g of almonds"* — a table lookup with a 396-character answer,
one of the shortest in the set, and the judge spent 3,000 output tokens on it. Both cases have
smaller-than-median prompts. Nothing about the input explains the spend, so the model is
looping rather than writing, and a 6,000-token cap would most likely buy a longer loop and a
bigger bill.

**The ragged reason fields in section 2 point at the same cause.** 9.3% of reason strings carry
trailing JSON punctuation and 7.4% contain newlines, which is the model fighting the
structured-output format rather than the content. Two cases where that fight does not terminate
is a consistent picture.

### Cheapest fix first, in order

1. **Retry just the two.** Non-determinism is real on this judge — q04's verbosity verdict
   flipped between the 16-case and 86-case runs on identical input. Two calls, **about $0.03**.
   Not run, because it is a paid call.
2. **If they truncate again, drop effort to `low` for those two.** Effort is the thinking
   control on this model, and thinking is what is being spent. Cheaper per call, not dearer.
3. **Only if both fail: `thinking: {"type": "between_tools"}`**, which turns thinking off on
   `claude-sonnet-5-5` and is accepted at effort `high` or below. It removes the thinking
   budget from the equation entirely. Check verdict quality on a few known cases before
   trusting it, since the judge's accuracy may depend on that thinking.

Do **not** raise `max_tokens` again before trying 1 and 2.
