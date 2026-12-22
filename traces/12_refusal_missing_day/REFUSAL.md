# REFUSED — no revenue number was published

**Code:** `DRIFT_STOP`

**Why:** pickups cover 30 of 31 calendar days; thinnest day has 0.69 x the median day's rows (min 0.5): missing or truncated day(s)

## Evidence
```json
{
  "stop_findings": [
    {
      "code": "PARTIAL_MONTH",
      "severity": "stop",
      "message": "pickups cover 30 of 31 calendar days; thinnest day has 0.69 x the median day's rows (min 0.5): missing or truncated day(s)",
      "evidence": {
        "days_covered": 30,
        "days_in_month": 31,
        "daily_min_over_median": 0.6876171230688187
      }
    }
  ]
}
```

## Human decision needed
A person must review the evidence above, amend `contract/contract.json` (or fix the source) and re-run. The squad will not guess.