# Monthly taxi revenue squad

Four agents + an orchestrator that turn one NYC yellow-taxi parquet file into **revenue by pickup zone × payment type**, adapt to schema drift it can prove safe, and **refuse** (exit 2, no number written) when it can't.

## Run it (a few minutes the first time: ~60 MB download; cached runs take seconds)

```bash
./run.sh 2025-03          # any month from 2020 on (run by me on real months 2024-01, 2024-07, 2025-01/03/06/10, 2026-09; pre-2020 volumes fall outside the row band and are refused); downloads the parquet from TLC if absent; creates .venv on first use
echo $?                   # 0 accepted | 2 refused -> human needed | 3 internal error
```
Exit codes are real: refusals (incl. an unpublished month) exit 2 with a `REFUSAL.md`; unexpected errors exit 3 with a trace. Needs Python ≥3.9. Deps: `duckdb`, `pyarrow` (`requirements.txt`). No API keys, no LLM calls, no login.

Results land in `runs/<month>/` (git-ignored scratch; curated copies live in `output/` and `traces/`): `out/` (csv, summary.json, evidence.json) **only if accepted**; otherwise `REFUSAL.md`. Either way: `trace.md` (human) and `trace.jsonl` (machine), `drift_report.json`, `verdict_N.json`.
Re-running the same command resumes from checkpoints; `--fresh` discards them.

| flag | purpose |
|---|---|
| `--source file.parquet` | use a local file for `--month` (how fixtures are run) |
| `--tag name` | run dir name under `runs/` |
| `--fault leak_out_of_month` | inject a builder bug that the repair loop fixes on attempt 2 |
| `--fault corrupt_amounts` | inject an unfixable bug → `NO_REMEDY` refusal |
| `--fault leak_then_corrupt` | both remedies fail → `RETRIES_EXHAUSTED` refusal |
| `--explain` | optional LLM plain-English note after the decision (needs `pip install anthropic` + `ANTHROPIC_API_KEY`; never gates anything) |
| `--crash-after build#1` | `os._exit(137)` right after that checkpoint; run again to resume |

## What's committed
| path | what |
|---|---|
| `output/2024-01/`, `output/2025-01/` | the answers + `evidence.json` (all verifier checks, drift report, hashes) |
| `traces/1_clean_pass_…` | clean pass (2024-01) |
| `traces/2_drift_caught_and_adapted_…` | 2025-01: new `cbd_congestion_fee` caught, re-proven by verifier, flagged |
| `traces/3_refusal_semantic_drift_…` | schema identical, payment codes 1↔2 swapped → STOP |
| `traces/4_repair_loop_…` | builder forgot the month filter; verifier rejects; builder diagnoses from the feedback numbers, flips the lever; accepted on attempt 2 |
| `traces/5_refusal_no_remedy_found` | deterministic builder bug no remedy fixes → `NO_REMEDY` refusal after 2 attempts |
| `traces/5b_refusal_retries_exhausted` | month-filter bug + corrupt amounts: both remedies tried, 3 rejections → `RETRIES_EXHAUSTED` |
| `traces/6_kill_9_and_resume` | `os._exit(137)` after build#1; resume skips finished steps |
| `traces/7…10`, `12`, `13` | refusals: amounts in cents, required column renamed, partial month, duplicated rows, one missing day, renumbered zone ids |
| `traces/14_real_2026-09_…` | real 2026-09: new `request_source` column on 31% of rows → accepted, loudly flagged (`output/2026-09/` too) |
| `traces/11_adapt_*` | adaptations that DO change the build: required column case-rename (alias), rare new payment code (`UNMAPPED_CODE_7` row) |
| `NOTE.md` | the two-page design note |
| `tools/demo.sh` | runs the walkthrough below end to end (Enter between steps; `DEMO_NOPAUSE=1` to skip pauses, about 1 min) |

**Warning:** `tools/make_traces.sh` deletes and regenerates `traces/` and `output/`.

Reproduce everything (from a fresh clone, after `./run.sh 2025-01` has created `.venv` and downloaded the data):
```bash
.venv/bin/python tools/make_fixtures.py && tools/make_traces.sh      # drift fixtures, all traces, both outputs
.venv/bin/python tools/verifier_mutation_test.py                     # 14 corruptions of an accepted output: all must be rejected
.venv/bin/python tests/test_squad.py                                 # sentinel unit tests + "edit the CSV between verify and publish" attack
```
(`make_fixtures.py` downloads the two source months itself if missing.)

## Revenue definition (defended)
`revenue = total_amount − tip_amount`, in integer cents per row, in-month pickups only; refunds/negatives netted; every payment code (incl. dispute, no-charge) reported as its own row.
* `total_amount` is the only column that already contains every fee/toll/surcharge, so a *new additive fee column cannot change the number*. Summing components would break the day TLC adds one.
* Tips excluded: they are the driver's, and cash tips aren't recorded, so including them would make card zones look richer than cash zones.
* Row-level components do **not** sum to `total_amount` in the real data (vendor 1 lists the 2.50 congestion surcharge on ~20% of rows without charging it). I found this by testing; it is why reconciliation is only an *aggregate* drift signal.

## Layout
```
squad/orchestrator.py   control flow, budgets, checkpoints, refusal (no domain logic)
squad/agents/scout.py   profiles the file with SQL (facts only)
squad/agents/sentinel.py drift decision PASS/ADAPT/STOP + typed amendments
squad/agents/builder.py builds the table; bounded repair levers
verifier/verify.py      standalone; imports nothing from squad/; pyarrow, not DuckDB
contract/contract.json  revenue definition, bands, policy, budgets (human-owned)
```

## Assumptions (one line each)
* "Month we name" = `YYYY-MM` of a TLC yellow file; month membership is by **pickup** timestamp (TLC timestamps are local time, used as-is).
* Zone names come from TLC's lookup, frozen in `contract/`; ids 264/265 are labelled Unknown/N/A by that file and kept.
* Bands were calibrated on 2024-01, 2024-07, 2025-01, 2025-06, 2025-10; wide on purpose (they catch units/semantics, not 5% wobble).
* Agents are deterministic roles with separate tools and information, not LLM calls (see NOTE.md for why, and where an LLM would fit).
* The squad needs the full month's rows in memory for the verifier (≈4M rows × 6 columns); a laptop is fine.

## Try it yourself (what `tools/demo.sh` runs)
After `./run.sh 2025-01` and `.venv/bin/python tools/make_fixtures.py`:
```bash
./run.sh 2025-03 --tag demo_a                                                          # unseen month: new fee column adapted, re-proven by the verifier
./run.sh 2026-09 --tag demo_b                                                          # real new column request_source: accepted and flagged
./run.sh 2025-01 --source data/fixtures/payment_codes_swapped.parquet --tag demo_c     # exit 2, REFUSAL.md, no out/
./run.sh 2025-01 --source data/fixtures/missing_day.parquet --tag demo_d               # exit 2: one day missing
.venv/bin/python tools/verifier_mutation_test.py && .venv/bin/python tests/test_squad.py   # verifier rejects 14/14 corruptions
./run.sh 2024-01 --tag demo_f --fault leak_out_of_month                                # repair loop: fixed on attempt 2
./run.sh 2024-01 --tag demo_g --fault leak_then_corrupt                                # RETRIES_EXHAUSTED, exit 2
./run.sh 2024-01 --tag demo_h --crash-after build#1; ./run.sh 2024-01 --tag demo_h     # killed (137), then resumed
```
Each run writes `runs/<tag>/` with `trace.md`, `trace.jsonl`, `state.db` and either `out/` or `REFUSAL.md`.
