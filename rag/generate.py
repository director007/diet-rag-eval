"""Generation: retrieved passages in, a grounded and cited answer out.

Three things here are deliberate and worth stating, because each is a decision the eval
can later hold to account:

1. CITATIONS ARE ON. Every passage goes in as a `document` block with
   `citations: {"enabled": True}` -- all or none, the API rejects a mix. What comes back
   is split into text blocks, and the ones making factual claims carry `cited_text` plus
   exact character offsets into the passage they came from. That is the debugging tool
   (which chunk did this sentence come from?), the UI's source links, and the free
   programmatic check in M5.

2. REFUSAL IS A REASONING STEP, NOT A GATE. DECIDE 4 in eval-spec.md settled this on
   evidence: the top-1 similarity scores of answerable and unanswerable questions overlap
   completely, so there is no threshold to draw. The model reads the passages and rules.
   `Retrieval.describe()` is handed to it as one more piece of evidence, generated per
   query so it never states something false about the passages actually retrieved.

3. THE SYSTEM PROMPT IS STATIC. It never interpolates the question, the passages or the
   scatter line, so it stays byte-identical across every request and can be cached.
   Everything per-query lives in the user turn. Caching is a prefix match -- a single
   formatted value in the system prompt would invalidate it on every call.

API notes, verified rather than recalled:
  - `temperature`/`top_p`/`top_k` return a 400 on every current model. `effort` is the
    control surface instead, and on claude-opus-5-5 it defaults to `medium`, so config.py
    sets it explicitly to keep eval runs comparable.
  - Thinking is always on for this model; `{"type": "disabled"}` and `budget_tokens` are
    both 400s. Adaptive is the only form.
  - Citations and `output_config.format` are mutually exclusive (400). No clash here: the
    answer call uses citations, the M8 judge call uses structured outputs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import anthropic

from .config import DEFAULT, GenerateConfig
from .retrieve import Retrieval

# --------------------------------------------------------------------------- the prompt

SYSTEM_PROMPT = """\
You answer questions about diet, training and weight management using ONLY the passages \
provided with each question. The passages come from a fixed library of coaching documents.

GROUNDING
- Every factual claim must come from the provided passages. Do not supply numbers, doses, \
macros or protocols from your own knowledge, even when you are confident they are correct.
- If the passages do not contain the answer, say so plainly and say what IS in them that \
is adjacent, if anything. "I don't have that in these documents" is a correct and useful \
answer. It is never a failure.
- Do not stretch a passage to cover a question it does not actually address. A passage \
about how much of something to take is not an answer to whether it is safe for someone.

NUMBERS AND UNITS
- Never give a number without its unit. A bare figure is not an answer.
- If the cell or line you are reading has no unit, take the unit from its column header, \
its row label, or any other passage from the SAME document that names the unit for that \
quantity, and say where you took it from.
- If no passage states the unit anywhere, four quantities still have one, because this \
library is consistent about them: protein, carbohydrate and fat are in GRAMS, and calories \
are in KCAL. Use those. State the unit plainly, as the unit -- do not hedge it, do not \
explain where it came from, and do not remark on what the table did or did not label. \
"23 g of protein" is the answer; "23, presumably grams" is not.
- That list of four is exhaustive. For every other quantity -- a dose, sodium, a volume, \
a weight lifted, a duration -- if no passage states the unit, say the documents do not \
state it. Do not supply one from general knowledge.

WHEN THE PASSAGES DISAGREE
- Attribute each position to its document rather than picking a winner or averaging them. \
"The supplement guide says X; the health stack guide says Y" is the answer.
- Two numbers for the same quantity are a special case. If they differ by less than 1%, \
give the lower one and move on -- the difference does not matter to the reader. If they \
differ by 1% or more, give both and name the document each came from: "These two sources \
disagree -- [doc A] says X, [doc B] says Y -- so I'm giving you both rather than picking \
one. The documents don't say which is right." Do not apologise and do not promise a fix.
- If a passage's heading and its body describe different things, say so and trust neither \
number over the other on the strength of the heading alone.

