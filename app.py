"""The chat UI.

Two jobs, and the second one is the reason this milestone comes before the programmatic
checks. The first job is obvious: a box to type into. The second is to make M7 -- a week
of real use, logging every bad answer -- something you will actually do rather than
something you intend to do.

So four things sit alongside the chat:

  THE RETRIEVAL INSPECTOR. Under every answer, the five passages that produced it, with
  their similarity scores, and a tick on the ones the answer actually cited. When an
  answer is wrong this tells you WHICH LAYER broke, in one glance:
      5 passages from 5 documents  -> retrieval found no home. Fix chunking or search.
      5 passages from 1 document, nothing cited -> retrieval was fine. Fix the prompt.
  Reading five chunks yourself to work that out, dozens of times a week, is the friction
  that stops people from doing M7 properly.

  THE SCATTER LINE. The same number the model is told (rag/retrieve.py explains why it is
  context and not a gate). Showing it here means you see exactly what the model saw.

  LOG THIS ANSWER. One click appends the question, the answer and your note to
  notes/failures.md. That file is the raw material for the M8 rubric, where every real
  failure should map to a grading criterion that would have caught it. A log that needs a
  context switch to write to does not get written to.

  THE DAILY COUNTER AND ITS HISTORY. How many questions you asked today, how many on each
  earlier day, and under which category. M7's stopping rule is saturation -- stop when
  five consecutive new questions teach you nothing new -- and you cannot apply a rule
  about consecutive questions without a count. The category breakdown answers the harder
  question: which of the eval's eleven categories has real use never once touched?
  Those are the cases that are still imagination. See notes/usage.json.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import streamlit as st
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rag.config import DEFAULT, ROOT
from rag.generate import generate
from rag.retrieve import Retriever

load_dotenv()

FAILURES = ROOT / "notes" / "failures.md"
USAGE = ROOT / "notes" / "usage.json"
GOLDEN = ROOT / "eval" / "golden.jsonl"
INDEX_NAME = "chunks_t512_o10"

st.set_page_config(page_title="Diet & Training RAG", page_icon="🍲", layout="wide")


@st.cache_resource(show_spinner="Loading the index...")
def get_retriever(name: str) -> Retriever:
    """Cached so the 1,381 vectors load once per server, not once per question."""
    return Retriever.load(name)


# ------------------------------------------------- M7's daily counter and its history

# THE COUNTER IS DERIVED, NEVER STORED, and that is the whole design.
#
# The obvious build is a number on disk plus a nightly reset. It breaks quietly: this app
# is not running at midnight, so the reset fires whenever you next open it -- and if you
# skip Wednesday, Tuesday's count is still sitting there waiting to be called Thursday's.
# You would be reading a number that is wrong in a way nothing in the UI can show you.
#
# So nothing is reset. Every question is written down with the day it was asked, and
# "today" is a filter over that list. There is no refresh step, which means there is no
# refresh step that can fail. The history comes free: it is the same file, un-filtered.

UNTAGGED = "untagged"
NEW_KIND = "other -- a kind the golden set does not have"


@st.cache_data(show_spinner=False)
def categories() -> list[str]:
    """The category list, read from the GOLDEN SET rather than hardcoded here.

    The reason to tag real questions at all is to find out which of the eval's categories
    real use never touches -- contradictory_request has 3 cases, and whether that is a gap
    depends on whether you ever actually ask one. A second list maintained here would
    drift, and then the counter would measure the distance between two taxonomies instead
    of the thing you wanted to know.
    """
    return sorted({json.loads(l)["tags"][0] for l in open(GOLDEN) if l.strip()})


def load_usage() -> dict[str, list[dict]]:
    """{"2026-11-26": [{...}, ...], ...}. Missing file means no questions yet, not an error."""
    if USAGE.exists():
        return json.loads(USAGE.read_text())
    return {}


def save_usage(usage: dict) -> None:
    USAGE.parent.mkdir(parents=True, exist_ok=True)
    USAGE.write_text(json.dumps(usage, indent=2, ensure_ascii=False) + "\n")


def record_question(turn: dict) -> None:
    """Write one question into today's list. Called once, on the ask."""
    answer = turn["answer"]
    ret = answer.retrieval
    usage = load_usage()
    usage.setdefault(datetime.now().strftime("%Y-%m-%d"), []).append({
        "id": turn["id"],
        "time": datetime.now().strftime("%H:%M"),
        "question": turn["question"],
        "category": UNTAGGED,
        "logged_failure": False,
        # The answer itself, because the chat pane does NOT survive a refresh: Streamlit
        # keeps turns in st.session_state, which is in-memory and per browser session.
        # Before this field existed, refreshing lost every answer you had not explicitly
        # logged as a failure. Now the file is the transcript and the pane is just a view.
        "answer": answer.text,
        # Enough of the answer's shape to spot a pattern later without re-running anything.
        "answer_chars": len(answer.text),
        "citations": len(answer.citations),
        "scatter": ret.scatter,
        "top_score": round(ret.top_score, 3),
        "cost_usd": round(answer.cost_usd, 5),
        # The same stamp failures.md carries, for the same reason: a day's questions are
        # only comparable with another day's if both days ran the same bot.
        "k": turn["k"], "effort": turn["effort"], "fingerprint": turn["fingerprint"],
    })
    save_usage(usage)


