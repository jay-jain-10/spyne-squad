# Walkthrough guide (45 min) — what to say, what to run

## The 60-second pitch
> Spyne asked for a squad that turns one NYC taxi month into revenue by zone × payment, that finance can trust, on a month I haven't seen. The worst outcome is a silent wrong number, so every choice favours refusing over guessing. Four roles — Scout measures, Sentinel decides pass/adapt/stop, Builder produces, an independent Verifier recomputes every cell in a separate process on a different engine — plus an orchestrator for budgets, checkpoints and refusals. Adaptations only happen with evidence the verifier can re-prove, and are always flagged. When it can't prove safety it exits 2 with a `REFUSAL.md` and writes no number.

Two honest framings to say before they ask: (1) the agents are **deterministic roles, not LLM calls** — chosen so the money path is reproducible and cent-exact; an optional `--explain` adds an advisory LLM note after the decision. (2) The verifier is **information discipline, not a sandbox**, and shares the revenue definition and bands with the builder.

## Pre-flight (do the day before)
- [ ] Fresh clone in a new folder; follow README literally; `./run.sh 2024-01` exits 0.
- [ ] `.venv/bin/python tools/make_fixtures.py` (fixtures are gitignored).
- [ ] `tools/demo.sh` runs clean (about 1 min with data cached).
- [ ] Export `NOTE.md` to PDF: must be ≤2 pages. Trim if not.
- [ ] Optional, your personal key only: `.venv/bin/pip install anthropic && export ANTHROPIC_API_KEY=… && ./run.sh 2025-01 --source data/fixtures/payment_codes_swapped.parquet --tag explain_demo --explain && cat runs/explain_demo/EXPLANATION.md`. Expect exit 2 + `EXPLANATION.md`. Only aggregate stats from public taxi data are sent. **If you don't run it, say "untested live".**
- [ ] Terminal font large; `runs/` cleared (`rm -rf runs/demo_*`); two terminals (one to run, one to open traces).

## Agenda
| min | what | do / say | prove |
|---|---|---|---|
| 0–3 | Frame | The pitch above. Contract = revenue definition + bands + budgets, owned by a human. | — |
| 3–10 | **Unseen month** `./run.sh 2025-03` (demo.sh step 1) | Not built against. Sentinel finds `cbd_congestion_fee`; adopts it only because it shrinks the aggregate gap +2.74% → +0.45%; verifier re-proves from raw rows. Status `ACCEPTED_WITH_ADAPTATIONS`. Open `trace.md`. | drift + trace |
| 10–15 | **Real new column** 2026-09 (step 2) | `request_source` on 31% of rows / 38% of revenue. **Decision: accept-and-flag, not refuse**: revenue is `total_amount`-based so the number is still right; refusing would reject a month finance wants. Flagged with shares + top values for a human to decide on a split. | judgement |
| 15–22 | **Refusals** (steps 3, 4) | Codes 1↔2 swapped, schema identical: cash trips would carry 14% tips, impossible. One missing day: −3% revenue, nothing else changes. Both: exit 2, `REFUSAL.md`, no `out/`. | drift 25% |
| 22–30 | **Verifier** (step 5) | Separate process, `python -I`, scrubbed env, inbox of 4 files; builder sees only `{check, expected, actual}`. Mutation test 14/14 rejected (1-cent change, revenue swapped between cells with the same grand total). Tamper test: SHA-256 hand-off. | verification 25% |
| 30–36 | **Repair + durability** (steps 6–8) | Builder forgot month filter → verifier rejects → builder **diagnoses** from the numbers (overshoot 18 == 18 out-of-month rows) → fixes → attempt 2. Both remedies fail → `RETRIES_EXHAUSTED`. `kill -9` then resume: 3 steps skipped. | bounded loop, durable state |
| 36–41 | **Code tour** | `contract.json` → `orchestrator.py` (step wrapper, refuse, publish hash check) → `sentinel.py` (gap-evidence rule, table) → `builder.py` (levers, `diagnose`) → `verify.py` (V0–V9, imports nothing from `squad/`) → `state.py`. | agent design 30% |
| 41–45 | **Honesty** | Weaknesses below. Then questions. | judgement 20% |

