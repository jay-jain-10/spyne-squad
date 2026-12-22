# Trace — 2025-01 — **REFUSED: DRIFT_STOP**

Who did what, what was checked, why it was accepted/refused. Generated from `trace.jsonl` (append-only).


## `start`
- `+   0.0s` **orchestrator** run_start: month=2025-01 contract=v1.0.0 resumed=False fault=None src_sha256=7abc99a21f62… budgets={'max_repairs': 3, 'max_steps': 14, 'max_sql_calls': 60, 'max_wall_seconds': 900, 'verifier_timeout_seconds': 300}

## `profile`
- `+   0.0s` **scout** step_start: `{}`
- `+   0.0s` **scout** tool `duckdb.sql` — describe schema (20 rows, 0.0s)
  - `select column_name, column_type from (describe select * from read_parquet(?))`
- `+   0.3s` **scout** tool `duckdb.sql` — scope + null + shape stats (1 rows, 0.24s)
  - `select count(*), count(*) filter (where "tpep_pickup_datetime" >= TIMESTAMP '2025-01-01 00:00:00' AND "tpep_pickup_datetime" < TIMESTAMP '2025-02-01 00:00:00'), cast(min("tpep_pickup_datetime") as varchar), cast(max("tpep_pickup_datetime") as varchar), count(*) filter (where "tpep_pickup_datetime" >`
- `+   0.3s` **scout** tool `duckdb.sql` — payment code distribution (6 rows, 0.01s)
  - `select "payment_type", count(*) from read_parquet(?) where "tpep_pickup_datetime" >= TIMESTAMP '2025-01-01 00:00:00' AND "tpep_pickup_datetime" < TIMESTAMP '2025-02-01 00:00:00' group by 1 order by 1`
- `+   0.4s` **scout** tool `duckdb.sql` — semantic cross-checks: tip share and mean fare by payment code (1 rows, 0.04s)
  - `select sum(cast("tip_amount" as double)) filter (where "payment_type"=2) / nullif(sum(cast("total_amount" as double)) filter (where "payment_type"=2),0), sum(cast("tip_amount" as double)) filter (where "payment_type"=1) / nullif(sum(cast("total_amount" as double)) filter (where "payment_type"=1),0),`
- `+   0.4s` **scout** tool `duckdb.sql` — pickup zone ids absent from lookup (0 rows, 0.02s)
  - `select "PULocationID", count(*) from read_parquet(?) where "tpep_pickup_datetime" >= TIMESTAMP '2025-01-01 00:00:00' AND "tpep_pickup_datetime" < TIMESTAMP '2025-02-01 00:00:00' and "PULocationID" not in (select LocationID from read_csv(?, header=true)) group by 1`
- `+   0.5s` **scout** tool `duckdb.sql` — numeric column sums (cents) in scope (1 rows, 0.1s)
  - `select sum(cast(round(coalesce("VendorID",0)*100) as bigint)) filter (where "tpep_pickup_datetime" >= TIMESTAMP '2025-01-01 00:00:00' AND "tpep_pickup_datetime" < TIMESTAMP '2025-02-01 00:00:00'), sum(cast(round(coalesce("passenger_count",0)*100) as bigint)) filter (where "tpep_pickup_datetime" >= T`
- `+   0.5s` **scout** tool `duckdb.sql` — daily row counts: min day / median day (1 rows, 0.01s)
  - `with d as (select cast("tpep_pickup_datetime" as date) dd, count(*) n from read_parquet(?) where "tpep_pickup_datetime" >= TIMESTAMP '2025-01-01 00:00:00' AND "tpep_pickup_datetime" < TIMESTAMP '2025-02-01 00:00:00' group by 1) select min(n)::double / nullif(median(n),0) from d`
- `+   0.5s` **scout** tool `duckdb.sql` — airport-fee rows: share picked up in JFK/LGA zones (132,138) (1 rows, 0.01s)
  - `select count(*), count(*) filter (where "PULocationID" in (132,138)) from read_parquet(?) where "tpep_pickup_datetime" >= TIMESTAMP '2025-01-01 00:00:00' AND "tpep_pickup_datetime" < TIMESTAMP '2025-02-01 00:00:00' and "Airport_fee" > 0`
- `+   0.6s` **scout** tool `duckdb.sql` — null counts of component columns in scope (1 rows, 0.02s)
  - `select count(*) filter (where "fare_amount" is null), count(*) filter (where "extra" is null), count(*) filter (where "mta_tax" is null), count(*) filter (where "improvement_surcharge" is null), count(*) filter (where "tolls_amount" is null), count(*) filter (where "congestion_surcharge" is null), c`
