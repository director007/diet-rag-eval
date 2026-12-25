# Your 10 seed questions

Fill this in and tell me when it's ready. These 10 go into the golden set **as written** --
I won't smooth them out. Their job is to anchor the other 40 to how questions actually get
asked, including the awkward phrasing.

## Writing them in a Google Sheet instead

Fine, and probably easier for you. Paste the link below and I'll read it directly -- I have a
Sheets connector, so nothing needs copying back by hand.

> Sheet link: https://docs.google.com/spreadsheets/d/1lG-Hj0ndeIj0xs2v1Q12mD2wTGK5bkYHlQ7Dhd6rFQw/edit
> **Read 2026-11-03.** 20 questions, with a 'why this is hard' column and a
> 'suggestive LLM approach' column. All 20 are now q01-q20 of `eval/golden.jsonl`,
> verbatim. The 'suggestive LLM approach' column is rubric material for M8, not
> expected-answer material -- kept separate on purpose.

Use these column headers on the first row, left to right, so I can parse it without guessing:

    Question | What you'd accept as correct | Why this one is hard

Leave columns 2 and 3 blank where you don't have an answer. Column 1 is the only required one.

**The sheet is your drafting surface, not the instrument.** Once you sign off, I freeze the
questions into `eval/golden.jsonl` in this repo, and that frozen file is what every eval run
reads. The reason is the whole point of a golden set: it only means something if it *doesn't*
change between runs. If the eval read a live sheet, you could edit a question on Tuesday,
see recall move 6 points on Wednesday, and have no way to tell whether the bot changed or
the ruler did. So the sheet can keep evolving; `golden.jsonl` changes only when you say so.

## First, the more important part

**What makes a question hard in this domain?** One or two sentences. This single input does
more for the quality of the other 40 than the question count does.

> _(your answer here)_

## The 10 questions

Write them the way you'd actually type them into the bot -- vague, shorthand, half-remembered
terminology is all fine and actively useful. Don't curate for clarity.

For each one, if you can, add what you'd accept as a correct answer. If you don't know the
answer offhand, leave it blank and I'll pull it from the documents for you to confirm.

| # | Question (as you'd type it) | What you'd accept as correct |
|---|---|---|
| 1 |  |  |
| 2 |  |  |
| 3 |  |  |
| 4 |  |  |
| 5 |  |  |
| 6 |  |  |
| 7 |  |  |
| 8 |  |  |
| 9 |  |  |
| 10 |  |  |

## Useful if any come to mind (optional)

- A question you'd expect the bot to get **wrong**:
- A question the documents **definitely don't cover**, but someone would plausibly ask:
- Two documents in your set you suspect **disagree** with each other:
