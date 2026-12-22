"""AGENT 3 — Builder. Owns: produce revenue_by_zone_payment.csv from the contract (+ sentinel amendments).
Sees verifier feedback only as {failed check ids, numeric deltas} — never the verifier's code or data path."""
from __future__ import annotations
import csv, os
import duckdb
from .scout import month_window, q

# failed check id -> ordered remedies the builder may try. Anything else => no remedy => escalate.
# A remedy is only chosen if it would CHANGE the build (scope_month is a no-op when scope is already on).
NUMERIC_FAILS = ["V2_TRIPS", "V3_REVENUE", "V4_CELLS"]
REPAIR_LEVERS = {fid: ["scope_month", "fresh_connection"] for fid in NUMERIC_FAILS}
DEFAULT_LEVERS = {"scope_month": True}


def diagnose(tools, step, source, month, feedback, levers, ts_col="tpep_pickup_datetime"):
    """Use ONLY the verifier's feedback numbers plus the builder's own tools to pick a remedy.
    If the trip-count overshoot equals the number of source rows outside the month window, the month filter is the bug."""
    v2 = next((f for f in feedback if f["check"] == "V2_TRIPS"), None)
    if v2 is None or not isinstance(v2["expected"], int):
        return None
    start, end = month_window(month)
    _, r = tools.sql(step, "diagnosis: rows outside the month window", f"select count(*) from read_parquet(?) where not coalesce({q(ts_col)} >= ? and {q(ts_col)} < ?, false)", [source, start, end])
    overshoot = v2["actual"] - v2["expected"]
    if overshoot > 0 and overshoot == r[0][0] and not levers.get("scope_month", True):
        return {"remedy": "scope_month", "reason": f"trip overshoot {overshoot} == {r[0][0]} source rows outside {month}: month filter is off"}
    return None


def choose_levers(prev_levers, failed_ids, hint=None):
    """Repair policy: a diagnosed remedy first, else the next generic remedy that actually changes the build."""
    lev = dict(prev_levers)
    if hint and hint["remedy"] == "scope_month":
        return {**lev, "scope_month": True}, "scope_month"
    for fid in failed_ids:
        for remedy in REPAIR_LEVERS.get(fid, []):
            if remedy == "scope_month" and not lev.get("scope_month", True):
                return {**lev, "scope_month": True}, remedy
            if remedy == "fresh_connection" and not lev.get("fresh_connection"):
                return {**lev, "fresh_connection": True}, remedy  # rebuild on a clean engine/connection: remedy for transient state corruption
    return lev, None


def tools_cols(tools, source):
    return {r[0] for r in tools.con.execute("select column_name from (describe select * from read_parquet(?))", [source]).fetchall()}


def build(tools, step, source, month, contract, amend, lookup_path, out_dir, levers, fault, attempt):
    A = amend.get("aliases", {})
    fare_actual = A.get("fare_amount", "fare_amount")  # informational column; if absent in a month the sentinel has flagged COMPONENT_MISSING and fare is reported as 0
    col = lambda canon: q(A.get(canon, canon))
    ts, pu, pay = (col(c) for c in ("tpep_pickup_datetime", "PULocationID", "payment_type"))
    tot, tip = (f"cast({col(c)} as double)" for c in ("total_amount", "tip_amount"))  # DECIMAL-safe
    start, end = month_window(month)
    scope_on = levers.get("scope_month", True)  # fault leak_out_of_month starts the builder with this lever OFF (see orchestrator); repair flips it
    if levers.get("fresh_connection"):
        tools.con = duckdb.connect()
    where = f"{ts} >= TIMESTAMP '{start}' AND {ts} < TIMESTAMP '{end}'" if scope_on else "true"
    have_fare = fare_actual in tools_cols(tools, source)
    fare_sql = f"sum(cast(round(coalesce({q(fare_actual)},0)*100) as bigint))" if have_fare else "cast(0 as bigint)"
    cols, rows = tools.sql(step, "aggregate revenue cents by zone x payment", f"""
        select coalesce(cast({pu} as integer), -1) as pickup_location_id,
               coalesce(cast({pay} as integer), -1) as payment_type_code,
               count(*) as trips,
               sum(cast(round(coalesce({tot},0)*100) as bigint) - cast(round(coalesce({tip},0)*100) as bigint)) as revenue_cents,
               {fare_sql} as fare_cents
        from read_parquet(?) where {where} group by 1,2 order by 1,2""", [source])
    if scope_on:
        _, out_rows = tools.sql(step, "rows out of scope (reported, not dropped silently)", f"select count(*) from read_parquet(?) where not coalesce(({where}), false)", [source])
        excluded = out_rows[0][0]
    else:
        excluded = 0
    zones = {int(r["LocationID"]): r for r in csv.DictReader(open(lookup_path))}
    pay_lbl = contract["payment_types"]
    final = []
    for z, p, n, rc, fc in rows:
        if z == -1:
            zname, boro = "NULL_ZONE", ""
        elif z in zones:
            zname, boro = zones[z]["Zone"], zones[z]["Borough"]
        else:
            zname, boro = f"UNMAPPED_ZONE_{z}", ""
        plabel = "MISSING" if p == -1 else pay_lbl.get(str(p), f"UNMAPPED_CODE_{p}")
        final.append([z, zname, boro, p, plabel, n, int(rc), int(fc)])
    if fault in ("corrupt_amounts", "leak_then_corrupt") and final:  # deterministic builder bug no lever can fix: proves retries are bounded and end in refusal
        big = max(final, key=lambda r: r[6])
        big[6] = int(big[6] * 1.01)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "revenue_by_zone_payment.csv")
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["pickup_location_id", "pickup_zone", "borough", "payment_type_code", "payment_type", "trips", "revenue_cents", "revenue_usd", "fare_cents", "fare_usd"])
        for r in final:
            w.writerow(r[:7] + [f"{r[6] / 100:.2f}", r[7], f"{r[7] / 100:.2f}"])
    claims = {"cells": len(final), "total_trips": sum(r[5] for r in final), "total_revenue_cents": sum(r[6] for r in final),
              "excluded_out_of_scope_rows": excluded, "levers": {k: v for k, v in levers.items() if not k.startswith("_")}}
    return path, claims
