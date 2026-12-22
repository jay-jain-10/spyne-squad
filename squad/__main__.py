import argparse, sys
from .orchestrator import run_squad

p = argparse.ArgumentParser(prog="squad", description="Monthly NYC yellow-taxi revenue squad")
sub = p.add_subparsers(dest="cmd", required=True)
r = sub.add_parser("run")
r.add_argument("--month", required=True, help="YYYY-MM")
r.add_argument("--source", help="local parquet path (default: download from TLC)")
r.add_argument("--tag", help="run directory name under runs/ (default: month)")
r.add_argument("--fault", choices=["leak_out_of_month", "corrupt_amounts", "leak_then_corrupt"], help="inject a builder bug to exercise repair/refusal")
r.add_argument("--crash-after", help="hard-kill the process after this step checkpoints (e.g. build#1) to demo resume")
r.add_argument("--fresh", action="store_true", help="discard checkpoints")
r.add_argument("--explain", action="store_true", help="optional LLM plain-English note after the decision (needs ANTHROPIC_API_KEY); never gates anything")
a = p.parse_args()
sys.exit(run_squad(a.month, a.source, a.tag, a.fault, a.crash_after, a.fresh, a.explain))
