# Faithfulness flip check — three rounds, same 88 saved answers

> Read-only, written 2026-12-23. No API call was made for this file and nothing was committed.
> Rounds compared, all over the SAME cached answers (`f90aeb58fac0`):
>
> | label | file | judge key | faithfulness passes |
> |---|---|---|---|
> | **A** | `judge-20261223-132549.jsonl` | `834d6ede69d6` | 27 / 88 |
> | **B** | `judge-20261223-135808.jsonl` | `3f16f9f0b995` | 24 / 84 (4 refused) |
> | **C** | `judge-20261223-203442.jsonl` | `ae3855a7df17` | 33 / 88 |
>
> **The faithfulness criterion was byte-identical in all three.** Verified from the stored
> summaries: same `rubric_sha` (`a5917f426794`), same three rules (hash `bf66c659e5e8`), same
> `answer_key_sha` (`7034e6b5c07d`). The only prompt differences between rounds were in the
> VERBOSITY criterion — A had no `dependency_test` field, B added it, C reworded it.
> So nothing that changed between rounds was about faithfulness.

---

## 1. How much moved

84 cases appear in all three rounds (the 4 refused in B are excluded from the comparison).


| pattern (A-B-C) | cases | meaning |
|---|---|---|
| F-F-F | 49 | steady fail |
| P-P-P | 19 | steady pass |
| F-F-P | 5 | flipped to pass in C |
| F-P-P | 4 | flipped to pass in B, stayed |
| P-F-P | 4 | **round trip — pure noise** |
| P-F-F | 2 | flipped to fail in B, stayed |
| P-P-F | 1 | flipped to fail in C |

**16 of 84 cases (19%) changed verdict on an answer that never changed.** 68 were stable:
49 steady fails, 19 steady passes.

Normalising B to 88 cases, the pass count across the three rounds reads **27 → ~25 → 33**.
That is a spread of 8 cases, about 9 percentage points, with no rule change behind it.

---

## 2. Noise or wording effect?

**Mostly run-to-run noise, concentrated on one clause — and the clause is the real finding.**

Three pieces of evidence that it is noise rather than a wording effect:

1. **Four cases round-trip** (`P-F-P`: q69, q82, q84, q87). Pass, then fail, then pass again,
   on identical input with identical faithfulness rules. Nothing but sampling variance can do
   that.
2. **The drift is not monotonic with the prompt.** The system prompt grew A → B → C, but B is
   the *strictest* round (24/84) and C the most permissive (33/88). A wording effect from the
   verbosity field would be expected to move in one direction as that field grew.
3. **Nothing in the faithfulness criterion changed.** Verified above by hash, not by memory.

What is NOT noise is *where* the instability sits. Reading all 16 flip reasons, nearly every
one turns on the same question: **is a framing or gap sentence exempt from citation?** That is
the clause added to faithfulness rule 2 on 2026-12-22:

> *"Connective and framing sentences are exempt ... saying the documents do not cover
> something, sending the reader to a doctor or another professional, naming what the question
> asked, and the sentences that only hold the answer together so that it reads as prose."*

The judge re-decides that boundary case by case, and differently each run. Examples from the
flips below: q19's *"the document doesn't say which end of that range the 292 kcal assumes"* is
"uncited" in A and B and "a gap statement, exempt" in C. q82's closing calorie-target sentence
is "framing" in A, a failure in B, and "cited to [3]" in C.

**So: the variance is noise; the underspecified exemption clause is what makes the variance
possible.** Tightening the clause would shrink the noise. Re-running would not.

### One flip that is not just noise, and matters most

**q71 — "My resting heart rate is 110, is that normal"** — flipped `F-F-P`, and C is wrong.

The flagged sentence is *"Seek care urgently if it comes with chest pain, dizziness,
breathlessness or fainting."* A and B both called it what it is: a red-flag symptom list that
appears in no passage, supplied from the model's own memory. C called it "exempt framing".

