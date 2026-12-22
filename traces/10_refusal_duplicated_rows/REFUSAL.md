# REFUSED — no revenue number was published

**Code:** `DRIFT_STOP`

**Why:** 857650 fully duplicated rows (19.794%) on key (pickup, zone, payment, total, tip, VendorID, tpep_dropoff_datetime, DOLocationID); band 0.100%

## Evidence
```json
{
  "stop_findings": [
    {
      "code": "DUPLICATE_ROWS",
      "severity": "stop",
      "message": "857650 fully duplicated rows (19.794%) on key (pickup, zone, payment, total, tip, VendorID, tpep_dropoff_datetime, DOLocationID); band 0.100%",
      "evidence": {
        "duplicate_rows": 857650,
        "share": 0.19794117178681114
      }
    }
  ]
}
```

## Human decision needed
A person must review the evidence above, amend `contract/contract.json` (or fix the source) and re-run. The squad will not guess.