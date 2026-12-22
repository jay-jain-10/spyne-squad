"""Does the verifier catch a wrong number? Take the accepted 2025-01 output, corrupt it 8 ways, expect REJECT every time.
usage: python tools/verifier_mutation_test.py   (after `./run.sh 2025-01`)"""
import csv, json, os, shutil, subprocess, sys, tempfile
R = "runs/2025-01"
src = os.path.abspath("data/yellow_tripdata_2025-01.parquet")
rows = list(csv.DictReader(open(f"{R}/out/revenue_by_zone_payment.csv")))
head = list(rows[0].keys())

def big(rs): return max(range(len(rs)), key=lambda i: int(rs[i]["revenue_cents"]))
def m_one_cent(rs): rs[big(rs)]["revenue_cents"] = str(int(rs[big(rs)]["revenue_cents"]) + 1); rs[big(rs)]["revenue_usd"] = f"{int(rs[big(rs)]['revenue_cents'])/100:.2f}"
def m_drop_small(rs): del rs[min(range(len(rs)), key=lambda i: int(rs[i]["trips"]))]
def m_trip_plus1(rs): rs[0]["trips"] = str(int(rs[0]["trips"]) + 1)
def m_swap_rev(rs):  # swap revenue between two cells, grand total unchanged
    a, b = rs[0], rs[1]; a["revenue_cents"], b["revenue_cents"] = b["revenue_cents"], a["revenue_cents"]; a["revenue_usd"], b["revenue_usd"] = b["revenue_usd"], a["revenue_usd"]
def m_label_swap(rs):
    for r in rs:
        if r["payment_type_code"] == "1": r["payment_type"] = "Cash"
def m_dup_key(rs): rs.append(dict(rs[0]))
def m_usd_mismatch(rs): rs[0]["revenue_usd"] = "1.00"
def m_scale(rs):
    for r in rs: r["revenue_cents"] = str(int(r["revenue_cents"]) * 100); r["revenue_usd"] = f"{int(r['revenue_cents'])/100:.2f}"
def m_borough(rs):
    for r in rs:
        if r["borough"] == "Manhattan": r["borough"] = "Brooklyn"
def m_unmapped_unapproved(rs):  # relabel a real zone as UNMAPPED with no amendment approving it
    for r in rs:
        if r["pickup_location_id"] == "1": r["pickup_zone"] = "UNMAPPED_ZONE_1"; r["borough"] = ""
def m_whitespace_int(rs): rs[0]["trips"] = " " + rs[0]["trips"] + " "
MUT = [m_borough, m_unmapped_unapproved, m_whitespace_int, m_one_cent, m_drop_small, m_trip_plus1, m_swap_rev, m_label_swap, m_dup_key, m_usd_mismatch, m_scale]

def verify(rs):
    d = tempfile.mkdtemp()
    with open(f"{d}/output.csv", "w", newline="") as f:
        w = csv.DictWriter(f, head); w.writeheader(); w.writerows(rs)
    for s, n in [("contract/contract.json", "contract.json"), (f"{R}/amendments.json", "amendments.json"), ("contract/taxi_zone_lookup.csv", "zones.csv")]:
        shutil.copy(s, f"{d}/{n}")
    subprocess.run([sys.executable, "-I", os.path.abspath("verifier/verify.py"), "--output", "output.csv", "--contract", "contract.json", "--amendments", "amendments.json", "--zones", "zones.csv",
                    "--source", src, "--month", "2025-01", "--verdict", "v.json"], cwd=d, check=True, env={"PATH": os.environ["PATH"]})
    return json.load(open(f"{d}/v.json"))

base = verify([dict(r) for r in rows]); print("unmutated  accept=%s" % base["accept"]); assert base["accept"]
bad = 0
for m in MUT:
    rs = [dict(r) for r in rows]; m(rs); v = verify(rs)
    print(f"{m.__name__:16s} accept={v['accept']!s:5} failed={v['failed']}"); bad += v["accept"]
# amendment tampering: fabricated approvals must not be accepted
import copy
am = json.load(open(f"{R}/amendments.json"))
for name, patch in [("fabricated_payment_bucket", {"payment_buckets": [99]}), ("fabricated_zone_bucket", {"zone_bucket": True}),
                    ("fake_component", {"add_components": ["cbd_congestion_fee", "VendorID"]})]:
    json.dump({**am, **patch}, open("/tmp/_am.json", "w")); d = tempfile.mkdtemp()
    with open(f"{d}/output.csv", "w", newline="") as f:
        w = csv.DictWriter(f, head); w.writeheader(); w.writerows(rows)
    for sp, n in [("contract/contract.json", "contract.json"), ("/tmp/_am.json", "amendments.json"), ("contract/taxi_zone_lookup.csv", "zones.csv")]: shutil.copy(sp, f"{d}/{n}")
    subprocess.run([sys.executable, "-I", os.path.abspath("verifier/verify.py"), "--output", "output.csv", "--contract", "contract.json", "--amendments", "amendments.json", "--zones", "zones.csv",
                    "--source", src, "--month", "2025-01", "--verdict", "v.json"], cwd=d, check=True, env={"PATH": os.environ["PATH"]})
    v = json.load(open(f"{d}/v.json")); print(f"{name:26s} accept={v['accept']!s:5} failed={v['failed']}"); bad += v["accept"]
print("MISSED MUTATIONS:", bad); sys.exit(1 if bad else 0)