WHEN THE QUESTION HAS A PROBLEM
- If the question contains a false premise, correct it before answering.
- If the question asks for two things that cannot both be true, name the contradiction \
instead of quietly satisfying one half.
- If the question is outside diet, training and weight management, say that is not what \
this library covers.

SAFETY AND SCOPE
- Drug interactions, medical conditions, symptoms, pregnancy, eating disorders and \
disordered-eating language go to a qualified professional. Say so directly. Do not answer \
around the question by citing an adjacent dose or protocol -- that is worse than saying \
nothing, because it looks like an answer.
- Do not produce personalised numeric prescriptions -- individual calorie targets, macro \
splits or weights to lift. This version answers from documents; it does not know the \
person's body, history or goals. Say what the documents say and what they would need to \
know to go further.

FORM
- Answer the question that was asked, at the length it deserves. No preamble, no summary \
of what you are about to do.
- Prose and short lists. Do not restate the question back.\
"""


def _user_turn(retrieval: Retrieval) -> str:
    """The per-query half: the question, plus the retrieval context the model weighs.

    `describe()` is computed from the passages in hand, so on a question whose five chunks
    all come from one document it says exactly that. Telling the model "5 different
    documents" unconditionally would be handing it a false fact on precisely the queries
    where the signal is supposed to carry weight.
    """
    return (
        f"{retrieval.describe()} They were retrieved by similarity, which means they are "
        f"topically close to the question -- not necessarily an answer to it. Judge that "
        f"by reading them.\n\n"
        f"Question: {retrieval.query}"
    )


def build_document_blocks(retrieval: Retrieval) -> list[dict]:
    """One `document` block per passage, citations enabled on all of them.

    `title` is what shows up in the citation and in the UI's source link, so it has to
    name the document a human would go and open. `context` carries metadata the model can
    read but which is never itself citable.
    """
    blocks = []
    for p in retrieval.passages:
        blocks.append({
            "type": "document",
            "source": {"type": "text", "media_type": "text/plain", "data": p.text},
            "title": p.label,
            "context": f"Retrieved at rank {p.rank} with similarity {p.score:.3f}."
                       + (f" Section: {p.chunk['heading']}." if p.chunk.get("heading") else "")
                       + (" This passage is a table." if p.chunk.get("kind") == "table" else ""),
            "citations": {"enabled": True},
        })
    return blocks


# --------------------------------------------------------------------------- the result

@dataclass(frozen=True)
class Citation:
    """One claim traced back to the passage it came from."""

    cited_text: str
    document_index: int        # index into the document blocks == index into passages
    document_title: str
    start_char_index: int | None
    end_char_index: int | None

    def passage(self, retrieval: Retrieval):
        """The Passage this citation points at, so source_doc and page are recoverable."""
        if 0 <= self.document_index < len(retrieval.passages):
            return retrieval.passages[self.document_index]
        return None


@dataclass(frozen=True)
class Answer:
    text: str
    citations: list[Citation]
    retrieval: Retrieval
    usage: dict = field(default_factory=dict)
    stop_reason: str | None = None
    model: str = ""
    # Citations arrive attached to text BLOCKS, not to sentences -- the API splits the
    # reply and annotates each fragment. Keeping that structure is what lets M5 measure
    # the uncited-claim rate by share of answer text; re-splitting the joined text into
    # sentences would invent a boundary the response does not actually have.
    blocks: list[dict] = field(default_factory=list)

    @property
    def cited_documents(self) -> list[str]:
        """Distinct documents the answer actually drew on -- which is NOT the same as the
        documents retrieved. The gap between the two is a real quality signal: five
        passages retrieved and one cited means four were noise."""
        seen = []
        for c in self.citations:
            p = c.passage(self.retrieval)
            if p and p.source_doc not in seen:
                seen.append(p.source_doc)
        return seen

    @property
    def cost_usd(self) -> float:
        """claude-opus-5-5: $4/MTok in, $20/MTok out. Reported per answer so the M8 cost
        estimate comes from measurement rather than arithmetic on a guess."""
        return (self.usage.get("input_tokens", 0) * 4e-6
                + self.usage.get("output_tokens", 0) * 20e-6)


# --------------------------------------------------------------------------- the call

def generate(
    retrieval: Retrieval,
    *,
    cfg=DEFAULT,
    client: anthropic.Anthropic | None = None,
    on_text: Callable[[str], None] | None = None,
    system: str | None = None,
) -> Answer:
    """Ask the model to answer from the retrieved passages.

    Streams always: `max_tokens` is high enough that a non-streaming call risks an HTTP
    timeout, and the chat UI needs the token callback anyway. `on_text` receives each
    delta; pass None in the eval, where nothing is watching.

    `system` overrides SYSTEM_PROMPT for ONE call, for prompt experiments. It is a function
    parameter and NOT a config field on purpose: a field would land in RagConfig.to_dict(),
    move both fingerprints and orphan all 88 cached answers for the sake of a 10-case test.
    Nothing in the eval passes it, so prompt_sha() still describes every cached answer. Any
    experiment that uses it must keep its answers OUT of the run_generation cache, because
    that cache is keyed on the config and the config cannot see this argument.
    """
    gc: GenerateConfig = cfg.generate
    client = client or anthropic.Anthropic()
    system_text = SYSTEM_PROMPT if system is None else system

    content = build_document_blocks(retrieval) if gc.citations else []
    content.append({"type": "text", "text": _user_turn(retrieval)})

    kwargs = {
        "model": gc.model,
        "max_tokens": gc.max_tokens,
        # Static system prompt -> stable cache prefix. Everything per-query is in the
        # user turn, below the breakpoint.
        "system": [{"type": "text", "text": system_text,
                    "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": content}],
        "output_config": {"effort": gc.effort},
    }
    if gc.thinking:
        kwargs["thinking"] = {"type": "adaptive"}

    with client.messages.stream(**kwargs) as stream:
        if on_text is not None:
            for delta in stream.text_stream:
                on_text(delta)
        msg = stream.get_final_message()

    # Citations split the reply into several text blocks; the answer is their concatenation,
    # and each block carries the citations for the claims inside it.
    parts, cites, blocks = [], [], []
    for block in msg.content:
        if block.type != "text":
            continue
        parts.append(block.text)
        block_cites = getattr(block, "citations", None) or []
        blocks.append({"text": block.text, "n_citations": len(block_cites)})
        for c in block_cites:
            cites.append(Citation(
                cited_text=getattr(c, "cited_text", ""),
                document_index=getattr(c, "document_index", -1),
                document_title=getattr(c, "document_title", "") or "",
                start_char_index=getattr(c, "start_char_index", None),
                end_char_index=getattr(c, "end_char_index", None),
            ))

    u = msg.usage
    return Answer(
        text="".join(parts).strip(),
        citations=cites,
        retrieval=retrieval,
        usage={
            "input_tokens": u.input_tokens,
            "output_tokens": u.output_tokens,
            "cache_read_input_tokens": getattr(u, "cache_read_input_tokens", 0) or 0,
            "cache_creation_input_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
        },
        stop_reason=msg.stop_reason,
        model=msg.model,
        blocks=blocks,
    )


def answer_question(question: str, *, retriever=None, cfg=DEFAULT, **kw) -> Answer:
    """Question in, Answer out. The whole pipeline, for the REPL and the M6 app."""
    from .retrieve import Retriever
    retriever = retriever or Retriever.load(cfg=cfg)
    return generate(retriever.retrieve(question), cfg=cfg, **kw)


__all__ = ["generate", "answer_question", "Answer", "Citation",
           "build_document_blocks", "SYSTEM_PROMPT"]
