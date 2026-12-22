# REFUSED — no revenue number was published

**Code:** `DRIFT_STOP`

**Why:** only 0.0% of airport-fee trips are picked up in JFK/LGA zones (132,138); expected >= 80%. Zone ids may be renumbered; every zone label would be wrong.

## Evidence
```json
{
  "stop_findings": [
    {
      "code": "ZONE_IDS_SUSPECT",
      "severity": "stop",
      "message": "only 0.0% of airport-fee trips are picked up in JFK/LGA zones (132,138); expected >= 80%. Zone ids may be renumbered; every zone label would be wrong.",
      "evidence": {
        "share": 2.2912866949564198e-05
      }
    }
  ]
}
```

## Human decision needed
A person must review the evidence above, amend `contract/contract.json` (or fix the source) and re-run. The squad will not guess.