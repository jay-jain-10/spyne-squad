"""Orchestrator: owns control flow, budgets, durability, escalation. Contains NO domain logic about revenue or drift."""
from __future__ import annotations
import fcntl, hashlib, json, os, re, shutil, subprocess, sys, time
from .state import Run, Budget, sha256_file, sha256_text
from .tools import Tools, valid_parquet
from .agents import scout, sentinel, builder
from .report import render_trace
from .explain import explain

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTRACT_DIR = os.path.join(ROOT, "contract")
EXIT_OK, EXIT_REFUSED, EXIT_ERROR = 0, 2, 3


class Tamper(Exception):
    pass
MONTH_RE = re.compile(r"^(20\d\d)-(0[1-9]|1[0-2])$")


def code_hash():
    h = hashlib.sha256()
    for d in ("squad", "verifier"):
        for dp, _, fs in sorted(os.walk(os.path.join(ROOT, d))):
            for f in sorted(fs):
                if f.endswith(".py"):
                    h.update(open(os.path.join(dp, f), "rb").read())
    return h.hexdigest()


def run_squad(month, source=None, tag=None, fault=None, crash_after=None, fresh=False, explain_flag=False):
    if not MONTH_RE.match(month or ""):
        print(f"invalid --month {month!r}: expected YYYY-MM", file=sys.stderr)
        return EXIT_ERROR
    contract_text = open(os.path.join(CONTRACT_DIR, "contract.json")).read()
    contract = json.loads(contract_text)
    lookup = os.path.join(CONTRACT_DIR, contract["zone_lookup"])
    run_dir = os.path.join(ROOT, "runs", tag or month)
    os.makedirs(run_dir, exist_ok=True)
    lock = open(os.path.join(run_dir, ".lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print(f"another squad process is running in runs/{tag or month}; refusing to share its state", file=sys.stderr)
        return EXIT_ERROR
    run = Run(run_dir, contract["budgets"])
    pending = []  # events produced before we know whether state is valid

    # --- source resolution (idempotent cache) ---
    class _Buf:  # buffer fetch events until the state key is validated
        def event(self, *a): pending.append(a)
        def count_sql(self, s): pass
    fetch_tools = Tools(_Buf(), "orchestrator")
    out_dir = os.path.join(run_dir, "out")

    def refuse(code, why, evidence, exit_code=EXIT_REFUSED):
        shutil.rmtree(out_dir, ignore_errors=True)  # a refusal must never leave a stale number behind
        run.event("refuse", "orchestrator", "refusal", {"code": code, "why": why, "evidence": evidence})
        md = ["# REFUSED — no revenue number was published", "", f"**Code:** `{code}`", "", f"**Why:** {why}", "", "## Evidence", "```json", json.dumps(evidence, indent=2, default=str), "```", "",
              "## Human decision needed", "A person must review the evidence above, amend `contract/contract.json` (or fix the source) and re-run. The squad will not guess."]
        open(os.path.join(run_dir, "REFUSAL.md"), "w").write("\n".join(md))
        if explain_flag:
            explain(run, run_dir, month, "REFUSED: " + code, {"why": why, "evidence": evidence})
        render_trace(run, run_dir, month, "REFUSED: " + code)
        return exit_code

    try:
        src = source or fetch_tools.fetch_source("fetch", month, os.path.join(ROOT, "data"))
        if not os.path.exists(src):
            raise FileNotFoundError(src)
    except Exception as e:  # unpublished month (HTTP 403/404), no network, bad path
        for ev in pending:
            run.event(*ev)
        run.event("fetch", "orchestrator", "run_start", {"month": month, "source": os.path.basename(str(source)) if source else "download", "source_sha256": "n/a", "contract_version": contract["contract_version"], "resumed_from_checkpoints": False, "fault_injection": fault, "budgets": contract["budgets"]})
        return refuse("SOURCE_UNAVAILABLE", f"could not obtain source file for {month}: {type(e).__name__}: {e}", {"month": month})
    if not valid_parquet(src):
        for ev in pending:
            run.event(*ev)
        run.event("fetch", "orchestrator", "run_start", {"month": month, "source": os.path.basename(src), "source_sha256": "n/a", "contract_version": contract["contract_version"], "resumed_from_checkpoints": False, "fault_injection": fault, "budgets": contract["budgets"]})
        return refuse("SOURCE_UNREADABLE", f"{os.path.basename(src)} is not a readable parquet file (truncated or corrupt)", {"file": os.path.basename(src)})
    src_sha = sha256_file(src)
    key = sha256_text(json.dumps([month, contract_text, src_sha, fault, code_hash(), sha256_file(lookup)]))
    if fresh or run.meta("key") != key:
        if run.meta("key") and not fresh:
            pending.insert(0, ("state", "orchestrator", "state_invalidated", {"reason": "month/contract/source/fault changed since last run; discarding checkpoints"}))
        run.reset()
        for f in os.listdir(run_dir):  # wipe every artifact of a previous, different run; keep only the state db
            if not f.startswith("state.db") and f != "trace.jsonl":
                fp = os.path.join(run_dir, f)
                shutil.rmtree(fp, ignore_errors=True) if os.path.isdir(fp) else os.remove(fp)
        run.set_meta("key", key)
        resumed = False
    else:
        resumed = True
    for e in pending:
        run.event(*e)
    run.event("start", "orchestrator", "run_start", {"month": month, "source": os.path.relpath(src, ROOT) if src.startswith(ROOT) else src, "source_sha256": src_sha,
                                                    "contract_version": contract["contract_version"], "resumed_from_checkpoints": resumed, "fault_injection": fault,
                                                    "budgets": contract["budgets"]})
    def step(name, agent, fn):
        cached = run.done(name)
        if cached is not None:
            run.event(name, "orchestrator", "resume_skip", {"note": "step already completed in an earlier process; reusing checkpoint, not redoing work"})
            return cached
        run.check_budget(name)
        t0 = time.time()
        run.event(name, agent, "step_start", {})
        out = fn()
        run.finish(name, out, t0)
        if crash_after == name:
            run.event(name, "orchestrator", "crash_injected", {"note": "os._exit(137) right after checkpoint"})
            os._exit(137)
        return out

    try:
        # ---------------- 1. SCOUT ----------------
        tools_s = Tools(run, "scout")
        prof = step("profile", "scout", lambda: scout.profile(tools_s, "profile", src, month, contract, lookup))
        run.event("profile", "scout", "handoff", {"to": "sentinel", "facts": {k: prof.get(k) for k in ("rows", "rows_in_month", "median_total_amount", "mean_revenue_per_trip", "payment_codes", "unmapped_zone_rows")}})

        # ---------------- 2. SENTINEL ----------------
        def do_drift():
            rep = sentinel.assess(prof, contract, month)
            for f in rep["findings"]:
                run.event("drift", "sentinel", "finding", f)
            run.event("drift", "sentinel", "decision", {"decision": rep["decision"], "amendments": rep["amendments"]})
            return rep
        drift = step("drift", "sentinel", do_drift)
        json.dump(drift, open(os.path.join(run_dir, "drift_report.json"), "w"), indent=2)
        if drift["decision"] == "STOP":
            stops = [f for f in drift["findings"] if f["severity"] == "stop"]
            return refuse("DRIFT_STOP", "; ".join(f["message"] for f in stops), {"stop_findings": stops})
        amend = drift["amendments"]
        amend_path = os.path.join(run_dir, "amendments.json")
        json.dump(amend, open(amend_path, "w"), indent=2)

        # ---------------- 3. BUILD <-> VERIFY repair loop (bounded) ----------------
        levers, verdict, history = dict(builder.DEFAULT_LEVERS), None, []
        if fault in ("leak_out_of_month", "leak_then_corrupt"):
            levers["scope_month"] = False  # simulated builder bug: month filter forgotten
        tools_b = Tools(run, "builder")
        max_rep = contract["budgets"]["max_repairs"]
        for attempt in range(1, max_rep + 1):
            def do_build():
                path, claims = builder.build(tools_b, f"build#{attempt}", src, month, contract, amend, lookup, os.path.join(run_dir, f"attempt_{attempt}"), levers, fault, attempt)
                run.event(f"build#{attempt}", "builder", "decision", {"claims": claims, "levers": claims["levers"]})
                return {"path": os.path.relpath(path, run_dir), "claims": claims}
            b = step(f"build#{attempt}", "builder", do_build)

            def do_verify():
                inbox = os.path.join(run_dir, "verify_inbox")
                shutil.rmtree(inbox, ignore_errors=True)
                os.makedirs(inbox)
                for s, d in [(os.path.join(run_dir, b["path"]), "output.csv"), (os.path.join(CONTRACT_DIR, "contract.json"), "contract.json"),
                             (amend_path, "amendments.json"), (lookup, "zones.csv")]:
                    shutil.copy(s, os.path.join(inbox, d))
                run.event(f"verify#{attempt}", "orchestrator", "handoff", {"to": "verifier", "inbox_contents": sorted(os.listdir(inbox)) + ["(+ read-only path to source parquet)"],
                                                                         "withheld": ["builder SQL", "builder claims", "builder levers/retry history", "sentinel reasoning", "fault-injection flag (scrubbed env)"]})
                vp = os.path.join(run_dir, f"verdict_{attempt}.json")
                t0 = time.time()
                env = {"PATH": os.environ.get("PATH", "")}  # clean env: verifier cannot see fault flags
                r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "verifier", "verify.py"), "--output", "output.csv", "--contract", "contract.json", "--amendments", "amendments.json",
                                    "--zones", "zones.csv", "--source", os.path.abspath(src), "--month", month, "--verdict", vp], cwd=inbox, env=env, capture_output=True, text=True, timeout=contract["budgets"]["verifier_timeout_seconds"])
                if r.returncode != 0 or not os.path.exists(vp):
                    raise RuntimeError("verifier crashed: " + r.stderr[-800:])
                v = json.load(open(vp))
                for c in v["checks"]:
                    run.event(f"verify#{attempt}", "verifier", "check", c)
                run.event(f"verify#{attempt}", "verifier", "decision", {"accept": v["accept"], "failed": v["failed"], "seconds": round(time.time() - t0, 1), "facts": v["facts"]})
                return v
            verdict = step(f"verify#{attempt}", "verifier", do_verify)
            history.append({"attempt": attempt, "failed": verdict["failed"]})
            if verdict["accept"]:
                break
            if attempt == max_rep:
                break
            # builder sees ONLY failed ids + expected/actual numbers
            fb = [{"check": c["id"], "expected": c["expected"], "actual": c["actual"]} for c in verdict["checks"] if not c["pass"]]
            hint = builder.diagnose(tools_b, f"repair#{attempt}", src, month, fb, levers, amend.get("aliases", {}).get("tpep_pickup_datetime", "tpep_pickup_datetime"))
            new_levers, remedy = builder.choose_levers(levers, verdict["failed"], hint)
            run.event(f"repair#{attempt}", "builder", "repair", {"feedback_received": fb, "diagnosis": hint, "remedy_chosen": remedy, "attempts_left": max_rep - attempt})
            if remedy is None:
                return refuse("NO_REMEDY", f"verifier rejected ({verdict['failed']}) and builder has no remedy mapped to those failures", {"history": history, "verdict": verdict})
            levers = new_levers
        if not verdict["accept"]:
            return refuse("RETRIES_EXHAUSTED", f"verifier rejected the output {len(history)} times ({history}); bounded at {max_rep} attempts", {"history": history, "last_verdict_failed": verdict["failed"],
                          "failed_checks": [c for c in verdict["checks"] if not c["pass"]]})

        # ---------------- 4. PUBLISH (only reachable via verifier accept) ----------------
        def do_publish():
            shutil.rmtree(out_dir, ignore_errors=True)
            os.makedirs(out_dir)
            verified = os.path.join(run_dir, "verify_inbox", "output.csv")
            h = sha256_file(verified) if os.path.exists(verified) else None
            if h != verdict["output_sha256"]:
                raise Tamper(f"file in verify_inbox ({h}) is not the file the verifier accepted ({verdict['output_sha256']})")
            shutil.copy(verified, os.path.join(out_dir, "revenue_by_zone_payment.csv"))
            F = verdict["facts"]
            warnings = [f for f in drift["findings"] if f["severity"] == "adapt"]
            summary = {"month": month, "status": "ACCEPTED_WITH_ADAPTATIONS" if warnings else "ACCEPTED", "revenue_definition": contract["revenue_definition"]["expr"],
                       "total_trips": F["in_month_rows"], "total_revenue_usd": F["independent_total_revenue_cents"] / 100,
                       "excluded_out_of_month_rows": F["out_of_month_rows"], "attempts": len(history),
                       "builder_claim_matches_verifier": b["claims"]["total_revenue_cents"] == F["independent_total_revenue_cents"],
                       "cost": {"sql_calls": run.sql_calls, "steps_executed": run.step_total(), "step_seconds": round(run.step_seconds(), 1), "budgets": contract["budgets"]},
                       "adaptations_for_human_review": [f["message"] for f in warnings]}
            json.dump(summary, open(os.path.join(out_dir, "summary.json"), "w"), indent=2)
            json.dump({"verifier_verdict": verdict, "drift_report": drift, "source_sha256": src_sha, "contract_sha256": sha256_text(contract_text),
                       "output_sha256": h}, open(os.path.join(out_dir, "evidence.json"), "w"), indent=2)
            rp = os.path.join(run_dir, "REFUSAL.md")
            if os.path.exists(rp):
                os.remove(rp)
            run.event("publish", "orchestrator", "outcome", {"status": summary["status"], "why_accepted": [f"{c['id']}: {c['why']}" for c in verdict["checks"] if c["pass"]], **summary})
            return summary
        run.check_budget("publish")
        run.event("publish", "orchestrator", "step_start", {"note": "publish is idempotent and never served from a checkpoint: out/ is always rebuilt from the verified file"})
        summary = do_publish()
        if explain_flag:
            explain(run, run_dir, month, summary["status"], {"summary": summary, "findings": drift["findings"]})
        render_trace(run, run_dir, month, summary["status"])
        print(json.dumps(summary, indent=2))
        return EXIT_OK
    except Budget as e:
        return refuse("BUDGET_EXHAUSTED", str(e), {"sql_calls": run.sql_calls})
    except Tamper as e:
        return refuse("OUTPUT_TAMPERED", str(e), {})
    except Exception as e:  # never exit 1 with no trace: every failure is either a refusal (2) or a traced error (3)
        import traceback
        return refuse("INTERNAL_ERROR", f"{type(e).__name__}: {e}", {"traceback": traceback.format_exc()[-1500:].replace(ROOT, "<repo>").replace(os.path.expanduser("~"), "~")}, EXIT_ERROR)
