# Trace — 2025-01 — **REFUSED: DRIFT_STOP**

Who did what, what was checked, why it was accepted/refused. Generated from `trace.jsonl` (append-only).


## `start`
- `+   0.0s` **orchestrator** run_start: month=2025-01 contract=v1.0.0 resumed=False fault=None src_sha256=cb72fb11003f… budgets={'max_repairs': 3, 'max_steps': 14, 'max_sql_calls': 60, 'max_wall_seconds': 900, 'verifier_timeout_seconds': 300}

## `profile`
- `+   0.0s` **scout** step_start: `{}`
- `+   0.0s` **scout** tool `duckdb.sql` — describe schema (20 rows, 0.0s)
  - `select column_name, column_type from (describe select * from read_parquet(?))`
- `+   0.2s` **scout** tool `duckdb.sql` — scope + null + shape stats (1 rows, 0.19s)
  - `select count(*), count(*) filter (where "tpep_pickup_datetime" >= TIMESTAMP '2025-01-01 00:00:00' AND "tpep_pickup_datetime" < TIMESTAMP '2025-02-01 00:00:00'), cast(min("tpep_pickup_datetime") as varchar), cast(max("tpep_pickup_datetime") as varchar), count(*) filter (where "tpep_pickup_datetime" >`
- `+   0.3s` **scout** tool `duckdb.sql` — payment code distribution (6 rows, 0.01s)
  - `select "payment_type", count(*) from read_parquet(?) where "tpep_pickup_datetime" >= TIMESTAMP '2025-01-01 00:00:00' AND "tpep_pickup_datetime" < TIMESTAMP '2025-02-01 00:00:00' group by 1 order by 1`
- `+   0.3s` **scout** tool `duckdb.sql` — semantic cross-checks: tip share and mean fare by payment code (1 rows, 0.03s)
  - `select sum(cast("tip_amount" as double)) filter (where "payment_type"=2) / nullif(sum(cast("total_amount" as double)) filter (where "payment_type"=2),0), sum(cast("tip_amount" as double)) filter (where "payment_type"=1) / nullif(sum(cast("total_amount" as double)) filter (where "payment_type"=1),0),`
- `+   0.3s` **scout** tool `duckdb.sql` — pickup zone ids absent from lookup (0 rows, 0.01s)
  - `select "PULocationID", count(*) from read_parquet(?) where "tpep_pickup_datetime" >= TIMESTAMP '2025-01-01 00:00:00' AND "tpep_pickup_datetime" < TIMESTAMP '2025-02-01 00:00:00' and "PULocationID" not in (select LocationID from read_csv(?, header=true)) group by 1`
- `+   0.4s` **scout** tool `duckdb.sql` — numeric column sums (cents) in scope (1 rows, 0.07s)
  - `select sum(cast(round(coalesce("VendorID",0)*100) as bigint)) filter (where "tpep_pickup_datetime" >= TIMESTAMP '2025-01-01 00:00:00' AND "tpep_pickup_datetime" < TIMESTAMP '2025-02-01 00:00:00'), sum(cast(round(coalesce("passenger_count",0)*100) as bigint)) filter (where "tpep_pickup_datetime" >= T`
- `+   0.4s` **scout** tool `duckdb.sql` — daily row counts: min day / median day (1 rows, 0.01s)
  - `with d as (select cast("tpep_pickup_datetime" as date) dd, count(*) n from read_parquet(?) where "tpep_pickup_datetime" >= TIMESTAMP '2025-01-01 00:00:00' AND "tpep_pickup_datetime" < TIMESTAMP '2025-02-01 00:00:00' group by 1) select min(n)::double / nullif(median(n),0) from d`
- `+   0.4s` **scout** tool `duckdb.sql` — airport-fee rows: share picked up in JFK/LGA zones (132,138) (1 rows, 0.01s)
  - `select count(*), count(*) filter (where "PULocationID" in (132,138)) from read_parquet(?) where "tpep_pickup_datetime" >= TIMESTAMP '2025-01-01 00:00:00' AND "tpep_pickup_datetime" < TIMESTAMP '2025-02-01 00:00:00' and "Airport_fee" > 0`
- `+   0.4s` **scout** tool `duckdb.sql` — null counts of component columns in scope (1 rows, 0.02s)
  - `select count(*) filter (where "fare_amount" is null), count(*) filter (where "extra" is null), count(*) filter (where "mta_tax" is null), count(*) filter (where "improvement_surcharge" is null), count(*) filter (where "tolls_amount" is null), count(*) filter (where "congestion_surcharge" is null), c`
