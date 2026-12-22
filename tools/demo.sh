#!/usr/bin/env bash
# Live demo for the 45-minute walkthrough. Press Enter between steps (DEMO_NOPAUSE=1 to run straight through).
# Needs: ./run.sh 2025-01 once (data + .venv) and `.venv/bin/python tools/make_fixtures.py` once (fixtures).
cd "$(dirname "$0")/.."
pause() { [ -n "$DEMO_NOPAUSE" ] || read -r -p "  [Enter to continue] "; }
hdr()   { printf '\n\033[1m=== %s ===\033[0m\n' "$1"; }
run()   { printf '\033[2m$ %s\033[0m\n' "$*"; "$@"; rc=$?; echo "  -> exit code $rc"; }
# runq: like run, but filters the output with an egrep pattern and still shows the real exit code
runq()  { pat="$1"; shift; printf '\033[2m$ %s\033[0m\n' "$*"; "$@" | grep -E "$pat"; echo "  -> exit code ${PIPESTATUS[0]:-${pipestatus[1]}}"; }
rm -rf runs/demo_*

hdr "1. UNSEEN MONTH: 2025-03 (never built against)"; pause
runq '"status"|total_trips|total_revenue|cbd_congestion' ./run.sh 2025-03 --tag demo_2025-03
echo "  open runs/demo_2025-03/trace.md  (who did what, 9 verifier checks, why accepted)"

hdr "2. REAL NEW COLUMN: 2026-09 (request_source on ~31% of rows)"; pause
runq '"status"|request_source|total_revenue' ./run.sh 2026-09 --tag demo_2026-09

hdr "3. REFUSAL: schema identical, payment codes 1<->2 swapped"; pause
run ./run.sh 2025-01 --source data/fixtures/payment_codes_swapped.parquet --tag demo_swap
sed -n 1,8p runs/demo_swap/REFUSAL.md; echo "  out/ exists? $( [ -d runs/demo_swap/out ] && echo YES-BAD || echo no - no number written )"

hdr "4. REFUSAL: one whole day missing (revenue would be -3%, nothing else changes)"; pause
run ./run.sh 2025-01 --source data/fixtures/missing_day.parquet --tag demo_day
grep -m1 'Why' runs/demo_day/REFUSAL.md | cut -c1-200

hdr "5. VERIFIER: 14 corruptions of an accepted output, all must be rejected"; pause
[ -d runs/2025-01/out ] || ./run.sh 2025-01 >/dev/null
.venv/bin/python tools/verifier_mutation_test.py
echo; echo "  + tamper-between-verify-and-publish, resume-after-refusal, sentinel unit tests:"
.venv/bin/python tests/test_squad.py; rm -rf runs/test_dur runs/test_tamper

hdr "6. REPAIR LOOP: builder forgot the month filter"; pause
runq '"status"|attempts' ./run.sh 2024-01 --tag demo_repair --fault leak_out_of_month
grep -o '"diagnosis": {[^}]*}' runs/demo_repair/trace.jsonl | head -1

hdr "7. BOUNDED RETRIES: both remedies fail -> escalate"; pause
run ./run.sh 2024-01 --tag demo_exhaust --fault leak_then_corrupt
grep -m1 'Code' runs/demo_exhaust/REFUSAL.md

hdr "8. KILL -9 AND RESUME"; pause
run ./run.sh 2024-01 --tag demo_resume --crash-after build#1
runq '"status"' ./run.sh 2024-01 --tag demo_resume
echo "  steps skipped on resume: $(grep -c resume_skip runs/demo_resume/trace.jsonl)"

hdr "DONE. Committed evidence: traces/ (16 runs), output/ (2024-01, 2025-01, 2026-09), NOTE.md"
