"""Fast checks, no network: python tests/test_squad.py  (sentinel on hand-written profiles; resume-tamper end to end needs data/ 2024-01)"""
import copy, json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from squad.agents.sentinel import assess
C = json.load(open("contract/contract.json"))
BASE = dict(schema={"tpep_pickup_datetime": "TIMESTAMP", "PULocationID": "INTEGER", "payment_type": "BIGINT", "total_amount": "DOUBLE", "tip_amount": "DOUBLE",
                    "fare_amount": "DOUBLE", "VendorID": "INTEGER", "tpep_dropoff_datetime": "TIMESTAMP", "passenger_count": "BIGINT", "trip_distance": "DOUBLE",
                    "RatecodeID": "BIGINT", "store_and_fwd_flag": "VARCHAR", "DOLocationID": "INTEGER", "extra": "DOUBLE", "mta_tax": "DOUBLE", "improvement_surcharge": "DOUBLE",
                    "tolls_amount": "DOUBLE", "congestion_surcharge": "DOUBLE", "Airport_fee": "DOUBLE"},
            rows=3_000_000, rows_in_month=3_000_000, ts_min="2025-01-01", ts_max="2025-01-31", required_null_rows=0, median_total_amount=20.0, mean_revenue_per_trip=23.0,
            negative_total_rows=30000, credit_rows=2_100_000, revenue_cents=6_900_000_000, payment_codes={"0": 300000, "1": 2100000, "2": 400000, "3": 20000, "4": 60000},
            unmapped_zone_rows={}, column_sums_cents={"fare_amount": 6_900_000_000}, null_total_rows=0, null_tip_rows=0, days_covered=31, days_in_month=31, duplicate_rows=0, dedup_key_extra=[],
            daily_min_over_median=0.7, airport_rows=200000, airport_zone_rows=190000, component_null_rows={"congestion_surcharge": 100000}, new_categorical={},
            cash_tip_share=0.0001, credit_tip_share=0.146, cash_credit_fare_ratio=0.93)

def dec(**kw):
    p = copy.deepcopy(BASE)
    for k, v in kw.items(): p[k] = v
    return assess(p, C, "2025-01")["decision"]

assert dec() == "PASS"
assert dec(credit_rows=300_000) == "STOP"                      # payment semantics changed
assert dec(median_total_amount=2000.0) == "STOP"               # unit drift
assert dec(days_covered=15) == "STOP"                          # partial month
assert dec(duplicate_rows=100_000) == "STOP"                   # duplicated rows
assert dec(rows_in_month=0) == "STOP"                          # wrong month
assert dec(null_total_rows=50) == "ADAPT"                      # surfaced, not absorbed
assert dec(unmapped_zone_rows={"300": 10}) == "ADAPT"
assert dec(unmapped_zone_rows={"300": 100_000}) == "STOP"
s = copy.deepcopy(BASE["schema"]); s["new_fee"] = "DOUBLE"
assert dec(schema=s, column_sums_cents={"fare_amount": 6_900_000_000, "new_fee": 0}) == "ADAPT"  # unexplained numeric col: flagged
s = copy.deepcopy(BASE["schema"]); s["payment_type"] = "VARCHAR"
assert dec(schema=s, incomplete=True) == "STOP"
assert dec(cash_tip_share=0.146, credit_tip_share=0.0001) == "STOP"    # codes 1<->2 swapped: tip semantics flip even if shares stay in band
assert dec(cash_credit_fare_ratio=2.0) == "STOP"
s = copy.deepcopy(BASE["schema"]); s["platform_fee"] = "DOUBLE"
assert dec(schema=s, column_sums_cents={"fare_amount": 6_900_000_000, "platform_fee": 100_000_000}) == "STOP"   # 1.4% of revenue, unexplained
assert dec(schema=s, column_sums_cents={"fare_amount": 6_900_000_000, "platform_fee": 1_000_000}) == "ADAPT"    # 0.01%: flagged only
assert dec(days_covered=30) == "STOP"                           # one whole day missing
assert dec(daily_min_over_median=0.3) == "STOP"                 # truncated day
assert dec(airport_zone_rows=0) == "STOP"                       # zone ids renumbered
assert dec(new_categorical={"request_source": {"non_null_rows": 900_000, "revenue_cents": 2_000_000_000, "top_values": {"HV0003": 700000}}}) == "ADAPT"  # material new segment: flagged loudly
tz = copy.deepcopy(BASE["schema"]); tz["tpep_pickup_datetime"] = "TIMESTAMP WITH TIME ZONE"
assert dec(schema=tz) == "STOP"
print("sentinel tests passed")

# resume after a refusal must rebuild out/ (publish is never served from a checkpoint)
if os.path.exists("data/yellow_tripdata_2024-01.parquet"):
    subprocess.run(["rm", "-rf", "runs/test_dur"])
    run = lambda *x: subprocess.run([sys.executable, "-m", "squad", "run", "--month", "2024-01", "--tag", "test_dur", *x], capture_output=True)
    assert run().returncode == 0
    assert run("--source", "/nonexistent").returncode == 2 and not os.path.exists("runs/test_dur/out")
    assert run().returncode == 0 and os.path.exists("runs/test_dur/out/revenue_by_zone_payment.csv") and not os.path.exists("runs/test_dur/REFUSAL.md")
    subprocess.run(["rm", "-rf", "runs/test_dur"])
    print("resume-after-refusal test passed")

# resume must never publish a file the verifier did not accept
if os.path.exists("data/yellow_tripdata_2024-01.parquet"):
    py = sys.executable
    subprocess.run(["rm", "-rf", "runs/test_tamper"])
    r = subprocess.run([py, "-m", "squad", "run", "--month", "2024-01", "--tag", "test_tamper", "--crash-after", "verify#1"], capture_output=True); assert r.returncode == 137
    f = "runs/test_tamper/verify_inbox/output.csv"; t = open(f).read().replace(",1,Credit card,", ",1,Credit card,", 1)
    lines = t.split("\n"); parts = lines[1].split(","); parts[6] = str(int(parts[6]) + 100_000_000); lines[1] = ",".join(parts)
    open(f, "w").write("\n".join(lines))
    r = subprocess.run([py, "-m", "squad", "run", "--month", "2024-01", "--tag", "test_tamper"], capture_output=True)
    assert r.returncode == 2 and "OUTPUT_TAMPERED" in open("runs/test_tamper/REFUSAL.md").read(), r.stdout
    assert not os.path.exists("runs/test_tamper/out")
    print("tamper-after-verify test passed")
