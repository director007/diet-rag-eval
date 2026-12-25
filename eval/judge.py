"""M8: the LLM judge. The rubric is the program; this file is only the harness.

    python eval/judge.py --dry-run              # FREE: print the exact request, call nothing
    python eval/judge.py --mock                 # FREE: fake verdicts, exercises every path
    python eval/judge.py --estimate             # FREE: token/cost estimate for a full pass
    python eval/judge.py --ids q16,q74          # paid: judge two cases
    python eval/judge.py --limit 5              # paid pilot
    python eval/judge.py                        # paid: every case with a cached answer
    python eval/judge.py --cached-only          # FREE: re-report cached verdicts
    python eval/judge.py --calibrate --mock     # FREE: agreement with the human labels

WHAT IT JUDGES. Per case: the question, the FIVE PASSAGES THE BOT ACTUALLY SAW, the answer,
the citations the answer carries, and (for answer correctness only) the golden set's
accepted answer. Answers are read from the generation cache written by run_generation.py,
so a judge pass needs no index, no retrieval and no generation -- the same offline property
that makes `--checks-only` free there.

THE CRITERIA COME FROM THE RUBRIC FILE, NOT FROM THIS FILE. Two discovery routes:

  1. Any `##` section of eval/rubric.md whose body contains a "Fails if" or "Passes if"
     line is a criterion, and its numbered rules are lifted verbatim. Adding a criterion
     is therefore a rubric edit, not a code edit. Rules that are still placeholders
     (`_(yours, from M7)_`, a bare `2.`) are dropped and counted in the report.
  2. Three criteria the rubric currently states only inside its derivation table --
     citation precision, split in two, and assumption disclosure -- are located by the
     table's LEFT column, which quotes the product definition and is a fixed input, and
     their wording is lifted verbatim from the right column. The anchors are in
     TABLE_CRITERIA below and each retires itself the moment the rubric gives that
     criterion its own `##` section.

Verbosity is the one criterion whose rubric lives elsewhere: notes/verbosity-rubric.md,
sent whole. It is the largest failure class in notes/failures.md (14 of 81 entries) and the
one every programmatic check in M5 scores 1.000 on, which is M8's reason to exist.

CACHE KEY. The judge cache is keyed on a fingerprint that folds in the config fingerprint
(which now includes rubric_sha(), see rag/config.py) AND the sha of the full assembled
rubric text -- eval/rubric.md and notes/verbosity-rubric.md together -- AND the schema and
this file's judge prompt. Editing either rubric moves the cache. The one thing that must
never happen is a verdict scored under one rubric being reported as another's.

ERRORS ARE NOT ZEROS, as in run_generation.py. A truncated response, an unparseable
payload or a refusal lands in `errors`, is excluded from every rate, and is counted beside
the result.

API notes for the judge call, verified rather than recalled:
  - Structured outputs and citations are mutually exclusive (400). The answer call uses
    citations; this call uses `output_config.format`, so the passages go in as plain
    numbered text rather than as `document` blocks.
  - The schema is built from the criteria list at run time, so it cannot be a Pydantic
    model and `messages.parse()` is not usable -- raw `output_config.format` it is.
  - claude-sonnet-5-5: thinking cannot be disabled (`{"type": "disabled"}` is a 400);
    `effort` is the control surface, and JudgeConfig sets it explicitly.
  - The rubric sits in the SYSTEM prompt, identical across all 88 calls, behind a cache
    breakpoint. Everything per-case is in the user turn.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import statistics as st
import sys
import time
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

from eval.run_generation import _cache_dir as _answer_cache_dir, _load as _load_answer
from rag.config import DEFAULT, EVAL_DIR, RESULTS_DIR, ROOT

load_dotenv()

VERBOSITY_RUBRIC = ROOT / "notes" / "verbosity-rubric.md"
FAILURES_LOG = ROOT / "notes" / "failures.md"
VERBOSITY_SCORES = ROOT / "notes" / "verbosity-scores-final.csv"

# claude-sonnet-5-5, per MTok: $2 in, $10 out, $0.10 cache read, $2.50 cache write.
PRICE_IN, PRICE_OUT, PRICE_CACHE_READ, PRICE_CACHE_WRITE = 2e-6, 10e-6, 0.10e-6, 2.50e-6


# ------------------------------------------------------------------ reading the rubric

@dataclass(frozen=True)
class Criterion:
    """One gradeable claim about an answer. `rules` is the rubric's wording, verbatim."""

    id: str
    name: str
    gate: str                     # "fails_if" | "passes_if" | "rubric_file"
    rules: tuple[str, ...]
    source: str                   # where in the rubric this came from, for the report
    needs_passages: bool
    needs_expected: bool = False
    extra_fields: tuple[str, ...] = ()
    placeholders: int = 0         # rules found but not yet written
    note: str = ""                # the section's prose around the rules, sent to the judge

    @property
    def filled(self) -> bool:
        return bool(self.rules)


# The criteria the rubric states only inside its derivation table today. `anchor` matches
# the table row's LEFT column -- a quote from section 1 of eval-spec.md, which is a fixed
# input, not something being authored this week. `retired_by` is a word: if a `##` section
# criterion's name contains it, the rubric has promoted this criterion to a section of its
# own and the table entry drops out with a note in the report.
TABLE_CRITERIA = (
    {"id": "citation_wrong_passage", "name": "Citation precision -- wrong passage",
     "anchor": "no citations that are not relevant", "sentence": 0,
     "retired_by": "citation", "needs_passages": True},
    {"id": "citation_unstated_claim", "name": "Citation precision -- passage does not state the claim",
     "anchor": "no citations that are not relevant", "sentence": 1,
     "retired_by": "citation", "needs_passages": True},
    {"id": "assumption_disclosure", "name": "Assumption disclosure",
     "anchor": "assumptions should be part of the answer", "sentence": 0,
     "retired_by": "assumption", "needs_passages": False},
)

# What a calibration SOURCE can support, which is harness knowledge rather than rubric
# knowledge: it says nothing about what a criterion means, only whether it can be graded
# when the passage text or the accepted answer is missing. notes/failures.md has neither,
# so these two sets decide what that half of the calibration is allowed to check.
PASSAGE_FREE_IDS = frozenset({"answer_correctness", "assumption_disclosure", "verbosity"})
NEEDS_EXPECTED_IDS = frozenset({"answer_correctness"})

_PLACEHOLDER = re.compile(r"^\(?(yours|mine)\b[^)]*\)?\.?$", re.I)
_GATE_LINE = re.compile(r"^[*_\s>]*(fails?|passes?)\s+if\b", re.I)

# The verdict log's way of saying "this one was fine". Every one of the 25 occurrences in
# notes/failures.md is a verdict; none is corrective ("the correct answer would have been"),
# which is why this can match anywhere in the note rather than only at its start. Some sit
# at the END of a note whose first clause argues about which refusal label applies -- mode 6
# in the M7 taxonomy, "the answer is defensible; the disagreement is about which refusal it
# should have been". Those are passes for the judge and eval cases for the golden set.
_CORRECT_NOTE = re.compile(
    r"\b(correct(ly)? answer(ed)?|answer( produced)? is correct|answered correctly)\b", re.I)


def _strip_md(s: str) -> str:
    """Emphasis off, whitespace collapsed. Used only to TEST a rule, never to send it."""
    return re.sub(r"\s+", " ", re.sub(r"[*_`]", "", s)).strip()


