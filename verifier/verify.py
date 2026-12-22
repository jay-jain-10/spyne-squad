"""AGENT 4 — Independent Verifier. Standalone script: imports NOTHING from the squad package.
Inputs (only): --output csv, --contract json, --amendments json, --zones csv, --source parquet, --month.
It never sees builder code, SQL, claims, levers or retry history. Different engine (pyarrow vs the builder's DuckDB)
and a different formulation (it recomputes every cell from raw rows; it also re-derives the gap evidence behind any amendment)."""
import argparse, csv, datetime as dt, hashlib, json, re, sys
import pyarrow as pa, pyarrow.compute as pc, pyarrow.parquet as pq


def window(month):
    y, m = map(int, month.split("-"))
    return dt.datetime(y, m, 1), dt.datetime(y + (m == 12), 1 if m == 12 else m + 1, 1)


def main():
    ap = argparse.ArgumentParser()
    for a in ("output", "contract", "amendments", "zones", "source", "month", "verdict"):
        ap.add_argument("--" + a, required=True)
    a = ap.parse_args()
    C = json.load(open(a.contract))
    AM = json.load(open(a.amendments))
    B = C["bands"]
    checks = []

    def check(cid, ok, expected, actual, why):
        checks.append({"id": cid, "pass": bool(ok), "expected": expected, "actual": actual, "why": why})

    # ---------- read the output under test
    with open(a.output) as f:
        rd = list(csv.DictReader(f))
    want_cols = ["pickup_location_id", "pickup_zone", "borough", "payment_type_code", "payment_type", "trips", "revenue_cents", "revenue_usd", "fare_cents", "fare_usd"]
    got_cols = list(rd[0].keys()) if rd else []
    INT = re.compile(r"^-?\d+$")
    strict = all(INT.match(r.get(k) or "") for r in rd for k in ("pickup_location_id", "payment_type_code", "trips", "revenue_cents", "fare_cents"))
    try:
        if not strict:
            raise ValueError("non-canonical integer field")
        cells = {(int(r["pickup_location_id"]), int(r["payment_type_code"])): (int(r["trips"]), int(r["revenue_cents"]), r) for r in rd}
        fares = {(int(r["pickup_location_id"]), int(r["payment_type_code"])): int(r["fare_cents"]) for r in rd}
        parse_ok = len(cells) == len(rd)
    except Exception as e:
        cells, fares, parse_ok = {}, {}, False
    nonpos = sum(1 for v in cells.values() if v[0] <= 0)
    fmt = lambda c: ("%d.%02d" % (abs(c) // 100, abs(c) % 100)) if c >= 0 else "-%d.%02d" % (abs(c) // 100, abs(c) % 100)
    usd_ok = all(v[2]["revenue_usd"] == fmt(v[1]) and v[2]["fare_usd"] == fmt(fares[k]) for k, v in cells.items()) if parse_ok else False
    check("V1_SHAPE", got_cols == want_cols and parse_ok and nonpos == 0 and usd_ok, "columns match, unique (zone,payment) keys, trips>0, usd==cents/100",
          {"columns_ok": got_cols == want_cols, "unique_keys": parse_ok, "nonpositive_trip_cells": nonpos, "usd_matches_cents": usd_ok}, "output is well-formed and has no duplicate grain keys")

    # ---------- independent recomputation from raw rows with pyarrow
    pf = pq.ParquetFile(a.source)
    names = pf.schema_arrow.names
    low = {n.lower(): n for n in names}
    def res(canon):
        # contract canonical name -> actual: exact, else case-insensitive. The amendment alias must agree (checked below).
        return canon if canon in names else low.get(canon.lower())
    req = {k: res(k) for k in C["required_columns"]}
    alias_ok = all((AM.get("aliases", {}).get(k, k) == v) for k, v in req.items() if v)
    check("V0_COLUMNS_RESOLVED", all(req.values()) and alias_ok, "all required columns resolvable and consistent with amendment aliases", {"resolved": req, "alias_consistent": alias_ok},
          "verifier resolves columns itself instead of trusting the builder's mapping")
    if not all(req.values()):
        return finish(a, checks)
    fare_col = res("fare_amount")
    comp_cols = [res(c) for c in C["known_component_columns"] if res(c)]
    add_cols = AM.get("add_components", [])
    opt_cols = [res(k) for k in ("VendorID", "tpep_dropoff_datetime", "DOLocationID") if res(k)]
    t = pq.read_table(a.source, columns=sorted(set(list(req.values()) + comp_cols + add_cols + opt_cols + ([fare_col] if fare_col else []))))
    ts = t[req["tpep_pickup_datetime"]]
    start, end = window(a.month)
    s_, e_ = pa.scalar(start, type=ts.type), pa.scalar(end, type=ts.type)
    inm = pc.fill_null(pc.and_(pc.greater_equal(ts, s_), pc.less(ts, e_)), False)
    def cents(colname):
        x = pc.fill_null(t[colname].cast(pa.float64()), 0.0)
        return pc.cast(pc.round(pc.multiply(x, 100.0), round_mode="half_towards_infinity"), pa.int64())
    rev = pc.subtract(cents(req["total_amount"]), cents(req["tip_amount"]))
    pu = pc.fill_null(t[req["PULocationID"]].cast(pa.int64()), -1)
    pay = pc.fill_null(t[req["payment_type"]].cast(pa.int64()), -1)
    fare = cents(fare_col) if fare_col else pa.array([0] * t.num_rows, pa.int64())
    tipc, totc = cents(req["tip_amount"]), cents(req["total_amount"])
    air_col = res("Airport_fee")
    air = cents(air_col) if air_col else pa.array([0] * t.num_rows, pa.int64())
    extra_arrays = {("k_" + c): t[c] for c in opt_cols}
    tb = pa.table({"pu": pu, "pay": pay, "rev": rev, "fare": fare, "tip": tipc, "tot": totc, "ts": ts, "air": air, **extra_arrays}).filter(inm)
    g = tb.group_by(["pu", "pay"]).aggregate([("rev", "sum"), ("rev", "count"), ("fare", "sum")]).to_pylist()
    fare_truth = {(r["pu"], r["pay"]): r["fare_sum"] for r in g}
    truth = {(r["pu"], r["pay"]): (r["rev_count"], r["rev_sum"]) for r in g}
    n_total, n_in = t.num_rows, tb.num_rows
    tot_rev_truth = sum(v[1] for v in truth.values())

    out_trips = sum(v[0] for v in cells.values())
    out_rev = sum(v[1] for v in cells.values())
    check("V2_TRIPS", out_trips == n_in, n_in, out_trips, "trip count conservation: every in-month source row is in exactly one cell (so output + out-of-month rows == all source rows: nothing vanishes)")
    check("V3_REVENUE", out_rev == tot_rev_truth, tot_rev_truth, out_rev, "grand total revenue (cents) equals independent recomputation, exact")
    bad = []
    for k in set(truth) | set(cells):
        tv, cv = truth.get(k), cells.get(k)
        if tv is None or cv is None or tv[0] != cv[0] or tv[1] != cv[1] or fare_truth.get(k) != fares.get(k):
            bad.append({"cell": list(k), "truth": [tv, fare_truth.get(k)], "output": None if cv is None else [cv[0], cv[1], fares.get(k)]})
    check("V4_CELLS", not bad, "all %d cells identical to independent recomputation" % len(truth), {"mismatched_cells": len(bad), "examples": bad[:5]},
          "cell-by-cell comparison of every (zone, payment) cell, not a sample")

    # ---------- labels
    zrows = {int(r["LocationID"]): r for r in csv.DictReader(open(a.zones))}
    pay_names = C["payment_types"]
    lab_bad = []
    for (z, p), v in cells.items():
        r = v[2]
        ez, eb = ("NULL_ZONE", "") if z == -1 else ((zrows[z]["Zone"], zrows[z]["Borough"]) if z in zrows else ("UNMAPPED_ZONE_%d" % z, ""))
        ep = "MISSING" if p == -1 else pay_names.get(str(p), "UNMAPPED_CODE_%d" % p)
        if r["pickup_zone"] != ez or r["payment_type"] != ep or r["borough"] != eb:
            lab_bad.append({"zone": z, "pay": p, "zone_label": r["pickup_zone"], "borough": r["borough"], "pay_label": r["payment_type"]})
    # governance of UNMAPPED buckets: derived from raw data, not from the amendment
    unm_zone_rows = sum(n for (z, _p), (n, _r) in truth.items() if z != -1 and z not in zrows)
    unm_pay_codes = sorted({p for (_z, p) in truth if p != -1 and str(p) not in pay_names})
    unm_pay_rows = sum(n for (_z, p), (n, _r) in truth.items() if p != -1 and str(p) not in pay_names)
    gov_ok = (bool(AM.get("zone_bucket")) == (unm_zone_rows > 0)
              and sorted(int(x) for x in AM.get("payment_buckets", [])) == unm_pay_codes
              and unm_zone_rows / max(n_in, 1) <= B["unmapped_zone_share_max"] and unm_pay_rows / max(n_in, 1) <= B["unmapped_payment_share_max"])
    if not gov_ok:
        lab_bad.append({"unmapped_governance": {"zone_rows": unm_zone_rows, "payment_codes": unm_pay_codes, "amendment_zone_bucket": AM.get("zone_bucket"), "amendment_payment_buckets": AM.get("payment_buckets")}})
    check("V5_LABELS", not lab_bad, "zone/borough/payment labels equal contract lookup; UNMAPPED_* rows exist iff an amendment approves them and their share is within contract bands", {"bad": lab_bad[:5], "n": len(lab_bad)},
          "labels cannot silently disagree with codes (e.g. cash vs credit swap)")

    # ---------- plausibility bands re-derived by verifier from raw data
    mean_rev = tot_rev_truth / 100 / max(n_in, 1)  # from SOURCE rows, not from the output under test
    neg_share = pc.sum(pc.cast(pc.less(tb["rev"], 0), pa.int64())).as_py() / max(n_in, 1)
    out_share = (n_total - n_in) / max(n_total, 1)
    credit = pc.sum(pc.cast(pc.equal(tb["pay"], 1), pa.int64())).as_py() / max(n_in, 1)
    def tip_share(code):
        m = pc.equal(tb["pay"], code)
        tot_ = pc.sum(pc.filter(tb["tot"], m)).as_py() or 0
        return (pc.sum(pc.filter(tb["tip"], m)).as_py() or 0) / tot_ if tot_ else None
    def mean_fare(code):
        m = pc.equal(tb["pay"], code)
        v = pc.mean(pc.filter(tb["fare"], m)).as_py()
        return v
    cash_tip, credit_tip = tip_share(2), tip_share(1)
    mf2, mf1 = mean_fare(2), mean_fare(1)
    fare_ratio = (mf2 / mf1) if (mf1 and mf2 is not None and fare_col) else None
    sem_ok = (cash_tip is not None and cash_tip <= B["cash_tip_share_max"]) and (credit_tip is not None and B["credit_tip_share"][0] <= credit_tip <= B["credit_tip_share"][1]) \
        and (fare_ratio is None or B["cash_credit_fare_ratio"][0] <= fare_ratio <= B["cash_credit_fare_ratio"][1])
    ok = sem_ok and B["mean_revenue_per_trip"][0] <= mean_rev <= B["mean_revenue_per_trip"][1] and B["credit_card_share"][0] <= credit <= B["credit_card_share"][1] \
        and neg_share <= B["negative_total_share_max"] and out_share <= B["out_of_month_share_max"] and B["rows"][0] <= n_in <= B["rows"][1]
    check("V6_SOURCE_PLAUSIBLE", ok, "bands from contract", {"rows": n_in, "mean_revenue_per_trip": round(mean_rev, 2), "credit_share": round(credit, 4),
                                                         "negative_share": round(neg_share, 4), "out_of_month_share": round(out_share, 6),
                                                         "cash_tip_share": cash_tip and round(cash_tip, 5), "credit_tip_share": credit_tip and round(credit_tip, 4), "cash_credit_fare_ratio": fare_ratio and round(fare_ratio, 3)},
          "re-derives plausibility bands from raw source rows (units, semantics); this repeats the sentinel check independently, it does not test output cells (V3/V4 do)")

    # ---------- V9: source-level semantic checks, independent re-derivation of what the sentinel gates on
    days = pc.value_counts(pc.cast(tb["ts"], pa.date32())).to_pylist()
    dcounts = sorted(d["counts"] for d in days)
    med_day = dcounts[len(dcounts) // 2] if dcounts else 0
    ny, nm = int(a.month[:4]), int(a.month[5:])
    dim = (window(a.month)[1] - window(a.month)[0]).days
    min_over_med = (dcounts[0] / med_day) if med_day else 0
    keys = ["ts", "pu", "pay", "tot", "tip"] + [c for c in tb.column_names if c.startswith("k_")]
    dup_rows = n_in - tb.group_by(keys).aggregate([]).num_rows
    med_total = (pc.quantile(tb["tot"], 0.5)[0].as_py() or 0) / 100
    codes = {int(r["values"]): r["counts"] for r in pc.value_counts(tb["pay"]).to_pylist() if r["values"] is not None}
    mix_bad = {str(k): round(codes.get(int(k), 0) / max(n_in, 1), 4) for k, mx in B["payment_code_share_max"].items() if codes.get(int(k), 0) / max(n_in, 1) > mx}
    cash_sh = codes.get(2, 0) / max(n_in, 1)
    air_rows = pc.sum(pc.cast(pc.greater(tb["air"], 0), pa.int64())).as_py() or 0
    air_zone = pc.sum(pc.cast(pc.and_(pc.greater(tb["air"], 0), pc.or_(pc.equal(tb["pu"], 132), pc.equal(tb["pu"], 138))), pa.int64())).as_py() or 0
    air_share = air_zone / air_rows if air_rows else None
    v9_ok = (len(dcounts) == dim and min_over_med >= B["daily_min_over_median_min"] and dup_rows / max(n_in, 1) <= B["duplicate_share_max"]
             and B["median_total_amount"][0] <= med_total <= B["median_total_amount"][1] and not mix_bad and cash_sh >= B["cash_share_min"]
             and (air_rows < B["airport_rows_min_for_check"] or air_share >= B["airport_zone_share_min"]))
    check("V9_SOURCE_SEMANTICS", v9_ok, "every calendar day present (thinnest >= %.0f%% of median day), duplicates <= %.1f%%, median fare in band, payment mix in band, airport-fee trips in JFK/LGA zones >= %.0f%%" % (
        B["daily_min_over_median_min"] * 100, B["duplicate_share_max"] * 100, B["airport_zone_share_min"] * 100),
          {"days_present": len(dcounts), "days_in_month": dim, "thinnest_over_median": round(min_over_med, 3), "duplicate_rows": dup_rows, "median_total": round(med_total, 2),
           "payment_codes_over_max": mix_bad, "cash_share": round(cash_sh, 4), "airport_rows": air_rows, "airport_zone_share": air_share and round(air_share, 3)},
          "re-derives the sentinel's coverage/duplicate/mix/zone gates from raw rows, so a sentinel miss is not a verifier miss")

    # ---------- amendments are only accepted with independently re-derived evidence
    gap = out_rev
    comps_sum = 0
    for c in comp_cols:
        comps_sum += pc.sum(pc.filter(cents(c), inm)).as_py() or 0
    gap0 = tot_rev_truth - comps_sum
    ev, ok7 = {}, True
    gap = gap0
    for c in add_cols:
        s = pc.sum(pc.filter(cents(c), inm)).as_py() or 0
        new = gap - s
        good = s != 0 and abs(new) <= B["component_explains_gap_ratio"] * abs(gap)
        ev[c] = {"gap_before": round(gap / max(tot_rev_truth, 1), 5), "gap_after": round(new / max(tot_rev_truth, 1), 5), "explains": good}
        ok7 &= good
        gap = new
    gap_ratio = gap / tot_rev_truth if tot_rev_truth else float("inf")
    ok7 &= abs(gap_ratio) <= B["aggregate_gap_abs_max"]
    typ_ok = set(AM.keys()) <= {"aliases", "add_components", "ignored_columns", "payment_buckets", "zone_bucket", "evidence", "note"}
    check("V7_FEE_AMENDMENTS", ok7 and typ_ok, "every added component re-explains the gap; final gap within ±%.0f%%" % (B["aggregate_gap_abs_max"] * 100),
          {"final_gap_ratio": round(gap_ratio, 5), "components": ev, "amendment_types_allowed": typ_ok},
          "each added fee component is re-proven from raw data; alias/bucket amendments are checked in V0/V5")

    return finish(a, checks, {"source_rows": n_total, "in_month_rows": n_in, "out_of_month_rows": n_total - n_in, "independent_total_revenue_cents": tot_rev_truth, "cells": len(truth)})


def finish(a, checks, facts=None):
    failed = [c["id"] for c in checks if not c["pass"]]
    v = {"output_sha256": hashlib.sha256(open(a.output, "rb").read()).hexdigest(), "accept": not failed, "failed": failed, "checks": checks, "facts": facts or {}}
    json.dump(v, open(a.verdict, "w"), indent=2, default=str)
    return 0


if __name__ == "__main__":
    sys.exit(main())
