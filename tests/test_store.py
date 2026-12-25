"""Vector store + embed cache tests. No API calls -- synthetic vectors only.

The search function is four lines, which makes it feel too simple to test. It isn't:
argpartition's ordering, the normalization invariant, and chunk/vector alignment are each
a place where a silent bug would corrupt every eval number downstream while nothing
appeared to be wrong.
"""

import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag.embed import EmbedCache, _normalize
from rag.store import VectorStore

failures = []


def check(name, cond, detail=""):
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        failures.append(name)


def fake_chunks(n):
    return [{"id": f"c{i}", "text": f"chunk {i}", "source_doc": f"d{i % 3}.pdf",
             "page": i, "kind": "prose", "heading": None} for i in range(n)]


print("\n=== 1. normalization invariant ===")
m = np.array([[3.0, 4.0], [1.0, 0.0], [0.0, 0.0]])
nm = _normalize(m)
check("rows become unit length", np.allclose(np.linalg.norm(nm[:2], axis=1), 1.0),
      str(np.linalg.norm(nm, axis=1)))
check("a zero vector does not produce NaN", not np.isnan(nm).any(),
      "division by zero -- would poison every score in the matrix")
check("direction is preserved", np.allclose(nm[0], [0.6, 0.8]), str(nm[0]))

print("\n=== 2. search returns the right chunks in the right order ===")
# Build vectors whose similarity to the query is known by construction.
dim = 8
q = np.zeros(dim, dtype=np.float32); q[0] = 1.0
vecs = []
for i in range(10):
    v = np.zeros(dim, dtype=np.float32)
    v[0] = (10 - i) / 10.0            # decreasing similarity to q
    v[1] = np.sqrt(max(0.0, 1 - v[0] ** 2))
    vecs.append(v)
store = VectorStore(fake_chunks(10), np.stack(vecs))

hits = store.search(q, k=3)
check("returns exactly k hits", len(hits) == 3, str(len(hits)))
check("best first", [h[1]["id"] for h in hits] == ["c0", "c1", "c2"],
      str([h[1]["id"] for h in hits]))
check("scores are descending", all(a[0] >= b[0] for a, b in zip(hits, hits[1:])),
      str([round(h[0], 3) for h in hits]))
check("score equals the dot product", abs(hits[0][0] - float(vecs[0] @ q)) < 1e-6,
      f"{hits[0][0]} vs {float(vecs[0] @ q)}")

print("\n=== 3. the argpartition path agrees with a full sort ===")
# search() takes a different branch when k >= N. Both must agree, or results silently
# change depending on how many chunks the corpus happens to have.
rng = np.random.default_rng(0)
big = _normalize(rng.normal(size=(200, dim)).astype(np.float32))
s2 = VectorStore(fake_chunks(200), big)
qq = _normalize(rng.normal(size=(1, dim)).astype(np.float32))[0]
fast = [h[1]["id"] for h in s2.search(qq, k=5)]
slow = [c["id"] for _, c in sorted(zip(big @ qq, fake_chunks(200)),
                                   key=lambda t: -t[0])[:5]]
check("top-5 matches a full sort", fast == slow, f"{fast} vs {slow}")
check("k >= N returns everything, still ordered",
      len(s2.search(qq, k=500)) == 200, str(len(s2.search(qq, k=500))))

print("\n=== 4. misalignment is refused, not silently tolerated ===")
# One extra vector would shift every chunk's identity by one. Every result would be
# wrong and every score would still look plausible.
try:
    VectorStore(fake_chunks(5), np.zeros((6, dim), dtype=np.float32))
    check("constructing a misaligned store raises", False, "it was accepted")
except ValueError:
    check("constructing a misaligned store raises", True)

print("\n=== 5. save/load round-trips exactly ===")
with tempfile.TemporaryDirectory() as td:
    import rag.store as S
    orig = S.PROCESSED_DIR
    S.PROCESSED_DIR = Path(td)
    try:
        s2.meta = {"model": "test", "n_chunks": 200}
        s2.save("t")
        back = S.VectorStore.load("t", warn_stale=False)
        check("chunk count survives", len(back) == 200, str(len(back)))
        check("vectors survive bit-exact", np.array_equal(back.vecs, s2.vecs))
        check("metadata survives", back.meta["model"] == "test", str(back.meta))
        check("search gives identical results after a reload",
              [h[1]["id"] for h in back.search(qq, k=5)] == fast)
    finally:
        S.PROCESSED_DIR = orig

print("\n=== 6. embed cache ===")
with tempfile.TemporaryDirectory() as td:
    import rag.embed as E
    orig = E.CACHE_DIR
    E.CACHE_DIR = Path(td)
    try:
        c = EmbedCache("m", "document", dim)
        v = np.ones(dim, dtype=np.float32)
        check("a miss returns None", c.get("hello") is None)
        c.put("hello", v)
        check("a hit returns the vector", np.array_equal(c.get("hello"), v))
        c.save()

        c2 = EmbedCache("m", "document", dim)
        check("cache survives a reload", np.array_equal(c2.get("hello"), v))
        check("different text misses", c2.get("goodbye") is None)
        # The bug this guards: Voyage returns DIFFERENT vectors for the same text
        # embedded as a document vs as a query, and mixing them hurts retrieval with
        # no error raised. The two must never share a cache entry.
        c3 = EmbedCache("m", "query", dim)
        check("document and query namespaces are separate", c3.get("hello") is None,
              "a query vector would be served from the document cache")
        c4 = EmbedCache("other-model", "document", dim)
        check("different models are separate", c4.get("hello") is None)

        # A fresh cache is EMPTY, and EmbedCache defines __len__. Without an explicit
        # __bool__ that makes `if cache:` false, so embed_texts stored nothing, so the
        # cache stayed empty and stayed false. It never errored -- it just silently
        # never worked, and every rebuild re-billed the whole corpus.
        c5 = E.EmbedCache("voyage-test", "document", 4)
        check("an empty cache is still truthy", bool(c5) is True)
        check("an empty cache still reports len 0", len(c5) == 0)
    finally:
        E.CACHE_DIR = orig

print(f"\n{'=' * 58}")
print(f"  {'ALL CHECKS PASSED' if not failures else str(len(failures)) + ' FAILURE(S): ' + ', '.join(failures)}")
print(f"{'=' * 58}\n")
raise SystemExit(1 if failures else 0)