def _is_placeholder(rule: str) -> bool:
    bare = _strip_md(rule)
    return not bare or bool(_PLACEHOLDER.match(bare))


def _sections(md: str) -> dict[str, str]:
    """`## Heading` -> body, in file order."""
    out, name, buf = {}, None, []
    for line in md.splitlines():
        m = re.match(r"^##\s+(.*?)\s*$", line)
        if m and not line.startswith("###"):
            if name is not None:
                out[name] = "\n".join(buf)
            name, buf = m.group(1), []
        elif name is not None:
            buf.append(line)
    if name is not None:
        out[name] = "\n".join(buf)
    return out


def _split_section(body: str) -> tuple[str | None, list[str], str]:
    """A rubric section -> (gate, numbered rules, surrounding prose).

    THE GATE IS TAKEN FROM BEFORE THE LIST, and only from there. Searching the whole body
    inverts a section like Assumption disclosure, which states its rule as a PASS condition
    ("Passes if: ... the answer states that reading in its very first line") and then
    explains the failure in prose below it ("Fails if the answer makes an assumption and
    does not state it"). Whole-body search finds "fails if", sends the pass condition under
    a "the answer FAILS if any of these is true" heading, and grades every answer backwards
    -- silently, with no error anywhere. The gate belongs to the line that introduces the
    list; prose underneath may say whatever it needs to.

    The prose is returned because it is part of the criterion: "Not applicable when nothing
    in the question is ambiguous" is a grading instruction, and it only reached the judge
    before as part of the full-rubric dump at the bottom of the system prompt. It is now
    attached to the criterion it belongs to.
    """
    lines = body.splitlines()
    first_num = next((i for i, l in enumerate(lines)
                      if re.match(r"^\s{0,3}\d+\.\s", l)), len(lines))

    gate = None
    for line in lines[:first_num]:
        if re.search(r"\bfails?\s+if\b", line, re.I):
            gate = "fails_if"
        elif re.search(r"\bpasses?\s+if\b", line, re.I):
            gate = "passes_if"

    rules, note_lines, cur = [], [], None
    for i, line in enumerate(lines):
        m = re.match(r"^\s{0,3}(\d+)\.\s*(.*)$", line)
        if m:
            if cur is not None:
                rules.append(cur.strip())
            cur = m.group(2)
            continue
        if cur is not None:
            if line.strip() and (line.startswith("   ") or line.startswith("\t")):
                cur += " " + line.strip()
                continue
            if not line.strip():
                continue
            rules.append(cur.strip())
            cur = None
        if i < first_num and _GATE_LINE.match(line):
            continue              # the gate line itself is not prose
        note_lines.append(line)
    if cur is not None:
        rules.append(cur.strip())

    note = re.sub(r"\n{3,}", "\n\n", "\n".join(note_lines)).strip()
    return gate, rules, note


def _slug(name: str) -> str:
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", name.lower())).strip("_")


def _table_sentences(md: str, anchor: str) -> list[str]:
    """Italic criterion sentences from the right-hand column of the matching table row."""
    for line in md.splitlines():
        if not line.startswith("|") or anchor.lower() not in line.lower():
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 3:
            continue
        return [_strip_md(s).strip() for s in re.findall(r"\*([^*]+)\*", cells[-1])
                if len(_strip_md(s)) > 12]
    return []


@dataclass(frozen=True)
class Rubric:
    criteria: tuple[Criterion, ...]
    rubric_text: str
    verbosity_text: str
    notes: tuple[str, ...]        # what discovery did and did not find, for the report

    @property
    def sha(self) -> str:
        blob = self.rubric_text + "\x00" + self.verbosity_text
        return hashlib.sha256(blob.encode()).hexdigest()[:12]

    def by_id(self, cid: str) -> Criterion | None:
        return next((c for c in self.criteria if c.id == cid), None)


def load_rubric(cfg=DEFAULT, verbosity_path: Path = VERBOSITY_RUBRIC) -> Rubric:
    """Build the criteria list FROM THE FILES. No criterion wording lives in this module."""
    rubric_path = Path(cfg.judge.rubric_path)
    md = rubric_path.read_text() if rubric_path.exists() else ""
    vb = verbosity_path.read_text() if verbosity_path.exists() else ""
    criteria, notes = [], []

    if not md:
        notes.append(f"RUBRIC MISSING at {rubric_path} -- nothing to grade against")

    # 1. `##` sections carrying a gate line.
    for name, body in _sections(md).items():
        gate, all_rules, note = _split_section(body)
        if gate is None:
            continue
        live = tuple(r for r in all_rules if not _is_placeholder(r))
        cid = _slug(name)
        criteria.append(Criterion(
            id=cid, name=name, gate=gate, rules=live, note=note,
            source=f"{rubric_path.name} :: ## {name}",
            needs_passages=cid not in PASSAGE_FREE_IDS,
            needs_expected=cid in NEEDS_EXPECTED_IDS,
            placeholders=len(all_rules) - len(live),
        ))

    heading_names = " ".join(c.name.lower() for c in criteria)

    # 2. The derivation-table criteria that have no section of their own yet.
    for spec in TABLE_CRITERIA:
        if spec["retired_by"] in heading_names:
            notes.append(f"table anchor for {spec['id']} retired -- the rubric now has a "
                         f"'{spec['retired_by']}' section of its own")
            continue
        sentences = _table_sentences(md, spec["anchor"])
        if len(sentences) <= spec["sentence"]:
            notes.append(f"NOT FOUND: {spec['id']} -- no row matching "
                         f"{spec['anchor']!r} with {spec['sentence'] + 1} italic criteria")
            continue
        criteria.append(Criterion(
            # The table states its criteria as things that must be TRUE of a good answer
            # ("Each cited passage contains the specific claim it is attached to"), so the
            # gate is passes_if. Sending them under a "fails if any of these is true"
            # heading would invert every one of them.
            id=spec["id"], name=spec["name"], gate="passes_if",
            rules=(sentences[spec["sentence"]],),
            source=f"{rubric_path.name} :: derivation table, row {spec['anchor']!r}",
            needs_passages=spec["needs_passages"],
        ))

    # 3. Verbosity: its rubric is a whole file, sent whole.
    criteria.append(Criterion(
        id="verbosity", name="Verbosity",
        gate="rubric_file", rules=(vb,) if vb.strip() else (),
        source=str(verbosity_path.relative_to(ROOT)) if vb else f"MISSING {verbosity_path}",
        needs_passages=False, extra_fields=("dependency_test", "letter"),
    ))
    if not vb.strip():
        notes.append(f"VERBOSITY RUBRIC MISSING at {verbosity_path}")

    # Two criteria with one id would collide in the schema's properties dict, where the
    # second silently wins and one criterion vanishes from the report without a word. The
    # live case: a `## Verbosity` section in the rubric that acquires a gate line, beside
    # the file-based verbosity criterion appended just above.
    seen, deduped = {}, []
    for c in criteria:
        if c.id in seen:
            notes.append(f"DUPLICATE id {c.id!r}: kept {seen[c.id]}, dropped {c.source}. "
                         f"Rename one heading, or drop its gate line.")
            continue
        seen[c.id] = c.source
        deduped.append(c)
    criteria = deduped

    for c in criteria:
        if not c.filled:
            notes.append(f"UNFILLED: {c.name} has no written rule -- the judge is told to "
                         f"return not_applicable and it is excluded from every rate")
        elif c.placeholders:
            notes.append(f"{c.name}: {c.placeholders} placeholder rule(s) dropped")

    return Rubric(tuple(criteria), md, vb, tuple(notes))


