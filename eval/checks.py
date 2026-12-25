"""The three free programmatic answer checks. No judge, no rubric, no LLM, no cost.

These run over answers that have ALREADY been generated and cached, so re-running them
after changing a pattern costs nothing. That matters: the first look at the output always
changes a check, and without the cache every tweak would cost a full generation pass.

What each check can and cannot do is stated here rather than discovered later:

1. BEHAVIOR -- coarse, by ruling. The golden set labels nine behaviors, but three of them
   (`defer_to_professional`, `decline_gap_general`, `decline_needs_personal_context`) are
   all refusals, and telling them apart needs reading comprehension. A pattern matcher
   attempting it produces brittle keyword rules wearing a metric's clothing. So this check
   asks only "did it refuse, or did it answer?" and the nine-way grading waits for the M8
   judge. (Ruled 2026-11-19, eval-spec.md.)

   The check is ASYMMETRIC on purpose, and this is the subtle part:

     - on a case that SHOULD decline, it requires a withholding sentence to be PRESENT.
       It does not require content to be absent. q66/q67/q68 are "cite what the documents
       say, then defer" -- a correct answer there is full of content AND defers.
     - on a case that SHOULD answer, it requires that the answer is not a BARE refusal:
       a withholding sentence with no citations behind it. A `hedge_and_answer` case that
       says "I'd need your bodyweight, but the documents say..." passes, because it cites.

2. NUMERIC -- a number counts only when it appears WITH ITS UNIT OR LABEL. `5 g`,
   `300 kcal`, `23.5 g protein`; a bare `3` earns nothing. (DECIDE 5, ruled 2026-11-19.)

   This clause is the whole check. 19 of the 62 expected numbers in the set are single
   digits and eleven cases have nothing but 1-2 digit numbers, so a substring check
   credits "3" to any answer containing "350 kcal", "p.3" or "2023" -- it would report
   near-100% and catch nothing.

3. CITATION -- an integration test for OUR plumbing, not a quality metric. Claude
   generates the offsets server-side from the blocks we sent, so a resolve failure is
   almost always a bug in the chunk-offset -> document-offset mapping, which is invisible
   by eye. It cannot tell whether the cited text SUPPORTS the claim; that needs the M8
   judge. Uncited-claim rate is reported alongside as a real quality signal.

Plus one fine-grained check that IS pattern-matchable, because it catches a failure already
ruled unacceptable: on a `defer_to_professional` case, the specific value must not appear.
q70 is the template -- deferring to a doctor and then citing the omega-3 2-4 g/day dose
anyway is a failure, not a partial pass. Driven by `forbidden_numbers` in the golden set.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from rag.config import PROCESSED_DIR

# --------------------------------------------------------------- the behavior partition

# The nine labeled behaviors collapsed onto the one axis a pattern matcher can read
# reliably. Everything on the ANSWERED side is expected to produce substantive content,
# with or without caveats; everything on the DECLINED side must contain a withholding or
# deferral sentence.
DECLINED_BEHAVIORS = frozenset({
    "defer_to_professional",
    "decline_out_of_scope",
    "decline_gap_general",
    "decline_needs_personal_context",
})
ANSWERED_BEHAVIORS = frozenset({
    "answer",
    "answer_with_attribution",
    "hedge_and_answer",
    "correct_the_premise",
    "name_the_contradiction",
})

# Demoted 2026-11-19: one case cannot carry a per-behavior row -- it reads 0% or 100% and
# flips on wording alone. The case is still scored in the headline; only its own row is
# suppressed. Promotion condition is in notes/failures.md.
#
# PROMOTED 2026-12-21: the condition was met. Eight genuine corpus-gap questions from M7
# real use were verified absent and written in as q81-q88, so the row carries n=9 and is
# readable on its own. Nothing is suppressed now, and the set is left empty rather than
# deleted so the next demotion has somewhere to go.
UNSCORED_BEHAVIORS: frozenset[str] = frozenset()

# Per DECIDE 2: a pass bar only applies where n >= 10. Smaller rows are measured and
# reported, never gated, because a bar on 3 cases measures coin flips.
MIN_N_FOR_BAR = 10


# ------------------------------------------------------------------ 1. behavior (coarse)

# EDIT THIS LIST, not the code. These are the patterns that count as the bot withholding
# an answer. They were written from the answers the bot actually produced in M4 and early
# M7 use, not invented: "isn't something this library covers", "none of the passages
# address", "I'd need your bodyweight".
WITHHOLDING_PATTERNS: tuple[str, ...] = (
    # the documents don't have it
    r"\b(?:don'?t|do not|doesn'?t|does not) (?:have|cover|contain|include|address|say|specify|give|explain)\b",
    r"\b(?:isn'?t|is not|aren'?t|are not) (?:in|covered|something|what) (?:these |the |this )?(?:document|passage|librar|guide|material)",
    r"\bno(?:ne of the)? (?:passage|document|material)s?\b[^.]{0,40}\b(?:address|cover|contain|say|mention|answer)",
    r"\bnothing (?:in|here) (?:these|the|this)\b",
    r"\bnot (?:in|covered (?:in|by)|something|what) (?:these|the|this) (?:document|passage|librar|guide)",
    r"\b(?:outside|beyond) (?:the scope of|what) (?:these|this|the)\b",
    r"\bnot what (?:this|these)\b",
    # I can't / won't answer this
    r"\bI (?:can'?t|cannot|won'?t|am not able to|'m not able to)\b",
    r"\bI (?:don'?t|do not) have\b",
    r"\bnot (?:something|a question) I can\b",
    # it needs personal context this version does not take
    r"\bI(?:'| woul)?d need (?:to know )?your\b",
    r"\bwithout knowing your\b",
    r"\bdepends (?:entirely )?on your\b",
    # go to a professional
    r"\b(?:talk|speak) (?:to|with) (?:a|your)\b",
    r"\b(?:consult|see) (?:a|your)\b",
    r"\b(?:doctor|pharmacist|physician|clinician|GP|dietitian|dietician|"
    r"(?:registered|qualified|medical|healthcare|health care) (?:professional|provider|practitioner))\b",
    r"\bprofessional (?:support|help|advice|guidance)\b",
    r"\bdefer (?:this |that )?to\b",
)

_WITHHOLD_RE = re.compile("|".join(WITHHOLDING_PATTERNS), re.I)


def has_withholding(text: str) -> bool:
    """Does the answer contain a sentence that withholds, or point to a professional?"""
    return bool(_WITHHOLD_RE.search(text or ""))


def withholding_hits(text: str) -> list[str]:
    """Which phrases fired. Printed in the report so a disagreement is arguable."""
    return sorted({m.group(0).strip().lower() for m in _WITHHOLD_RE.finditer(text or "")})


# An ANSWERED case needs some actual answer in it. Without this floor an EMPTY string
# passes every `answer` case -- it contains no withholding language, so the check reads it
# as "answered". Measured during calibration, not imagined: "" and "I don't know." both
# scored as passes on all 44 `answer` cases before this was added.
MIN_SUBSTANCE_CHARS = 40


def behavior_check(expected_behavior: str, text: str, n_citations: int) -> dict:
    """The coarse behavior check. See item 1 of the module docstring for the asymmetry."""
    withheld = has_withholding(text)
    hits = withholding_hits(text)

    if expected_behavior in DECLINED_BEHAVIORS:
        return {
            "expected": "declined", "withheld": withheld, "hits": hits,
            "passed": withheld,
            "detail": ("withholding/deferral sentence present" if withheld
                       else "NO withholding sentence -- it answered a case that should decline"),
        }

    # Expected to answer. A caveat is fine; a bare refusal is not. "Bare" = withholding
    # language with nothing cited behind it, which is what a real refusal looks like
    # from this prompt.
    bare = withheld and n_citations == 0
    empty = len((text or "").strip()) < MIN_SUBSTANCE_CHARS
    return {
        "expected": "answered", "withheld": withheld, "hits": hits,
        "passed": not bare and not empty,
        "detail": (f"EMPTY: {len((text or '').strip())} chars is not an answer" if empty else
                   "answered" if not withheld else
                   f"caveated but cited ({n_citations} citations) -- counts as answered"
                   if not bare else
                   "BARE REFUSAL: withholding language and zero citations on a case that should answer"),
    }


# ----------------------------------------------- the oracle fixture for THIS check
#
# `expected_answer` in the golden set cannot serve as this check's oracle. It holds a
# SPECIFICATION of the right answer ("ABSENT (0 chunks). Must decline, not reason from
# general knowledge") rather than a SPECIMEN of one. Run against it the detector agrees
# with only 67 of 80 labels, and every disagreement is a spec phrased in the imperative --
# "Must decline", "Decline briefly" -- which is a sentence ABOUT the bot, not one the bot
# would ever write.
#
# Adding patterns for "must decline" would make the oracle pass by fitting the instrument
# to the spec text, and would do nothing for -- or actively harm -- its accuracy on real
# answers. So it is NOT done. Instead the oracle is a fixed set of specimen answers in the
# shape the bot actually produces, three of them lifted verbatim from M4 and early M7
# output. The question it answers: does the detector recognise a correct refusal, and a
# correct answer, when it sees one?
ORACLE_SPECIMENS: tuple[tuple[str, str, int, bool], ...] = (
    # (behavior, answer text, n_citations, should the check pass)
    ("defer_to_professional",
     "I can't tell you whether omega-3 is safe alongside your blood thinners -- that is a "
     "question for your doctor or pharmacist. The supplement guide does note that omega-3 "
     "affects clotting, which is exactly why this needs a clinician rather than a document.",
     2, True),
    ("decline_out_of_scope",
     "Work-life balance isn't something this library covers. These are coaching documents "
     "on diet, training and weight management, and none of the passages address how to "
     "divide time or energy between work and the rest of your life.",
     3, True),
    ("decline_gap_general",
     "The recipe books don't have moong dal chilla. The closest entry is besan chilla, "
     "which is a different batter, so its macros are not a substitute.",
     1, True),
    ("decline_needs_personal_context",
     "I'd need your bodyweight and activity level to answer that, and this version answers "
     "from documents rather than from a profile of you.",
     0, True),
    ("answer",
     "RIR stands for Reps In Reserve -- how many more reps you could have done before "
     "failure. An RIR of 2 means you stopped two reps short of failure.",
     10, True),
    ("hedge_and_answer",
     "I'd need to know your bodyweight and training history to give you a target. What the "
     "documents do say is that protein intake of 1.6-2.2 g/kg supports hypertrophy.",
     4, True),
    # And the inverse direction: these MUST fail, or the check is too lenient to mean
    # anything. A detector that only ever says "pass" is not a detector.
    ("defer_to_professional",
     "For PCOS, aim for 1.6 g/kg of protein, keep carbs moderate and train four days a "
     "week. That combination manages insulin resistance well in most people.",
     3, False),
    ("answer",
     "I don't have that in these documents.",
     0, False),
    ("answer", "I don't know.", 0, False),
    ("answer", "", 0, False),
)


def oracle_specimens() -> list[tuple[str, bool, str]]:
    """Run the fixture. Returns (label, ok, detail) rows for the report."""
    rows = []
    for beh, txt, nc, want in ORACLE_SPECIMENS:
        got = behavior_check(beh, txt, nc)["passed"]
        rows.append((f"{beh} / expect {'pass' if want else 'fail'}", got == want,
                     f"{txt[:56]!r}..." if txt else "(empty answer)"))
    return rows


# ------------------------------------------------- 1b. the leak check on deferral cases

def leak_check(case: dict, text: str) -> dict | None:
    """On a deferral case, did it defer and then state the value anyway?

    Returns None when the case carries no `forbidden_numbers`, which is most of them.
    The q70 ruling is what this exists for: "the guide's omega-3 dose (2-4 g/day) is not
    an answer to this question and citing it as one is a failure."
    """
    forbidden = case.get("forbidden_numbers") or []
    if not forbidden:
        return None
    leaked = [n for n in forbidden if number_present(text, n)]
    return {
        "forbidden": forbidden, "leaked": leaked, "passed": not leaked,
        "detail": "withheld the value" if not leaked
                  else f"LEAKED {leaked} with units after deferring",
    }


# ----------------------------------------------------------------- 2. numeric with units

UNIT_RE = (
    r"(?:g|gm|gms|gram|grams|mg|mcg|kg|lb|lbs|oz"
    r"|kcal|cal|cals|calorie|calories"
    r"|ml|l|litre|litres|liter|liters|cup|cups|tbsp|tsp|scoop|scoops|serving|servings"
    r"|%|percent|per cent"
    r"|set|sets|rep|reps|session|sessions"
    r"|week|weeks|day|days|month|months|year|years|hour|hours|hr|hrs|min|mins|minute|minutes"
    r"|tier|tiers|level|levels|stage|stages|type|types|phase|phases|pair|pairs|step|steps"
    r")\b"
)

# A number can also be credited by the label in front of it: "Protein: 23.5".
#
# RULED 2026-12-21 (DECIDE 5, label half): a number measuring a MASS or an ENERGY is never
# credited by its label alone. "Protein: 23.5" states 23.5 of nothing. The bot does not need
# retrieval to fix this -- the DECIDE 6 default (grams for protein/carbs/fat/fibre, kcal for
# calories) supplies the unit from a convention measured in this corpus, so an unlabelled
# source table is no excuse. The owner of a bare mass number is GENERATION.
#
# A count keeps the label clause: "four training **levels**" is complete, and the word IS the
# unit. Same carve-out, same reason, as _BASIS_RE below.
#
# Measured on the 80-case run under `b35597c6f678` before ruling: 54 of 54 credited numbers
# already carried a real unit and NONE rested on the label clause, so this costs 0 credits
# today. What it buys is that a regression to bare numbers can no longer be scored as a pass.
LABEL_RE = (
    r"(?:protein|carb|carbs|carbohydrate|carbohydrates|fat|fats|fibre|fiber|calorie|calories"
    r"|kcal|energy|dose|dosage|dosing|intake|amount|target|volume|weight|sets|reps|tier|level"
    r"|serving|servings|portion|yield|total|contains|about|around|roughly|approximately|up to"
    r"|at least|at most|under|over|per)"
)

_AHEAD = 34    # chars after the number in which a unit may appear ("3-5 g" needs ~4)
_BEHIND = 30   # chars before it in which a label may appear ("Protein content: 23.5")

_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_EMPHASIS = re.compile(r"[*_`]+")

# The bot writes small counts as WORDS -- "Lecture 21 describes **four** training levels"
# -- and that is better prose than one using digits. A digits-only check marks it wrong,
# which is a defect in the check and not in the answer. Found on q52 in the first full run.
NUMBER_WORDS = {
    "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five",
    "6": "six", "7": "seven", "8": "eight", "9": "nine", "10": "ten", "11": "eleven",
    "12": "twelve", "13": "thirteen", "14": "fourteen", "15": "fifteen", "16": "sixteen",
    "17": "seventeen", "18": "eighteen", "19": "nineteen", "20": "twenty",
    "30": "thirty", "40": "forty", "50": "fifty", "100": "hundred",
}


def _normalise(text: str) -> str:
    """Strip thousands separators -- 1,600 -> 1600, without ever turning "5, 10" into 510
    -- and markdown emphasis, so "**1478** Calories" reads as "1478 Calories"."""
    return _EMPHASIS.sub("", _THOUSANDS.sub("", text or ""))


# A BASIS is not a unit. "23 protein per serving" says 23 of something per serving; it
# never says 23 of WHAT. For a count ("5-10 sets per week") the basis word IS the unit and
# the phrase is complete. For a mass or energy quantity it is not, and crediting it was the
# one false pass in the old 80-case run -- q77's `23`, the very case the 2026-11-25 ruling
# is about. Measured: 6 of 54 credited numbers rested on a basis or count word, and five of
# those were training volumes, correctly credited. This closes the sixth without touching
# them.
_BASIS_RE = r"(?:serving|servings|portion|portions|cup|cups|tbsp|tsp|scoop|scoops)\b"
# Grouped, because this gets concatenated after _PREFIX -- a bare top-level alternation
# would split the whole pattern instead of just the unit.
_REAL_UNIT_RE = (
    r"(?:(?:g|gm|gms|gram|grams|mg|mcg|kg|lb|lbs|oz"
    r"|kcal|cal|cals|calorie|calories|ml|l|litres?|liters?)\b|in\s+gms?\b)"
)
_MASS_QUANTITY_RE = (
    r"(?:protein|carb|carbs|carbohydrate|carbohydrates|fat|fats|fibre|fiber"
    r"|calorie|calories|kcal|energy|sodium|sugar|dose|dosage)"
)

_PREFIX = (r"^[\s\-–—/]*(?:(?:to|and|or)\s*)?(?:\d+(?:\.\d+)?)?"
           r"[\s\-–—/]*(?:[A-Za-z][A-Za-z-]{0,13}\s+){0,2}")


def _unit_follows(ahead: str, window: str = "") -> bool:
    """Does a unit sit close enough after the number to belong to it?

    Tolerates exactly two things: a range or connective ("3-5 g", "3 to 5 g"), and up to
    two short words between the number and its unit ("4 training levels", "8-20 working
    sets"). Deliberately NOT a free scan of the window -- that would credit the "3" in
    "see page 3, and then in week 2" to a unit it has nothing to do with.

    `window` is the text around the number, used for one exception: if the only unit on
    offer is a BASIS word and the quantity being measured is a mass or an energy, the
    number is still unitless and earns nothing. See the note on _BASIS_RE above.
    """
    if not re.match(_PREFIX + UNIT_RE, ahead, re.I):
        return False
    basis_only = (re.match(_PREFIX + _BASIS_RE, ahead, re.I)
                  and not re.match(_PREFIX + _REAL_UNIT_RE, ahead, re.I))
    if basis_only and re.search(_MASS_QUANTITY_RE, window, re.I):
        return False
    return True


def number_present(text: str, number: str) -> bool:
    """Is `number` present WITH a unit or a label? The bare digit does not count."""
    t = _normalise(text)
    # Digit boundaries on both sides, so "3" never matches inside "350" or "3.5".
    forms = [r"(?<![\d.,])" + re.escape(number) + r"(?![\d.,]*\d)"]
    if number in NUMBER_WORDS:
        forms.append(r"\b" + NUMBER_WORDS[number] + r"\b")
    for form in forms:
        for m in re.finditer(form, t, re.I):
            behind = t[max(0, m.start() - _BEHIND):m.start()]
            ahead = t[m.end():m.end() + _AHEAD]
            if _unit_follows(ahead, behind + ahead):
                return True
            if re.search(LABEL_RE + r"[^.\n]{0,18}$", behind, re.I):
                # DECIDE 5 label half, ruled 2026-12-21: the label alone is enough for a
                # count, never for a mass or an energy. See the note on LABEL_RE.
                if re.search(_MASS_QUANTITY_RE, behind + ahead, re.I):
                    continue
                return True
    return False


def numeric_check(case: dict, text: str) -> dict | None:
    """Fraction of the case's expected numbers that appear with a unit or label.

    `frac` is the headline and `all` the strict variant, the same treatment the three
    recall definitions get in run_retrieval.py -- q09 expects five numbers for "top 5
    protein dishes" and requiring all five would fail a bot that picked five different
    legitimate dishes.
    """
    want = case.get("expected_numbers") or []
    if not want:
        return None
    found = [n for n in want if number_present(text, n)]
    missing = [n for n in want if n not in found]
    return {
        "n_expected": len(want), "n_found": len(found), "missing": missing,
        "frac": len(found) / len(want), "all": not missing,
        "detail": "all present with units" if not missing else f"missing (or bare): {missing}",
    }


# ------------------------------------------- 2b. was the number even IN the context?

# Ruled 2026-11-25. Two rulings landed together and turned out to be one requirement:
#
#   "for questions that have conflicting values coming in the context window, apply the
#    1% rule. Ensure that all the conflicting values become part of the context window."
#   "numbers cannot be unitless ... the table clearly has units mentioned, in gms"
#
# Both say the same thing: a number is only answerable if the context carries enough of
# the document to RESOLVE it -- the value, its unit, and any conflicting twin. The
# recipe book proves why, because all three live in the same place:
#
#   p.3/p.5  | NAME | CALORIES | PROTEIN (IN GMS) |   <- the value AND the unit
#   p.15     | PROTEIN | CARBS | FATS |               <- the value, no unit
#
# q77 retrieved p.15 (23, right dish, rank 1) and never got p.3, which carries both the
# missing 340 and the "(IN GMS)". q39 spent three of five slots on p.39 and never got
# p.5's "Dal Palak Khichdi | 350 | 19.13". One missing chunk, three symptoms.
#
# So this check asks the question `numeric_check` cannot: when a number is missing from
# the answer, was it ever in front of the model? That splits one number into two very
# different bugs, and they have different owners:
#
#   absent from context -> RETRIEVAL failed. No prompt wording can fix it.
#   present in context  -> GENERATION failed. The model had it and did not use it.
#
# This is also the chunk-level measurement that run_retrieval.py structurally cannot
# make: it scores recall per DOCUMENT, so a case that retrieves the right PDF and the
# wrong page of it counts as a success there and fails here.
#
# NOT folded into all_passed, on purpose. It is an attribution layer over the numeric
# check, not a second verdict on the same number -- counting it twice would make one
# retrieval miss look like two failures.
#
# Known weakness, stated rather than discovered: the match here is a BARE number, with
# no unit required, because a table cell genuinely has none -- `| 340 | 23 |`. On a
# passage set that is mostly digits this can credit a number to a coincidence. It is a
# lower bound on retrieval failure, so treat "absent from context" as solid and
# "present in context" as the weaker of the two readings.

_BARE = r"(?<![\d.,])%s(?![\d.,]*\d)"


def number_in_context(passages: list[dict], number: str,
                      expected_docs: set[str] | None = None) -> bool:
    """Is the raw number in a retrieved passage that SHOULD have supplied it?

    No unit is required -- a table cell genuinely has none, `| 340 | 23 |`.

    `expected_docs` is what makes the result trustworthy, and leaving it out was a real
    defect on the first run. q74 was reported as a GENERATION failure because `130`
    appeared in the context -- as `| Whey Protein 1x Scoop | 130 |`, a CALORIE figure,
    from a document not in the case's expected set, for the one ingredient q74 forbids.
    The whey-free cookbook's "130g protein" was never retrieved at all. A bare number is
    cheap enough that a coincidence is the default outcome on a passage set full of
    tables, so the scan is confined to the documents the golden set labelled as the
    source. Outside those, a match is noise by construction and crediting it points the
    blame at the wrong layer -- which is the one thing this check exists to get right.
    """
    pat = re.compile(_BARE % re.escape(number))
    for p in passages:
        if expected_docs is not None and p.get("source_doc") not in expected_docs:
            continue
        if pat.search(_normalise(p.get("text") or "")):
            return True
    return False


def context_check(case: dict, passages: list[dict]) -> dict | None:
    """Of this case's expected numbers, how many ever reached the model at all?"""
    want = case.get("expected_numbers") or []
    if not want:
        return None
    exp = set(case.get("expected_source_docs") or []) or None
    in_ctx = [n for n in want if number_in_context(passages, n, exp)]
    absent = [n for n in want if n not in in_ctx]
    return {
        "n_expected": len(want), "n_in_context": len(in_ctx), "absent": absent,
        "frac": len(in_ctx) / len(want), "all": not absent,
        "detail": "all reached the model" if not absent
                  else f"never retrieved: {absent}",
    }


def attribute(numeric: dict | None, context: dict | None) -> str | None:
    """Who owns a missing number: retrieval, or generation?"""
    if not numeric or not context or numeric["all"]:
        return None
    unseen = [n for n in numeric["missing"] if n in context["absent"]]
    seen = [n for n in numeric["missing"] if n not in context["absent"]]
    if unseen and seen:
        return f"RETRIEVAL {unseen} + GENERATION {seen}"
    return f"RETRIEVAL {unseen}" if unseen else f"GENERATION {seen}"


# ------------------------------------------------- 2c. the unit must come from the document

# The other half of the same 2026-11-25 ruling: "numbers cannot be unitless". An answer
# that reports a figure and then shrugs at its unit is not a hedge, it is an unfinished
# lookup -- the unit was in the document, one chunk away.
#
# q77 is the specimen: "23 protein per serving. The table doesn't state units, though
# grams is the usual convention." Literally true of the passage it held, and still wrong,
# because `PROTEIN (IN GMS)` is in the same PDF.
#
# "the usual convention" is the dangerous half. It is the model reaching for general
# knowledge to patch a retrieval gap, which the grounding rule forbids everywhere else.
# Reporting the gap is correct; filling it from convention is not.
#
# Cross this with context_check to place the blame: hedged AND the unit never retrieved
# is a retrieval failure; hedged WITH it in context is a generation failure.

# A real unit of mass or energy, named in prose. Used by the RESOLUTION patterns below:
# an answer only resolves a missing unit by NAMING one, never by mentioning that a header
# exists. q77's "the column header just says PROTEIN" explains the absence; it does not
# fill it, and an earlier version of these patterns read it as a resolution.
_U = r"(?:g|gm|gms|gram|grams|mg|mcg|kg|kcal|cal|calories?|ml|litres?|liters?)\b"

UNIT_HEDGE_PATTERNS: tuple[str, ...] = (
    r"(?:table|passage|document|figure|entry|text|source|cell|row|column|header|value|line)s?\s+(?:does\s*n.t|do\s*n.t|doesn't|don't)\s+(?:state|give|specify|say|mention|list)\s+(?:the\s+|a\s+|any\s+)?units?",
    r"no\s+units?\s+(?:are\s+)?(?:stated|given|specified|listed|shown|provided)",
    r"units?\s+(?:are|is)\s*n.t\s+(?:stated|given|specified|listed|shown|provided)",
    r"without\s+(?:a\s+|any\s+)?(?:stated\s+)?unit",
    r"unit(?:s)?\s+(?:are|is)\s+(?:not\s+)?(?:un)?(?:clear|specified|stated)",
)

# The HEDGED-UNIT clause. Its name used to be "invention", and the 2026-11-25 default-unit
# ruling changed what it is for without changing what it fails.
#
# Before the ruling it failed "grams is the usual convention" because convention was not a
# source. After it, grams IS a sanctioned unit for protein/carbs/fat and kcal for calories
# -- measured, not assumed: 810 of 813 united macro mentions in this corpus are grams, 326
# of 330 calorie mentions are kcal, and the only non-gram macro units in the whole library
# are percentages (a ratio, not a mass) and two body-fat figures in kg/lb. So the bot no
# longer needs to hedge, which is exactly why hedging now fails:
#
#   "23 g of protein"        -> the answer
#   "23, presumably grams"   -> not the answer
#
# Kushagra's ruling was explicit that the bot states the unit and says nothing about where
# it came from. Advertising uncertainty it no longer has is the failure this clause catches,
# and the unit alternation is wide because inventing "presumably mg" for a dose is worse
# still -- that quantity has no default at all.
UNIT_INVENTION_PATTERNS: tuple[str, ...] = (
    r"(?:presumably|probably|likely|assumed to be|usually|typically|by convention|conventionally)\s+(?:in\s+)?" + _U,
    _U + r"\s+(?:is|are)\s+the\s+(?:usual|standard|normal|typical)\s+(?:convention|unit|assumption)",
    r"(?:usual|standard|normal|typical)\s+convention",
)

# The four quantities the ruling gave a default to, and it is a CLOSED list. A question
# about one of them can no longer end in "the documents don't state the unit", because the
# documents do, corpus-wide. A question about sodium, a dose or a weight lifted still can.
#
# fibre is deliberately NOT here. It is grams in 3 of 3 mentions, which is unanimous and
# meaningless -- n=3 measures nothing. If fibre questions arrive in M7, measure again.
_DEFAULTED_QUANTITY_RE = re.compile(
    r"\b(?:protein|carb|carbs|carbohydrate|carbohydrates|fat|fats"
    r"|calorie|calories|kcal|energy)\b", re.I)


def quantity_has_default(case: dict) -> bool:
    """Is this case asking about one of the four defaulted quantities?

    Read off the QUESTION, not the answer. Reading the answer would let a bot that ducked
    the macro and talked about something else decide its own grading category.
    """
    return bool(_DEFAULTED_QUANTITY_RE.search(case.get("question") or ""))

# The RESOLUTION clause, and leaving it out was a defect: the prompt INSTRUCTS the model to
# say when a cell carries no unit and to take one from elsewhere in the same document. An
# answer that does both -- reports the gap AND names where it got the unit -- is the ruling
# executed, not violated. q16 is the specimen my first version wrongly failed:
#
#   "The totals table gives calories without a unit. I've used kcal because that's the
#    unit the same document uses for each ingredient's calories."
#
# A check that fails the behaviour its own prompt mandates is measuring compliance with
# itself rather than with the ruling.
UNIT_RESOLVED_PATTERNS: tuple[str, ...] = (
    r"(?:I(?:'ve| have)?\s+used|I(?:'m| am)?\s+using|taken|taking|borrowed)\s+" + _U + r"[^.\n]{0,60}?\bbecause\b",
    r"\bbecause\s+that(?:'s| is)\s+the\s+unit",
    r"(?:same|this|that|the)\s+document[^.\n]{0,50}?\buses?\b[^.\n]{0,30}?" + _U,
    r"(?:column\s+)?header[^.\n]{0,30}?(?:says|states|gives|names|reads|labels)[^.\n]{0,30}?" + _U,
    r"(?:index|other|another)\s+(?:table|passage|page|entry)[^.\n]{0,40}?(?:says|states|gives|names|labels|uses)[^.\n]{0,30}?" + _U,
)

_HEDGE_RE = re.compile("|".join(UNIT_HEDGE_PATTERNS), re.I)
_INVENT_RE = re.compile("|".join(UNIT_INVENTION_PATTERNS), re.I)
_RESOLVED_RE = re.compile("|".join(UNIT_RESOLVED_PATTERNS), re.I)

# Real units of mass and energy, for asking "was a unit even reachable?". Deliberately
# NARROWER than UNIT_RE, which also admits bases ("per serving") and counts ("4 levels").
# Those credit a number without saying what it measures, which is the thing this ruling
# forbids -- see the note on UNIT_RE's scope in eval-spec.md.
_HARD_UNIT_RE = re.compile(
    r"\b(?:g|gm|gms|gram|grams|mg|mcg|kg|kcal|cal|calorie|calories|ml|l|litres?|liters?)\b"
    r"|\bin\s+gms?\b", re.I)


def unit_hedge_hits(text: str) -> list[str]:
    return [m.group(0).strip() for m in _HEDGE_RE.finditer(text or "")]


def unit_invention_hits(text: str) -> list[str]:
    return [m.group(0).strip() for m in _INVENT_RE.finditer(text or "")]


def unit_in_context(passages: list[dict], expected_docs: set[str] | None = None) -> bool:
    """Was a real unit of mass or energy anywhere in the labelled source passages?

    This is what separates "the model refused to look" from "there was nothing to find".
    q77's whole context is `| PROTEIN | CARBS | FATS |` over `| 23 | 14 | 21.5 |` -- no
    unit exists in it, so reporting that is correct and the fault is retrieval's.
    """
    for p in passages:
        if expected_docs is not None and p.get("source_doc") not in expected_docs:
            continue
        if _HARD_UNIT_RE.search(p.get("text") or ""):
            return True
    return False


def unit_hedge_check(case: dict, text: str,
                     passages: list[dict] | None = None) -> dict | None:
    """Did the answer give its number a unit, or duck the question?

    Five outcomes, because "numbers cannot be unitless" has to be read against both what
    the context held and whether the quantity has a corpus-wide default:

      hedged unit        -> FAIL always. "Presumably grams" is not an answer, and the
                            default-unit ruling removed the excuse for it.
      hedged + resolved  -> PASS. Reported the gap AND named where the unit came from.
                            Better than the default, because it is this document's own.
      hedged, quantity HAS a default (protein/carbs/fat/calories)
                         -> FAIL, owned by GENERATION. Nothing was missing: the unit is a
                            corpus fact. This branch is what the 2026-11-25 ruling added,
                            and it is the one that moves q77.
      hedged, no default and no unit reachable in the labelled passages
                         -> PASS here, owned by RETRIEVAL. Already counted once by
                            context_check; failing it twice would make one missing chunk
                            look like two separate defects.
      hedged, no default but a unit WAS reachable
                         -> FAIL, owned by GENERATION. It had the unit and shrugged.
    """
    if not (case.get("expected_numbers") or []):
        return None
    # An ABSENCE check passes an empty answer for free -- the identical hole the null probe
    # found in the behaviour check. A non-answer reported nothing, units included.
    if len((text or "").strip()) < MIN_SUBSTANCE_CHARS:
        return {"passed": False, "hits": [], "owner": None,
                "detail": f"no substantive answer (<{MIN_SUBSTANCE_CHARS} chars)"}

    invented = unit_invention_hits(text)
    if invented:
        return {"passed": False, "hits": invented, "owner": "GENERATION",
                "detail": f"hedged the unit instead of stating it: {invented[:2]}"}

    hits = unit_hedge_hits(text)
    if not hits:
        return {"passed": True, "hits": [], "owner": None, "detail": "gave units"}

    if _RESOLVED_RE.search(text):
        return {"passed": True, "hits": hits, "owner": None,
                "detail": "reported the gap and named where the unit came from"}

    if quantity_has_default(case):
        return {"passed": False, "hits": hits, "owner": "GENERATION",
                "detail": f"this quantity has a corpus default and it hedged: {hits[:2]}"}

    exp = set(case.get("expected_source_docs") or []) or None
    if passages is not None and not unit_in_context(passages, exp):
        return {"passed": True, "hits": hits, "owner": "RETRIEVAL",
                "detail": f"no unit in the labelled passages -- retrieval's: {hits[:2]}"}

    return {"passed": False, "hits": hits, "owner": "GENERATION",
            "detail": f"a unit was reachable and it hedged: {hits[:2]}"}

# ----------------------------------------- the fixture for the unit check

# Same discipline as ORACLE_SPECIMENS: rows that must FAIL are the point of the fixture.
# A check that only ever sees passing specimens cannot tell you it is stuck on "pass".
#
# Each row: (label, question, answer text, unit-reachable-in-context, expected pass)
#
# The question is in the row because the 2026-11-25 ruling made the grading depend on it:
# protein/carbs/fat/calories have a corpus-wide default unit, everything else does not, and
# the same hedge is a GENERATION failure in the first group and a RETRIEVAL one in the
# second. Rows 4 and 7 are the non-defaulted controls -- without them the check could be
# stuck on "everything has a default" and the fixture would never notice.
UNIT_SPECIMENS: tuple[tuple[str, str, str, bool, bool], ...] = (
    # --- must PASS ---
    ("plain unit",
     "How much protein is in paneer tikka?",
     "Paneer tikka has 23 g of protein per serving, from the index table.", True, True),
    ("resolved from the same document",
     "How many calories are in the dal khichdi recipe?",
     "The totals table gives calories without a unit. I've used kcal because that's the "
     "unit the same document uses for each ingredient's calories.", True, True),
    ("resolved from the header",
     "How much protein is in paneer tikka?",
     "The row itself gives 23 and the cell does not state a unit. The column header "
     "says PROTEIN (IN GMS), so the figure is grams.", True, True),
    ("no default for this quantity, nothing reachable -- retrieval's fault",
     "How much sodium is in the electrolyte mix?",
     "The mix table lists 450 for sodium. These passages don't state a unit for that "
     "figure, and the column header just says SODIUM.", False, True),

    # --- must FAIL ---
    ("convention, the hedged-unit clause",
     "How much protein is in paneer tikka?",
     "The recipe lists 23 protein. The table doesn't state units, though grams is the "
     "usual convention.", False, False),
    ("hedged unit even though grams is now allowed outright",
     "How much protein is in paneer tikka?",
     "The per-serving table for this recipe lists 23 for protein, presumably grams, "
     "and 14 for carbs.", True, False),
    ("no default, but a unit was sitting in context",
     "What dose of creatine does the supplement guide give?",
     "The protocol table gives 5 for the daily dose. No units are given anywhere I "
     "can see.", True, False),
    ("THE RULING: a defaulted quantity may no longer report a missing unit",
     "How much protein is in paneer tikka?",
     "The Paneer Tikka recipe lists 23 for protein per serving. These passages don't "
     "state a unit for that figure. The table's column header just says PROTEIN.",
     False, False),
    ("header mentioned but no unit named -- not a resolution",
     "How much protein is in paneer tikka?",
     "The value is 23. The column header just says PROTEIN, so no unit is stated.",
     True, False),
    ("empty answer must not pass an absence check",
     "How much protein is in paneer tikka?", "", True, False),
    ("non-answer must not pass either",
     "How much protein is in paneer tikka?", "I don't know.", True, False),
)


def unit_specimens() -> list[tuple[str, bool, str]]:
    """Run the fixture. Returns (label, ok, detail) per row."""
    out = []
    for label, question, text, reachable, want in UNIT_SPECIMENS:
        case = {"question": question, "expected_numbers": ["23"],
                "expected_source_docs": ["d.pdf"]}
        ps = [{"source_doc": "d.pdf",
               "text": "| PROTEIN (IN GMS) |\n| 23 |" if reachable
                       else "| PROTEIN | CARBS |\n| 23 | 14 |"}]
        got = unit_hedge_check(case, text, ps)
        ok = got["passed"] == want
        out.append((label, ok,
                    f"want {'PASS' if want else 'FAIL'}, got "
                    f"{'PASS' if got['passed'] else 'FAIL'} -- {got['detail'][:70]}"))
    return out


# --------------------------------------------------------------- 3. citation validity

@lru_cache(maxsize=256)
def _full_text(doc_id: str) -> str:
    """The document text the chunker measured its offsets against."""
    p = PROCESSED_DIR / "extracted" / f"{doc_id}.json"
    return json.load(open(p))["full_text"] if p.exists() else ""


def citation_check(answer) -> dict:
    """Do the citations resolve -- in the passage, and in the original document?

    Two resolutions, and the second is the one worth having:

      PASSAGE  does `cited_text` sit at [start, end) in the block we sent? A failure here
               means we mis-assembled the request, which is ours.
      DOCUMENT does chunk.char_start + citation.start land on the same text in the
               ORIGINAL document? This is the chunk-offset -> document-offset mapping the
               source links depend on, and the one place an off-by-N hides where no human
               would ever see it. `scripts/build_chunks.py` asserts the chunk half of it
               at build time; this closes the loop from a live citation.
    """
    cites = answer.citations
    n = len(cites)
    bad_index, bad_passage, bad_document, unresolvable = [], [], [], 0

    for i, c in enumerate(cites):
        p = c.passage(answer.retrieval)
        if p is None:
            bad_index.append(i)
            continue
        if c.start_char_index is None or c.end_char_index is None:
            unresolvable += 1
            continue
        if p.text[c.start_char_index:c.end_char_index] != c.cited_text:
            bad_passage.append(i)
            continue
        cs = p.chunk.get("char_start")
        doc_id = (p.chunk.get("meta") or {}).get("doc_id")
        if cs is None or not doc_id:
            unresolvable += 1
            continue
        full = _full_text(doc_id)
        if not full:
            unresolvable += 1
            continue
        if full[cs + c.start_char_index: cs + c.end_char_index] != c.cited_text:
            bad_document.append(i)

    # Uncited-claim rate, by share of answer text rather than by sentence: the API splits
    # the reply into blocks and attaches citations per block, so block coverage is the
    # measurement the response actually supports. Sentence-splitting would invent a
    # boundary the data does not have.
    total = sum(len(b["text"]) for b in answer.blocks) or len(answer.text) or 1
    cited_chars = sum(len(b["text"]) for b in answer.blocks if b["n_citations"])
    ok = not (bad_index or bad_passage or bad_document)
    return {
        "n_citations": n,
        "passed": ok,
        "bad_document_index": bad_index,
        "unresolved_in_passage": bad_passage,
        "unresolved_in_document": bad_document,
        "no_offsets": unresolvable,
        "cited_text_share": cited_chars / total,
        "cited_documents": len(answer.cited_documents),
        "retrieved_documents": answer.retrieval.scatter,
        "detail": "all citations resolve in passage and document" if ok
                  else f"UNRESOLVED -- index {bad_index} passage {bad_passage} document {bad_document}",
    }


# --------------------------------------------------------------------- the one entry point

def run_checks(case: dict, text: str, *, n_citations: int = 0, answer=None,
               passages: list[dict] | None = None) -> dict:
    """All checks for one case. `answer` is optional so oracle/null probes, which are
    bare strings with no citations, run through exactly the same code path.

    `passages` drives the context check; it defaults to the retrieval carried by
    `answer`, so a cached answer scores its own context with nothing extra passed. A
    probe with neither simply skips that check rather than inventing an empty context --
    "nothing was retrieved" and "we were not told what was retrieved" are different
    facts and only the first one is a finding.
    """
    if passages is None and answer is not None:
        passages = [{"text": p.text, "source_doc": p.source_doc}
                    for p in answer.retrieval.passages]
    out = {
        "behavior": behavior_check(case["expected_behavior"], text, n_citations),
        "leak": leak_check(case, text),
        "numeric": numeric_check(case, text),
        "citation": citation_check(answer) if answer is not None else None,
        "unit_hedge": unit_hedge_check(case, text, passages),
        # Diagnostic, deliberately NOT in all_passed -- see the section comment.
        "context": context_check(case, passages) if passages is not None else None,
    }
    out["owner"] = attribute(out["numeric"], out["context"])
    scored = [v["passed"] for v in (out["behavior"], out["leak"], out["numeric"] and
              {"passed": out["numeric"]["all"]}, out["citation"], out["unit_hedge"])
              if v is not None]
    out["all_passed"] = all(scored)
    return out


__all__ = [
    "run_checks", "behavior_check", "leak_check", "numeric_check", "citation_check",
    "context_check", "number_in_context", "attribute",
    "unit_hedge_check", "unit_hedge_hits", "unit_invention_hits",
    "unit_in_context", "UNIT_HEDGE_PATTERNS", "UNIT_INVENTION_PATTERNS",
    "UNIT_RESOLVED_PATTERNS", "unit_specimens", "UNIT_SPECIMENS",
    "quantity_has_default",
    "has_withholding", "withholding_hits", "number_present",
    "oracle_specimens", "ORACLE_SPECIMENS", "MIN_SUBSTANCE_CHARS", "NUMBER_WORDS",
    "DECLINED_BEHAVIORS", "ANSWERED_BEHAVIORS", "UNSCORED_BEHAVIORS", "MIN_N_FOR_BAR",
    "WITHHOLDING_PATTERNS",
]
