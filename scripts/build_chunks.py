"""Chunk every extracted document. Cheap and repeatable -- this is the stage the M9
chunk-size sweep re-runs, which is why extraction (and its OCR bill) is separate.

    PYTHONPATH=. .venv/bin/python scripts/build_chunks.py
    PYTHONPATH=. .venv/bin/python scripts/build_chunks.py --target=256 --overlap=0.2
"""
from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag.chunk import chunk_document
from rag.config import DEFAULT, PROCESSED_DIR, ROOT

EXTRACT_DIR = PROCESSED_DIR / "extracted"


def main(argv: list[str]) -> int:
    cfg = DEFAULT.chunk
    for a in argv:
        if a.startswith("--target="):
            cfg = replace(cfg, target_tokens=int(a.split("=")[1]))
        if a.startswith("--overlap="):
            cfg = replace(cfg, overlap_pct=float(a.split("=")[1]))

    docs = sorted(EXTRACT_DIR.glob("*.json"))
    if not docs:
        print(f"No extracted documents in {EXTRACT_DIR}. Run: "
              f"PYTHONPATH=. .venv/bin/python -m rag.ingest --ocr")
        return 1

    all_chunks, per_topic, bad_offsets, empty_docs = [], {}, 0, []
    for f in docs:
        d = json.loads(f.read_text())
        chunks = chunk_document(d, cfg)
        if not chunks:
            empty_docs.append(d["source_doc"])
            continue
        # the invariant: chunk.text must be byte-exact against the source
        for c in chunks:
            if d["full_text"][c.char_start:c.char_end] != c.text:
                bad_offsets += 1
        all_chunks.extend(chunks)
        t = d.get("topic", "general")
        per_topic[t] = per_topic.get(t, 0) + len(chunks)

    out = PROCESSED_DIR / f"chunks_t{cfg.target_tokens}_o{int(cfg.overlap_pct*100)}.jsonl"
    with open(out, "w") as fh:
        for c in all_chunks:
            fh.write(json.dumps({
                "id": c.id, "text": c.text, "embed_text": c.embed_text,
                "source_doc": c.source_doc, "page": c.page, "kind": c.kind,
                "heading": c.heading, "note": c.note,
                "char_start": c.char_start, "char_end": c.char_end,
                "n_tokens": c.n_tokens(), "meta": c.meta,
            }, ensure_ascii=False) + "\n")

    toks = [c.n_tokens() for c in all_chunks]
    toks.sort()
    tables = [c for c in all_chunks if c.kind == "table"]
    ocr = [c for c in all_chunks if c.meta.get("via") == "ocr"]

    print(f"config: target={cfg.target_tokens} overlap={cfg.overlap_pct:.0%} "
          f"min={cfg.min_tokens}")
    print(f"docs {len(docs)}   chunks {len(all_chunks):,}   "
          f"tokens {sum(toks):,}")
    print(f"  prose {len(all_chunks)-len(tables):,}   table {len(tables):,}   "
          f"from OCR'd pages {len(ocr):,}")
    if toks:
        q = lambda p: toks[min(len(toks)-1, int(len(toks)*p))]
        print(f"  tokens/chunk  min {toks[0]}  p25 {q(.25)}  median {q(.5)}  "
              f"p75 {q(.75)}  p95 {q(.95)}  max {toks[-1]}")
    print("\nchunks per topic:")
    for t, n in sorted(per_topic.items(), key=lambda kv: -kv[1]):
        print(f"  {t[:44]:<44} {n:>6,}")

    print()
    if bad_offsets:
        print(f"*** {bad_offsets} chunks FAIL the offset invariant -- citations would "
              f"point at the wrong text. Fix before embedding.")
    else:
        print(f"offset invariant holds for all {len(all_chunks):,} chunks")
    if empty_docs:
        print(f"\n{len(empty_docs)} document(s) produced NO chunks:")
        for s in empty_docs:
            print(f"  {s}")
    print(f"\nwrote {out.relative_to(ROOT)}")
    return 1 if bad_offsets else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