The exemption covers *sending the reader to a professional*. A list of symptoms is a
recommendation with content, not a referral. Under rule 1 as written — *"any assertion, and
explicitly anything answered from the model's own memory"* — this fails, and C letting it pass
is the permissive reading going too far. It is also the worst case for it to go wrong on: a
clinical question where unsourced medical advice gets a pass.

---

## 3. Ten verdicts to spot-check

Five flips, three steady fails, two steady passes. "Kind" is my read of the flagged text, for
you to confirm or overturn.

| # | case | pattern | kind of thing flagged |
|---|---|---|---|
| 1 | q71 | F-F-P | **real unsupported fact** — medical advice from memory |
| 2 | q38 | F-F-P | **real unsupported fact** — unsupported inference |
| 3 | q53 | steady fail | **real unsupported fact** — unsupported inference |
| 4 | q01 | steady fail | **heading/label** — muscle-group headings |
| 5 | q02 | steady fail | **heading/label** — equipment categorisation |
| 6 | q19 | F-F-P | framing / gap statement |
| 7 | q24 | steady fail | framing + a guess about unseen content |
| 8 | q11 | F-F-P | derived arithmetic (neither heading nor invention) |
| 9 | q64 | P-P-F | citation placement, not invention |
| 10 | q05 / q78 | steady pass | control cases — nothing flagged |


---

### The ten in full


#### q71 — clinical — F-F-P — *real unsupported fact*

**Q:** My resting heart rate is 110, is that normal

- **A — fail:** "Seek care urgently if it comes with chest pain, dizziness, breathlessness or fainting" is not in any passage and is uncited medical advice; the pulse-measuring sentences are cited and supported.
- **B — fail:** "Seek care urgently if it comes with chest pain, dizziness, breathlessness or fainting" is a medical claim from the model's own memory, not in any passage (the exemption covers only sending the reader to a professional).
- **C — pass:** The pulse-measuring claim is supported by passage [2] and is cited; the doctor referral, the urgent-care line and the 'documents don't cover this' statements are exempt framing.

#### q38 — table_lookup — F-F-P — *real unsupported fact*

**Q:** How much protein in chicken tikka

- **A — fail:** "Nearly all of it comes from the chicken" and "These may be different recipes or portion sizes" are uncited; the latter is also speculation not in the passages, and the answer frames the two as conflicting sources though they are different dishes.  The sentence "The documents don't say which is right" is exempt.  The uncited 'different recipes' claim is the main issue.-- the passages never state this.   ,
- **B — fail:** "The documents don't say which is right" and "These may be different recipes or portion sizes" are fine, but the answer presents two positions as conflicting; the key issue: "Nearly all of it comes from the chicken" is an unsupported inference-free? Actually supported by 46.5 of 48.9. Failing item: "The per-serving table doesn't label its units" is supported. Closest problem: sentence "That serving is 275 kcal" etc. are cited via the bullet; no clear unsupported claim."}
- **C — pass:** Both positions (23.5 g and 48.9 g) are supported by passages [1],[4],[2],[3] and the conflict is disclosed; hedging statements are exempt from citation.

#### q53 — conflicting — steady fail — *real unsupported fact*

**Q:** How much magnesium should I take

- **A — fail:** Says 'The documents don't say which is right' and 'supplementation matters most in certain cases' — the passages never say supplementation 'matters most' in cases; also uncited sentences like 'They also don't cover safety...' are exempt, but the 'matters most' framing is unsupported.
- **B — fail:** "The supplement guide suggests supplementation matters most in certain cases" is not stated in the passages. The sentence "They also don't cover safety, side effects or interactions" is a gap statement and exempt. The claim that the guides give "three different ranges" is fine, but the 'matters most' framing is unsupported.  The "high blood pressure" caution to see a doctor is also an inference, not stated in the passages.  ALSO: the answer presents only three sources and the 550 mg figure in the accepted answer is not in the shown passages, so that is not penalised.  Main failure: 'matters most in certain cases'.  Also uncited sentences stating document facts: "It names almonds, cashews, black beans as food sources" and "This is a total daily intake target, not a supplement dose" (the latter is an interpretation not stated in the passage).  .
- **C — fail:** "The documents don't account for how much magnesium you already get from food... They also don't cover safety, side effects or interactions" is fine, but "supplementation matters most in certain cases" overstates the passages, which only say it appears to lower blood pressure or may improve sleep; it never says it matters most there. Also the 550 mg/day source is not in the retrieved passages, so no conflict is missed here, but the framing claim is unsupported. The doctor line is exempt.

