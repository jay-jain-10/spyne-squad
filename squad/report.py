from __future__ import annotations
import json, os


def render_trace(run, run_dir, month, outcome):
    ev = [dict(zip(("ts", "step", "agent", "kind", "detail"), r)) for r in run.db.execute("select ts,step,agent,kind,detail from events order by id")]
    L = [f"# Trace — {month} — **{outcome}**", "", "Who did what, what was checked, why it was accepted/refused. Generated from `trace.jsonl` (append-only).", ""]
    cur = None
    t0 = ev[0]["ts"] if ev else 0
    for e in ev:
        d = json.loads(e["detail"])
        if e["step"] != cur:
            cur = e["step"]
            L += ["", f"## `{cur}`"]
        k, a, off = e["kind"], e["agent"], f"+{e['ts'] - t0:6.1f}s"
        if k == "run_start":
            L.append(f"- `{off}` **{a}** run_start: month={d['month']} contract=v{d['contract_version']} resumed={d['resumed_from_checkpoints']} fault={d['fault_injection']} src_sha256={d['source_sha256'][:12]}… budgets={d['budgets']}")
        elif k == "tool_call":
            lab = d.get("label") or d.get("tool")
            L.append(f"- `{off}` **{a}** tool `{d['tool']}` — {lab} ({d.get('rows', '')} rows, {d.get('seconds', '')}s)")
            if d.get("sql"):
                L.append(f"  - `{d['sql'][:300]}`")
        elif k == "finding":
            L.append(f"- `{off}` **{a}** finding [{d['severity'].upper()}] `{d['code']}`: {d['message']}")
        elif k == "check":
            L.append(f"- `{off}` **{a}** check {'PASS' if d['pass'] else '**FAIL**'} `{d['id']}` — {d['why']}. expected={json.dumps(d['expected'], default=str)[:160]} actual={json.dumps(d['actual'], default=str)[:260]}")
        elif k == "decision":
            L.append(f"- `{off}` **{a}** DECISION: `{json.dumps(d, default=str)[:700]}`")
        elif k == "outcome":
            L.append(f"- `{off}` **{a}** OUTCOME **{d['status']}**: trips={d['total_trips']:,} revenue=${d['total_revenue_usd']:,.2f}")
            L.append("  - why accepted: " + "; ".join(d["why_accepted"]))
            if d["adaptations_for_human_review"]:
                L.append("  - adaptations flagged for human review: " + " | ".join(d["adaptations_for_human_review"]))
        else:
            L.append(f"- `{off}` **{a}** {k}: `{json.dumps(d, default=str)[:600]}`")
    open(os.path.join(run_dir, "trace.md"), "w").write("\n".join(L) + "\n")
