# REFUSED — no revenue number was published

**Code:** `DRIFT_STOP`

**Why:** required column 'PULocationID' absent; refusing to guess a replacement

## Evidence
```json
{
  "stop_findings": [
    {
      "code": "COL_MISSING",
      "severity": "stop",
      "message": "required column 'PULocationID' absent; refusing to guess a replacement",
      "evidence": {
        "canonical": "PULocationID",
        "closest_names": [
          "DOLocationID",
          "RatecodeID"
        ]
      }
    }
  ]
}
```

## Human decision needed
A person must review the evidence above, amend `contract/contract.json` (or fix the source) and re-run. The squad will not guess.