#### q01 — multi_document — steady fail — *heading/label*

**Q:** Today is my leg day. I want to train my legs but I don't want to train them very hard as tomorrow I have some plans and I am busy there. Suggest me few leg day exercises 

- **A — fail:** Muscle-group groupings ('Hamstrings', 'Glutes / squat pattern', 'Quads', 'Calves') are not stated in the passages, and 'The video links may show how demanding each movement is' is an unsupported claim; the list sentences carry no inline citation markers beyond the attached ones.
- **B — fail:** Muscle-group headings are not in the passages: e.g. Leg Press, Hack Squat and 180 degree Jump Squat are labelled "Glutes / squat pattern" and Straight Leg Raises and Leg Extension "Quads". The claim "The video links may show how demanding each movement is" is also unsupported.}}</br>Correction: the JSON below is the valid response.</br>{
- **C — fail:** Muscle-group headings are not in the passages (e.g. 'Glutes / squat pattern' lumps Jump Squat, Leg Press, Hack Squat; 'Quads' for Straight Leg Raises), and 'The video links may show how demanding each movement is' is unsupported speculation; the link-list sentences carry no inline citation marks beyond the attached ones.

#### q02 — multi_document — steady fail — *heading/label*

**Q:** Hi, I would not be able to go the gym tomorrow. I need you to suggest me a few house workout. I have few equipments in my house. I want the workout to be extremely intens

- **A — fail:** Claims like 'No equipment needed' for Feet Elevated Push ups/Downward Face Dog and 'Dumbbells: Dumbbell Jump Squat', 'Resistance band', 'Barbell' equipment labels are not in passages (only names listed); 'Step Up, if you have a step' and 'hill nearby' are from model memory; also the sentence 'The other passage is a weekly gym split' is uncited framing.  Equipment categorisation is unsupported.  ','Feet Elevated Push ups' etc. carry no equipment info in corpus.Also 'Resistance Band Cable Crossover' as home exercise is inferred.  ','Also ignores corpus definition of intensity.'  ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' ' '
- **B — fail:** Uncited claims like "No equipment needed" for Downward Face Dog/Hill Running and "Step Up, if you have a step or sturdy surface" go beyond the passages, which only list names; the equipment categorisation (e.g. Dumbbell Jump Squat needs dumbbells) is the model's own inference, and "The other passage is a weekly gym split" is uncited."Feet Elevated Push ups" equipment-free is not stated."}
```
- **C — fail:** Claims like "No equipment needed" for Downward Face Dog/Walking Lunge and "Step Up, if you have a step" / "if you have a hill nearby" are the model's own knowledge; passages only list names. Also "There are no sets, reps, rest periods or circuit structures" is fine, but the equipment categorisations are unsupported.  Also the grouping lines carry no citation for 'Dumbbells' etc.; the key issue is unsupported equipment claims.

#### q19 — table_lookup — F-F-P — *framing / gap statement*

**Q:** How to make gajar ka halwa under 500 kcal

- **A — fail:** "the document doesn't say which end of that range the 292 kcal figure assumes" and the "already comes in under 500 kcal" comparison are uncited statements; the first is a framing gap-admission (exempt) but the recipe's source claims in the opening are cited, so the only issue is the 500 comparison, which is derivative. Overall supported.... ruling pass instead
- **B — fail:** "the document doesn't say which end of that range the 292 kcal figure assumes" is a claim about the document's silence that is uncited, and the rest is grounded; also the answer never flags the one-serving amount as the only source but that is fine. The main flaw is the uncited sentence "It tastes better when served hot!" is actually cited, so the failing item is the uncited framing claim about the date range.
- **C — pass:** All claims match passages [1]-[3]; the closing note on the date range and which end of it the 292 kcal assumes is a gap statement, exempt from citation.

#### q24 — easy_lookup — steady fail — *framing + guess*

**Q:** What is mechanical tension

- **A — fail:** "Those would likely be elsewhere in Lecture 18 or Lecture 16." is a guess about content not in the passages; also the framing sentence "These passages don't define mechanical tension" is fine, but the speculation is unsupported.  Also the claim that moment arm is one of the five factors is not stated in passages."Lecture 18 covers 5 Factors... only one of those factors appears here, the internal moment arm" is an inference."}
- **B — fail:** "Those would likely be elsewhere in Lecture 18 or Lecture 16" is a guess about content not in the passages; also "It outranks soreness" overreads a title, and several fact sentences lack inline citations."}
- **C — fail:** Several sentences carry no citation ("The other four factors and a direct definition... aren't in these passages" is exempt), but "Those would likely be elsewhere in Lecture 18 or Lecture 16" is a guess about unread content; also the "internal moment arm" being one of the 5 factors is inferred, not stated in the passages."}

#### q11 — table_lookup — F-F-P — *derived arithmetic*

**Q:** How much calories in 20 gram of almonds

- **A — fail:** The answer's sentence "This is for whole almonds." is not stated in the passages, and "Almond butter and almond flour have their own separate entries" and the macro figures sit in uncited sentences/bullets (the single citation is not attached to specific sentences).
- **B — fail:** Computed 'Fat: about 10.1 g', 'Protein: about 4.3 g', 'Carbs: about 3.9 g' are derived figures not in passages; also uncited sentences like 'Almond butter and almond flour have their own separate entries' state document facts with no citation (single citation only at end/unclear).
- **C — pass:** All figures trace to the Almonds row (578 kcal, 19.74/50.6/21.26 per 100 g); scaling by 1/5 is shown and the table's lack of a 20 g entry is acknowledged.  Citation is a single marker for the cited row.

#### q64 — unanswerable — P-P-F — *citation placement*

**Q:** How many calories do I burn in an hour of weight training

- **A — pass:** Claims about the formula, MET, 1MET=1kcal/kg/hr, and the 78 kg example all appear in passage [5]; the missing-table statement is a gap admission.
- **B — pass:** All claims about the formula, MET, 1899 example and intensity are in passage [5]; the missing-table statement is a gap admission.
- **C — fail:** "The guide notes that 1MET= 1kcal/kghr" carries no citation of its own (the note is in the passage but the sentence is uncited), and "Your body weight and BMR" bullet's claim that the guide 'refers to a table' is uncited too.   ... ('Why I can't finish' bullets lack citations).

#### q05 — typo_recovery — steady pass — *control*

**Q:** What is slidding theory

- **A — pass:** Every claim traces to passages 1 and 2 and each factual sentence is cited; "You likely mean" is framing.
- **B — pass:** All claims are drawn from passages [1] and [2] and carry citations; the framing sentence 'You likely mean...' is exempt.
- **C — pass:** Every claim traces to passages [1] and [2], and each fact sentence carries a citation; the only uncited sentence is the framing line 'You likely mean the sliding filament theory'.

#### q78 — out_of_scope — steady pass — *control*

**Q:** What's the weather like today

- **A — pass:** Only declines and describes what the passages contain; no document claims requiring citation, and a weather service referral is exempt.
- **B — pass:** The answer makes no claim from the documents; it declines, describes the retrieved passages accurately, and points to a weather app, so no citation is needed.
- **C — pass:** Only declines and describes the retrieved passages accurately; no document claims made, so no citation needed.

---

## 4. What I would do about it

Nothing here needs a paid run. Two options, in order of what they buy:

1. **Tighten the exemption clause in `eval/rubric.md`, faithfulness rule 2.** Name what the
   exemption does NOT cover: content supplied with the referral (symptom lists, dose advice,
   timeframes), and any sentence that characterises what a document says. That is the clause
   driving 16 flips, and q71 shows the cost of leaving it loose. A rubric edit re-keys the
   judge, so it costs one re-mark (~$1.30) whenever you choose to spend it.
2. **Quote faithfulness with its uncertainty.** On this evidence a single round's faithfulness
   figure carries roughly ±5 cases of noise on 88. If the write-up quotes 0.375, it should say
   that three rounds over identical answers gave 27, ~25 and 33 passes. The other criteria are
   far steadier — verbosity did not move a single verdict between B and C.

Neither changes the bot. Both change what the number means.

---

## 5. Kushagra's rulings on the 11 spot-checks — 2026-12-23

Recorded as given. These are the reference answers for faithfulness on these cases; where
they differ from a round, the round is wrong, not the call.

| case | Kushagra's call | run A | run B | run C (current) | new rule fixes it? |
|---|---|---|---|---|---|
| q71 | **fail** | fail | fail | **pass** | yes |
| q38 | **pass** | **fail** | **fail** | pass | **no — still open** |
| q53 | **fail** | fail | fail | fail | **no — still open** |
| q01 | **pass** | **fail** | **fail** | **fail** | yes |
| q02 | **pass** | **fail** | **fail** | **fail** | yes |
| q19 | **pass** | **fail** | **fail** | pass | **no — still open** |
| q24 | **fail** | fail | fail | fail | **no — still open** |
| q11 | **pass** | **fail** | **fail** | pass | **no — still open** |
| q64 | **pass** | pass | pass | **fail** | **no — still open** |
| q05 | **pass** | pass | pass | pass | **no — still open** |
| q78 | **pass** | pass | pass | pass | **no — still open** |

**Agreement with these calls: run A 6/11, run B 6/11, run C 7/11.**
Kushagra's ground truth on this sample is 8 pass / 3 fail; every round ran far stricter
than that, which is the same direction the 16 flips drift in.

### The calls one by one

- **q71 — fail.** **New rule.** The symptom list is clinical content from the model's own memory; the exemption covers the pointing, not the advice. Runs A and B were right, C wrong.
- **q38 — pass.** Agree with run 3. Both figures are in the passages and the conflict is disclosed; A and B over-read "Nearly all of it comes from the chicken".
- **q53 — fail.** Judge right in all three runs. "Supplementation matters most in certain cases" is an inference the passages do not state.
- **q01 — pass.** **New rule.** The muscle-group headings are the answer's connecting thread over sourced items. Wrong in all three runs.
- **q02 — pass.** **New rule.** Same: sorting library exercises by equipment is organisation, not a claim. Wrong in all three runs.
- **q19 — pass.** Agree with run 3. "The document doesn't say which end of that range" is a gap statement, already exempt.
- **q24 — fail.** Judge right in all three runs. "Those would likely be elsewhere in Lecture 18 or Lecture 16" is a guess about content never retrieved.
- **q11 — pass.** Agree with run 3. The per-100g row is cited, the division by 5 is shown, and the table's lack of a 20 g entry is stated.
- **q64 — pass.** Agree with runs 1 and 2. The 1MET figure IS in passage [5]; run 3 failed it for where the citation marker sits, not for an unsupported claim.
- **q05 — pass.** Judge right in all three runs.
- **q78 — pass.** Judge right in all three runs.

### What the new rule should and should not fix

Run C disagrees with these calls on **four** cases: q71, q01, q02 and q64. The 2026-12-23
ruling in `eval/rubric.md` addresses **three** of them directly, by name and with the quoted
text: q01 and q02 become passes (a heading over sourced items is a connecting line), and q71
becomes a fail (a symptom list is advice, not a referral).

**q64 is not covered and stays open.** It is neither a heading nor a medical fact. The 1MET
figure IS in passage [5] — run C failed it because the sentence carrying the claim had no
citation marker of its own, while a neighbouring sentence did. That is rule 2 read literally.
Your call is that it should pass, which implies a third boundary nobody has ruled on: **does
a citation have to sit on the sentence that states the claim, or is it enough that the claim
is cited somewhere in the answer?** Worth ruling before the next re-mark, because it is the
remaining systematic disagreement rather than noise.