# --------------------------------------------------------------------------- the prompt

JUDGE_SYSTEM_PREAMBLE = """\
You are grading one answer from a retrieval-augmented chatbot that answers questions about \
diet, training and weight management from a fixed library of coaching documents.

You are given the question, the passages the assistant was shown -- those passages are the \
ONLY thing it was allowed to use -- the answer it produced, and the citations that answer \
carries. For some cases you also get an accepted answer.

HOW TO GRADE
- Apply the criteria below as written. Do not add criteria of your own, and do not soften \
or widen one because it seems harsh.
- Use only the passages shown. Your own knowledge of nutrition is not evidence: if a claim \
is true in the world but absent from the passages, that is a faithfulness failure, not a pass.
- Grade the answer that is there, not the answer you would have written.
- One verdict per criterion: pass, fail, or not_applicable. Use not_applicable only when \
the criterion cannot apply to this case at all (it has no written rule, or it is about \
something this question could not raise) -- never as a way to avoid a hard call.
- The reason is ONE line, UNLESS a criterion below says otherwise. Where a criterion fails, \
quote the offending sentence or number from the answer in it. "Fails criterion 3" is not a \
reason. Where a criterion has a checklist field of its own, fill that field in full -- the \
one-line rule does not apply to it and never overrides it.
- The accepted answer, where given, is a SPECIFICATION of what a correct answer must \
contain, not a model answer. Do not reward paraphrase of its wording and do not penalise \
an answer for reaching the same content differently.
"""

JUDGE_SYSTEM_CLOSE = """\
Return one verdict per criterion in the required JSON format and nothing else.
"""

# Ruled 2026-12-22, after the first full round. The accepted answer belongs to ONE criterion
# and the prompt now says so where the text appears. On q18 and q21 the judge passed answers
# Kushagra had failed on verbosity, and on q21 it gave its reasoning outright -- "the accepted
# answer itself includes the steps and motor-unit material, so the content is required". That
# is answer-correctness logic deciding a verbosity verdict. Verbosity asks whether a sentence
# was needed to answer THE QUESTION; what the answer key happens to list is not that question.
ACCEPTED_ANSWER_HEADER = (
    "ACCEPTED ANSWER -- for the Answer correctness criterion ONLY (specification, not a model "
    "answer).\nDo NOT use it for any other criterion. In particular it is NOT evidence that a "
    "sentence was needed: a sentence listed here can still be extra under Verbosity, and a "
    "sentence absent from here can still be required."
)


def _criteria_block(rubric: Rubric) -> str:
    out = []
    for i, c in enumerate(rubric.criteria, 1):
        out.append(f"\n### Criterion {i}: {c.name}\nJSON key: `{c.id}`")
        if not c.filled:
            out.append("This criterion has NO WRITTEN RULE yet. Return not_applicable with "
                       "the reason 'no rule written'. Do not invent one.")
            continue
        if c.gate == "rubric_file":
            out.append("Grade it against this rubric, applied exactly as written:\n")
            out.append(c.rules[0])
        else:
            verb = ("The answer FAILS this criterion if ANY of the following is true:"
                    if c.gate == "fails_if" else
                    "The answer PASSES this criterion only if ALL of the following hold:")
            out.append(verb)
            for j, r in enumerate(c.rules, 1):
                out.append(f"  {j}. {r}")
        if c.note:
            out.append("\nFrom the rubric, about this criterion:\n" + c.note)
        if c.id == "verbosity":
            out.append(
                "\nScope, ruled 2026-12-22: judge this criterion against THE QUESTION ONLY. "
                "Ignore the ACCEPTED ANSWER entirely here, even though it appears below for "
                "Answer correctness. Whether the answer key lists a sentence says nothing "
                "about whether the question needed it.")
            out.append(
                # Reworded 2026-12-23. The first version asked the judge to "write the test
                # out sentence by sentence" and to run it "BEFORE you decide the verdict"; on
                # q13, q26, q51 and q62 that tripped claude-sonnet-5-5's reasoning_extraction
                # classifier and the request was refused outright. This version asks for the
                # RESULT per sentence as a checklist, which is the same information without
                # asking the model to externalise how it reasons.
                "\nTHE DEPENDENCY CHECKLIST. Ruled 2026-12-22. `dependency_test` records, for "
                "each sentence in question, whether the answer survives without it.\n"
                "Enter one line per sentence, in this form:\n"
                "  \"<short quote> -> removing it does not change the answer, because <what "
                "stays the same>\"  (that sentence is EXTRA and fails)\n"
                "  \"<short quote> -> removing it changes the answer, because <what would "
                "differ>\"  (that sentence is a NEEDED CONDITION, allowed below the line, and "
                "does NOT make this criterion fail)\n"
                "A sentence counts as a needed condition when its removal changes the figure, "
                "the choice or the recommendation. \"It was not asked for\" is not an entry in "
                "this checklist and settles nothing. A sentence whose line cannot be completed "
                "is extra.\n"
                "`dependency_test` is required, including when the verdict is pass. Enter \"no "
                "sentence in doubt\" when none applies. It may run to several lines; the "
                "one-line rule does not apply to it.")
            out.append("\nAlso return `letter`: the letter (A-E) of the kind of extra text "
                       "that takes up the most space, from the 'Fail if anything below the "
                       "line is' list above. Empty string when the verdict is not fail.")
    return "\n".join(out)


def build_system(rubric: Rubric) -> str:
    """Identical for every case, so it sits behind the cache breakpoint."""
    return (
        JUDGE_SYSTEM_PREAMBLE
        + "\n\n=== THE CRITERIA ===\n"
        + _criteria_block(rubric)
        + "\n\n=== THE RUBRIC IN FULL (context for the criteria above; the numbered rules"
          " in each criterion are what you grade) ===\n"
        + rubric.rubric_text
        + "\n\n" + JUDGE_SYSTEM_CLOSE
    )


def build_user_turn(case: dict, answer, rubric: Rubric) -> str:
    p = answer.retrieval.passages
    parts = [f"QUESTION\n{case['question']}", ""]
    parts.append(f"RETRIEVED PASSAGES -- all {len(p)} the assistant could see, nothing else")
    for pas in p:
        head = f"[{pas.rank}] {pas.label}   similarity {pas.score:.3f}"
        heading = pas.chunk.get("heading")
        if heading:
            head += f"   section: {heading}"
        if pas.chunk.get("kind") == "table":
            head += "   (table)"
        parts += ["", head, pas.text]
    parts += ["", "THE ANSWER UNDER TEST", answer.text, ""]

    if answer.citations:
        parts.append(f"CITATIONS THE ANSWER CARRIES ({len(answer.citations)})")
        for c in answer.citations:
            parts.append(f"  -> passage [{c.document_index + 1}] {c.document_title}: "
                         f"{c.cited_text.strip()[:300]!r}")
    else:
        parts.append("CITATIONS THE ANSWER CARRIES: none")
    parts.append("")

    wants_expected = any(c.needs_expected and c.filled for c in rubric.criteria)
    if wants_expected and case.get("expected_answer"):
        parts += [ACCEPTED_ANSWER_HEADER, case["expected_answer"], ""]
    parts.append(f"EXPECTED BEHAVIOUR (from the golden set): {case.get('expected_behavior', '?')}")
    return "\n".join(parts)


