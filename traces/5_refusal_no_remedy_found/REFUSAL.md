# REFUSED — no revenue number was published

**Code:** `NO_REMEDY`

**Why:** verifier rejected (['V3_REVENUE', 'V4_CELLS']) and builder has no remedy mapped to those failures

## Evidence
```json
{
  "history": [
    {
      "attempt": 1,
      "failed": [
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
    }
  ],
  "verdict": {
    "output_sha256": "c3df7069314f7a180e81f075d180c4c81014268e3270f04287f38c2786fca2b0",
    "accept": false,
    "failed": [
      "V3_REVENUE",
      "V4_CELLS"
    ],
    "checks": [
      {
        "id": "V1_SHAPE",
        "pass": true,
        "expected": "columns match, unique (zone,payment) keys, trips>0, usd==cents/100",
        "actual": {
          "columns_ok": true,
          "unique_keys": true,
          "nonpositive_trip_cells": 0,
          "usd_matches_cents": true
        },
        "why": "output is well-formed and has no duplicate grain keys"
      },
      {
        "id": "V0_COLUMNS_RESOLVED",
        "pass": true,
        "expected": "all required columns resolvable and consistent with amendment aliases",
        "actual": {
          "resolved": {
            "tpep_pickup_datetime": "tpep_pickup_datetime",
            "PULocationID": "PULocationID",
            "payment_type": "payment_type",
            "total_amount": "total_amount",
            "tip_amount": "tip_amount"
          },
          "alias_consistent": true
        },
        "why": "verifier resolves columns itself instead of trusting the builder's mapping"
      },
      {
        "id": "V2_TRIPS",
        "pass": true,
        "expected": 2964606,
        "actual": 2964606,
        "why": "trip count conservation: every in-month source row is in exactly one cell (so output + out-of-month rows == all source rows: nothing vanishes)"
      },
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
      },
      {
        "id": "V5_LABELS",
        "pass": true,
        "expected": "zone/borough/payment labels equal contract lookup; UNMAPPED_* rows exist iff an amendment approves them and their share is within contract bands",
        "actual": {
          "bad": [],
          "n": 0
        },
        "why": "labels cannot silently disagree with codes (e.g. cash vs credit swap)"
      },
      {
        "id": "V6_SOURCE_PLAUSIBLE",
        "pass": true,
        "expected": "bands from contract",
        "actual": {
          "rows": 2964606,
          "mean_revenue_per_trip": 23.47,
          "credit_share": 0.7822,
          "negative_share": 0.012,
          "out_of_month_share": 6e-06,
          "cash_tip_share": 0.0001,
          "credit_tip_share": 0.1476,
          "cash_credit_fare_ratio": 0.963
        },
        "why": "re-derives plausibility bands from raw source rows (units, semantics); this repeats the sentinel check independently, it does not test output cells (V3/V4 do)"
      },
      {
        "id": "V9_SOURCE_SEMANTICS",
        "pass": true,
        "expected": "every calendar day present (thinnest >= 50% of median day), duplicates <= 0.1%, median fare in band, payment mix in band, airport-fee trips in JFK/LGA zones >= 80%",
        "actual": {
          "days_present": 31,
          "days_in_month": 31,
          "thinnest_over_median": 0.695,
          "duplicate_rows": 0,
          "median_total": 20.1,
          "payment_codes_over_max": {},
          "cash_share": 0.1481,
          "airport_rows": 232750,
          "airport_zone_share": 0.953
        },
        "why": "re-derives the sentinel's coverage/duplicate/mix/zone gates from raw rows, so a sentinel miss is not a verifier miss"
      },
      {
        "id": "V7_FEE_AMENDMENTS",
        "pass": true,
        "expected": "every added component re-explains the gap; final gap within \u00b13%",
        "actual": {
          "final_gap_ratio": -0.01837,
          "components": {},
          "amendment_types_allowed": true
        },
        "why": "each added fee component is re-proven from raw data; alias/bucket amendments are checked in V0/V5"
      }
    ],
    "facts": {
      "source_rows": 2964624,
      "in_month_rows": 2964606,
      "out_of_month_rows": 18,
      "independent_total_revenue_cents": 6956637374,
      "cells": 1105
    }
  }
}
```

## Human decision needed
A person must review the evidence above, amend `contract/contract.json` (or fix the source) and re-run. The squad will not guess.