# REFUSED — no revenue number was published

**Code:** `DRIFT_STOP`

**Why:** new numeric column 'cbd_congestion_fee' sums to 1.85% of revenue (> 0.5%) and does not explain the gap; its meaning is unknown; pickups cover 16 of 31 calendar days; thinnest day has 0.78 x the median day's rows (min 0.5): missing or truncated day(s)

## Evidence
```json
{
  "stop_findings": [
    {
      "code": "COL_ADDED_UNEXPLAINED_MATERIAL",
      "severity": "stop",
      "message": "new numeric column 'cbd_congestion_fee' sums to 1.85% of revenue (> 0.5%) and does not explain the gap; its meaning is unknown",
      "evidence": {
        "column": "cbd_congestion_fee",
        "sum_usd": 705905.25,
        "share": 0.01847598980469539
      }
    },
    {
      "code": "PARTIAL_MONTH",
      "severity": "stop",
      "message": "pickups cover 16 of 31 calendar days; thinnest day has 0.78 x the median day's rows (min 0.5): missing or truncated day(s)",
      "evidence": {
        "days_covered": 16,
        "days_in_month": 31,
        "daily_min_over_median": 0.7838820987137773
      }
    }
  ]
}
```

## Human decision needed
A person must review the evidence above, amend `contract/contract.json` (or fix the source) and re-run. The squad will not guess.