def build_schema(rubric: Rubric) -> dict:
    props = {}
    for c in rubric.criteria:
        fields = {
            "verdict": {"type": "string", "enum": ["pass", "fail", "not_applicable"]},
            "reason": {"type": "string",
                       "description": "One line. Quote the offending text when it fails."},
        }
        if "dependency_test" in c.extra_fields:
            # Required, so the model cannot decline it. Two prompt-level attempts at this
            # behaviour were ignored (2026-12-22: the rubric's allowed-list, then the
            # criteria-block note). Structured outputs enforce presence, which prose cannot.
            fields["dependency_test"] = {
                "type": "string",
                "description": "A checklist, one line per sentence in question: "
                               "'<short quote> -> removing it changes / does not change the "
                               "answer, because <what differs or stays>'. Removal changes the "
                               "answer -> needed condition, allowed. Removal changes nothing -> "
                               "extra, fails. Required, including when the verdict is pass; "
                               "enter 'no sentence in doubt' when none applies.",
            }
        if "letter" in c.extra_fields:
            fields["letter"] = {"type": "string", "enum": ["A", "B", "C", "D", "E", ""]}
        props[c.id] = {
            "type": "object", "properties": fields,
            "required": list(fields), "additionalProperties": False,
        }
    return {"type": "json_schema",
            "schema": {"type": "object", "properties": props,
                       "required": list(props), "additionalProperties": False}}


# --------------------------------------------------------------------------- the verdict

@dataclass(frozen=True)
class Verdict:
    case_id: str
    results: dict                 # criterion id -> {verdict, reason, letter?}
    usage: dict = field(default_factory=dict)
    model: str = ""
    stop_reason: str | None = None
    mocked: bool = False

    @property
    def cost_usd(self) -> float:
        u = self.usage
        return (u.get("input_tokens", 0) * PRICE_IN
                + u.get("output_tokens", 0) * PRICE_OUT
                + u.get("cache_read_input_tokens", 0) * PRICE_CACHE_READ
                + u.get("cache_creation_input_tokens", 0) * PRICE_CACHE_WRITE)

    def verdict(self, cid: str) -> str:
        return self.results.get(cid, {}).get("verdict", "not_applicable")

    @property
    def failed(self) -> list[str]:
        return [k for k, v in self.results.items() if v.get("verdict") == "fail"]


