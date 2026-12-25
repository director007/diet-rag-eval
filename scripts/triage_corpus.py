"""Corpus triage: what is actually in data/raw, and is it extractable?

Run BEFORE building ingestion. The thing we're looking for is scanned/image-only
PDFs -- they yield almost no text, so they'd be silently indexed as empty and the
bot would never cite them. OCR is out of V1 scope, so they need to be identified
and set aside rather than discovered later as mysterious retrieval gaps.
"""
from __future__ import annotations

import sys, warnings
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag.config import RAW_DIR

CHARS_PER_TOKEN = 4.0          # rough; good enough for a cost estimate
SCANNED_THRESHOLD = 50         # chars/page below this => almost certainly image-only
SPARSE_THRESHOLD = 250         # chars/page below this => worth a look


def sample_pages(n: int, k: int = 8) -> list[int]:
    if n <= k:
        return list(range(n))
    step = n / k
    return sorted({int(i * step) for i in range(k)})


def main() -> int:
    from pypdf import PdfReader

    pdfs = sorted(p for p in RAW_DIR.rglob("*.pdf"))
    others = [p for p in RAW_DIR.rglob("*")
              if p.is_file() and p.suffix.lower() != ".pdf" and p.name != ".DS_Store"]

    print(f"Found {len(pdfs)} PDFs under {RAW_DIR.relative_to(RAW_DIR.parent.parent)}")
    if others:
        print(f"Also {len(others)} non-PDF file(s):")
        for o in others:
            print(f"   ? {o.relative_to(RAW_DIR)}  ({o.stat().st_size // 1024} KB)")
    print()

    rows, errors = [], []
    for p in pdfs:
        try:
            r = PdfReader(str(p))
            if r.is_encrypted:
                try:
                    r.decrypt("")
                except Exception:
                    errors.append((p, "encrypted")); continue
            n = len(r.pages)
            if n == 0:
                errors.append((p, "zero pages")); continue
            idxs = sample_pages(n)
            chars = 0
            for i in idxs:
                try:
                    chars += len(r.pages[i].extract_text() or "")
                except Exception:
                    pass
            cpp = chars / max(len(idxs), 1)
            rows.append({
                "path": p, "pages": n, "chars_per_page": cpp,
                "est_tokens": int(n * cpp / CHARS_PER_TOKEN),
                "mb": p.stat().st_size / 1e6,
            })
        except Exception as e:
            errors.append((p, f"{type(e).__name__}: {e}"))

    def bucket(cpp: float) -> str:
        if cpp < SCANNED_THRESHOLD: return "SCANNED?"
        if cpp < SPARSE_THRESHOLD:  return "sparse"
        return "text"

    for r in rows:
        r["bucket"] = bucket(r["chars_per_page"])

    # ---- per-folder summary ----
    print("=" * 78)
    print(f"{'folder':<42} {'docs':>4} {'pages':>6} {'est tokens':>11} {'scanned':>8}")
    print("=" * 78)
    folders: dict[str, list] = {}
    for r in rows:
        folders.setdefault(str(r["path"].parent.relative_to(RAW_DIR)), []).append(r)
    for f in sorted(folders):
        rs = folders[f]
        print(f"{f[:42]:<42} {len(rs):>4} {sum(x['pages'] for x in rs):>6} "
              f"{sum(x['est_tokens'] for x in rs):>11,} "
              f"{sum(1 for x in rs if x['bucket']=='SCANNED?'):>8}")
    print("=" * 78)
    tot_pages = sum(r["pages"] for r in rows)
    tot_tok = sum(r["est_tokens"] for r in rows)
    print(f"{'TOTAL':<42} {len(rows):>4} {tot_pages:>6} {tot_tok:>11,} "
          f"{sum(1 for r in rows if r['bucket']=='SCANNED?'):>8}")
    print()

    # ---- problems ----
    flagged = [r for r in rows if r["bucket"] != "text"]
    if flagged:
        print(f"--- {len(flagged)} document(s) needing a decision ---")
        for r in sorted(flagged, key=lambda x: x["chars_per_page"]):
            print(f"  [{r['bucket']:<9}] {r['chars_per_page']:>6.0f} ch/pg  "
                  f"{r['pages']:>4}pg  {r['mb']:>5.1f}MB  {r['path'].relative_to(RAW_DIR)}")
        print()
    if errors:
        print(f"--- {len(errors)} unreadable ---")
        for p, why in errors:
            print(f"  {why:<28} {p.relative_to(RAW_DIR)}")
        print()

    # ---- cost ----
    print("--- embedding cost, one full pass (voyage-4 @ $0.06/M, 200M free) ---")
    print(f"  est. tokens:      {tot_tok:>12,}")
    print(f"  cost if billed:   ${tot_tok / 1e6 * 0.06:>11.2f}")
    print(f"  % of free tier:   {tot_tok / 200e6 * 100:>11.2f}%")
    print(f"  full re-embeds available on the free tier: ~{int(200e6 / max(tot_tok,1)):,}")
    print()
    print("--- biggest documents ---")
    for r in sorted(rows, key=lambda x: -x["est_tokens"])[:8]:
        print(f"  {r['est_tokens']:>9,} tok  {r['pages']:>4}pg  {r['path'].relative_to(RAW_DIR)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
