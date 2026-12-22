"""AGENT 1 — Scout. Owns: facts about the file. Runs SQL, makes NO judgements about drift or revenue."""
from __future__ import annotations
import datetime as dt, os
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ..state import sha256_file

NUMERIC = ("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "FLOAT", "DOUBLE", "DECIMAL")


def month_window(month):
    y, m = map(int, month.split("-"))
    start = dt.datetime(y, m, 1)
    end = dt.datetime(y + (m == 12), 1 if m == 12 else m + 1, 1)
    return start, end


def type_class(t):
    t = t.upper()
    if t.startswith("TIMESTAMP"):
        return "timestamp"
    if t.startswith(NUMERIC):
        return "integer" if t.startswith(("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT")) else "number"
    return "other"


def q(c):
    return '"' + c.replace('"', '""') + '"'


def profile(tools, step, source, month, contract, lookup_path):
    cols_t = dict(tools.sql(step, "describe schema", "select column_name, column_type from (describe select * from read_parquet(?))", [source])[1])
    lower = {c.lower(): c for c in cols_t}
    req = {}
    for canon in contract["required_columns"]:
        a = lower.get(canon.lower())
        if a:
            req[canon] = a
    prof = {"source": (os.path.relpath(source, REPO) if os.path.abspath(source).startswith(REPO) else os.path.basename(source)), "sha256": sha256_file(source), "schema": cols_t, "required_resolved": req}
    if len(req) < len(contract["required_columns"]):
        prof["incomplete"] = True  # sentinel will STOP; no point scanning with missing columns
        return prof
    for canon, want in contract["required_columns"].items():  # wrong types would crash the SQL below; hand them to the sentinel instead
        got = type_class(cols_t[req[canon]])
        if "TIME ZONE" in cols_t[req[canon]].upper():  # tz-aware timestamps make "calendar month" host-timezone dependent: refuse instead of guessing
            prof["incomplete"] = True
            return prof
        if not (got == want or (want == "number" and got in ("integer", "number"))):
            prof["incomplete"] = True
            return prof
    ts, pu, pay = (q(req[k]) for k in ("tpep_pickup_datetime", "PULocationID", "payment_type"))
    tot, tip = (f"cast({q(req[k])} as double)" for k in ("total_amount", "tip_amount"))  # DECIMAL money -> DOUBLE so results are JSON-safe
    start, end = month_window(month)
    opt = [lower[k] for k in ("vendorid", "tpep_dropoff_datetime", "dolocationid") if k in lower]
    extra_key = "".join(", " + q(c) for c in opt)
    scope = f"{ts} >= TIMESTAMP '{start}' AND {ts} < TIMESTAMP '{end}'"
    _, r = tools.sql(step, "scope + null + shape stats", f"""
        select count(*), count(*) filter (where {scope}),
               cast(min({ts}) as varchar), cast(max({ts}) as varchar),
               count(*) filter (where {scope} and ({ts} is null or {pu} is null or {pay} is null or {tot} is null or {tip} is null)),
               median({tot}) filter (where {scope}),
               count(*) filter (where {scope} and {tot} < 0),
               count(*) filter (where {scope} and {pay} = 1),
               sum(cast(round(coalesce({tot},0)*100) as bigint) - cast(round(coalesce({tip},0)*100) as bigint)) filter (where {scope}),
               count(*) filter (where {scope} and {tot} is null), count(*) filter (where {scope} and {tip} is null),
               count(distinct cast({ts} as date)) filter (where {scope}),
               (select count(*) from (select {ts}, {pu}, {pay}, {tot}, {tip}{extra_key} from read_parquet(?) where {scope}))
                 - (select count(*) from (select distinct {ts}, {pu}, {pay}, {tot}, {tip}{extra_key} from read_parquet(?) where {scope}))
        from read_parquet(?)""", [source, source, source])
    n, n_in, tmin, tmax, nulls, med, neg, credit, rev_c, null_tot, null_tip, days_covered, dup_rows = r[0]
    prof.update(null_total_rows=null_tot, null_tip_rows=null_tip, days_covered=days_covered, days_in_month=(end - start).days, duplicate_rows=dup_rows, dedup_key_extra=opt, rows=n, rows_in_month=n_in, ts_min=str(tmin), ts_max=str(tmax), required_null_rows=nulls, median_total_amount=med,
                negative_total_rows=neg, credit_rows=credit, revenue_cents=int(rev_c or 0),
                mean_revenue_per_trip=(rev_c / 100 / n_in) if n_in else None)
    _, rows = tools.sql(step, "payment code distribution", f"select {pay}, count(*) from read_parquet(?) where {scope} group by 1 order by 1", [source])
    prof["payment_codes"] = {str(k): v for k, v in rows}
    fare = lower.get("fare_amount")
    _, r = tools.sql(step, "semantic cross-checks: tip share and mean fare by payment code", f"""
        select sum({tip}) filter (where {pay}=2) / nullif(sum({tot}) filter (where {pay}=2),0),
               sum({tip}) filter (where {pay}=1) / nullif(sum({tot}) filter (where {pay}=1),0),
               {f"avg(cast({q(fare)} as double)) filter (where {pay}=2) / nullif(avg(cast({q(fare)} as double)) filter (where {pay}=1),0)" if fare else "null"}
        from read_parquet(?) where {scope}""", [source])
    prof["cash_tip_share"], prof["credit_tip_share"], prof["cash_credit_fare_ratio"] = r[0]
    _, rows = tools.sql(step, "pickup zone ids absent from lookup", f"""
        select {pu}, count(*) from read_parquet(?) where {scope}
          and {pu} not in (select LocationID from read_csv(?, header=true)) group by 1""", [source, lookup_path])
    prof["unmapped_zone_rows"] = {str(k): v for k, v in rows}
    # column sums in scope for every numeric column outside the required set (gap evidence)
    num_cols = [c for c, t in cols_t.items() if type_class(t) in ("integer", "number") and c not in req.values()]
    if num_cols:
        sel = ", ".join(f"sum(cast(round(coalesce({q(c)},0)*100) as bigint)) filter (where {scope})" for c in num_cols)
        _, r = tools.sql(step, "numeric column sums (cents) in scope", f"select {sel} from read_parquet(?)", [source])
        prof["column_sums_cents"] = {c: int(v or 0) for c, v in zip(num_cols, r[0])}
    else:
        prof["column_sums_cents"] = {}
    # --- extra profile for the sentinel: daily coverage, airport/zone sanity, component nulls, new categorical columns
    _, r = tools.sql(step, "daily row counts: min day / median day", f"""
        with d as (select cast({ts} as date) dd, count(*) n from read_parquet(?) where {scope} group by 1)
        select min(n)::double / nullif(median(n),0) from d""", [source])
    prof["daily_min_over_median"] = r[0][0]
    air = lower.get("airport_fee")
    if air:
        _, r = tools.sql(step, "airport-fee rows: share picked up in JFK/LGA zones (132,138)", f"""
            select count(*), count(*) filter (where {pu} in (132,138)) from read_parquet(?) where {scope} and {q(air)} > 0""", [source])
        prof["airport_rows"], prof["airport_zone_rows"] = r[0]
    else:
        prof["airport_rows"], prof["airport_zone_rows"] = 0, 0
    comps = [lower[c.lower()] for c in contract["known_component_columns"] if c.lower() in lower]
    if comps:
        sel = ", ".join(f"count(*) filter (where {q(c)} is null)" for c in comps)
        _, r = tools.sql(step, "null counts of component columns in scope", f"select {sel} from read_parquet(?) where {scope}", [source])
        prof["component_null_rows"] = {c: int(v) for c, v in zip(comps, r[0])}
    else:
        prof["component_null_rows"] = {}
    known_l = {k.lower() for k in list(contract["known_component_columns"]) + list(contract["other_known_columns"]) + list(contract["required_columns"])}
    prof["new_categorical"] = {}
    for c, t in cols_t.items():
        if c.lower() in known_l or type_class(t) != "other":
            continue
        _, r = tools.sql(step, f"new non-numeric column '{c}': coverage and revenue share", f"""
            select count(*) filter (where {q(c)} is not null and cast({q(c)} as varchar) <> ''),
                   sum(cast(round(coalesce({tot},0)*100) as bigint) - cast(round(coalesce({tip},0)*100) as bigint)) filter (where {q(c)} is not null and cast({q(c)} as varchar) <> '')
            from read_parquet(?) where {scope}""", [source])
        _, top = tools.sql(step, f"top values of '{c}'", f"select cast({q(c)} as varchar), count(*) from read_parquet(?) where {scope} and {q(c)} is not null group by 1 order by 2 desc limit 5", [source])
        prof["new_categorical"][c] = {"non_null_rows": r[0][0], "revenue_cents": int(r[0][1] or 0), "top_values": {k: v for k, v in top}}
    return prof
