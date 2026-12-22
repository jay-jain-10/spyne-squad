#!/usr/bin/env bash
# WARNING: deletes and regenerates traces/ and output/ (timings in traces will differ). Do not run casually.
# Regenerates every committed trace + both month outputs. Needs data/ parquet files + fixtures (tools/make_fixtures.py).
cd "$(dirname "$0")/.."; rm -rf traces output; mkdir -p traces output
keep() { # keep <run-tag> <trace-dir>
  mkdir -p traces/$2; for f in trace.md trace.jsonl drift_report.json amendments.json REFUSAL.md; do [ -f runs/$1/$f ] && cp runs/$1/$f traces/$2/; done; cp runs/$1/verdict_*.json traces/$2/ 2>/dev/null; true; }
rm -rf runs/*
./run.sh 2024-01 >/dev/null;                                              keep 2024-01 1_clean_pass_2024-01
./run.sh 2025-01 >/dev/null;                                              keep 2025-01 2_drift_caught_and_adapted_2025-01
./run.sh 2025-01 --source data/fixtures/payment_codes_swapped.parquet --tag refuse_swap >/dev/null; keep refuse_swap 3_refusal_semantic_drift_payment_codes_swapped
./run.sh 2024-01 --tag repair --fault leak_out_of_month >/dev/null;       keep repair 4_repair_loop_builder_bug_fixed_on_retry
./run.sh 2024-01 --tag exhaust0 --fault leak_then_corrupt >/dev/null;                keep exhaust0 5b_refusal_retries_exhausted
./run.sh 2024-01 --tag exhaust --fault corrupt_amounts >/dev/null;        keep exhaust 5_refusal_no_remedy_found
./run.sh 2024-01 --tag resume --crash-after build#1 >/dev/null; ./run.sh 2024-01 --tag resume >/dev/null; keep resume 6_kill_9_and_resume
./run.sh 2025-01 --source data/fixtures/amounts_in_cents.parquet --tag refuse_cents >/dev/null; keep refuse_cents 7_refusal_units_changed_to_cents
./run.sh 2025-01 --source data/fixtures/pickup_column_renamed.parquet --tag refuse_rename >/dev/null; keep refuse_rename 8_refusal_required_column_renamed
./run.sh 2025-01 --source data/fixtures/half_month.parquet --tag refuse_half >/dev/null; keep refuse_half 9_refusal_partial_month
./run.sh 2025-01 --source data/fixtures/dup_rows.parquet --tag refuse_dup >/dev/null; keep refuse_dup 10_refusal_duplicated_rows
./run.sh 2025-01 --source data/fixtures/payment_type_capitalised.parquet --tag adapt_alias >/dev/null; keep adapt_alias 11_adapt_required_column_case_rename
./run.sh 2025-01 --source data/fixtures/rare_new_payment_code.parquet --tag adapt_code >/dev/null; keep adapt_code 11_adapt_rare_new_payment_code
for m in 2024-01 2025-01; do mkdir -p output/$m; cp runs/$m/out/* output/$m/; done
./run.sh 2025-01 --source data/fixtures/missing_day.parquet --tag refuse_day >/dev/null; keep refuse_day 12_refusal_missing_day
./run.sh 2025-01 --source data/fixtures/zones_shifted.parquet --tag refuse_zones >/dev/null; keep refuse_zones 13_refusal_zone_ids_renumbered
./run.sh 2026-09 >/dev/null; keep 2026-09 14_real_2026-09_new_request_source_column; mkdir -p output/2026-09; cp runs/2026-09/out/* output/2026-09/
