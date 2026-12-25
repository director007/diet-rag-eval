"""Query the index from the command line -- the M2 inspectable artifact.

    python scripts/search.py "how much protein in chicken tikka"
    python scripts/search.py "gajar ka halwa" -k 10 --full
    python scripts/search.py            # interactive

Read the top 5 for a handful of questions. If the right chunk is not in there, no amount
of prompt engineering downstream will recover it -- that is the whole argument for
measuring retrieval before generation.
"""

from __future__ import annotations

import argparse
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

from rag.config import DEFAULT
from rag.store import VectorStore

load_dotenv()


def show(hits, full: bool = False) -> None:
    for rank, (score, c) in enumerate(hits, 1):
        doc = c["source_doc"].split("/")[-1]
        head = c.get("heading") or "-"
        print(f"\n  {rank}. {score:.4f}  {doc}  p{c['page']}  [{c['kind']}]")
        print(f"      {head}")
        body = " ".join(c["text"].split()) if not full else c["text"]
        if full:
            print(textwrap.indent(body, "      "))
        else:
            print(textwrap.fill(body[:420] + ("..." if len(body) > 420 else ""),
                                width=94, initial_indent="      ", subsequent_indent="      "))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="*")
    ap.add_argument("-k", type=int, default=DEFAULT.retrieve.k)
    ap.add_argument("--name", default="chunks_t512_o10")
    ap.add_argument("--full", action="store_true", help="print whole chunks, not snippets")
    a = ap.parse_args()

    try:
        store = VectorStore.load(a.name)
    except FileNotFoundError:
        print(f"no index named '{a.name}'. run: python scripts/build_index.py")
        return 1
    print(f"{store!r}  model={store.meta.get('model')}")

    if a.query:
        q = " ".join(a.query)
        print(f"\nquery: {q}")
        show(store.search_text(q, k=a.k), a.full)
        return 0

    print("\ninteractive -- blank line or Ctrl-D to quit")
    while True:
        try:
            q = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not q:
            return 0
        show(store.search_text(q, k=a.k), a.full)


if __name__ == "__main__":
    raise SystemExit(main())
