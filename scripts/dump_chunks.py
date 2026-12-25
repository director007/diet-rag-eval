"""Write a readable chunk dump for human review -- the M1 gate.

The test when reading it: **does this chunk make sense standing completely alone?**
If it doesn't, no amount of retrieval or prompt tuning will fix it, because this is
exactly what the model will be handed.

    PYTHONPATH=. .venv/bin/python scripts/dump_chunks.py
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rag.config import PROCESSED_DIR, ROOT

OUT = ROOT / "notes" / "chunk_review.md"

# Larger than the largest chunk in the corpus, so nothing is cut in practice.
TRUNCATE_AT = 12000


def load(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def fmt(c: dict, idx: int | None = None) -> str:
    head = f"#### {'' if idx is None else f'[{idx}] '}{c['source_doc']}  ·  p{c['page']}"
    meta = (f"`{c['kind']}` · {c['n_tokens']} tok · via `{c['meta'].get('via','?')}` · "
            f"chars {c['char_start']}–{c['char_end']}")
    bits = [head, meta]
    if c.get("heading"):
        bits.append(f"**heading:** {c['heading']}")
    if c.get("note"):
        bits.append(f"**doc note:** {c['note']}")
    body = c["text"]
    # Show the chunk WHOLE. A review instrument that silently cuts a table row
    # makes a complete row look like a row with missing cells -- which cost a
    # full review pass once already. The safety valve cuts only on a line
    # boundary, and says so inside the fence where it cannot be missed.
    if len(body) > TRUNCATE_AT:
        head_, _, _ = body[:TRUNCATE_AT].rpartition("\n")
        shown = head_ or body[:TRUNCATE_AT]
        dropped = body[len(shown):].count("\n") + 1
        body = (
            shown
            + f"\n\n>>> CUT BY THE DUMP SCRIPT, NOT BY THE CHUNKER: "
            + f"{dropped} more line(s), {len(body) - len(shown)} more chars. "
            + "The chunk itself is complete. <<<"
        )
    bits.append("```\n" + body + "\n```")
    return "\n\n".join(bits)


def main() -> int:
    files = sorted(PROCESSED_DIR.glob("chunks_t*.jsonl"))
    if not files:
        print("No chunk file. Run scripts/build_chunks.py first.")
        return 1
    path = files[0]
    chunks = load(path)
    random.seed(7)

    prose = [c for c in chunks if c["kind"] == "prose"]
    tables = [c for c in chunks if c["kind"] == "table"]
    ocr = [c for c in chunks if c["meta"].get("via") == "ocr"]
    calorie = [c for c in chunks if "DIYCalorieLibrary" in c["source_doc"]]

    def stats(label, xs):
        if not xs:
            return f"| {label} | 0 | – | – | – |"
        t = sorted(x["n_tokens"] for x in xs)
        return (f"| {label} | {len(xs):,} | {t[0]} | {t[len(t)//2]} | {t[-1]} |")

    L = [f"# Chunk review — `{path.name}`", "",
         "**How to read this:** for each chunk ask one question — *would this make sense",
         "to someone who saw only this text?* That is literally all the model gets. Flag",
         "anything that is a stray caption, a table without column labels, or a sentence",
         "cut mid-thought.", "",
         "| group | count | min tok | median | max |", "|---|---|---|---|---|",
         stats("all", chunks), stats("prose", prose), stats("table", tables),
         stats("from OCR'd pages", ocr), "",
         "---", "", "## 1. Random prose chunks", ""]
    for i, c in enumerate(random.sample(prose, min(10, len(prose))), 1):
        L.append(fmt(c, i)); L.append("")

    L += ["---", "", "## 2. Table chunks — do the columns have labels?", ""]
    for i, c in enumerate(random.sample(tables, min(10, len(tables))), 1):
        L.append(fmt(c, i)); L.append("")

    L += ["---", "",
          "## 3. Calorie library — the unlabelled-macro-columns case", "",
          "The source prints `Carbs | Fats | Protein` only on page 2. Every chunk below",
          "should carry the doc note supplying that, or a macro lookup is a coin flip.", ""]
    for i, c in enumerate(calorie[:6], 1):
        L.append(fmt(c, i)); L.append("")

    L += ["---", "", "## 4. Chunks from OCR'd pages (recipe books)", ""]
    for i, c in enumerate(random.sample(ocr, min(8, len(ocr))), 1):
        L.append(fmt(c, i)); L.append("")

    L += ["---", "", "## 5. Smallest chunks — are these worth retrieving at all?", ""]
    for i, c in enumerate(sorted(chunks, key=lambda x: x["n_tokens"])[:8], 1):
        L.append(fmt(c, i)); L.append("")

    L += ["---", "", "## 6. Largest chunks — would these swamp a prompt?", ""]
    for i, c in enumerate(sorted(chunks, key=lambda x: -x["n_tokens"])[:4], 1):
        L.append(fmt(c, i)); L.append("")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(L))
    print(f"wrote {OUT.relative_to(ROOT)}  ({len(OUT.read_text()):,} chars)")
    print(f"  prose {len(prose):,}  tables {len(tables):,}  ocr {len(ocr):,}  "
          f"calorie-library {len(calorie)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
