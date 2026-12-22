# REFUSED — no revenue number was published

**Code:** `RETRIES_EXHAUSTED`

**Why:** verifier rejected the output 3 times ([{'attempt': 1, 'failed': ['V2_TRIPS', 'V3_REVENUE', 'V4_CELLS']}, {'attempt': 2, 'failed': ['V3_REVENUE', 'V4_CELLS']}, {'attempt': 3, 'failed': ['V3_REVENUE', 'V4_CELLS']}]); bounded at 3 attempts

## Evidence
```json
{
  "history": [
    {
      "attempt": 1,
      "failed": [
        "V2_TRIPS",
        "V3_REVENUE",
        "V4_CELLS"
      ]
    },
    {
      "attempt": 2,
      "failed": [
        "V3_REVENUE",
        "V4_CELLS"
      ]
    },
    {
      "attempt": 3,
      "failed": [
        "V3_REVENUE",
        "V4_CELLS"
      ]
    }
  ],
  "last_verdict_failed": [
    "V3_REVENUE",
    "V4_CELLS"
  ],
  "failed_checks": [
    {
      "id": "V3_REVENUE",
      "pass": false,
      "expected": 6956637374,
      "actual": 6964457430,
      "why": "grand total revenue (cents) equals independent recomputation, exact"
    },
    {
      "id": "V4_CELLS",
      "pass": false,
      "expected": "all 1105 cells identical to independent recomputation",
      "actual": {
        "mismatched_cells": 1,
        "examples": [
          {
            "cell": [
              132,
              1
            ],
            "truth": [
              [
                103470,
                782005650
              ],
              685681007
            ],
            "output": [
              103470,
              789825706,
              685681007
            ]
          }
        ]
      },
      "why": "cell-by-cell comparison of every (zone, payment) cell, not a sample"
    }
  ]
}
```

## Human decision needed
A person must review the evidence above, amend `contract/contract.json` (or fix the source) and re-run. The squad will not guess.