## Weaknesses to volunteer (before they find them)
1. **In-band shifts pass:** moving cash trips to "flex fare", swapping two rare codes or two zone ids. Real fix: an external control total from finance. Month-over-month was rejected: real mixes move a lot (flex fare 5%→28%).
2. **Common-mode:** builder and verifier share the revenue definition, bands and null convention (null money → 0, flagged, capped by the 0.1% band).
3. **Not a sandbox:** same OS user. Nothing is passed and no code shared, but it could read the repo.
4. **±3% gap band works only because adaptation shrinks the gap first** (2026-09: +4.41% → +2.49%). A small shift there would refuse.
5. Exact-row duplicate detection only; pickup time used as given (local).
6. `--explain` untested live (unless you ran it).
7. Revenue is customer-billed: includes pass-through fees; `fare_amount` is reported per cell so finance can net them.
8. Repair is bounded retry-and-escalate with one diagnosis rule, not self-healing.

## What the review process found (credibility, mention it)
Three parallel Opus reviewer agents (verifier, drift, docs/honesty), then two outside reviews, found real defects, all fixed and now tested: a crash-between-verify-and-publish hole that could publish an unverified number; a rigged repair demo; unseen drifts accepted silently (partial month, duplicates, missing day, renumbered zones); stale outputs after a later refusal; exit code 1 with no trace on type drift.

## Q&A prep
| question | answer |
|---|---|
| Why no LLM agents? | The money path must be reproducible and cent-exact; an LLM adds variance, not checks. It fits as advisory: `--explain` writes a plain-English escalation note after the decision. |
| What does the split earn? | Measuring vs deciding (Sentinel is unit-tested on hand-written profiles); producing vs accepting. Merge them and each grades its own homework. |
| Why `total − tip`? | `total_amount` already contains every fee, so a new additive fee column can't change the number. Cash tips aren't recorded, so including tips would make card zones look richer. Includes pass-through charges; `fare_amount` is reported too. |
| Why is null money 0? | Flagged as an adaptation and refused above 0.1% of rows; below that the effect is tiny and visible. |
| Why accept `request_source` instead of refusing? | Number is unaffected and still right; refusing blocks a real month. It's flagged loudly so finance can choose to split. |
| How would you break it? | See weakness 1: in-band semantic shifts. |
| How does the verifier stay independent? | Different process, engine and code; only 4 files + source path; builder gets numbers only; hash-pinned hand-off; 14/14 mutations rejected. Limit: shared definition and bands. |
| What if a budget is hit? | Refusal (`BUDGET_EXHAUSTED`), never a partial result. Steps/SQL persist across resume. |
| Resume safety? | Checkpoint key = month + contract + zone lookup + source SHA + fault + squad/verifier code hash. Publish is never served from a checkpoint. |
| With another week? | Finance control total (ledger) as a hard gate; month-over-month as a soft signal; richer builder diagnosis rules (today one: month filter); a sandboxed verifier; persist adaptations back into a versioned contract after human approval. |
| What would you not trust? | Bands calibrated on 6 months; a shock would refuse (right direction, costs a human). |

## Key numbers to have in your head
2024-01: 2,964,606 trips, $69,566,373.74, ACCEPTED. 2025-01: 3,475,204 trips, $78,718,492.10, adapted (cbd fee, gap +1.70% → −0.43%). 2025-03: 4,145,224 trips, $97,027,450.08. 2026-09: $113,768,573.38, `request_source` 30.7% rows / 37.8% revenue. A normal run: 4 steps, 8 SQL calls, seconds when cached. Budgets: ≤3 builds, ≤14 steps, ≤60 SQL calls, 900 s.

## Where things are
`README.md` run + layout · `NOTE.md` 2-page design note · `output/{2024-01,2025-01,2026-09}/` results + `evidence.json` · `traces/` 16 runs (1 clean, 2 drift, 3 semantic refusal, 4 repair, 5/5b no-remedy & exhausted, 6 resume, 7–10/12/13 refusals, 11 adaptations, 14 real 2026-09) · `tests/`, `tools/verifier_mutation_test.py`, `tools/demo.sh`.