def amend_question(qid: str, **fields) -> None:
    """Change a recorded question in place -- its category, or its failure flag."""
    usage = load_usage()
    for day in usage.values():
        for row in day:
            if row.get("id") == qid:
                row.update(fields)
                save_usage(usage)
                return


def render_usage() -> None:
    """Today's count, the per-day history, and the categories real use has never touched."""
    usage = load_usage()
    today = datetime.now().strftime("%Y-%m-%d")
    rows_today = usage.get(today, [])
    total = sum(len(v) for v in usage.values())

    head = (f"Usage — {len(rows_today)} today, {total} over {len(usage)} day"
            f"{'s' if len(usage) != 1 else ''}")
    with st.expander(head):
        if not total:
            st.caption("No questions recorded yet. Ask one.")
            return

        if rows_today:
            st.markdown("**Today, by category**")
            counts = Counter(r.get("category", UNTAGGED) for r in rows_today)
            st.write("  ·  ".join(f"`{c}` {n}" for c, n in counts.most_common()))
            if counts.get(UNTAGGED):
                st.caption(f"{counts[UNTAGGED]} still untagged — tag them under each "
                           f"answer, or the history cannot tell you what you asked about.")

        st.markdown("**Per day**")
        st.dataframe(
            [{"date": d,
              "questions": len(rows),
              "failures logged": sum(1 for r in rows if r.get("logged_failure")),
              "untagged": sum(1 for r in rows
                              if r.get("category", UNTAGGED) == UNTAGGED),
              # `or 0`, not a default: a backfilled row stores cost_usd as null because
              # the failure log never recorded it, and None is not 0.
              "cost": f"${sum(r.get('cost_usd') or 0 for r in rows):.3f}",
              "categories": ", ".join(
                  f"{c}×{n}" for c, n in
                  Counter(r.get("category", UNTAGGED) for r in rows
                          if r.get("category", UNTAGGED) != UNTAGGED).most_common())
                  or "—"}
             for d, rows in sorted(usage.items(), reverse=True)],
            hide_index=True, use_container_width=True)

        # Tagging from HERE, not only under a live answer, because the questions most in
        # need of a tag are the ones whose turn is gone -- a refresh, a restart, or a row
        # recovered from failures.md. A picker that only works on the current session can
        # only tag what was never at risk.
        untagged = [(d, r) for d in sorted(usage, reverse=True)
                    for r in usage[d] if r.get("category", UNTAGGED) == UNTAGGED]
        if untagged:
            st.markdown(f"**Untagged ({len(untagged)})**")
            for d, r in untagged[:25]:
                c1, c2 = st.columns([3, 2])
                c1.caption(f"{d} {r.get('time','')} — {r['question'][:70]}")
                opts = [UNTAGGED, *categories(), NEW_KIND]
                pick = c2.selectbox("Category", opts, key=f"ucat_{r['id']}",
                                    label_visibility="collapsed")
                if pick != UNTAGGED:
                    amend_question(r["id"], category=pick)
                    st.rerun()

        # The actionable half. A category with no real question behind it is a category
        # whose eval cases came from imagination, which is what M7 exists to fix.
        asked = {r.get("category") for day in usage.values() for r in day}
        never = [c for c in categories() if c not in asked]
        if never:
            st.markdown("**Never asked in real use**")
            st.write("  ·  ".join(f"`{c}`" for c in never))
            st.caption("These are the eval categories your own questions have not reached. "
                       "Each one is either a gap in the case set or a sign the category "
                       "does not matter in practice -- and you cannot tell which from here.")


