"""OPTIONAL, off by default (--explain). Runs AFTER the decision is final and never changes it.
Turns the structured findings into a plain-English note for the finance owner. Needs `pip install anthropic` + ANTHROPIC_API_KEY;
otherwise it is skipped silently (one trace event). Only aggregate profile stats from public taxi data are sent."""
from __future__ import annotations
import json, os

MODEL = "claude-sonnet-5-5"


def explain(run, run_dir, month, outcome, material):
    try:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError("no ANTHROPIC_API_KEY")
        import anthropic
        msg = anthropic.Anthropic().messages.create(
            model=MODEL, max_tokens=700,
            messages=[{"role": "user", "content": "You are helping a finance team. In <=150 words, plain English, explain this automated taxi-revenue run outcome, what changed in the data, "
                       "and exactly what a human should decide next. Do not invent numbers.\n\nMonth: %s\nOutcome: %s\nEvidence JSON:\n%s" % (month, outcome, json.dumps(material, default=str)[:6000])}])
        text = msg.content[0].text
        open(os.path.join(run_dir, "EXPLANATION.md"), "w").write("# Plain-English note (LLM-written, advisory only; the decision above was made by deterministic code)\n\n" + text + "\n")
        run.event("explain", "explainer", "explanation", {"model": MODEL, "chars": len(text)})
    except Exception as e:
        run.event("explain", "explainer", "explain_skipped", {"reason": f"{type(e).__name__}: {e}"[:200]})
