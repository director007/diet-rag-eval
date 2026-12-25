"""Verify both API keys work. Run after filling in .env:
    PYTHONPATH=. .venv/bin/python scripts_check_keys.py
Costs well under a cent.
"""
import os, sys
from dotenv import load_dotenv

load_dotenv()
ok = True

print("=== Voyage ===")
if not os.getenv("VOYAGE_API_KEY"):
    print("  MISSING  VOYAGE_API_KEY not set in .env"); ok = False
else:
    try:
        import voyageai
        r = voyageai.Client().embed(["chicken breast protein content"],
                                    model="voyage-4", input_type="query")
        v = r.embeddings[0]
        print(f"  OK  voyage-4 returned a {len(v)}-dim vector; first 3: {[round(x,4) for x in v[:3]]}")
        print(f"      tokens used: {r.total_tokens}")
    except Exception as e:
        print(f"  FAILED  {type(e).__name__}: {e}"); ok = False

print("\n=== Anthropic ===")
if not os.getenv("ANTHROPIC_API_KEY"):
    print("  MISSING  ANTHROPIC_API_KEY not set in .env"); ok = False
else:
    try:
        import anthropic
        m = anthropic.Anthropic().messages.create(
            model="claude-opus-5-5", max_tokens=16,
            thinking={"type": "adaptive"},
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": "Reply with the single word: ready"}],
        )
        txt = "".join(b.text for b in m.content if b.type == "text").strip()
        print(f"  OK  claude-opus-5-5 replied: {txt!r}")
        print(f"      tokens in/out: {m.usage.input_tokens}/{m.usage.output_tokens}")
    except Exception as e:
        print(f"  FAILED  {type(e).__name__}: {e}"); ok = False

print("\n" + ("Both keys working -- ready for M1 ingestion." if ok else "Fix the above, then re-run."))
sys.exit(0 if ok else 1)
