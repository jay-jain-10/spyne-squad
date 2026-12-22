"""Builds synthetic drifted months from a real one, to prove the squad catches change it has never seen.
usage: python tools/make_fixtures.py   (needs data/yellow_tripdata_2025-01.parquet)"""
import os, sys, duckdb
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from squad.tools import TLC_URL
import urllib.request
for _m in ("2025-01", "2024-01"):  # fixtures are derived from real files; fetch them if missing
    _p = f"data/yellow_tripdata_{_m}.parquet"
    if not os.path.exists(_p):
        os.makedirs("data", exist_ok=True); urllib.request.urlretrieve(TLC_URL.format(month=_m), _p)
SRC = "data/yellow_tripdata_2025-01.parquet"
os.makedirs("data/fixtures", exist_ok=True)
cols = [r[0] for r in duckdb.sql(f"describe select * from '{SRC}'").fetchall()]

def make(name, select_expr):
    out = f"data/fixtures/{name}.parquet"
    duckdb.sql(f"copy (select {select_expr} from '{SRC}') to '{out}' (format parquet)")
    print("wrote", out)

star = lambda *drop: ", ".join(c for c in cols if c not in drop)
# 1. SEMANTIC drift, schema identical: payment codes 1<->2 swapped by the source system. Only distributions reveal it.
make("payment_codes_swapped", star("payment_type") + ", case payment_type when 1 then 2 when 2 then 1 else payment_type end as payment_type")
# 2. UNIT drift: money columns delivered in cents.
make("amounts_in_cents", star("total_amount", "tip_amount") + ", total_amount*100 as total_amount, tip_amount*100 as tip_amount")
# 3. RENAME the pipeline cannot safely guess: PULocationID -> pickup_zone_id
make("pickup_column_renamed", star("PULocationID") + ", PULocationID as pickup_zone_id")
# 4. BENIGN rename (case only): Airport_fee -> airport_fee -> should be ADAPTED, loudly.
make("airport_fee_lowercase", star("Airport_fee") + ", Airport_fee as airport_fee")
# 5. NEW money column that explains nothing: material (6% of revenue) -> STOP; tiny (<0.5%) -> adapt with warning
make("unexplained_new_column", star() + ", round(random()*3, 2) as platform_fee")
make("unexplained_tiny_column", star() + ", case when random() < 0.002 then 5.0 else 0.0 end as platform_fee")
# 6. NEW payment code 7 on ~0.1% of rows -> adapt with visible UNMAPPED bucket
make("rare_new_payment_code", star("payment_type") + ", case when random() < 0.001 then 7 else payment_type end as payment_type")
# 7. ADAPT that changes the builder's SQL: required column spelled differently (case only) -> alias in amendments
make("payment_type_capitalised", star("payment_type") + ", payment_type as Payment_Type")
# 8. PARTIAL month: only pickups before Jan 17
duckdb.sql(f"copy (select * from '{SRC}' where tpep_pickup_datetime < '2025-01-17') to 'data/fixtures/half_month.parquet' (format parquet)")
# 9. DUPLICATED rows: first 9 days written twice
duckdb.sql(f"copy (select * from '{SRC}' union all select * from '{SRC}' where tpep_pickup_datetime < '2025-01-10') to 'data/fixtures/dup_rows.parquet' (format parquet)")
# 10. TYPE drift: payment_type delivered as text
make("payment_type_as_text", star("payment_type") + ", case payment_type when 1 then 'CRD' when 2 then 'CSH' else 'OTH' end as payment_type")
# 11. TYPE drift: pickup timestamp as epoch seconds
make("pickup_as_epoch", star("tpep_pickup_datetime") + ", epoch(tpep_pickup_datetime)::bigint as tpep_pickup_datetime")
# 12. WRONG MONTH: a January-2024 file handed to a 2025-01 run
duckdb.sql("copy (select * from 'data/yellow_tripdata_2024-01.parquet') to 'data/fixtures/wrong_month.parquet' (format parquet)") if os.path.exists("data/yellow_tripdata_2024-01.parquet") else None
# 13. NULL money: 0.09% of total_amount nulled
make("null_totals", star("total_amount") + ", case when random() < 0.0009 then null else total_amount end as total_amount")
# 14. MISSING DAY: Jan 31 dropped entirely (-3% revenue, schema and distributions unchanged)
duckdb.sql(f"copy (select * from '{SRC}' where cast(tpep_pickup_datetime as date) <> date '2025-01-31') to 'data/fixtures/missing_day.parquet' (format parquet)")
# 15. RENUMBERED ZONES: every PULocationID shifted by +1 (labels would all be wrong)
make("zones_shifted", star("PULocationID") + ", PULocationID + 1 as PULocationID")
# 16. DECIMAL money columns
make("decimal_money", star("total_amount", "tip_amount") + ", cast(total_amount as decimal(10,2)) as total_amount, cast(tip_amount as decimal(10,2)) as tip_amount")
# 17. TRUNCATED parquet (interrupted download)
b = open(SRC, "rb").read(); open("data/fixtures/truncated.parquet", "wb").write(b[: int(len(b) * 0.6)])
# 18. TIMEZONE-AWARE pickup timestamps
make("tz_aware", star("tpep_pickup_datetime") + ", cast(tpep_pickup_datetime as timestamptz) as tpep_pickup_datetime")
# 19. EMPTY file with correct schema
duckdb.sql(f"copy (select * from '{SRC}' where false) to 'data/fixtures/empty.parquet' (format parquet)")