def render_category_picker(turn: dict, key: str) -> None:
    """Tag the question AFTER reading the answer, because that is when you know.

    Several of these categories -- unanswerable, false_premise, vague_underspecified --
    are things you discover from the reply, not things you knew when you typed.
    """
    opts = [UNTAGGED, *categories(), NEW_KIND]
    cur = turn.get("category", UNTAGGED)
    pick = st.selectbox("Category", opts, key=f"cat_{key}",
                        index=opts.index(cur) if cur in opts else 0,
                        label_visibility="collapsed")
    if pick != cur:
        turn["category"] = pick
        amend_question(turn["id"], category=pick)
        st.rerun()


# --------------------------------------------------------------------------- sidebar

with st.sidebar:
    st.subheader("Settings")
    k = st.slider("Passages retrieved (k)", 1, 10, DEFAULT.retrieve.k,
                  help="More passages lift recall by construction, and add distractors. "
                       "That trade is what the M9 k-sweep has to resolve -- this slider "
                       "lets you feel it before measuring it.")
    effort = st.selectbox("Effort", ["low", "medium", "high", "xhigh"],
                          index=["low", "medium", "high", "xhigh"].index(DEFAULT.generate.effort),
                          help="How hard the model thinks. Recorded in eval runs so two "
                               "results are only compared at the same setting.")
    if k != DEFAULT.retrieve.k or effort != DEFAULT.generate.effort:
        st.warning(f"Off the M7 baseline (k={DEFAULT.retrieve.k}, "
                   f"effort={DEFAULT.generate.effort}). Answers logged now are marked as "
                   f"a different bot.", icon="⚠️")

    st.divider()
    st.metric("Questions today",
              len(load_usage().get(datetime.now().strftime("%Y-%m-%d"), [])))
    st.caption(f"Index: `{INDEX_NAME}`")
    st.caption(f"Model: `{DEFAULT.generate.model}`")
    if st.session_state.get("spend"):
        st.metric("Spend this session", f"${st.session_state['spend']:.3f}")
    if st.button("Clear conversation"):
        st.session_state["turns"] = []
        st.rerun()

cfg = DEFAULT.variant(
    retrieve=replace(DEFAULT.retrieve, k=k),
    generate=replace(DEFAULT.generate, effort=effort),
)

with st.sidebar:
    st.caption(f"Config: `{cfg.fingerprint()}`")
    if cfg.fingerprint() != DEFAULT.fingerprint():
        st.caption("(differs from the baseline because of the sliders above)")

# --------------------------------------------------------------------------- state

st.session_state.setdefault("turns", [])   # list of {question, answer}
st.session_state.setdefault("spend", 0.0)


def render_inspector(answer, key: str) -> None:
    """The panel that says which layer broke."""
    ret = answer.retrieval
    cited = {c.document_index for c in answer.citations}

    flag = "scattered" if ret.scatter >= 4 else ("focused" if ret.scatter <= 2 else "mixed")
    cols = st.columns(4)
    cols[0].metric("Top score", f"{ret.top_score:.3f}")
    cols[1].metric("Documents", f"{ret.scatter} of {len(ret.passages)}", help=flag)
    cols[2].metric("Passages cited", f"{len(cited)} of {len(ret.passages)}")
    cols[3].metric("Cost", f"${answer.cost_usd:.4f}")

    st.caption(f"Told to the model: _{ret.describe()}_")

    for p in ret.passages:
        mark = "✅" if (p.rank - 1) in cited else "⬜"
        head = f"{mark}  **{p.rank}.**  `{p.score:.3f}`  {p.label}"
        if p.chunk.get("heading"):
            head += f"  ·  _{p.chunk['heading']}_"
        if p.chunk.get("kind") == "table":
            head += "  ·  `table`"
        with st.expander(head):
            st.text(p.text[:2500])

    if answer.citations:
        st.markdown("**What the answer cited**")
        for c in answer.citations:
            st.markdown(f"- `[{c.document_index + 1}]` {c.document_title} — "
                        f"“{c.cited_text.strip()[:220]}”")