- `+   0.6s` **scout** handoff: `{"to": "sentinel", "facts": {"rows": 4332896, "rows_in_month": 4332853, "median_total_amount": 19.95, "mean_revenue_per_trip": 22.729845771365888, "payment_codes": {"0": 613399, "1": 3077312, "2": 511876, "3": 30933, "4": 99331, "5": 2}, "unmapped_zone_rows": {}}}`

## `drift`
- `+   0.6s` **sentinel** step_start: `{}`
- `+   0.6s` **sentinel** finding [ADAPT] `COL_ADDED_EXPLAINS_GAP`: new numeric column 'cbd_congestion_fee' reduces aggregate gap +1.38% -> -0.58%; recorded as a fee component already inside total_amount
- `+   0.6s` **sentinel** finding [INFO] `GAP_OK`: aggregate gap -0.58% within ±3%
- `+   0.6s` **sentinel** finding [INFO] `BAND_ROWS_OK`: rows in month = 4.333e+06 within [1500000, 6000000]
- `+   0.6s` **sentinel** finding [INFO] `BAND_MEDIAN_TOTAL_OK`: median total_amount = 19.95 within [12, 30]
- `+   0.6s` **sentinel** finding [INFO] `BAND_MEAN_REV_OK`: mean revenue per trip = 22.73 within [12, 40]
- `+   0.6s` **sentinel** finding [INFO] `BAND_CREDIT_SHARE_OK`: credit-card (code 1) share = 0.7102 within [0.4, 0.9]
- `+   0.6s` **sentinel** finding [INFO] `BAND_NEGATIVE_OK`: negative total share = 1.9401% <= 5.0000%
- `+   0.6s` **sentinel** finding [INFO] `BAND_OUT_OF_MONTH_OK`: out-of-month row share = 0.0010% <= 0.1000%
- `+   0.6s` **sentinel** finding [INFO] `BAND_NULLS_OK`: null share in required columns = 0.0000% <= 0.1000%
- `+   0.6s` **sentinel** finding [INFO] `COVERAGE_OK`: pickups cover 31/31 days; thinnest day = 0.71 x median
- `+   0.6s` **sentinel** finding [INFO] `ZONE_IDS_OK`: 96.3% of airport-fee trips are in JFK/LGA zones
- `+   0.6s` **sentinel** finding [INFO] `COMPONENT_NULLS`: component 'congestion_surcharge' is NULL on 14.2% of in-month rows (treated as 0 in the gap check; revenue uses total_amount and is unaffected). Likely a vendor/segment that does not report it.
- `+   0.6s` **sentinel** finding [INFO] `COMPONENT_NULLS`: component 'Airport_fee' is NULL on 14.2% of in-month rows (treated as 0 in the gap check; revenue uses total_amount and is unaffected). Likely a vendor/segment that does not report it.
- `+   0.6s` **sentinel** finding [STOP] `DUPLICATE_ROWS`: 857650 fully duplicated rows (19.794%) on key (pickup, zone, payment, total, tip, VendorID, tpep_dropoff_datetime, DOLocationID); band 0.100%
- `+   0.6s` **sentinel** finding [INFO] `SEMANTIC_TIPS_OK`: tip share cash 0.0131% / credit 14.61% as expected (cash tips unrecorded, card tips recorded)
- `+   0.6s` **sentinel** DECISION: `{"decision": "STOP", "amendments": {"aliases": {}, "add_components": ["cbd_congestion_fee"], "ignored_columns": [], "payment_buckets": [], "zone_bucket": false, "evidence": {"gap_before_extras": {"gap_cents": 136055665, "gap_ratio": 0.01381}, "cbd_congestion_fee": {"sum_cents": 193437675, "gap_ratio_before": 0.01381, "gap_ratio_after": -0.00583}}, "note": "not applied"}}`

## `refuse`
- `+   0.7s` **orchestrator** refusal: `{"code": "DRIFT_STOP", "why": "857650 fully duplicated rows (19.794%) on key (pickup, zone, payment, total, tip, VendorID, tpep_dropoff_datetime, DOLocationID); band 0.100%", "evidence": {"stop_findings": [{"code": "DUPLICATE_ROWS", "severity": "stop", "message": "857650 fully duplicated rows (19.794%) on key (pickup, zone, payment, total, tip, VendorID, tpep_dropoff_datetime, DOLocationID); band 0.100%", "evidence": {"duplicate_rows": 857650, "share": 0.19794117178681114}}]}}`
