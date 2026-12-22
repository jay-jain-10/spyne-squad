# REFUSED — no revenue number was published

**Code:** `DRIFT_STOP`

**Why:** credit-card (code 1) share = 11.23% outside contract band [40.00%, 90.00%]; payment code 2 (Cash) share 70.34% above max 30%; tip share of cash trips = 14.62%, of credit trips = 0.01%; expected cash <= 1%, credit in [8%, 30%] (payment codes may be remapped)

## Evidence
```json
{
  "stop_findings": [
    {
      "code": "BAND_CREDIT_SHARE",
      "severity": "stop",
      "message": "credit-card (code 1) share = 11.23% outside contract band [40.00%, 90.00%]",
      "evidence": {
        "value": 0.11234534720839409,
        "band": [
          0.4,
          0.9
        ]
      }
    },
    {
      "code": "PAYMENT_MIX",
      "severity": "stop",
      "message": "payment code 2 (Cash) share 70.34% above max 30%",
      "evidence": {
        "payment_code": "2",
        "share": 0.7033765499809508,
        "max": 0.3
      }
    },
    {
      "code": "SEMANTIC_TIPS",
      "severity": "stop",
      "message": "tip share of cash trips = 14.62%, of credit trips = 0.01%; expected cash <= 1%, credit in [8%, 30%] (payment codes may be remapped)",
      "evidence": {
        "cash": 0.14623153061618463,
        "credit": 0.00012482131129710092
      }
    }
  ]
}
```

## Human decision needed
A person must review the evidence above, amend `contract/contract.json` (or fix the source) and re-run. The squad will not guess.