def build_log_entry(turn: dict, note: str) -> str:
    """The failures.md entry for one answer. Pure, so it can be tested without Streamlit.

    The config knobs come from the TURN, never from the live sidebar: by the time you log
    a Wednesday answer the slider may have moved, and an entry that records the current
    knobs rather than the ones that produced the answer is worse than one that records
    none -- it looks authoritative and is wrong.

    .get() with fallbacks, because turns from a session started before the config stamp
    landed have no knobs recorded, and "unrecorded" must not silently read as "default".
    """
    ret = turn["answer"].retrieval
    t_k = turn.get("k", "?")
    t_eff = turn.get("effort", "?")
    drift = (t_k != DEFAULT.retrieve.k or t_eff != DEFAULT.generate.effort)
    return (
        f"\n---\n\n## {datetime.now():%Y-%m-%d %H:%M} — {turn['question']}\n\n"
        f"**What is wrong:** {note.strip()}\n\n"
        f"**Config:** k={t_k}, effort={t_eff}, "
        f"fingerprint `{turn.get('fingerprint', 'unrecorded')}`"
        + ("  ⚠️ **NOT the frozen M7 baseline** — this entry describes a different bot "
           "from the rest of the log.\n\n" if drift else "\n\n")
        + f"**Retrieval:** top-1 {ret.top_score:.3f}, "
        f"{len(ret.passages)} passages from {ret.scatter} documents "
        f"({', '.join(Path(d).name for d in ret.documents)}); "
        f"the answer cited {len(turn['answer'].cited_documents)} of them.\n\n"
        f"**Answer given:**\n\n> "
        + turn["answer"].text.replace("\n", "\n> ") + "\n"
    )


def render_logger(turn: dict, key: str) -> None:
    """M7's logging, one click away from the answer it is about."""
    with st.popover("Log this answer", use_container_width=False):
        note = st.text_area("What is wrong with it?", key=f"note_{key}",
                            placeholder="Wrong number · refused when it shouldn't have · "
                                        "vague · cited the wrong passage · oddly confident")
        if st.button("Append to notes/failures.md", key=f"save_{key}", type="primary"):
            if not note.strip():
                st.warning("Write what is wrong first -- an entry with no diagnosis is "
                           "not usable material for the M8 rubric.")
            else:
                with open(FAILURES, "a") as fh:
                    fh.write(build_log_entry(turn, note))
                amend_question(turn["id"], logged_failure=True)
                st.success(f"Logged to {FAILURES.relative_to(ROOT)}")


# --------------------------------------------------------------------------- the chat

st.title("Diet & Training assistant")
st.caption("Answers come only from the document library. It will say so when they do not "
           "cover your question — that is working as intended, not a failure.")

render_usage()

for i, turn in enumerate(st.session_state["turns"]):
    with st.chat_message("user"):
        st.write(turn["question"])
    with st.chat_message("assistant"):
        st.markdown(turn["answer"].text)
        with st.expander(f"Retrieval details — {turn['answer'].retrieval.scatter} "
                         f"document(s), top score "
                         f"{turn['answer'].retrieval.top_score:.3f}"):
            render_inspector(turn["answer"], key=str(i))
        left, right = st.columns([1, 3])
        with left:
            render_category_picker(turn, key=str(i))
        with right:
            render_logger(turn, key=str(i))

if question := st.chat_input("Ask about diet, training or weight management"):
    with st.chat_message("user"):
        st.write(question)

    with st.chat_message("assistant"):
        retriever = get_retriever(INDEX_NAME)
        with st.spinner("Searching the library..."):
            retrieval = retriever.retrieve(question, k=k)

        placeholder = st.empty()
        buf: list[str] = []

        def on_text(delta: str) -> None:
            buf.append(delta)
            placeholder.markdown("".join(buf) + "▌")

        try:
            answer = generate(retrieval, cfg=cfg, on_text=on_text)
        except Exception as exc:                      # noqa: BLE001
            placeholder.empty()
            st.error(f"The answer call failed: {exc}")
            st.stop()

        placeholder.markdown(answer.text)

    st.session_state["spend"] += answer.cost_usd
    # The config is stamped HERE, not read in render_logger, because the sidebar is live:
    # by the time you log a Wednesday answer the slider may have moved. A log entry that
    # records the CURRENT knobs rather than the ones that produced the answer is worse
    # than one that records none, because it looks authoritative and is wrong.
    turn = {
        "id": uuid4().hex[:12],
        "question": question, "answer": answer, "category": UNTAGGED,
        "k": k, "effort": effort, "fingerprint": cfg.fingerprint(),
    }
    st.session_state["turns"].append(turn)
    record_question(turn)
    st.rerun()