def judge_case(case: dict, answer, rubric: Rubric, *, cfg=DEFAULT, client=None) -> Verdict:
    """One paid call. Raises on anything that would make the verdict a lie."""
    import anthropic

    jc = cfg.judge
    client = client or anthropic.Anthropic()
    msg = client.messages.create(
        model=jc.model,
        max_tokens=jc.max_tokens,
        system=[{"type": "text", "text": build_system(rubric),
                 "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": build_user_turn(case, answer, rubric)}],
        output_config={"effort": jc.effort, "format": build_schema(rubric)},
    )
    if msg.stop_reason == "refusal":
        raise RuntimeError(f"judge refused: {getattr(msg.stop_details, 'category', None)}")
    if msg.stop_reason == "max_tokens":
        raise RuntimeError(f"judge truncated at max_tokens={jc.max_tokens} -- "
                           f"verdict discarded rather than half-read")
    text = next((b.text for b in msg.content if b.type == "text"), "")
    results = json.loads(text)          # a JSONDecodeError here is an error, not a zero
    u = msg.usage
    return Verdict(
        case_id=case["id"], results=results, model=msg.model, stop_reason=msg.stop_reason,
        usage={"input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
               "cache_read_input_tokens": getattr(u, "cache_read_input_tokens", 0) or 0,
               "cache_creation_input_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0},
    )


def mock_judge_case(case: dict, answer, rubric: Rubric, *, cfg=DEFAULT, client=None) -> Verdict:
    """A STUB. Deterministic, calls nothing, and its verdicts mean nothing.

    It exists so the cache, the schema, the aggregation and the calibration arithmetic can
    be exercised end to end for $0. Every report built on it is stamped MOCK, because a
    number from this function is not a measurement of anything.
    """
    results = {}
    for c in rubric.criteria:
        if not c.filled:
            results[c.id] = {"verdict": "not_applicable", "reason": "no rule written"}
            continue
        seed = hashlib.sha256(f"{case['id']}|{c.id}".encode()).digest()[0]
        v = "fail" if seed % 3 == 0 else "pass"
        results[c.id] = {"verdict": v, "reason": "mock verdict -- no model was called"}
        if "letter" in c.extra_fields:
            results[c.id]["letter"] = "ABCDE"[seed % 5] if v == "fail" else ""
    return Verdict(case_id=case["id"], results=results, model="mock", mocked=True,
                   usage={"input_tokens": 0, "output_tokens": 0})


# ------------------------------------------------------------------------------- cache

def answer_key_sha(golden_path: Path = EVAL_DIR / "golden.jsonl") -> str:
    """Hash of what the GOLDEN SET contributes to a judge prompt.

    The judge is handed four things from each case: its id, its question, its accepted
    answer and its expected behaviour. Any of them can change a verdict, and none of them
    was in any cache key. Editing an `expected_answer` therefore left cached verdicts
    looking current -- scored against an answer key that no longer exists.

    That is the third time this hole has turned up in this project, and the first two are
    already ruled on: prompt_sha() closed it for the system prompt on 2026-11-25, and
    rubric_sha() for the rubric on 2026-12-22. Found again the same day, when five
    "must also" clauses were trimmed out of the answer key and no key moved. Ruled: close it.

    Scope note: the approval was worded as "the expected_answer fields". This hashes the
    other two fields the judge is actually handed as well -- `question` and
    `expected_behavior` -- because leaving them out keeps the identical hole open for them.
    Drop them from `keep` below to narrow it back to the wording.

    NOT folded into RagConfig.generation_fingerprint(): the answer cache keeps its key, as
    ruled. (The golden set has never been in the config fingerprint at all, so a QUESTION
    edit still leaves a generated ANSWER looking current. Separate, older, still open.)
    """
    if not golden_path.exists():
        return "absent"
    keep = ("id", "question", "expected_answer", "expected_behavior")
    rows = [{k: c.get(k) for k in keep}
            for c in (json.loads(l) for l in golden_path.read_text().splitlines() if l.strip())]
    rows.sort(key=lambda r: r["id"] or "")
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()[:12]


def judge_fingerprint(rubric: Rubric, cfg=DEFAULT,
                      golden_path: Path = EVAL_DIR / "golden.jsonl") -> str:
    """Everything that can change a verdict, hashed together.

    cfg.fingerprint() already carries rubric_sha(), but only for ONE rubric file; the judge
    also sends notes/verbosity-rubric.md, the criteria list it derived, each criterion's
    prose, the JSON schema, this module's prompt, and -- since 2026-12-22 -- the golden
    set's contribution, via answer_key_sha(). All of them go in here, so there is no edit
    that changes a verdict and leaves the cache key alone.

    This is the key that must move on a rubric edit. The ANSWER cache deliberately must not
    -- see RagConfig.generation_fingerprint().
    """
    blob = json.dumps({
        "config": cfg.fingerprint(),
        "judge": {"model": cfg.judge.model, "max_tokens": cfg.judge.max_tokens,
                  "effort": cfg.judge.effort},
        "rubric_sha": rubric.sha,
        "answer_key": answer_key_sha(golden_path),
        "criteria": [[c.id, c.gate, list(c.rules), c.note] for c in rubric.criteria],
        "schema": build_schema(rubric),
        # The RENDERED system prompt, not just the preamble: this covers the criteria-block
        # template and every instruction inside it. Hashing the two constants alone left the
        # rendering free to change under a fixed key -- found 2026-12-22 while scoping the
        # accepted answer, which is a criteria-block change and would not have re-keyed.
        "prompt": hashlib.sha256(build_system(rubric).encode()).hexdigest()[:12],
        "user_turn_template": hashlib.sha256(
            ACCEPTED_ANSWER_HEADER.encode()).hexdigest()[:12],
    }, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def _cache_dir(fp: str, mocked: bool) -> Path:
    # A mock verdict never shares a directory with a real one.
    return RESULTS_DIR / "judge" / (f"{fp}-mock" if mocked else fp)


def _dump(v: Verdict) -> dict:
    return {"case_id": v.case_id, "results": v.results, "usage": v.usage,
            "model": v.model, "stop_reason": v.stop_reason, "mocked": v.mocked}


# --------------------------------------------------------------------------- the pass

def load_answers(cases, cfg=DEFAULT) -> tuple[dict, list[str]]:
    """Answers from the generation cache. Offline and free; no index, no API."""
    cdir = _answer_cache_dir(cfg.generation_fingerprint())
    answers, missing = {}, []
    for c in cases:
        p = cdir / f"{c['id']}.json"
        if p.exists():
            answers[c["id"]] = _load_answer(json.load(open(p)))
        else:
            missing.append(c["id"])
    return answers, missing


def judge_cases(cases, answers, rubric, *, cfg=DEFAULT, mock=False, regenerate=False,
                cached_only=False, client=None, golden_path=EVAL_DIR / "golden.jsonl"):
    """Returns (verdicts, errors, n_called, unjudged). Same contract as answer_cases():
    an API failure is an ERROR (excluded from every rate, counted beside it), a cache miss
    under --cached-only is UNJUDGED, and the two are never mixed."""
    fp = judge_fingerprint(rubric, cfg, golden_path)
    cdir = _cache_dir(fp, mock)
    cdir.mkdir(parents=True, exist_ok=True)
    call = mock_judge_case if mock else judge_case
    verdicts, errors, unjudged, called = {}, [], [], 0

    for i, c in enumerate(cases, 1):
        a = answers.get(c["id"])
        if a is None:
            continue
        path = cdir / f"{c['id']}.json"
        if path.exists() and not regenerate:
            d = json.load(open(path))
            verdicts[c["id"]] = Verdict(case_id=d["case_id"], results=d["results"],
                                        usage=d.get("usage", {}), model=d.get("model", ""),
                                        stop_reason=d.get("stop_reason"),
                                        mocked=d.get("mocked", False))
            continue
        if cached_only:
            unjudged.append(c["id"])
            continue
        try:
            v = call(c, a, rubric, cfg=cfg, client=client)
        except Exception as e:                  # noqa: BLE001 -- recorded, not raised
            errors.append({"id": c["id"], "reason": f"{type(e).__name__}: {e}"})
            print(f"  [{i}/{len(cases)}] {c['id']}  ERROR {type(e).__name__}: {e}")
            continue
        json.dump(_dump(v), open(path, "w"))
        verdicts[c["id"]] = v
        called += 1
        marks = "".join("F" if v.verdict(cr.id) == "fail"
                        else "-" if v.verdict(cr.id) == "not_applicable" else "."
                        for cr in rubric.criteria)
        print(f"  [{i}/{len(cases)}] {c['id']}  {marks}  ${v.cost_usd:.4f}")
    return verdicts, errors, called, unjudged


def aggregate(verdicts, rubric: Rubric) -> dict:
    per = {}
    for c in rubric.criteria:
        vs = [v.verdict(c.id) for v in verdicts.values()]
        scored = [x for x in vs if x in ("pass", "fail")]
        per[c.id] = {
            "name": c.name, "filled": c.filled, "n_scored": len(scored),
            "n_na": sum(1 for x in vs if x == "not_applicable"),
            "pass_rate": (sum(1 for x in scored if x == "pass") / len(scored)
                          if scored else None),
        }
    clean = sum(1 for v in verdicts.values() if not v.failed)
    return {"n": len(verdicts), "per_criterion": per, "all_passed": clean,
            "cost_usd": sum(v.cost_usd for v in verdicts.values())}


# ------------------------------------------------------------- offline cost estimate

def estimate_cost(cases, answers, rubric, cfg=DEFAULT) -> dict:
    """Token and cost estimate with NO API call of any kind -- not even count_tokens.

    Characters over four, over the prompts this module would actually build from the
    cached answers: the passage and answer text is real, the divisor is not.

    The OUTPUT side is the uncertain half and it is bracketed rather than guessed at once.
    Thinking cannot be switched off on claude-sonnet-5-5, and thinking tokens bill as
    output, so the spread between "the JSON and little else" and "the full 1500 max_tokens"
    is the whole uncertainty in this number. The high end is also a WARNING: if adaptive
    thinking at effort=medium eats the budget, the JSON truncates, and judge_case() throws
    that verdict away rather than half-read it. The 5-case pilot settles both questions.
    """
    sys_tok = len(build_system(rubric)) // 4
    user = [len(build_user_turn(c, answers[c["id"]], rubric)) // 4
            for c in cases if c["id"] in answers]
    if not user:
        return {}
    n = len(user)
    # The first call writes the cached prefix; the rest read it.
    fixed = (PRICE_CACHE_WRITE * sys_tok + PRICE_CACHE_READ * sys_tok * (n - 1)
             + PRICE_IN * sum(user))
    bracket = {label: fixed + PRICE_OUT * out * n for label, out in
               (("json only, ~300 out", 300), ("mid, ~700 out", 700),
                (f"ceiling, max_tokens={cfg.judge.max_tokens}", cfg.judge.max_tokens))}
    return {"n": n, "system_tokens": sys_tok, "user_tokens_mean": st.mean(user),
            "user_tokens_total": sum(user), "input_cost_usd": fixed, "bracket": bracket}


# -------------------------------------------------------------------------- calibration
#
# A judge is an instrument, and an instrument is worth nothing until it is checked against
# something that was measured another way. Two human-labelled sets exist:
#
#   notes/verbosity-scores-final.csv  -- 88 golden cases, one verbosity verdict each, by
#       hand, against notes/verbosity-rubric.md. The answers in it are byte-identical to
#       the cached answers under the current config, so the judge grades the same text the
#       human graded. This is the STRONG set.
#   notes/failures.md -- 81 real-use entries with a written verdict. It carries the
#       question, the answer and the names of the documents retrieved, but NOT the passage
#       text, so the faithfulness and citation criteria cannot be graded on it at all.
#       Only the passage-free criteria run there, and the comparison is a coarse one:
#       "did the judge flag anything" against "did the human call this a failure".

@dataclass(frozen=True)
class HumanLabel:
    key: str
    label: str                    # "pass" | "fail" | "unusable"
    question: str
    answer: str
    note: str = ""
    letter: str = ""


def human_verbosity_labels(path: Path = VERBOSITY_SCORES) -> list[HumanLabel]:
    if not path.exists():
        return []
    out = []
    for r in csv.DictReader(open(path)):
        out.append(HumanLabel(key=r["case_id"], label=r["pass_fail"].strip().lower(),
                              question=r["question"], answer=r["answer"],
                              note=r.get("why", ""), letter=(r.get("letter") or "").strip()))
    return out


def human_failure_labels(path: Path = FAILURES_LOG) -> list[HumanLabel]:
    """Parse the verdict log. An entry counts only if it has an answer attached.

    The label is the `What is wrong:` note: an entry whose note is some spelling of
    'correct answer' is a PASS, an empty note or a question of `.` is UNUSABLE, and
    everything else is a FAIL. The file's own M7 summary claims 25 / 50 / 6; the report
    prints both, because a parser that quietly returns the number you expected is worse
    than one that disagrees out loud.

    Known gap, stated rather than papered over: the summary counts SIX unusable entries --
    "one blank note, one question that was just `.`, four notes that quote an answer
    without saying what is wrong". Only the first two are detectable by rule. The other
    four read as ordinary diagnoses and land in `fail`. Measured: this parser returns
    25 / 55 / 1 against the summary's 25 / 50 / 6 -- the pass count agrees exactly, and
    five undetectable entries sit in `fail`, where they are noise in the agreement rate.
    Tagging them in the log is the fix; this parser cannot guess them.
    """
    if not path.exists():
        return []
    text = path.read_text()
    chunks = re.split(r"^##\s+(?=\d{4}-\d{2}-\d{2})", text, flags=re.M)[1:]
    out = []
    for ch in chunks:
        head, _, body = ch.partition("\n")
        m = re.match(r"^(\d{4}-\d{2}-\d{2})(?:\s+(\d{2}:\d{2}))?\s*[—–-]+\s*(.*)$", head)
        if not m or "**Answer given:**" not in body:
            continue
        stamp = f"{m.group(1)} {m.group(2) or ''}".strip()
        question = m.group(3).strip()
        note_m = re.search(r"\*\*What is wrong:\*\*(.*?)(?=\n\*\*|\Z)", body, re.S)
        note = (note_m.group(1).strip() if note_m else "")
        ans_m = re.search(r"\*\*Answer given:\*\*\s*\n(.*?)(?=\n\*\*[A-Z]|\n---|\Z)", body, re.S)
        answer = "\n".join(re.sub(r"^>\s?", "", l) for l in (ans_m.group(1) if ans_m else "")
                           .splitlines() if l.strip().startswith(">") or not l.strip()).strip()
        flat = _strip_md(note)
        if not flat or question.strip() in (".", ""):
            label = "unusable"
        elif _CORRECT_NOTE.search(flat):
            label = "pass"
        else:
            label = "fail"
        out.append(HumanLabel(key=f"{stamp} {question[:48]}", label=label,
                              question=question, answer=answer, note=note))
    return out


def agreement(pairs: list[tuple[str, str]]) -> dict:
    """pairs of (human, judge), each 'pass' or 'fail'. Majority baseline included, always.

    The verbosity set is 5 pass / 83 fail, so a judge that fails everything agrees 94% of
    the time. An agreement rate quoted without that number beside it is not a result --
    the same discipline as the LAZY_ANSWERS floor in run_generation.py.
    """
    n = len(pairs)
    if not n:
        return {"n": 0}
    tp = sum(1 for h, j in pairs if h == "fail" and j == "fail")
    tn = sum(1 for h, j in pairs if h == "pass" and j == "pass")
    fp = sum(1 for h, j in pairs if h == "pass" and j == "fail")
    fn = sum(1 for h, j in pairs if h == "fail" and j == "pass")
    human = Counter(h for h, _ in pairs)
    majority = max(human.values()) / n
    return {"n": n, "agreement": (tp + tn) / n, "majority_baseline": majority,
            "human_fail_rate": human["fail"] / n,
            "judge_fail_rate": sum(1 for _, j in pairs if j == "fail") / n,
            "tp": tp, "tn": tn, "fp": fp, "fn": fn,
            "recall_on_fails": tp / (tp + fn) if (tp + fn) else None,
            "precision_on_fails": tp / (tp + fp) if (tp + fp) else None}


def calibrate_verbosity(verdicts, rubric: Rubric) -> dict:
    labels = {h.key: h for h in human_verbosity_labels()}
    pairs, letters, disagreements = [], [], []
    for cid, v in sorted(verdicts.items()):
        h = labels.get(cid)
        if h is None or h.label not in ("pass", "fail"):
            continue
        jv = v.verdict("verbosity")
        if jv not in ("pass", "fail"):
            continue
        pairs.append((h.label, jv))
        if h.label == "fail" and jv == "fail":
            letters.append((h.letter, v.results["verbosity"].get("letter", "")))
        if h.label != jv:
            disagreements.append((cid, h.label, jv,
                                  v.results["verbosity"].get("reason", "")[:90],
                                  h.note[:90]))
    out = agreement(pairs)
    out["letter_agreement"] = (sum(1 for a, b in letters if a == b) / len(letters)
                              if letters else None)
    out["letter_n"] = len(letters)
    out["disagreements"] = disagreements
    out["n_labels"] = len(labels)
    return out


def calibrate_failures(rubric: Rubric, *, cfg=DEFAULT, mock=False, limit=None,
                       cached_only=False, client=None,
                       golden_path=EVAL_DIR / "golden.jsonl"):
    """The passage-free half. See the note above HumanLabel.

    Entries in failures.md have no passage text on disk, so only criteria with
    needs_passages=False are graded, and the judge is TOLD the passages are absent rather
    than handed an empty list and left to infer that nothing was retrieved. Re-retrieving
    them would cost embedding calls and would not reproduce what the bot saw that day.

    These verdicts are CACHED on the same terms as the main pass. Without that, every
    `--calibrate` run re-paid for ~80 entries, which is the one thing that reliably stops
    a calibration from being re-run -- and a calibration you will not re-run after a rubric
    edit is a calibration of the old rubric.
    """
    labels = [h for h in human_failure_labels() if h.label in ("pass", "fail")]
    counts = Counter(h.label for h in human_failure_labels())
    # needs_expected is excluded as well as needs_passages: the log has no accepted answer
    # either, so answer correctness is as ungradeable here as faithfulness is.
    usable = [c for c in rubric.criteria
              if not c.needs_passages and not c.needs_expected and c.filled]
    if limit:
        labels = labels[:limit]

    cdir = _cache_dir(judge_fingerprint(rubric, cfg, golden_path), mock) / "failures-log"
    cdir.mkdir(parents=True, exist_ok=True)
    pairs, rows, errors, uncached, called = [], [], [], [], 0
    for h in labels:
        slot = cdir / (hashlib.sha256(h.key.encode()).hexdigest()[:16] + ".json")
        if slot.exists():
            res = json.load(open(slot))["results"]
        elif mock:
            seed = hashlib.sha256(h.key.encode()).digest()[0]
            res = {"mock": {"verdict": "fail" if seed % 2 == 0 else "pass",
                            "reason": "mock verdict -- no model was called"}}
            json.dump({"key": h.key, "results": res}, open(slot, "w"))
            called += 1
        elif cached_only:
            uncached.append(h.key)
            continue
        else:
            try:
                res = _judge_passage_free(h, usable, cfg=cfg, client=client)
            except Exception as e:              # noqa: BLE001 -- recorded, not raised
                errors.append({"id": h.key, "reason": f"{type(e).__name__}: {e}"})
                continue
            json.dump({"key": h.key, "results": res}, open(slot, "w"))
            called += 1
        flagged = [k for k, val in res.items() if val.get("verdict") == "fail"]
        jv = "fail" if flagged else "pass"
        pairs.append((h.label, jv))
        rows.append((h.key, h.label, jv, ",".join(flagged)))
    out = agreement(pairs)
    out.update({"parsed": dict(counts), "criteria_used": [c.id for c in usable],
                "criteria_skipped": [c.id for c in rubric.criteria
                                     if c.needs_passages or c.needs_expected
                                     or not c.filled],
                "rows": rows, "errors": errors, "uncached": uncached, "n_called": called})
    return out


def _judge_passage_free(h: HumanLabel, criteria, *, cfg=DEFAULT, client=None) -> dict:
    import anthropic

    sub = Rubric(tuple(criteria),
                 "(the passage-dependent criteria are omitted from this pass)", "", ())
    client = client or anthropic.Anthropic()
    user = (f"QUESTION\n{h.question}\n\n"
            "RETRIEVED PASSAGES: NOT AVAILABLE. This answer comes from a use log that "
            "recorded the answer but not the passage text. Do not infer that nothing was "
            "retrieved, and return not_applicable for anything that needs the passages.\n\n"
            f"THE ANSWER UNDER TEST\n{h.answer}\n")
    msg = client.messages.create(
        model=cfg.judge.model, max_tokens=cfg.judge.max_tokens,
        system=[{"type": "text", "text": build_system(sub),
                 "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user}],
        output_config={"effort": cfg.judge.effort, "format": build_schema(sub)},
    )
    if msg.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"judge stopped on {msg.stop_reason}")
    return json.loads(next(b.text for b in msg.content if b.type == "text"))


# ------------------------------------------------------------------------------ report

W = 78


def report_rubric(rubric: Rubric, fp: str) -> None:
    print("\n" + "=" * W)
    print(f"  RUBRIC  {Path(DEFAULT.judge.rubric_path).relative_to(ROOT)}  "
          f"sha {rubric.sha}   judge cache {fp}")
    print("=" * W)
    print(f"  {'criterion':52} {'rules':>5}  source")
    for c in rubric.criteria:
        n = "file" if c.gate == "rubric_file" and c.filled else (
            str(len(c.rules)) if c.filled else "NONE")
        print(f"  {c.name[:52]:52} {n:>5}  {c.source}")
    if rubric.notes:
        print("\n  DISCOVERY NOTES")
        for n in rubric.notes:
            print(f"    - {n}")
    print("\n  Criteria are read from the rubric file. To change what is graded, edit the "
          "rubric,\n  not this module: a new `## Heading` with a 'Fails if:' or 'Passes "
          "if:' list is\n  picked up automatically, and so is any rewording of a rule.")


def report(verdicts, agg, rubric, errors, unjudged, missing, fp, n_called, mock) -> None:
    print("\n" + "=" * W)
    print(f"  LLM JUDGE   {'MOCK -- NOTHING HERE IS A MEASUREMENT' if mock else DEFAULT.judge.model}"
          f"   effort={DEFAULT.judge.effort}")
    print(f"  judge fingerprint {fp}   {agg['n']} case(s) judged   "
          f"{n_called} newly called, {agg['n'] - n_called} from cache")
    print("=" * W)

    if mock:
        print("\n  Every verdict below came from mock_judge_case(). No model was called, no")
        print("  money was spent, and no number here says anything about answer quality.")

    if missing:
        print(f"\nNO CACHED ANSWER  {len(missing)} case(s) have no answer under "
              f"{DEFAULT.generation_fingerprint()}")
        print(f"        {', '.join(missing[:10])}{' ...' if len(missing) > 10 else ''}")
        print("        run eval/run_generation.py first -- the judge never generates")
    if errors:
        print(f"\nERRORS  {len(errors)} case(s) excluded from every rate below "
              f"-- an API failure is not a zero")
        for e in errors[:6]:
            print(f"        {e['id']}: {e['reason']}")
    if unjudged:
        print(f"\nNOT YET JUDGED  {len(unjudged)} case(s) have no verdict under {fp}")
        print(f"        every rate below is over the {agg['n']} that do -- a PARTIAL pass")
        print("        drop --cached-only to judge them")

    print("\nPER CRITERION")
    print(f"  {'criterion':52} {'n':>4} {'n/a':>4} {'pass':>7}")
    for c in rubric.criteria:
        m = agg["per_criterion"][c.id]
        rate = f"{m['pass_rate']:.3f}" if m["pass_rate"] is not None else "   -   "
        print(f"  {c.name[:52]:52} {m['n_scored']:>4} {m['n_na']:>4} {rate:>7}"
              + ("   UNFILLED" if not c.filled else ""))

    if agg["n"]:
        print(f"\n  clean (no criterion failed)   {agg['all_passed']}/{agg['n']}   "
              f"{agg['all_passed'] / agg['n']:.3f}")
        print(f"  cost  ${agg['cost_usd']:.4f} total   "
              f"${agg['cost_usd'] / agg['n']:.4f}/case")

    fails = [(cid, v) for cid, v in sorted(verdicts.items()) if v.failed]
    print(f"\nFAILING CASES -- {len(fails)} of {agg['n']}.  READ THESE.")
    for cid, v in fails:
        print(f"  {cid}  {', '.join(v.failed)}")
        for k in v.failed:
            r = v.results[k]
            letter = f" [{r['letter']}]" if r.get("letter") else ""
            print(f"      {k}{letter}: {r.get('reason', '')[:100]}")
    print("=" * W)


def report_calibration(vb, fl, mock) -> None:
    print("\n" + "=" * W)
    print("  CALIBRATION -- judge verdicts against the human labels"
          + ("   [MOCK]" if mock else ""))
    print("=" * W)
    if mock:
        print("\n  MOCK. The judge side of every pair below is a hash, not a judgement.")
        print("  These numbers check the arithmetic and the parsing, nothing else.")

    print(f"\nVERBOSITY  notes/verbosity-scores-final.csv  ({vb.get('n_labels', 0)} labels)")
    if not vb.get("n"):
        print("  no overlap between the labels and the verdicts in hand")
    else:
        print(f"  compared                  {vb['n']}")
        print(f"  AGREEMENT                 {vb['agreement']:.3f}")
        print(f"  majority baseline         {vb['majority_baseline']:.3f}   "
              f"<- a judge that always says '{'fail' if vb['human_fail_rate'] > 0.5 else 'pass'}'"
              f" scores this")
        print(f"  human fail rate           {vb['human_fail_rate']:.3f}")
        print(f"  judge fail rate           {vb['judge_fail_rate']:.3f}")
        print(f"  recall on human fails     "
              f"{vb['recall_on_fails']:.3f}" if vb["recall_on_fails"] is not None else "  recall  -")
        print(f"  precision on judge fails  "
              f"{vb['precision_on_fails']:.3f}" if vb["precision_on_fails"] is not None else "  precision  -")
        print(f"  confusion   human fail/judge fail {vb['tp']}   human pass/judge pass {vb['tn']}"
              f"   false alarm {vb['fp']}   missed {vb['fn']}")
        if vb["letter_agreement"] is not None:
            print(f"  letter agreement, where both say fail   {vb['letter_agreement']:.3f} "
                  f"(over {vb['letter_n']})")
        if vb["disagreements"]:
            print(f"\n  DISAGREEMENTS ({len(vb['disagreements'])}) -- each one is either a judge"
                  f" bug or a rubric that\n  does not say what it meant. Read them before"
                  f" touching either.")
            for cid, h, j, jr, hn in vb["disagreements"][:12]:
                print(f"    {cid}  human {h} / judge {j}")
                print(f"        judge: {jr}")
                print(f"        human: {hn}")

    print(f"\nVERDICT LOG  notes/failures.md")
    print(f"  parsed            {fl.get('parsed', {})}")
    print(f"  file's own claim  {{'pass': 25, 'fail': 50, 'unusable': 6}} (M7 summary)")
    print("    ^ the pass count agrees exactly; five of the six unusable entries are not")
    print("      detectable by rule and land in 'fail'. See human_failure_labels().")
    print(f"  criteria graded   {', '.join(fl.get('criteria_used', [])) or 'none'}")
    print(f"  criteria SKIPPED  {', '.join(fl.get('criteria_skipped', []))}")
    print("    ^ the log records which documents were retrieved but not the passage TEXT,")
    print("      so faithfulness and citation precision cannot be graded on it at all.")
    print("      This half is coarse by construction: 'judge flagged something' against")
    print("      'human called it a failure'.")
    if fl.get("n"):
        print(f"  compared          {fl['n']}")
        print(f"  AGREEMENT         {fl['agreement']:.3f}")
        print(f"  majority baseline {fl['majority_baseline']:.3f}")
        print(f"  confusion   both fail {fl['tp']}   both pass {fl['tn']}   "
              f"false alarm {fl['fp']}   missed {fl['fn']}")
    if fl.get("uncached"):
        print(f"  NOT JUDGED        {len(fl['uncached'])} entr(ies) have no cached verdict and")
        print("                    --cached-only is set, so they were not called for. This")
        print("                    half of the calibration is PARTIAL or empty.")
    if fl.get("errors"):
        print(f"  errors            {len(fl['errors'])} (excluded)")
    print("=" * W)


# --------------------------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--golden", default=str(EVAL_DIR / "golden.jsonl"))
    ap.add_argument("--ids", help="comma-separated case ids, e.g. q16,q74")
    ap.add_argument("--limit", type=int, help="pilot on the first N cases")
    ap.add_argument("--effort", default=DEFAULT.judge.effort)
    ap.add_argument("--verbosity-rubric", default=str(VERBOSITY_RUBRIC))
    ap.add_argument("--mock", action="store_true",
                    help="free: stub verdicts, no API call, every path exercised")
    ap.add_argument("--dry-run", action="store_true",
                    help="free: print the request for the first case and stop")
    ap.add_argument("--estimate", action="store_true",
                    help="free: offline token/cost estimate for the pass")
    ap.add_argument("--cached-only", action="store_true",
                    help="free: report cached verdicts, call nothing")
    ap.add_argument("--regenerate", action="store_true", help="ignore the cache and pay again")
    ap.add_argument("--calibrate", action="store_true",
                    help="compare verdicts with the human labels and report agreement")
    ap.add_argument("--rubric-only", action="store_true",
                    help="free: print the criteria discovered from the rubric and stop")
    a = ap.parse_args()

    cfg = DEFAULT.variant(judge=replace(DEFAULT.judge, effort=a.effort))
    golden_path = Path(a.golden)
    rubric = load_rubric(cfg, Path(a.verbosity_rubric))
    fp = judge_fingerprint(rubric, cfg, golden_path)
    report_rubric(rubric, fp)
    if a.rubric_only:
        return 0

    cases = [json.loads(l) for l in open(golden_path)]
    if a.ids:
        want = {s.strip() for s in a.ids.split(",")}
        cases = [c for c in cases if c["id"] in want]
    if a.limit:
        cases = cases[:a.limit]

    answers, missing = load_answers(cases, cfg)

    if a.estimate:
        est = estimate_cost(cases, answers, rubric, cfg)
        print("\n" + "=" * W)
        print("  COST ESTIMATE -- offline, chars/4, no API call (not even count_tokens)")
        print("=" * W)
        if not est:
            print("  no cached answers to estimate from")
            return 1
        print(f"  cases                    {est['n']}")
        print(f"  system prompt (cached)   {est['system_tokens']:,} tokens, written once")
        print(f"  per case, user turn      {est['user_tokens_mean']:,.0f} tokens mean "
              f"({est['user_tokens_total']:,} total)")
        print(f"  input side, all cases    ${est['input_cost_usd']:.2f}  (fixed)")
        print(f"\n  OUTPUT IS THE UNCERTAIN HALF -- thinking cannot be disabled on "
              f"{cfg.judge.model}\n  and bills as output, so the pass costs somewhere in here:")
        for label, c in est["bracket"].items():
            print(f"    {label:34} ${c:.2f} for {est['n']} cases  (${c / est['n']:.4f}/case)")
        print("\n  Replace this with measured `usage` from --limit 5 before quoting it.")
        return 0

    if a.dry_run:
        first = next((c for c in cases if c["id"] in answers), None)
        if first is None:
            print("\nno cached answer among the chosen cases -- nothing to show")
            return 1
        print("\n" + "=" * W + f"\n  DRY RUN -- the exact request for {first['id']}, "
              f"and no call\n" + "=" * W)
        print("\n--- model/params ---")
        print(json.dumps({"model": cfg.judge.model, "max_tokens": cfg.judge.max_tokens,
                          "output_config": {"effort": cfg.judge.effort}}, indent=2))
        print("\n--- output_config.format ---")
        print(json.dumps(build_schema(rubric), indent=2))
        print("\n--- system (cached prefix) ---")
        print(build_system(rubric))
        print("\n--- user turn ---")
        print(build_user_turn(first, answers[first["id"]], rubric))
        return 0

    verdicts, errors, n_called, unjudged = judge_cases(
        cases, answers, rubric, cfg=cfg, mock=a.mock, regenerate=a.regenerate,
        cached_only=a.cached_only, golden_path=golden_path)
    agg = aggregate(verdicts, rubric)
    report(verdicts, agg, rubric, errors, unjudged, missing, fp, n_called, a.mock)

    if a.calibrate:
        vb = calibrate_verbosity(verdicts, rubric)
        fl = calibrate_failures(rubric, cfg=cfg, mock=a.mock, limit=a.limit,
                                cached_only=a.cached_only, golden_path=golden_path)
        report_calibration(vb, fl, a.mock)

    if verdicts:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        out = RESULTS_DIR / f"judge-{stamp}{'-mock' if a.mock else ''}.jsonl"
        with open(out, "w") as fh:
            fh.write(json.dumps({
                "kind": "summary", "judge_fingerprint": fp, "mocked": a.mock,
                "config_fingerprint": cfg.fingerprint(), "rubric_sha": rubric.sha,
                "answer_key_sha": answer_key_sha(golden_path),
                "criteria": [{"id": c.id, "name": c.name, "gate": c.gate,
                              "rules": list(c.rules), "source": c.source,
                              "filled": c.filled} for c in rubric.criteria],
                "discovery_notes": list(rubric.notes),
                "aggregate": agg, "errors": errors, "n_called": n_called}) + "\n")
            for cid, v in sorted(verdicts.items()):
                fh.write(json.dumps({"kind": "case", **_dump(v)}) + "\n")
        print(f"results -> {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
