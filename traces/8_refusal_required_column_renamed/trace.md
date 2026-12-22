# Trace — 2025-01 — **REFUSED: DRIFT_STOP**

Who did what, what was checked, why it was accepted/refused. Generated from `trace.jsonl` (append-only).


## `start`
- `+   0.0s` **orchestrator** run_start: month=2025-01 contract=v1.0.0 resumed=False fault=None src_sha256=1692d6554603… budgets={'max_repairs': 3, 'max_steps': 14, 'max_sql_calls': 60, 'max_wall_seconds': 900, 'verifier_timeout_seconds': 300}

## `profile`
- `+   0.0s` **scout** step_start: `{}`
- `+   0.0s` **scout** tool `duckdb.sql` — describe schema (20 rows, 0.0s)
  - `select column_name, column_type from (describe select * from read_parquet(?))`
- `+   0.1s` **scout** handoff: `{"to": "sentinel", "facts": {"rows": null, "rows_in_month": null, "median_total_amount": null, "mean_revenue_per_trip": null, "payment_codes": null, "unmapped_zone_rows": null}}`

## `drift`
- `+   0.1s` **sentinel** step_start: `{}`
- `+   0.1s` **sentinel** finding [STOP] `COL_MISSING`: required column 'PULocationID' absent; refusing to guess a replacement
- `+   0.1s` **sentinel** DECISION: `{"decision": "STOP", "amendments": {"aliases": {}, "add_components": [], "ignored_columns": [], "payment_buckets": [], "zone_bucket": false, "evidence": {}, "note": "not applied"}}`

## `refuse`
- `+   0.1s` **orchestrator** refusal: `{"code": "DRIFT_STOP", "why": "required column 'PULocationID' absent; refusing to guess a replacement", "evidence": {"stop_findings": [{"code": "COL_MISSING", "severity": "stop", "message": "required column 'PULocationID' absent; refusing to guess a replacement", "evidence": {"canonical": "PULocationID", "closest_names": ["DOLocationID", "RatecodeID"]}}]}}`
