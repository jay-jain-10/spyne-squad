# REFUSED — no revenue number was published

**Code:** `DRIFT_STOP`

**Why:** aggregate gap between total_amount-tip and known components is +99.02% (band ±3%) after adaptation: an unexplained money column or changed semantics; median total_amount = 1,995 outside contract band [12, 30]; mean revenue per trip = 2,265.15 outside contract band [12, 40]

## Evidence
```json
{
  "stop_findings": [
    {
      "code": "GAP_BREACH",
      "severity": "stop",
      "message": "aggregate gap between total_amount-tip and known components is +99.02% (band \u00b13%) after adaptation: an unexplained money column or changed semantics",
      "evidence": {
        "gap_ratio": 0.9901702830458563
      }
    },
    {
      "code": "BAND_MEDIAN_TOTAL",
      "severity": "stop",
      "message": "median total_amount = 1,995 outside contract band [12, 30]",
      "evidence": {
        "value": 1995.0,
        "band": [
          12,
          30
        ]
      }
    },
    {
      "code": "BAND_MEAN_REV",
      "severity": "stop",
      "message": "mean revenue per trip = 2,265.15 outside contract band [12, 40]",
      "evidence": {
        "value": 2265.147372643448,
        "band": [
          12,
          40
        ]
      }
    }
  ]
}
```

## Human decision needed
A person must review the evidence above, amend `contract/contract.json` (or fix the source) and re-run. The squad will not guess.