"""The chunker. Hand-written on purpose -- this is where retrieval quality is decided.

Design note that matters more than it sounds: every function here works on **character
spans into the original document text**, never on substrings. That makes
`chunk.char_start / char_end` correct by construction, which is what lets M5's citation
check map a citation back to a highlight in the source PDF. Passing substrings around and
recomputing offsets later is the classic way to get an off-by-N bug that is invisible by eye
and silently ships.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from rag.config import ChunkConfig


@lru_cache(maxsize=1)
def _encoder():
    import tiktoken

    # Proxy for Claude's tokenizer -- close enough for sizing decisions, and it keeps
    # chunking offline/free. Exact counts for billing come from the API's usage field.
    return tiktoken.get_encoding("cl100k_base")


def token_len(text: str) -> int:
    return len(_encoder().encode(text, disallowed_special=()))


@dataclass
class Chunk:
    text: str
    source_doc: str
    page: int
    char_start: int          # offset into the ORIGINAL document text
    char_end: int
    kind: str = "prose"      # prose | table
    heading: str | None = None
    note: str | None = None  # doc-level fact the page omits; see doc_notes.json
    meta: dict = field(default_factory=dict)

    @property
    def id(self) -> str:
        return f"{self.source_doc}:{self.page}:{self.char_start}-{self.char_end}"

    @property
    def embed_text(self) -> str:
        """What actually gets embedded and shown to the model.

        `text` stays byte-exact against the source so char_start/char_end remain
        verifiable; context that is NOT in the source (the heading, a doc note) is
        layered on here instead. That keeps citation checking honest while still
        giving a context-free chunk something to match a query against.
        """
        parts = [p for p in (self.note, self.heading) if p]
        parts.append(self.text)
        return "\n\n".join(parts)

    def n_tokens(self) -> int:
        return token_len(self.text)


# --- span machinery ------------------------------------------------------------

Span = tuple[int, int]

# Coarse to fine. Each level is tried only when the level above leaves a piece oversized.
_SEPARATORS = ["\n\n", "\n", r"(?<=[.!?])\s+", " "]


def _split_on(text: str, span: Span, pattern: str) -> list[Span]:
    """Split one span at every match of `pattern`, keeping offsets absolute.
    Separator characters stay attached to the end of the preceding piece."""
    start, end = span
    out: list[Span] = []
    cursor = start
    for m in re.finditer(pattern, text[start:end]):
        cut = start + m.end()
        if cut > cursor:
            out.append((cursor, cut))
            cursor = cut
    if cursor < end:
        out.append((cursor, end))
    return out or [span]


def _atomize(text: str, span: Span, target: int, depth: int = 0) -> list[Span]:
    """Break a span into pieces that each fit `target` tokens, recursing through
    separators from coarse to fine. A piece that cannot be split further is emitted
    oversized rather than cut mid-token."""
    if token_len(text[span[0]:span[1]]) <= target:
        return [span]
    if depth >= len(_SEPARATORS):
        return _hard_split(text, span, target)

    pieces = _split_on(text, span, _SEPARATORS[depth])
    if len(pieces) == 1:
        return _atomize(text, span, target, depth + 1)

    out: list[Span] = []
    for p in pieces:
        out.extend(_atomize(text, p, target, depth + 1) if token_len(text[p[0]:p[1]]) > target else [p])
    return out


def _hard_split(text: str, span: Span, target: int) -> list[Span]:
    """Last resort: a single unbroken run longer than target (a URL, a long table row).
    Split on token boundaries so we never cut inside a character."""
    enc = _encoder()
    start, end = span
    ids = enc.encode(text[start:end], disallowed_special=())
    out: list[Span] = []
    cursor = start
    for i in range(0, len(ids), target):
        piece = enc.decode(ids[i:i + target])
        out.append((cursor, min(cursor + len(piece), end)))
        cursor += len(piece)
    return [(s, e) for s, e in out if e > s] or [span]


def _pack(text: str, atoms: list[Span], cfg: ChunkConfig) -> list[Span]:
    """Greedily pack atoms up to target_tokens, then apply backward overlap and
    forward-merge anything below min_tokens."""
    target = cfg.target_tokens
    groups: list[list[Span]] = []
    current: list[Span] = []
    current_tokens = 0

    for atom in atoms:
        n = token_len(text[atom[0]:atom[1]])
        if current and current_tokens + n > target:
            groups.append(current)
            current, current_tokens = [], 0
        current.append(atom)
        current_tokens += n
    if current:
        groups.append(current)

    # overlap: pull trailing atoms of the previous group onto the front of this one
    budget = int(target * cfg.overlap_pct)
    spans: list[Span] = []
    for i, g in enumerate(groups):
        s, e = g[0][0], g[-1][1]
        if i > 0 and budget > 0:
            spent = 0
            for atom in reversed(groups[i - 1]):
                n = token_len(text[atom[0]:atom[1]])
                if spent + n > budget:
                    break
                s = atom[0]
                spent += n
        spans.append((s, e))

    # merge undersized chunks forward (a 12-token orphan retrieves nothing useful)
    merged: list[Span] = []
    for s, e in spans:
        if merged and token_len(text[s:e]) < cfg.min_tokens:
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    return merged


# --- heading detection --------------------------------------------------------

_CAPS = r"[A-Z][A-Z0-9 \-&/,'()]"

_HEADING = re.compile(
    r"^(?:#{1,6}\s+\S.*"                            # markdown, any case
    rf"|{_CAPS}{{3,70}}"                            # ALL CAPS line
    # Multi-level number (3.1, 20.5, 1.2.3) -- any case. The sub-level is itself
    # strong evidence of a section number, so "3.1 Pre-Workout Nutrition" qualifies.
    r"|\d+\.\d+(?:\.\d+)*\s+\S.{0,70}"
    # A bare "N." heading must ALSO be ALL CAPS. Without that restriction every
    # numbered list item becomes a top-level heading -- "1. Carrots(grated) 100gm"
    # was splitting recipes into one chunk per ingredient and labelling the method
    # chunk with the name of an ingredient.
    rf"|\d+\.\s+{_CAPS}{{2,70}})$"
)


_MD_HEADING = re.compile(r"^(#{1,6})\s+\S")
_NUM_HEADING = re.compile(r"^(\d+(?:\.\d+)*)\.?\s")


def _heading_level(line: str, caps_level: int) -> int:
    """How significant a heading is: 1 = top-level section, higher = nested.

    Drives two things. Only the *most* significant level in a text hard-splits, so a
    recipe's `## Ingredients` / `## Procedure` stay in one chunk with the dish name.
    And the level builds the breadcrumb, so a nested chunk still says what it is under.
    """
    m = _MD_HEADING.match(line)
    if m:
        return len(m.group(1))
    m = _NUM_HEADING.match(line)
    if m:
        return m.group(1).count(".") + 1
    return caps_level  # bare ALL-CAPS line


def _headings(text: str) -> list[tuple[int, str, int]]:
    """(offset, heading_text, level) for each line that looks like a heading."""
    # A bare ALL-CAPS line is only treated as top-level when the text has no explicit
    # Markdown headings. In OCR'd documents `#` marks the real structure, and ALL-CAPS
    # lines there are usually running footers ("EKANSH TANEJA FITNESS") that must not
    # be allowed to hard-split a recipe in half.
    caps_level = 1 if not _MD_HEADING.search(text) else 2
    out = []
    for m in re.finditer(r"^.*$", text, re.MULTILINE):
        line = m.group().strip()
        if line and _HEADING.match(line) and len(line.split()) <= 12:
            out.append((m.start(), line.lstrip("# ").strip(),
                        _heading_level(line, caps_level)))
    return out


def _breadcrumbs(headings: list[tuple[int, str, int]]) -> list[tuple[int, str, int]]:
    """(offset, 'Parent > Child', level) -- the chain a reader needs to place a chunk.

    Without this, the chunk under `## Procedure` is labelled just "Procedure" and a
    retrieved cooking method belongs to no dish.
    """
    out, stack = [], []  # stack of (level, text)
    for pos, h, lvl in headings:
        while stack and stack[-1][0] >= lvl:
            stack.pop()
        stack.append((lvl, h))
        out.append((pos, " > ".join(t for _, t in stack), lvl))
    return out


def _heading_for(offset: int, crumbs: list[tuple[int, str, int]]) -> str | None:
    best = None
    for pos, h, _lvl in crumbs:
        if pos <= offset:
            best = h
        else:
            break
    return best


# --- public API ---------------------------------------------------------------

def chunk_prose(
    text: str, *, source_doc: str, page: int, cfg: ChunkConfig, base_offset: int = 0,
    crumbs: list[tuple[int, str, int]] | None = None,
    hard_offsets: set[int] | None = None,
) -> list[Chunk]:
    """Split prose. `base_offset` is added to every span so a page's chunks carry
    offsets into the whole-document text, not the page's slice.

    `crumbs` are document-level heading breadcrumbs at ABSOLUTE offsets. Passing them
    lets a chunk inherit a heading that appeared on an earlier page or before a table,
    which local detection cannot see.
    """
    if not text.strip():
        return []
    if crumbs is None:
        local = _headings(text) if cfg.heading_prefix else []
        crumbs = _breadcrumbs(local)
        abs_shift = 0
        top = min((lvl for _, _, lvl in local), default=None)
        hard_abs = {pos for pos, _, lvl in local if lvl == top}
    else:
        abs_shift = base_offset  # crumbs are absolute; local offsets are not
        # Taken from the document level rather than recomputed here. A span's own
        # heading levels can disagree with the document's -- a span with no Markdown
        # heading would promote a running ALL-CAPS footer to top level and split on it.
        hard_abs = hard_offsets or set()

    # TOP-LEVEL headings are HARD split points: a chunk never spans two sections.
    # Without this, a chunk starting just before a heading swallows text from the next
    # section while being labelled with the previous one.
    #
    # Only the most significant level splits, though. Making *every* heading a hard
    # split cut recipes apart -- `## Procedure` began a new chunk that no longer knew
    # which dish it belonged to. Deeper headings stay soft: `_atomize` already breaks
    # on the blank line before them, so `_pack` can keep a whole recipe together when
    # it fits inside the token target.
    bounds = sorted({0, *(q for p in hard_abs
                          if 0 < (q := p - abs_shift) < len(text))}) + [len(text)]

    out: list[Chunk] = []
    for lo, hi in zip(bounds, bounds[1:]):
        if not text[lo:hi].strip():
            continue
        atoms = _atomize(text, (lo, hi), cfg.target_tokens)
        for s, e in _pack(text, atoms, cfg):
            raw = text[s:e]
            body = raw.strip()
            if not body:
                continue
            # account for stripping so offsets stay exact
            lead = len(raw) - len(raw.lstrip())
            # Resolved at THIS chunk's start, not the section's. A chunk that begins
            # after a sub-heading must carry that sub-heading, or the second half of a
            # section is labelled with the first half's name.
            heading = _heading_for(abs_shift + s + lead, crumbs)
            out.append(
                Chunk(
                    text=body,
                    source_doc=source_doc,
                    page=page,
                    char_start=base_offset + s + lead,
                    char_end=base_offset + s + lead + len(body),
                    kind="prose",
                    heading=heading,
                )
            )
    return out


def chunk_table(
    table_md: str, *, source_doc: str, page: int, cfg: ChunkConfig,
    heading: str | None = None, base_offset: int = 0, n_header_rows: int = 1,
) -> list[Chunk]:
    """A table is ONE chunk and is never split by the prose splitter.

    This is the whole reason the table path exists. A naive splitter turns a macro table
    into `Chicken breast | 31 | 3.6 |` with no header row, and the bot then reports 31g
    of fat. Oversized tables split by row with the header repeated on every piece.
    """
    lines = table_md.split("\n")
    header, rows = lines[:n_header_rows], lines[n_header_rows:]

    def _mk(body: str, idx: int, total: int) -> Chunk:
        return Chunk(
            text=body,
            source_doc=source_doc,
            page=page,
            # A split table's pieces aren't contiguous (the header is repeated), so the
            # span points at the whole table. Citations land on the table, not a row.
            char_start=base_offset,
            char_end=base_offset + len(table_md),
            kind="table",
            heading=heading,
            meta={"table_part": idx, "table_parts": total, "rows": body.count("\n")},
        )

    if len(rows) <= cfg.table_max_rows:
        return [_mk(table_md, 0, 1)]

    parts = [rows[i:i + cfg.table_max_rows] for i in range(0, len(rows), cfg.table_max_rows)]
    return [_mk("\n".join(header + p), i, len(parts)) for i, p in enumerate(parts)]


# --- document driver ----------------------------------------------------------

_TABLE_LINE = re.compile(r"^\s*\|.*\|\s*$")


def _split_table_blocks(text: str) -> list[tuple[str, int, int]]:
    """Partition text into ("prose"|"table", start, end) spans.

    A table is a run of 2+ consecutive pipe-delimited lines. Both extraction paths
    emit Markdown tables, so this is the single place tables get recognised,
    regardless of whether the page was read natively or transcribed by OCR.
    """
    lines = text.split("\n")
    spans, cursor, run = [], 0, []
    starts = []
    for ln in lines:
        starts.append(cursor)
        cursor += len(ln) + 1

    def flush(kind, i0, i1):
        if i0 >= i1:
            return
        s = starts[i0]
        e = starts[i1 - 1] + len(lines[i1 - 1])
        if text[s:e].strip():
            spans.append((kind, s, e))

    i = 0
    while i < len(lines):
        if _TABLE_LINE.match(lines[i]):
            j = i
            while j < len(lines) and _TABLE_LINE.match(lines[j]):
                j += 1
            if j - i >= 2:
                flush("table", i, j)
                i = j
                continue
        j = i
        while j < len(lines) and not (
            _TABLE_LINE.match(lines[j])
            and j + 1 < len(lines)
            and _TABLE_LINE.match(lines[j + 1])
        ):
            j += 1
        flush("prose", i, j)
        i = j
    return spans


def _page_for(offset: int, page_offsets: list[dict]) -> int:
    """Map a full_text offset back to its page number.

    Pages are joined with a separator, so there are small gaps between one page's end
    and the next page's start. An offset landing in a gap used to fall through to the
    LAST page of the document -- every chunk in "Fix Your Sleep" was reported as p18,
    which would have sent every citation to the wrong page. Fall back to the nearest
    preceding page instead.
    """
    best = 0
    for po in page_offsets:
        if po["start"] <= offset < po["end"]:
            return po["page"]
        if po["start"] <= offset:
            best = po["page"]
        else:
            break
    return best or (page_offsets[0]["page"] if page_offsets else 0)


def _merge_small(chunks: list[Chunk], text: str, cfg: ChunkConfig,
                 hard_offsets: set[int] | None = None) -> list[Chunk]:
    """Merge undersized adjacent PROSE chunks, across heading and table boundaries.

    Needed because headings are hard split points and tables partition the text, so a
    heading whose body landed in an adjacent span is left stranded as its own chunk.
    Measured on this corpus before the pass: median chunk 15 tokens against a 512
    target, with 75% under 53 -- an OCR'd recipe page that should be one chunk was
    being cut into ten.

    Merges by re-slicing text[prev.char_start : cur.char_end], so the merged chunk
    stays byte-exact against the source and the offset invariant survives. Tables are
    never merged: one table is one retrievable unit.
    """
    for _ in range(6):                      # iterate; one pass under-merges
        out: list[Chunk] = []
        changed = False
        for c in chunks:
            prev = out[-1] if out else None
            if (prev is not None
                    and prev.kind == "prose" and c.kind == "prose"
                    and prev.source_doc == c.source_doc
                    and prev.char_end <= c.char_start
                    # Never glue two top-level sections together. Without this the
                    # tail of one recipe absorbed the next whole recipe, and the
                    # merged chunk kept the FIRST recipe's name -- so a search for
                    # "gajar ka halwa" found a chunk labelled "guava ice cream".
                    and not any(prev.char_start < b < c.char_end
                                for b in (hard_offsets or ()))
                    and (prev.n_tokens() < cfg.min_tokens or c.n_tokens() < cfg.min_tokens)
                    and token_len(text[prev.char_start:c.char_end]) <= cfg.target_tokens):
                body = text[prev.char_start:c.char_end]
                out[-1] = Chunk(
                    text=body, source_doc=prev.source_doc, page=prev.page,
                    char_start=prev.char_start, char_end=c.char_end, kind="prose",
                    heading=prev.heading or c.heading, note=prev.note,
                    meta={**c.meta, **prev.meta},
                )
                changed = True
            else:
                out.append(c)
        chunks = out
        if not changed:
            break
    return chunks


def _is_empty_shell(c: Chunk) -> bool:
    """A chunk that is pure scaffolding with no content of its own.

    Two shapes, both found in the M1 review:

    * A prose chunk that is nothing but heading lines -- "# INDEX / ## APPETIZERS /
      ### BEVERAGES", or a section heading whose body landed in the adjacent table
      span. It answers nothing, and the content it names is chunked separately and
      now carries the heading as a breadcrumb anyway, so the heading is not lost.
    * A table with a header and no data -- "| LECTURE 45 |  |  |", a page title that
      pdfplumber boxed as a table.

    Both would otherwise occupy a retrieval slot while carrying no answer.
    """
    if c.kind == "table":
        rows = [ln for ln in c.text.split("\n") if ln.strip().startswith("|")]
        # row 0 is the label row, row 1 the |---| separator; the rest is data
        has_data = any(cell.strip() for ln in rows[2:] for cell in ln.split("|"))
        if has_data:
            return False
        # No data rows. That is only scaffolding when the header is a short label
        # ("| LECTURE 45 |  |  |"). A header-only table can also be a whole page of
        # prose that pdfplumber boxed into one cell -- dropping those silently deleted
        # eleven of the eighteen pages of the sleep guide.
        label = " ".join(cell.strip() for ln in rows[:1] for cell in ln.split("|"))
        return len(label.strip()) < 60
    lines = [ln.strip() for ln in c.text.split("\n") if ln.strip()]
    return bool(lines) and all(_HEADING.match(ln) for ln in lines)


def chunk_document(doc: dict, cfg: ChunkConfig) -> list[Chunk]:
    """Extracted-document record -> chunks. Offsets are into doc["full_text"]."""
    text = doc["full_text"]
    if not text.strip():
        return []
    note = doc.get("chunk_note") or None
    src = doc["source_doc"]
    offs = doc.get("page_offsets", [])

    # Headings are found ONCE over the whole document, so a table or a continuation
    # page inherits the heading that introduced it even though that heading is not in
    # its own span. Tables previously got heading=None, which is why a meal's macro
    # totals arrived as numbers belonging to no meal.
    heads = _headings(text) if cfg.heading_prefix else []
    crumbs = _breadcrumbs(heads)
    top = min((lvl for _, _, lvl in heads), default=None)
    hard_offsets = {pos for pos, _, lvl in heads if lvl == top}

    out: list[Chunk] = []
    for kind, s, e in _split_table_blocks(text):
        page = _page_for(s, offs)
        if kind == "table":
            # n_header_rows=2 because a Markdown table's header is its label row plus
            # the |---| separator; splitting after row 1 would strand the separator.
            out.extend(chunk_table(
                text[s:e], source_doc=src, page=page, cfg=cfg,
                heading=_heading_for(s, crumbs), base_offset=s, n_header_rows=2))
        else:
            out.extend(chunk_prose(
                text[s:e], source_doc=src, page=page, cfg=cfg, base_offset=s,
                crumbs=crumbs, hard_offsets=hard_offsets))

    out = _merge_small(out, text, cfg, hard_offsets)
    # drop anything still too small to carry meaning on its own (a lone page number,
    # a stray caption) -- it would only waste a retrieval slot
    out = [c for c in out if c.n_tokens() >= 12 or c.kind == "table"]
    out = [c for c in out if not _is_empty_shell(c)]

    for c in out:
        # Resolved per chunk, not per span. A prose span can cover several pages, and
        # every chunk in it was inheriting the page the SPAN started on.
        c.page = _page_for(c.char_start, offs)
        c.note = note
        c.meta.setdefault("doc_id", doc["doc_id"])
        c.meta.setdefault("topic", doc.get("topic", "general"))
        c.meta.setdefault("via", next(
            (po["via"] for po in offs if po["start"] <= c.char_start < po["end"]), "text"))
    return out
