"""Embed every chunk and save the index.

Run after any change to chunking. Cheap on repeat runs: unchanged chunk text comes
straight out of the embed cache and costs nothing.

    python scripts/build_index.py
    python scripts/build_index.py --chunks chunks_t256_o10.jsonl --name t256
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

from rag.config import DEFAULT, PROCESSED_DIR, ROOT
from rag.embed import embed_texts, chunk_embed_text
from rag.store import VectorStore, _file_hash

load_dotenv()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunks", default="chunks_t512_o10.jsonl")
    ap.add_argument("--name", default=None, help="index name (default: derived from --chunks)")
    ap.add_argument("--no-cache", action="store_true")
    a = ap.parse_args()

    src = PROCESSED_DIR / a.chunks
    if not src.exists():
        print(f"no such chunk file: {src.relative_to(ROOT)}\n"
              f"run scripts/build_chunks.py first")
        return 1
    name = a.name or src.stem

    chunks = [json.loads(l) for l in open(src)]
    cfg = DEFAULT.embed
    print(f"{len(chunks):,} chunks from {src.name}")
    print(f"model {cfg.model}  dim {cfg.dim}  input_type={cfg.doc_input_type}  "
          f"batch {cfg.batch_size}")

    texts = [chunk_embed_text(c) for c in chunks]
    missing = sum(1 for c in chunks if not c.get("embed_text"))
    if missing:
        print(f"  note: {missing} chunks have no embed_text; using raw text for those")

    t0 = time.time()
    vecs, usage = embed_texts(texts, cfg=cfg, input_type=cfg.doc_input_type,
                              use_cache=not a.no_cache, progress=True)
    dt = time.time() - t0

    store = VectorStore(chunks, vecs, meta={
        "source_file": a.chunks,
        "source_hash": _file_hash(src),
        "model": cfg.model,
        "dim": cfg.dim,
        "input_type": cfg.doc_input_type,
        "n_chunks": len(chunks),
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "config_fingerprint": DEFAULT.fingerprint(),
    })
    store.save(name)

    print(f"\n{'':2}{'cached (free)':<22}{usage['cached']:>8,}")
    print(f"{'':2}{'newly embedded':<22}{usage['embedded']:>8,}")
    print(f"{'':2}{'API calls':<22}{usage['calls']:>8,}")
    print(f"{'':2}{'tokens billed':<22}{usage['tokens']:>8,}")
    print(f"{'':2}{'cost':<22}{'$' + format(usage['usd'], '.4f'):>8}")
    print(f"{'':2}{'wall time':<22}{dt:>7.1f}s")
    print(f"\nindex '{name}' saved -> {store!r}")
    print("inspect it:  python scripts/search.py \"how much protein in chicken tikka\"")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
