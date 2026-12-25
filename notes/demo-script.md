# Demo script — 2 minutes

**Rewritten 2026-12-24.** Audience: a hiring manager deciding whether I can do AI PM work.
The demo is evidence of judgement, not a feature tour. Lead with what works, close on the one
gap I own and what I am doing about it.

**Spoken length: 359 words, about 135 seconds at a natural pace.** The part-timings below are
targets, not measurements, and part 2 includes time where the answer is streaming and nothing
is being said. If you run long, cut the second paragraph of part 3 — the model tradeoff — the
Q&A below covers it.

Figures are from the current repo — answers from the generation cache `f90aeb58fac0`, judge
verdicts from the published round `214296cde7cf` (2026-12-23). The previous version is kept as
`notes/demo-script-old.md`.

Run `streamlit run app.py`. Leave the sidebar `k` at 5.

**Do not put a coaching PDF on screen.** The corpus is third-party material. Only the app is
shown.

**Four numbers in the whole script**, and no more: 73 documents, 88 questions, 85 of 86,
and the monthly cost range. Everything else is said in words. If you find yourself quoting a
decimal, you have left the script.

---

## 1 — What it is and who it's for (0:00–0:15)

> "A question-answering assistant over a coaching library — 73 documents of lecture notes and
> recipe books. For someone with a specific question who isn't going to read 900 pages. It
> answers from these documents and nothing else."

---

## 2 — It working (0:15–1:00)

Type:

```
how mcuh protien in paneer tika
```

> "Two typos, on purpose."

The whole answer:

> **"A serving of paneer tikka has 23 g of protein."**

Open the panel under it and point at the source line.

> "One sentence, with the page it came from. It matched a typo'd question to the right row,
> answered from the page rather than from what the model knows, and gave the number with its
> unit."

*(If you want one more beat here, the panel also shows which of the five fetched passages the
answer actually used. Four of five on a good question, one of five on a weak one — that ratio
is how I tell a retrieval problem from a writing problem.)*

New question:

```
What is the recipe of shawrma
```

> "There's no shawarma anywhere in this library. Watch the first line."

> **"I don't have a shawarma recipe in these documents."**

> "That's the guardrail, and the part I'd defend hardest — a bot that invents a recipe is worse
> than no bot.
>
> And then it over-explains. Three recipes nobody asked for, under a correct refusal. That's
> the gap I'll come back to."

---

## 3 — How I know it works (1:00–1:35)

Close the app. Talk.

> "Behind this is a test set of 88 questions I wrote — lookups, unanswerable ones, clinical
> ones. Scripts check part of it; for the rest a second AI judges each fact against the page it
> cites, and whether the answer runs long. The point isn't the judge, it's the calibration: I
> marked all 88 by hand first, and on running long it caught **85 of the 86** I flagged. An
> uncalibrated judge tells you nothing.
>
> On retrieval, two numbers. Recall is how much of what a question needs gets fetched — about
> **eight in ten** documents. Precision is how much of what's fetched is actually needed —
> about **two in three**. Ten passages instead of five lifts recall and costs precision, so I
> stayed at five."

---

## 4 — What's next (1:35–2:00)

> "That gap is the one that matters most. Correct, well sourced, too long — **between $990 and
> $2,550 a month at ten thousand answers a day.**
>
> I tried telling it to stop once it's answered. A quarter shorter, and it dropped a line it
> had to keep — so I didn't ship it. The judge now names the sentence to cut, so the next
> attempt is targeted."

**Last line:**

> "V1 is done — it retrieves, it answers, it refuses, and I can measure all three. Here's
> what's next. I'll use the sentences the judge flags to teach it to stop once it has answered. Then I fix how the cookbooks are chunked. Right now they're cut into fixed-size pieces, so a recipe's name and its nutrition numbers can land in different chunks, and the search misses the number. Chunking by recipe keeps each one whole, which should lift recall on recipe questions."

---

## If a question comes up

- **"Why not just use ChatGPT?"** — It answers from the open internet. The point here is that
  the answer comes from *these* documents, and you can see which page. That's the whole
  product.
- **"Can I try it?"** — Not hosted; the corpus isn't mine to redistribute. Happy to run any
  question you like, live.
- **"How do you know the judge is right?"** — I don't take it on trust. It's checked against
  88 answers I marked by hand, and I quote its catch rate rather than its agreement rate,
  because most of my own marks are failures and an agreement rate would flatter it.
- **"Did you compare models?"** — Yes, head to head on the whole set, same prompt and same
  retrieval, so the model was the only variable. The cheaper one came in around 60% cheaper
  and nearly twice as fast, and broke two of my own rules: it hedged a unit instead of stating
  it, and it blurred which document said what when two documents disagreed. I'm paying for
  strictness deliberately. *(Measured on the 80-case version of the set, before the judge
  existed — say so if asked.)*
- **"What would you do with more time?"** — Keyword search alongside the semantic search. The
  questions that fail are the ones where the right document exists and isn't retrieved, and
  they fail on exact terms — a dish name, "whey-free" — which is what keyword search is for.
- **"What's the weakest part?"** — Questions needing several documents at once. I can name the
  category, the cases, and the fix, which is the honest version of an answer.

## Don't demo these

- Anything from the vague or multi-document categories — correct behaviour there is a hedge
  plus a partial answer. Right product call, dull 90 seconds, and it invites a conversation
  about weaknesses before you've shown strength.
- Any case whose answer runs long. Part 4 covers over-talking as a decision I made; showing it
  on screen makes it look like a surprise instead.
