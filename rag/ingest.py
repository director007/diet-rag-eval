"""Extraction: PDFs -> cached per-page Markdown.

Two-stage design, and the split matters: **extraction** (this file) is expensive and
runs once; **chunking** (chunk.py) is cheap and re-runs for every config in the M9
sweep. If they were one stage, every chunk-size experiment would re-pay the OCR bill.

Per page, extraction produces ONE Markdown string with tables rendered inline as
Markdown tables, so native and OCR'd pages come out in the same shape and the chunker
has a single code path for both.

A page goes to Claude vision OCR for either of two reasons:

1. **No text layer.** 19 recipe PDFs in this corpus are image-only.
2. **A text layer that can't be trusted.** DIYCalorieLibraryUpdated.pdf renders some
   text twice ("SSoommee ffoooodd") and interleaves overlapping strings
   ("cBhooucronlvaitllee" = "Bournville" tangled with "Chocolate"). Indexing that
   produces chunks that embed as noise and get cited as gibberish, so degraded pages
   are re-read from a rendered image instead.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import sys
import warnings
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

warnings.filterwarnings("ignore")

from dotenv import load_dotenv

from rag.config import PROCESSED_DIR, RAW_DIR, ROOT

# Without this the Anthropic client raises "Could not resolve authentication method"
# per page and every OCR page lands as ocr_failed -- cheap to forget, slow to notice.
load_dotenv(ROOT / ".env")

CACHE_DIR = ROOT / "data" / "cache"
OCR_CACHE = CACHE_DIR / "ocr"
EXTRACT_DIR = PROCESSED_DIR / "extracted"
DOC_NOTES_PATH = ROOT / "doc_notes.json"

MIN_NATIVE_CHARS = 50       # below this, with no trustworthy text -> OCR
DEGRADED_LINE_FRAC = 0.15   # share of broken lines that condemns a page
MAX_IMAGE_EDGE = 1568       # Anthropic's recommended max long edge
RENDER_DPI = 200
OCR_MODEL = "claude-opus-5-5"
OCR_WORKERS = 6

OCR_PROMPT = (
    "Transcribe this page to clean Markdown.\n\n"
    "Rules:\n"
    "- Preserve every number exactly as printed (calories, macros, grams, sets, reps).\n"
    "- Render any table as a Markdown table and ALWAYS include its header row.\n"
    "- Use # / ## headings for titles and section headers.\n"
    "- Do not summarise, explain, or add anything not on the page.\n"
    "- If the page is blank or purely decorative, reply with exactly: [NO TEXT]\n\n"
    "Output only the transcription."
)


# --- doc notes ----------------------------------------------------------------

def load_doc_notes() -> dict:
    if not DOC_NOTES_PATH.exists():
        return {}
    raw = json.loads(DOC_NOTES_PATH.read_text())
    return {k: v for k, v in raw.items() if not k.startswith("_")}


def note_for(rel_path: str, notes: dict) -> dict | None:
    for key, val in notes.items():
        if key in rel_path:
            return val
    return None


# --- text-quality gate --------------------------------------------------------

def line_broken(ln: str) -> bool:
    """Detects a doubled-character line: "SSoommee ffoooodd" runs >50% identical
    adjacent pairs, against 1-4% for clean English -- a ~20x separation.

    Deliberately ONE signal. Language-independent (a word-frequency test punishes
    domain vocabulary; the system wordlist predates "macros" and "kcal"), and the
    alternatives were measured and dropped: a long-token rule cannot separate the
    interleaved "cBhooucronlvaitllee" from the legitimate "ScientificWorldJournal"
    (both: one long token in four), and de-interleaving recovers only near-words
    ("chocolatle"), so it does not match a dictionary either.

    Not a gap in practice: in this corpus interleaving and doubling are two symptoms
    of the same overprinting and occur on the SAME pages, so the doubling signal
    flags those pages and OCR repairs both. Page-level aggregation
    (DEGRADED_LINE_FRAC) does the rest, so a stray line either way cannot condemn
    a good page or save a bad one.
    """
    letters = [c.lower() for c in ln if c.isalpha()]
    if len(letters) < 16:
        return False
    doubled = sum(1 for a, b in zip(letters, letters[1:]) if a == b) / (len(letters) - 1)
    return doubled > 0.30


# A broken font cmap maps the "ti" ligature to "<". Measured across the corpus: 46
# occurrences, all in DIYExerciselibrary.pdf, and every one resolves to "ti"
# ("Ac<ve neck rota<on" -> "Active neck rotation"). No other document has an
# intra-word "<", and no other punctuation shows the same pattern, so the rule is
# applied everywhere rather than gated per document. It matters more than its size
# suggests: these are exercise NAMES, i.e. the keys a user searches by.
# The (?!br>) guard keeps the rule off the <br> tags the OCR model emits inside table
# cells. OCR text does not pass through here today, so this is insurance, not a fix.
_LIGATURE_TI = re.compile(r"(?<=[A-Za-z])<(?!br>)(?=[A-Za-z])")


def repair_ligatures(text: str) -> str:
    return _LIGATURE_TI.sub("ti", text)


def page_degraded(text: str) -> tuple[bool, float]:
    lines = [l for l in text.split("\n") if len([c for c in l if c.isalpha()]) >= 16]
    if len(lines) < 3:
        return False, 0.0
    frac = sum(1 for l in lines if line_broken(l)) / len(lines)
    return frac > DEGRADED_LINE_FRAC, frac


MAX_DATA_CELL_CHARS = 600   # a real data cell is short; this much text is a column of prose


def _md_table_blocks(md: str) -> list[list[str]]:
    """Consecutive pipe lines, grouped into tables."""
    out, cur = [], []
    for ln in md.split("\n"):
        if ln.strip().startswith("|"):
            cur.append(ln)
        else:
            if len(cur) >= 2:
                out.append(cur)
            cur = []
    if len(cur) >= 2:
        out.append(cur)
    return out


_SEP_ROW = re.compile(r"\s*\|[\s:|-]*-[\s:|-]*\|\s*")


def unwrap_prose_table(md: str) -> str | None:
    """A one-column table of prose -> plain prose, or None if it is a real table.

    pdfplumber boxes a page of body text into a single-column table when the page has
    a ruled border or a background panel. There is no tabular structure to preserve, so
    the pipes are pure noise: they pollute the embedding, they stop the heading inside
    the cell from being recognised, and they stop the text merging with its neighbours.
    Ten of the eighteen pages of the sleep guide came through this way, each one
    labelled with a heading from a different section.

    Conservative on purpose -- every row must hold at most one non-empty cell, and the
    text must read as prose. Measured over the corpus: 14 tables qualify.
    """
    rows = [ln for ln in md.split("\n") if ln.strip().startswith("|")]
    data = [ln for ln in rows if not _SEP_ROW.fullmatch(ln)]
    if not data:
        return None
    if any(sum(1 for c in ln.split("|")[1:-1] if c.strip()) > 1 for ln in data):
        return None
    text = " ".join(c.strip() for ln in data for c in ln.split("|") if c.strip())
    if len(text) <= 80 or not re.search(r"[.!?:]\s", text):
        return None
    # Hand anything this big to OCR instead. Unwrapping joins the cell into one line,
    # which loses the paragraph and heading structure; the vision model restores it
    # ("3 INTRODUCTION If you're feeling..." vs "# INTRODUCTION\n\nIf you're
    # feeling..."). Staying under the OCR threshold keeps the two routes from
    # competing for the same page, with the cheaper, worse one winning.
    if len(text) > MAX_DATA_CELL_CHARS:
        return None
    return text


def tables_misread(md: str) -> tuple[bool, str]:
    """Did pdfplumber mistake a designed page layout for a data grid?

    Found via the M1 chunk review, where it fails in both directions on the same
    corpus:

    * UNDER-merging -- on the supplement guide each *cell* became its own one-column
      table, so `| 46. |`, `| Hyaluronic acid |` and `| 10-40grams/day |` came out as
      three separate chunks. A dosage then sits in a chunk that cannot say which
      supplement it belongs to, which is the exact failure the table path exists to
      prevent.
    * OVER-merging -- on the cookbook a whole multi-column page landed inside one
      table cell, and the column text came out interleaved line by line
      ("There's a thin spaghetti Quinoa: hard to pronounce ..."). Unreadable, and no
      amount of chunking repairs it because the character order itself is wrong.

    Both mean the same thing: this page is a visual layout, not a table. Vision OCR
    reads it correctly, so the page is routed there. Returns (misread, reason).
    """
    blocks = _md_table_blocks(md)
    if not blocks:
        return False, ""
    for b in blocks:
        if max(ln.count("|") - 1 for ln in b) <= 1:
            return True, "table_fragmented"
    longest = max(len(c.strip()) for b in blocks for ln in b for c in ln.split("|"))
    if longest > MAX_DATA_CELL_CHARS:
        return True, "prose_in_table_cell"
    return False, ""


# --- helpers ------------------------------------------------------------------

def file_hash(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def discover_pdfs() -> tuple[list[Path], list[tuple[Path, Path]]]:
    """(unique pdfs, [(duplicate, original)]). Deduplicated by content hash rather
    than by deleting files: two identical recipe books would otherwise take two of the
    five retrieval slots for one query, cutting the distinct context the model sees."""
    seen: dict[str, Path] = {}
    unique, dupes = [], []
    for p in sorted(RAW_DIR.rglob("*.pdf")):
        h = file_hash(p)
        if h in seen:
            dupes.append((p, seen[h]))
        else:
            seen[h] = p
            unique.append(p)
    return unique, dupes


def _doubled_ratio(text: str) -> float:
    letters = [c.lower() for c in text if c.isalpha()]
    if len(letters) < 6:
        return 0.0
    return sum(1 for a, b in zip(letters, letters[1:]) if a == b) / (len(letters) - 1)


def dedouble(text: str) -> str:
    """Repair a doubled-character string: "FFoooodd IItteemm" -> "Food Item".

    Collapsing every doubled letter pair is exact for this defect but destructive for
    ordinary words ("coffee" -> "cofee"), so the caller must only apply it to strings
    that measure as doubled. A fully doubled cell scores ~0.50-0.60; the worst real
    words ("coffee", "toffee") reach 0.40, so DEDOUBLE_RATIO sits above both.
    """
    return re.sub(r"([A-Za-z])\1", r"\1", text)


DEDOUBLE_RATIO = 0.45   # repair a cell above this
DROP_ROW_RATIO = 0.30   # drop a row whose cells are all doubled noise


def _clean_cell(cell: str) -> str:
    """Per-CELL repair. Judging a whole row dilutes the signal: the header row
    '| FFoooodd IItteemm | Serving Size | MACROS (G) | Total Calories (Cal) |' scores
    only 0.22 overall because three of its four cells are clean, so a row-level test
    leaves the corrupt cell in place."""
    return dedouble(cell) if _doubled_ratio(cell) > DEDOUBLE_RATIO else cell


def _row_is_noise(cells: list[str]) -> bool:
    """True for a row that is nothing but doubled boilerplate.

    DIYCalorieLibraryUpdated.pdf repeats a doubled banner row inside the table on all
    19 pages; its data rows extract cleanly, so dropping the row beats OCR'ing a page
    whose numbers are already right.
    """
    joined = " ".join(c for c in cells if c.strip())
    return _doubled_ratio(joined) > DROP_ROW_RATIO


def table_to_markdown(rows) -> str:
    clean = [[_clean_cell(re.sub(r"\s+", " ", (c or "")).strip()) for c in r]
             for r in rows]
    clean = [r for r in clean if any(r) and not _row_is_noise(r)]
    if not clean:
        return ""
    width = max(len(r) for r in clean)
    clean = [r + [""] * (width - len(r)) for r in clean]
    head, body = clean[0], clean[1:]
    out = ["| " + " | ".join(head) + " |",
           "| " + " | ".join("---" for _ in head) + " |"]
    out += ["| " + " | ".join(r) + " |" for r in body]
    return "\n".join(out)


def _prose_excluding_tables(page, tables) -> str:
    """Page text minus table regions, so table content isn't duplicated into both a
    prose chunk and a table chunk (duplication wastes retrieval slots)."""
    if not tables:
        return page.extract_text() or ""
    boxes = [t.bbox for t in tables]

    def keep(obj):
        vm = (obj.get("top", 0) + obj.get("bottom", 0)) / 2
        hm = (obj.get("x0", 0) + obj.get("x1", 0)) / 2
        return not any(x0 <= hm <= x1 and top <= vm <= bot for x0, top, x1, bot in boxes)

    try:
        return page.filter(keep).extract_text() or ""
    except Exception:
        return page.extract_text() or ""


def extract_native_page(page) -> tuple[str, int]:
    """pdfplumber page -> (markdown, n_tables).

    Uses pdfplumber's default line-based table detection. The text-based strategy was
    measured and rejected: it found 9 'tables' in a page of nutrition prose with bullet
    points, i.e. it manufactures tables out of indented text.
    """
    try:
        tables = page.find_tables()
    except Exception:
        tables = []
    prose = _prose_excluding_tables(page, tables).strip()
    blocks = [prose] if prose else []
    links = extract_links(page)
    if links:
        blocks.append(links)
    n = 0
    for t in tables:
        try:
            md = table_to_markdown(t.extract())
        except Exception:
            md = ""
        if not md:
            continue
        # A single-column prose box is not a table; keep it as prose so it chunks,
        # merges and gets its heading detected like any other body text.
        unwrapped = unwrap_prose_table(md)
        if unwrapped:
            blocks.append(unwrapped)
        else:
            blocks.append(md)
            n += 1
    return repair_ligatures("\n\n".join(blocks)), n


def extract_links(page) -> str:
    """Link annotations as a Markdown list, anchored to the text they sit on.

    pdfplumber extracts no link annotations, so the exercise library's YouTube
    tutorial URLs were being dropped silently -- flagged in the M1 chunk review as
    "doesn't give the link to the exercise to view the video tutorial". The anchor
    text is recovered by cropping the page to the annotation rectangle, which is what
    makes the URL useful: "Active neck rotation: https://youtu.be/..." rather than a
    bare list of links belonging to nothing.
    """
    out, seen = [], set()
    for h in (page.hyperlinks or []):
        uri = h.get("uri")
        if not uri or uri in seen:
            continue
        seen.add(uri)
        label = ""
        try:
            crop = page.crop((h["x0"], h["top"], h["x1"], h["bottom"]))
            label = " ".join((crop.extract_text() or "").split())
        except Exception:
            pass
        out.append(f"- {label}: {uri}" if label else f"- {uri}")
    return "## Links on this page\n" + "\n".join(out) if out else ""


# --- OCR ----------------------------------------------------------------------

def render_page_jpeg(pdfium_page) -> bytes:
    """Render a page to JPEG. Used for image-only AND degraded-text pages -- one code
    path, and it works regardless of how the page stores its content."""
    from PIL import Image

    pil = pdfium_page.render(scale=RENDER_DPI / 72).to_pil().convert("RGB")
    if max(pil.size) > MAX_IMAGE_EDGE:
        s = MAX_IMAGE_EDGE / max(pil.size)
        pil = pil.resize((max(1, int(pil.width * s)), max(1, int(pil.height * s))),
                         Image.LANCZOS)
    buf = io.BytesIO()
    pil.save(buf, "JPEG", quality=85, optimize=True)
    return buf.getvalue()


def ocr_page(client, jpeg: bytes, hint: str = "") -> tuple[str, int, int]:
    prompt = OCR_PROMPT if not hint else f"{OCR_PROMPT}\n\n{hint}"
    msg = client.messages.create(
        model=OCR_MODEL, max_tokens=4000,
        thinking={"type": "adaptive"}, output_config={"effort": "low"},
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                         "data": base64.standard_b64encode(jpeg).decode()}},
            {"type": "text", "text": prompt},
        ]}],
    )
    text = "".join(b.text for b in msg.content if b.type == "text").strip()
    if text == "[NO TEXT]":
        text = ""
    return text, msg.usage.input_tokens, msg.usage.output_tokens


# --- document pipeline --------------------------------------------------------

_MD_SEP = re.compile(r"^\s*\|[\s:|-]*-[\s:|-]*\|\s*$", re.MULTILINE)


def count_md_tables(text: str) -> int:
    """Count Markdown tables by their separator row. Matches both the spaced form
    pdfplumber writes and the compact "|---|---|" Claude returns."""
    return len(_MD_SEP.findall(text))


def extract_document(path: Path, *, allow_ocr: bool, force: bool = False,
                     notes: dict | None = None) -> dict:
    import pdfplumber
    import pypdfium2 as pdfium

    notes = notes if notes is not None else load_doc_notes()
    doc_id = file_hash(path)
    rel = str(path.relative_to(RAW_DIR))
    note = note_for(rel, notes) or {}
    hint = note.get("ocr_hint", "")
    # Set when a document's text layer is known bad in ways the page-level detector
    # cannot see -- e.g. a few scrambled cells inside otherwise clean tables. On OCR
    # failure the native text is retained, so enabling this never loses content.
    always_ocr = bool(note.get("always_ocr"))
    # cache key includes the hint, so editing doc_notes.json invalidates stale OCR
    hint_sig = hashlib.md5(hint.encode()).hexdigest()[:8]

    out_path = EXTRACT_DIR / f"{doc_id}.json"
    if out_path.exists() and not force:
        rec = json.loads(out_path.read_text())
        rec["ocr_calls_this_run"] = 0   # served from cache; nothing was billed
        return rec

    pages: list[dict] = []
    ocr_jobs: list[int] = []

    with pdfplumber.open(path) as pdf:
        for i, pg in enumerate(pdf.pages):
            md, n_tables = extract_native_page(pg)
            degraded, frac = page_degraded(md)
            misread, misread_why = tables_misread(md)
            rec = {"page": i + 1, "via": "text", "text": md,
                   "n_tables": n_tables, "degraded_frac": round(frac, 3)}
            if len(md) < MIN_NATIVE_CHARS or degraded or misread or always_ocr:
                reason = ("no_text" if len(md) < MIN_NATIVE_CHARS
                          else "degraded_text" if degraded
                          else misread_why if misread else "always_ocr")
                if allow_ocr:
                    cached = OCR_CACHE / f"{doc_id}_{i+1}_{hint_sig}.md"
                    if cached.exists():
                        t = cached.read_text()
                        rec.update(via="ocr", text=t, n_tables=count_md_tables(t),
                                   ocr_reason=reason)
                    else:
                        ocr_jobs.append(i + 1)
                        rec.update(via="ocr_pending", ocr_reason=reason)
                else:
                    rec.update(via=f"skipped_{reason}")
            pages.append(rec)

    cost = {"in": 0, "out": 0, "pages": 0}
    if ocr_jobs:
        import anthropic

        client = anthropic.Anthropic()
        OCR_CACHE.mkdir(parents=True, exist_ok=True)
        doc = pdfium.PdfDocument(str(path))
        by_page = {p["page"]: p for p in pages}

        # render serially (pdfium objects aren't thread-safe), OCR concurrently
        jpegs = {}
        for pno in ocr_jobs:
            try:
                jpegs[pno] = render_page_jpeg(doc[pno - 1])
            except Exception as e:
                by_page[pno].update(via="ocr_failed", error=f"render: {e}")

        with ThreadPoolExecutor(max_workers=OCR_WORKERS) as ex:
            futs = {ex.submit(ocr_page, client, j, hint): p for p, j in jpegs.items()}
            for fut in as_completed(futs):
                pno = futs[fut]
                try:
                    text, tin, tout = fut.result()
                except Exception as e:
                    by_page[pno].update(via="ocr_failed", error=f"{type(e).__name__}: {e}")
                    continue
                (OCR_CACHE / f"{doc_id}_{pno}_{hint_sig}.md").write_text(text)
                by_page[pno].update(via="ocr", text=text, n_tables=count_md_tables(text))
                cost["in"] += tin; cost["out"] += tout; cost["pages"] += 1

    # full_text + page_offsets: chunk offsets are into full_text; page_offsets maps any
    # offset back to a page number for citation display.
    parts, offsets, cursor = [], [], 0
    for p in pages:
        t = p["text"]
        if not t.strip():
            continue
        parts.append(t)
        offsets.append({"page": p["page"], "start": cursor,
                        "end": cursor + len(t), "via": p["via"]})
        cursor += len(t) + 2
    full_text = "\n\n".join(parts)

    doc_rec = {
        "doc_id": doc_id,
        "source_doc": rel,
        "topic": rel.split("/")[1] if rel.count("/") >= 2 else "general",
        "n_pages": len(pages),
        "pages": pages,
        "full_text": full_text,
        "page_offsets": offsets,
        "n_chars": len(full_text),
        "chunk_note": note.get("chunk_note", ""),
        "ocr_usage": cost,
        # How many pages this process actually sent to the API. Zeroed when the record
        # is served from cache, so the summary can tell a paid run from a free one.
        "ocr_calls_this_run": cost["pages"],
    }
    EXTRACT_DIR.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc_rec, ensure_ascii=False))
    return doc_rec


def main(argv: list[str]) -> int:
    allow_ocr = "--ocr" in argv
    force = "--force" in argv
    limit = next((int(a.split("=")[1]) for a in argv if a.startswith("--limit=")), None)
    only = next((a.split("=", 1)[1] for a in argv if a.startswith("--only=")), None)

    if allow_ocr and not os.getenv("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not set (checked environment and .env).\n"
              "OCR would fail on every page, so stopping before any work is done.\n"
              "Fix .env, then: PYTHONPATH=. .venv/bin/python scripts/check_keys.py")
        return 2

    notes = load_doc_notes()
    pdfs, dupes = discover_pdfs()
    if only:
        pdfs = [p for p in pdfs if only.lower() in str(p).lower()]
    if limit:
        pdfs = pdfs[:limit]

    print(f"{len(pdfs)} unique PDFs"
          + (f", {len(dupes)} duplicate(s) skipped" if dupes else ""))
    for d, orig in dupes:
        print(f"  dup: {d.relative_to(RAW_DIR)}")
    print(f"doc notes: {len(notes)} entry/entries")
    print(f"OCR: {'ENABLED' if allow_ocr else 'disabled (pass --ocr)'}\n")

    ocr_reasons: Counter[str] = Counter()
    tot = {k: 0 for k in ("docs", "pages", "ocr_notext", "ocr_degraded", "skipped", "fresh_ocr",
                          "failed", "chars", "tables", "in", "out")}
    for i, p in enumerate(pdfs, 1):
        try:
            d = extract_document(p, allow_ocr=allow_ocr, force=force, notes=notes)
        except Exception as e:
            print(f"[{i}/{len(pdfs)}] {p.relative_to(RAW_DIR)}\n    FAILED "
                  f"{type(e).__name__}: {e}")
            tot["failed"] += 1
            continue
        vias: dict[str, int] = {}
        for pg in d["pages"]:
            vias[pg["via"]] = vias.get(pg["via"], 0) + 1
        ocr_n = vias.get("ocr", 0)
        reasons: dict[str, int] = {}
        for pg in d["pages"]:
            if pg.get("ocr_reason") and pg["via"] == "ocr":
                reasons[pg["ocr_reason"]] = reasons.get(pg["ocr_reason"], 0) + 1
        tot["docs"] += 1
        tot["pages"] += d["n_pages"]
        tot["ocr_notext"] += reasons.get("no_text", 0)
        tot["ocr_degraded"] += reasons.get("degraded_text", 0)
        ocr_reasons.update(reasons)
        tot["skipped"] += sum(v for k, v in vias.items() if k.startswith("skipped"))
        tot["failed"] += vias.get("ocr_failed", 0)
        tot["chars"] += d["n_chars"]
        tot["tables"] += sum(pg["n_tables"] for pg in d["pages"])
        tot["in"] += d["ocr_usage"]["in"]; tot["out"] += d["ocr_usage"]["out"]
        tot["fresh_ocr"] += d.get("ocr_calls_this_run", 0)
        tbl = sum(pg["n_tables"] for pg in d["pages"])
        nfail = vias.get("ocr_failed", 0)
        tag = f"  ocr={ocr_n}" if ocr_n else ""
        if nfail:
            err = next((pg.get("error", "?") for pg in d["pages"]
                        if pg["via"] == "ocr_failed"), "?")
            tag += f"  *** {nfail} OCR FAILED: {err[:70]}"
        print(f"[{i}/{len(pdfs)}] {str(p.relative_to(RAW_DIR))[:62]:<62} "
              f"{d['n_pages']:>4}pg {d['n_chars']:>7,}ch {tbl:>3}tbl{tag}", flush=True)

    print("\n" + "=" * 74)
    print(f"docs {tot['docs']}   pages {tot['pages']}   chars {tot['chars']:,}   "
          f"tables {tot['tables']}")
    # Every reason, summing to the real total. The old line printed only no_text and
    # degraded_text, so it under-reported by the whole layout-misread route.
    if ocr_reasons:
        print(f"OCR: {sum(ocr_reasons.values())} pages")
        for why, n in ocr_reasons.most_common():
            print(f"       {n:>4}  {why}")
    print(f"skipped {tot['skipped']}   failed {tot['failed']}")
    if tot["in"]:
        # This is the usage RECORDED IN THE EXTRACTIONS, which is cumulative over every
        # run that produced them -- not what this run spent. A run that hits the cache
        # for every page calls the API zero times and still reports the full figure, so
        # labelling it "this run" invited exactly the wrong conclusion about the bill.
        billed = "cumulative (cache hits cost nothing)" if not tot["fresh_ocr"] else \
                 f"{tot['fresh_ocr']} page(s) newly OCR'd this run"
        print(f"OCR usage recorded in extractions: {tot['in']:,} in / {tot['out']:,} out "
              f"= ${tot['in']/1e6*4 + tot['out']/1e6*20:.2f}  -- {billed}")
    print(f"extracted -> {EXTRACT_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