- `+   0.4s` **scout** handoff: `{"to": "sentinel", "facts": {"rows": 3475226, "rows_in_month": 3475204, "median_total_amount": 1995.0, "mean_revenue_per_trip": 2265.147372643448, "payment_codes": {"0": 540149, "1": 2444377, "2": 390423, "3": 23773, "4": 76481, "5": 1}, "unmapped_zone_rows": {}}}`

## `drift`
- `+   0.4s` **sentinel** step_start: `{}`
- `+   0.5s` **sentinel** finding [ADAPT] `COL_ADDED_UNEXPLAINED`: new numeric column 'cbd_congestion_fee' does NOT explain the gap; ignored. Revenue = total_amount - tip is unaffected. Needs human review.
- `+   0.5s` **sentinel** finding [STOP] `GAP_BREACH`: aggregate gap between total_amount-tip and known components is +99.02% (band ±3%) after adaptation: an unexplained money column or changed semantics
- `+   0.5s` **sentinel** finding [INFO] `BAND_ROWS_OK`: rows in month = 3.475e+06 within [1500000, 6000000]
- `+   0.5s` **sentinel** finding [STOP] `BAND_MEDIAN_TOTAL`: median total_amount = 1,995 outside contract band [12, 30]
- `+   0.5s` **sentinel** finding [STOP] `BAND_MEAN_REV`: mean revenue per trip = 2,265.15 outside contract band [12, 40]
- `+   0.5s` **sentinel** finding [INFO] `BAND_CREDIT_SHARE_OK`: credit-card (code 1) share = 0.7034 within [0.4, 0.9]
- `+   0.5s` **sentinel** finding [INFO] `BAND_NEGATIVE_OK`: negative total share = 1.8139% <= 5.0000%
- `+   0.5s` **sentinel** finding [INFO] `BAND_OUT_OF_MONTH_OK`: out-of-month row share = 0.0006% <= 0.1000%
- `+   0.5s` **sentinel** finding [INFO] `BAND_NULLS_OK`: null share in required columns = 0.0000% <= 0.1000%
- `+   0.5s` **sentinel** finding [INFO] `COVERAGE_OK`: pickups cover 31/31 days; thinnest day = 0.68 x median
- `+   0.5s` **sentinel** finding [INFO] `ZONE_IDS_OK`: 96.3% of airport-fee trips are in JFK/LGA zones
- `+   0.5s` **sentinel** finding [INFO] `COMPONENT_NULLS`: component 'congestion_surcharge' is NULL on 15.5% of in-month rows (treated as 0 in the gap check; revenue uses total_amount and is unaffected). Likely a vendor/segment that does not report it.
- `+   0.5s` **sentinel** finding [INFO] `COMPONENT_NULLS`: component 'Airport_fee' is NULL on 15.5% of in-month rows (treated as 0 in the gap check; revenue uses total_amount and is unaffected). Likely a vendor/segment that does not report it.
- `+   0.5s` **sentinel** finding [INFO] `DUPLICATES_OK`: duplicate rows 1 (0.0000%) <= 0.100%
- `+   0.5s` **sentinel** finding [INFO] `SEMANTIC_TIPS_OK`: tip share cash 0.0125% / credit 14.62% as expected (cash tips unrecorded, card tips recorded)
- `+   0.5s` **sentinel** DECISION: `{"decision": "STOP", "amendments": {"aliases": {}, "add_components": [], "ignored_columns": ["cbd_congestion_fee"], "payment_buckets": [], "zone_bucket": false, "evidence": {"gap_before_extras": {"gap_cents": 779447116036, "gap_ratio": 0.99017}}, "note": "not applied"}}`

## `refuse`
- `+   0.5s` **orchestrator** refusal: `{"code": "DRIFT_STOP", "why": "aggregate gap between total_amount-tip and known components is +99.02% (band \u00b13%) after adaptation: an unexplained money column or changed semantics; median total_amount = 1,995 outside contract band [12, 30]; mean revenue per trip = 2,265.15 outside contract band [12, 40]", "evidence": {"stop_findings": [{"code": "GAP_BREACH", "severity": "stop", "message": "aggregate gap between total_amount-tip and known components is +99.02% (band \u00b13%) after adaptation: an unexplained money column or changed semantics", "evidence": {"gap_ratio": 0.9901702830458563}}`
