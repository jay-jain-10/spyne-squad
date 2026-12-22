"""AGENT 2 — Drift Sentinel. Owns: compare profile to contract, decide PASS / ADAPT / STOP.
It is the only agent allowed to amend the contract, and only via a typed, evidence-carrying amendment list.
It never touches revenue numbers."""
from __future__ import annotations
import difflib
from .scout import type_class


def assess(prof, contract, month):
    F = []  # findings
    def add(code, sev, msg, **ev):
        F.append({"code": code, "severity": sev, "message": msg, "evidence": ev})

    am = {"aliases": {}, "add_components": [], "ignored_columns": [], "payment_buckets": [], "zone_bucket": False, "evidence": {}}
    cols = prof["schema"]
    lower = {c.lower(): c for c in cols}
    B = contract["bands"]

    # --- 1. required columns: present? renamed by case? right type?
    for canon, want in contract["required_columns"].items():
        if canon not in cols:
            a = lower.get(canon.lower())
            if a:
                am["aliases"][canon] = a
                add("COL_RENAMED_CASE", "adapt", f"required column '{canon}' now spelled '{a}'", canonical=canon, actual=a)
            else:
                sugg = difflib.get_close_matches(canon, list(cols), n=3, cutoff=0.4)
                add("COL_MISSING", "stop", f"required column '{canon}' absent; refusing to guess a replacement", canonical=canon, closest_names=sugg)
                continue
        actual = am["aliases"].get(canon, canon)
        if "TIME ZONE" in cols[actual].upper():
            add("TYPE_TZ_AWARE", "stop", f"column '{actual}' is timezone-aware ({cols[actual]}); calendar-month membership would depend on the host timezone. Refusing to guess.", column=actual)
            continue
        got = type_class(cols[actual])
        ok = got == want or (want == "number" and got in ("integer", "number")) or (want == "integer" and got == "integer")
        if not ok:
            add("TYPE_CHANGE", "stop", f"required column '{actual}' is {cols[actual]} ({got}), contract expects {want}", column=actual, type=cols[actual])
    if prof.get("incomplete") or any(f["severity"] == "stop" for f in F):
        return _decide(F, am)

    n0 = prof["rows_in_month"]
    if n0 == 0 or (prof["rows"] - n0) / max(prof["rows"], 1) > 0.5:
        add("WRONG_MONTH", "stop", (f"only {n0} of {prof['rows']} rows have pickup in {month}; file covers {prof['ts_min']} .. {prof['ts_max']}. Wrong file for the requested month?" if prof["rows"] else "file has no rows"),
            rows=prof["rows"], rows_in_month=n0, ts_min=prof["ts_min"], ts_max=prof["ts_max"])
        return _decide(F, am)

    # --- 2. component columns: rename / missing / new
    known = set(contract["known_component_columns"]) | set(contract["other_known_columns"]) | set(contract["required_columns"])
    comps = []
    for c in contract["known_component_columns"]:
        a = c if c in cols else lower.get(c.lower())
        if a is None:
            add("COMPONENT_MISSING", "adapt", f"known component '{c}' absent; revenue formula does not use it, gap check decides", column=c)
        else:
            if a != c:
                am["aliases"][c] = a
                add("COL_RENAMED_CASE", "adapt", f"component '{c}' now spelled '{a}'", canonical=c, actual=a)
            comps.append(a)
    known_l = {k.lower() for k in known}
    extras = [c for c in cols if c.lower() not in known_l]
    gone = [c for c in contract["other_known_columns"] if c.lower() not in lower]
    for c in gone:
        add("OTHER_COLUMN_MISSING", "adapt", f"non-revenue column '{c}' no longer present (not used by the revenue formula)", column=c)
    rev_c = prof["revenue_cents"]
    sums = prof["column_sums_cents"]
    gap = rev_c - sum(sums.get(c, 0) for c in comps)  # cents; positive => components under-explain total
    gap_ratio = gap / rev_c if rev_c else float("nan")
    am["evidence"]["gap_before_extras"] = {"gap_cents": gap, "gap_ratio": round(gap_ratio, 5)}
    for c in extras:
        t = type_class(cols[c])
        if t not in ("integer", "number"):
            am["ignored_columns"].append(c)
            if prof.get("new_categorical", {}).get(c, {}).get("non_null_rows", 0) > B["categorical_flag_row_share"] * max(prof["rows_in_month"], 1):
                continue  # reported once, with shares, as COL_ADDED_CATEGORICAL_MATERIAL
            add("COL_ADDED_NONNUMERIC", "adapt", f"new non-numeric column '{c}' ignored (not in revenue definition)", column=c, type=cols[c])
            continue
        s = sums.get(c, 0)
        new_gap = gap - s
        improves = rev_c and abs(new_gap) <= B["component_explains_gap_ratio"] * abs(gap) and s != 0
        if improves:
            am["add_components"].append(c)
            am["evidence"][c] = {"sum_cents": s, "gap_ratio_before": round(gap / rev_c, 5), "gap_ratio_after": round(new_gap / rev_c, 5)}
            add("COL_ADDED_EXPLAINS_GAP", "adapt", f"new numeric column '{c}' reduces aggregate gap {gap/rev_c:+.2%} -> {new_gap/rev_c:+.2%}; recorded as a fee component already inside total_amount",
                column=c, sum_usd=s / 100, gap_before=gap_ratio, gap_after=new_gap / rev_c)
            gap = new_gap
        elif rev_c and abs(s) / abs(rev_c) > B["unexplained_column_share_max"]:
            add("COL_ADDED_UNEXPLAINED_MATERIAL", "stop", f"new numeric column '{c}' sums to {s / rev_c:.2%} of revenue (> {B['unexplained_column_share_max']:.1%}) and does not explain the gap; its meaning is unknown",
                column=c, sum_usd=s / 100, share=s / rev_c)
        else:
            am["ignored_columns"].append(c)
            add("COL_ADDED_UNEXPLAINED", "adapt", f"new numeric column '{c}' does NOT explain the gap; ignored. Revenue = total_amount - tip is unaffected. Needs human review.",
                column=c, sum_usd=s / 100)
    gap_ratio = gap / rev_c if rev_c else float("nan")
    if not (abs(gap_ratio) <= B["aggregate_gap_abs_max"]):
        add("GAP_BREACH", "stop", f"aggregate gap between total_amount-tip and known components is {gap_ratio:+.2%} (band ±{B['aggregate_gap_abs_max']:.0%}) after adaptation: an unexplained money column or changed semantics",
            gap_ratio=gap_ratio)
    else:
        add("GAP_OK", "info", f"aggregate gap {gap_ratio:+.2%} within ±{B['aggregate_gap_abs_max']:.0%}", gap_ratio=gap_ratio)

    # --- 3. distribution / volume bands (semantic drift detectors)
    n_in = prof["rows_in_month"]
    def band(code, name, v, lo, hi):
        if v is None or not (lo <= v <= hi):
            pct = hi <= 1
            f = (lambda x: f"{x:.2%}") if pct else (lambda x: f"{x:,.2f}".rstrip("0").rstrip("."))
            add(code, "stop", f"{name} = {'missing' if v is None else f(v)} outside contract band [{f(lo)}, {f(hi)}]", value=v, band=[lo, hi])
        else:
            add(code + "_OK", "info", f"{name} = {v:.4g} within [{lo}, {hi}]", value=v)
    band("BAND_ROWS", "rows in month", n_in, *B["rows"])
    band("BAND_MEDIAN_TOTAL", "median total_amount", prof["median_total_amount"], *B["median_total_amount"])
    band("BAND_MEAN_REV", "mean revenue per trip", prof["mean_revenue_per_trip"], *B["mean_revenue_per_trip"])
    band("BAND_CREDIT_SHARE", "credit-card (code 1) share", prof["credit_rows"] / n_in if n_in else None, *B["credit_card_share"])
    for code, name, v, mx in [
        ("BAND_NEGATIVE", "negative total share", prof["negative_total_rows"] / max(n_in, 1), B["negative_total_share_max"]),
        ("BAND_OUT_OF_MONTH", "out-of-month row share", (prof["rows"] - n_in) / max(prof["rows"], 1), B["out_of_month_share_max"]),
        ("BAND_NULLS", "null share in required columns", prof["required_null_rows"] / max(n_in, 1), B["required_null_share_max"]),
    ]:
        if v > mx:
            add(code, "stop", f"{name} = {v:.4%} above max {mx:.4%}", value=v, max=mx)
        else:
            add(code + "_OK", "info", f"{name} = {v:.4%} <= {mx:.4%}", value=v)

    # --- 3b. coverage, duplication, payment mix, nulls
    miss = prof["days_in_month"] - prof["days_covered"]
    dm = prof["daily_min_over_median"]
    if miss > B["days_missing_max"] or dm is None or dm < B["daily_min_over_median_min"]:
        add("PARTIAL_MONTH", "stop", f"pickups cover {prof['days_covered']} of {prof['days_in_month']} calendar days; thinnest day has {dm if dm is None else round(dm, 2)} x the median day's rows (min {B['daily_min_over_median_min']}): missing or truncated day(s)",
            days_covered=prof["days_covered"], days_in_month=prof["days_in_month"], daily_min_over_median=dm)
    else:
        add("COVERAGE_OK", "info", f"pickups cover {prof['days_covered']}/{prof['days_in_month']} days; thinnest day = {dm:.2f} x median")
    if prof["airport_rows"] >= B["airport_rows_min_for_check"]:
        az = prof["airport_zone_rows"] / prof["airport_rows"]
        if az < B["airport_zone_share_min"]:
            add("ZONE_IDS_SUSPECT", "stop", f"only {az:.1%} of airport-fee trips are picked up in JFK/LGA zones (132,138); expected >= {B['airport_zone_share_min']:.0%}. Zone ids may be renumbered; every zone label would be wrong.", share=az)
        else:
            add("ZONE_IDS_OK", "info", f"{az:.1%} of airport-fee trips are in JFK/LGA zones")
    for c_, nn in prof["component_null_rows"].items():
        if nn / max(n_in, 1) > B["component_null_share_flag"]:
            add("COMPONENT_NULLS", "info", f"component '{c_}' is NULL on {nn / n_in:.1%} of in-month rows (treated as 0 in the gap check; revenue uses total_amount and is unaffected). Likely a vendor/segment that does not report it.", column=c_, null_share=nn / n_in)
    for c_, v in prof["new_categorical"].items():
        rs = v["non_null_rows"] / max(n_in, 1)
        rv = v["revenue_cents"] / prof["revenue_cents"] if prof["revenue_cents"] else 0
        if rs > B["categorical_flag_row_share"]:
            add("COL_ADDED_CATEGORICAL_MATERIAL", "adapt", f"new column '{c_}' is populated on {rs:.1%} of rows covering {rv:.1%} of revenue (top values {v['top_values']}); a new segment of trips. Revenue number is unaffected (total_amount), but finance should decide whether to split by it.",
                column=c_, row_share=rs, revenue_share=rv, top_values=v["top_values"])
    dshare = prof["duplicate_rows"] / max(n_in, 1)
    if dshare > B["duplicate_share_max"]:
        add("DUPLICATE_ROWS", "stop", f"{prof['duplicate_rows']} fully duplicated rows ({dshare:.3%}) on key (pickup, zone, payment, total, tip{''.join(', ' + c for c in prof['dedup_key_extra'])}); band {B['duplicate_share_max']:.3%}",
            duplicate_rows=prof["duplicate_rows"], share=dshare)
    else:
        add("DUPLICATES_OK", "info", f"duplicate rows {prof['duplicate_rows']} ({dshare:.4%}) <= {B['duplicate_share_max']:.3%}")
    for code, mx in B["payment_code_share_max"].items():
        sh = prof["payment_codes"].get(code, 0) / max(n_in, 1)
        if sh > mx:
            add("PAYMENT_MIX", "stop", f"payment code {code} ({contract['payment_types'].get(code)}) share {sh:.2%} above max {mx:.0%}", payment_code=code, share=sh, max=mx)
    cash = prof["payment_codes"].get("2", 0) / max(n_in, 1)
    if cash < B["cash_share_min"]:
        add("PAYMENT_MIX", "stop", f"cash (code 2) share {cash:.2%} below min {B['cash_share_min']:.0%}", payment_code="2", share=cash)
    ct, kt, fr = prof["cash_tip_share"], prof["credit_tip_share"], prof["cash_credit_fare_ratio"]
    if ct is None or ct > B["cash_tip_share_max"] or kt is None or not (B["credit_tip_share"][0] <= kt <= B["credit_tip_share"][1]):
        add("SEMANTIC_TIPS", "stop", f"tip share of cash trips = {ct:.2%}, of credit trips = {kt:.2%}; expected cash <= {B['cash_tip_share_max']:.0%}, credit in [{B['credit_tip_share'][0]:.0%}, {B['credit_tip_share'][1]:.0%}] (payment codes may be remapped)", cash=ct, credit=kt)
    else:
        add("SEMANTIC_TIPS_OK", "info", f"tip share cash {ct:.4%} / credit {kt:.2%} as expected (cash tips unrecorded, card tips recorded)")
    if fr is not None and not (B["cash_credit_fare_ratio"][0] <= fr <= B["cash_credit_fare_ratio"][1]):
        add("SEMANTIC_FARE", "stop", f"mean fare cash/credit = {fr:.2f} outside {B['cash_credit_fare_ratio']}", ratio=fr)
    nt = prof["null_total_rows"] + prof["null_tip_rows"]
    if nt:
        add("NULL_MONEY", "adapt", f"{prof['null_total_rows']} null total_amount and {prof['null_tip_rows']} null tip_amount rows in month are treated as 0 (they stay in trip counts); inspect",
            null_total=prof["null_total_rows"], null_tip=prof["null_tip_rows"])

    # --- 4. enumerations
    known_pay = set(contract["payment_types"])
    unseen = {k: v for k, v in prof["payment_codes"].items() if k not in known_pay and k != "None"}
    if unseen:
        share = sum(unseen.values()) / max(n_in, 1)
        if share <= B["unmapped_payment_share_max"]:
            am["payment_buckets"] = sorted(unseen, key=int)
            add("PAYMENT_CODE_NEW", "adapt", f"unseen payment codes {unseen} ({share:.3%} of rows) bucketed as UNMAPPED_CODE_n", codes=unseen, share=share)
        else:
            add("PAYMENT_CODE_NEW", "stop", f"unseen payment codes {unseen} = {share:.2%} of rows; meaning unknown", codes=unseen, share=share)
    unz = prof["unmapped_zone_rows"]
    if unz:
        share = sum(unz.values()) / max(n_in, 1)
        if share <= B["unmapped_zone_share_max"]:
            am["zone_bucket"] = True
            add("ZONE_ID_UNMAPPED", "adapt", f"pickup zone ids not in lookup {unz} ({share:.3%}) bucketed as UNMAPPED_ZONE_n", ids=unz, share=share)
        else:
            add("ZONE_ID_UNMAPPED", "stop", f"{share:.2%} of rows have zone ids not in lookup (lookup stale or ids re-numbered)", ids=unz, share=share)
    return _decide(F, am)


def _decide(F, am):
    sev = {f["severity"] for f in F}
    decision = "STOP" if "stop" in sev else ("ADAPT" if "adapt" in sev else "PASS")
    am = {k: v for k, v in am.items()}
    return {"decision": decision, "findings": F, "amendments": am if decision == "ADAPT" else {**am, "note": "not applied"} if decision == "STOP" else am}
