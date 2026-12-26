"""Chunker tests. The offset invariant is the important one -- it's what makes
M5's citation check meaningful and M6's source highlighting correct."""

import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag.chunk import chunk_prose, chunk_table, token_len
from rag.config import ChunkConfig

DOC = """NUTRITION FUNDAMENTALS

Protein is the macronutrient most associated with muscle repair and satiety. Current
evidence supports an intake of roughly 1.6 to 2.2 grams per kilogram of bodyweight per
day for individuals engaged in regular resistance training. Intakes beyond this range
have not reliably shown additional benefit in controlled trials.

Distribution across the day appears to matter less than total daily intake, though
there is modest evidence favouring 3 to 5 roughly even feedings. Each feeding should
contain enough leucine to trigger muscle protein synthesis.

CARBOHYDRATE TIMING

Carbohydrate needs scale with training volume and intensity rather than with bodyweight
alone. Endurance athletes training more than ten hours per week commonly require five to
ten grams per kilogram per day.

3.1 Pre-Workout Nutrition

A meal containing carbohydrate and protein two to three hours before training is a
reasonable default. Very high fat or very high fibre meals close to training can cause
gastrointestinal discomfort in some people.

This single paragraph is deliberately written to be extremely long so that it will exceed
any reasonable target token count on its own and therefore force the chunker to descend
past paragraph level into sentence level splitting. It contains several sentences. Here is
another one. And another, so that the sentence splitter has real work to do rather than
being handed a single unbreakable run of text. The purpose is to verify that offsets stay
exact even when the recursive descent goes two levels deep into the separator list, which
is precisely the situation where an off-by-one error in span arithmetic would appear.
"""

TABLE = """| Food | Protein (g) | Fat (g) | Carbs (g) |
| --- | --- | --- | --- |
| Chicken breast | 31.0 | 3.6 | 0.0 |
| Salmon | 20.4 | 13.4 | 0.0 |
| Lentils (cooked) | 9.0 | 0.4 | 20.1 |
| Greek yogurt | 10.0 | 0.4 | 3.6 |"""

cfg = ChunkConfig(target_tokens=120, overlap_pct=0.10, min_tokens=20)
failures = []


def check(name, cond, detail=""):
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        failures.append(name)


print("\n=== 1. offset invariant: DOC[start:end] == chunk.text ===")
chunks = chunk_prose(DOC, source_doc="guide.pdf", page=1, cfg=cfg)
bad = [c for c in chunks if DOC[c.char_start:c.char_end] != c.text]
check(f"all {len(chunks)} prose chunks round-trip exactly", not bad,
      f"first mismatch: {bad[0].id if bad else ''}")

print("\n=== 2. offsets survive a base_offset (page -> document mapping) ===")
PAD = "x" * 5000
shifted = chunk_prose(DOC, source_doc="guide.pdf", page=7, cfg=cfg, base_offset=len(PAD))
whole = PAD + DOC
bad = [c for c in shifted if whole[c.char_start:c.char_end] != c.text]
check("all chunks round-trip against the padded document", not bad,
      f"first mismatch: {bad[0].id if bad else ''}")

print("\n=== 3. size discipline ===")
over = [(c.id, c.n_tokens()) for c in chunks if c.n_tokens() > cfg.target_tokens * 1.35]
check("no chunk wildly exceeds target", not over, str(over[:2]))
under = [c for c in chunks[:-1] if c.n_tokens() < cfg.min_tokens]
check("no orphan chunks below min_tokens", not under,
      f"{len(under)} undersized")
print(f"        sizes: {sorted(c.n_tokens() for c in chunks)}")

print("\n=== 4. recursive descent actually happened ===")
# DOC's long paragraph is wrapped across lines, so the "\n" separator already yields
# small atoms and sentence splitting never fires. To exercise depth 2 we need one
# unwrapped line holding many sentences.
ONE_LINE = " ".join(f"Sentence number {i} says protein matters a great deal." for i in range(30))
assert "\n" not in ONE_LINE
deep = chunk_prose(ONE_LINE, source_doc="g", page=1, cfg=replace(cfg, target_tokens=40))
check("a single long line splits at sentence level", len(deep) > 3, f"got {len(deep)} chunks")
check("every chunk ends on a sentence boundary",
      all(c.text.endswith(".") for c in deep),
      "a chunk ended mid-sentence -> sentence regex is wrong")
check("sentence-split chunks round-trip exactly at depth 2",
      all(ONE_LINE[c.char_start:c.char_end] == c.text for c in deep),
      "offset drift once recursion goes two levels deep")
check("no sentence was lost or duplicated",
      sum(c.text.count("Sentence number") for c in
          chunk_prose(ONE_LINE, source_doc="g", page=1,
                      cfg=replace(cfg, target_tokens=40, overlap_pct=0.0))) == 30,
      "sentence count != 30 with overlap off")
check("chunk count is plausible for the input", 4 <= len(chunks) <= 14, f"got {len(chunks)}")

print("\n=== 5. heading attribution ===")
heads = {c.heading for c in chunks}
check("NUTRITION FUNDAMENTALS detected", "NUTRITION FUNDAMENTALS" in heads, str(heads))
check("CARBOHYDRATE TIMING detected", "CARBOHYDRATE TIMING" in heads, str(heads))
# A sub-heading is a SOFT boundary, so it does not start its own chunk while its
# section still fits the token target. When a chunk does begin after one, it must carry
# the full chain -- a chunk labelled only "Procedure" belongs to no recipe.
check("sub-heading becomes a breadcrumb, not a bare label",
      "CARBOHYDRATE TIMING > 3.1 Pre-Workout Nutrition" in heads, str(heads))
check("no chunk is labelled with a bare sub-heading",
      "3.1 Pre-Workout Nutrition" not in heads, str(heads))
check("embed_text prefixes the heading",
      any(c.embed_text.startswith("NUTRITION FUNDAMENTALS\n\n") for c in chunks))

print("\n=== 5b. a recipe is not cut apart by its own sub-headings ===")
# The bug this guards: every heading used to be a hard split, so `## Procedure` began a
# new chunk that no longer knew which dish it was for. Found in the M1 chunk review, on a
# halwa recipe whose how-to-make part had been severed from its name.
#
# The fixture below is INVENTED for this test. It copies the shape of a recipe page in the
# corpus -- dish heading, calorie line, numbered ingredients, bulleted method, pro tip, and
# an ingredient written without a space before its parenthesis -- but none of its text, so
# this repo can be published without reproducing a third-party cookbook.
RECIPE = """# Spiced Pear Porridge (No Added Sugar)

**Calories: 292 kcal**

## Ingredients

1. Pears(diced) 100gm
2. Oat milk 60ml
3. Star anise a pinch

## Procedure

- Warm a heavy pan, tip in the diced pears and let them soften for 5 mins on a medium flame.
- Pour in the oat milk, bring it up to a simmer, then lower the flame.
- Keep stirring until the liquid has cooked away.

## Pro Tip:

- Best spooned out while still steaming!
"""
rc = chunk_prose(RECIPE, source_doc="recipes.pdf", page=9, cfg=cfg)
check("whole recipe stays in one chunk", len(rc) == 1, f"got {len(rc)} chunks")
check("ingredients and method are together",
      any("Pears(diced)" in c.text and "lower the flame" in c.text for c in rc))
check("the dish name is on the chunk carrying the method",
      all(c.heading and c.heading.startswith("Spiced Pear Porridge") for c in rc),
      str([c.heading for c in rc]))
check("a running ALL-CAPS footer does not hard-split the recipe",
      len(chunk_prose("NORTHSIDE STRENGTH CO\n\n" + RECIPE,
                      source_doc="r.pdf", page=9, cfg=cfg)) <= 2)

print("\n=== 6. overlap ===")
with_ov = chunk_prose(DOC, source_doc="g", page=1, cfg=replace(cfg, overlap_pct=0.25))
no_ov = chunk_prose(DOC, source_doc="g", page=1, cfg=replace(cfg, overlap_pct=0.0))
overlaps = sum(1 for a, b in zip(with_ov, with_ov[1:]) if b.char_start < a.char_end)
check("consecutive chunks overlap when overlap_pct > 0", overlaps > 0, f"{overlaps} overlapping pairs")
check("no overlap when overlap_pct == 0",
      all(b.char_start >= a.char_end for a, b in zip(no_ov, no_ov[1:])))

print("\n=== 7. tables are never split by the prose path ===")
t = chunk_table(TABLE, source_doc="guide.pdf", page=2, cfg=cfg, heading="Macro reference")
check("small table stays as exactly one chunk", len(t) == 1, f"got {len(t)}")
check("header row retained", "Protein (g)" in t[0].text)
check("data rows retained", "Chicken breast" in t[0].text and "Greek yogurt" in t[0].text)
check("marked as kind=table", t[0].kind == "table")

print("\n=== 8. oversized table splits by row, header repeated on EVERY part ===")
big = TABLE.split("\n")
big = "\n".join(big[:2] + [f"| Food {i} | {i}.0 | 1.0 | 2.0 |" for i in range(25)])
parts = chunk_table(big, source_doc="g", page=3, cfg=replace(cfg, table_max_rows=10))
check("split into multiple parts", len(parts) == 3, f"got {len(parts)}")
check("EVERY part carries the header", all("Protein (g)" in p.text for p in parts),
      "a part without the header is the 31g-of-fat bug")
check("parts are labelled", all(p.meta["table_parts"] == 3 for p in parts))

print("\n=== 9. the bug this all exists to prevent ===")
# A header-less table chunk is the failure mode. Assert it cannot be produced.
headerless = [p for p in parts if "Protein" not in p.text]
check("no table chunk exists without its column labels", not headerless,
      f"{len(headerless)} headerless table chunks -- would cause wrong-column answers")

print("\n=== 10. edge cases ===")
check("empty input -> no chunks", chunk_prose("", source_doc="g", page=1, cfg=cfg) == [])
check("whitespace-only -> no chunks", chunk_prose("   \n\n  ", source_doc="g", page=1, cfg=cfg) == [])
tiny = chunk_prose("Protein matters.", source_doc="g", page=1, cfg=cfg)
check("short input -> one chunk, exact text", len(tiny) == 1 and tiny[0].text == "Protein matters.")
unbreakable = "A" * 3000
ub = chunk_prose(unbreakable, source_doc="g", page=1, cfg=cfg)
check("unbreakable run is hard-split, offsets still exact",
      all(unbreakable[c.char_start:c.char_end] == c.text for c in ub) and len(ub) > 1,
      f"{len(ub)} chunks")

print(f"\n{'='*58}")
print(f"  {'ALL CHECKS PASSED' if not failures else str(len(failures)) + ' FAILURE(S): ' + ', '.join(failures)}")
print(f"{'='*58}\n")
raise SystemExit(1 if failures else 0)
