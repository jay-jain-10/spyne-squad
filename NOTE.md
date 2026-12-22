# Design note — revenue squad

**In three lines.** (1) Four roles (Scout, Sentinel, Builder, Verifier) + an orchestrator turn a taxi parquet into revenue by zone × payment; the verifier recomputes every cell and the source-level gates independently, in exact cents. (2) Drift is ADAPT (only with re-provable evidence, always flagged) or STOP (refuse, exit 2, no number). (3) On real 2026-09, which has a column the contract never saw (`request_source`, 31% of rows), the squad accepted and flagged it loudly. Weakest point: shifts inside wide bands (§4).

**Revenue = customer-billed `total_amount − tip`**, integer cents. It includes pass-through charges (congestion/CBD fees, tolls, airport fee) that are not operator income; `fare_amount` is reported per cell so finance can net them. Refunds are netted; dispute/no-charge codes are their own rows.

## 1. Agent boundaries
| agent | owns | tools | may NOT |
|---|---|---|---|
| **Scout** | facts about the file | DuckDB SQL | judge anything |
| **Drift Sentinel** | PASS / ADAPT / STOP vs contract; only writer of amendments | Scout's profile | touch revenue |
| **Builder** | the output table | DuckDB SQL, zone lookup | accept its own work; see verifier code |
| **Verifier** | accept / reject | pyarrow, raw parquet | see builder code, SQL, claims, retry history |
| Orchestrator | order, budgets, checkpoints, refusal, publish | SQLite | domain logic |

Each split stops a job grading its own homework (measuring vs deciding; producing vs accepting). **Honest framing:** these are deterministic roles with separate tools and information, not LLM agents; the money path must be reproducible and cent-exact. `--explain` (off by default, skipped without an API key, never gates anything, untested against a live key) writes a plain-English escalation note after the decision.
Budgets per run: ≤3 builds, ≤14 steps, ≤60 SQL calls (persisted across resume); 900 s wall clock per process; 300 s verifier timeout. A breach is a refusal. A normal run uses 4 steps / 8 SQL calls (`summary.json → cost`).

## 2. Verifier independence — what is and isn't true
* **Information discipline, not a sandbox:** separate process, `python -I`, scrubbed env, working dir with only `output.csv`, contract, amendments, zone lookup (+ source path). Builder gets back only `{failed check, expected, actual}`. Same OS user, so it *could* read the repo; nothing is passed and no code is shared.
* **Method:** different engine (pyarrow vs DuckDB); every cell recomputed from raw rows, exact; strict parsing; labels incl. borough; `UNMAPPED_*` rows only if approved by an amendment and within share bands; fee amendments re-proven (V7). V6/V9 re-derive from the source: bands, every calendar day present (thinnest ≥50% of median), duplicates, payment mix, airport-fee trips in JFK/LGA zones, so a Sentinel miss is not a verifier miss.
* **Hand-off integrity:** the verdict carries the SHA-256 of the file it accepted; publish copies that file and refuses on mismatch (a reviewer found a crash-then-edit path that published unverified numbers).
* **Evidence:** `tools/verifier_mutation_test.py`: 14 corruptions (1 cent, revenue swapped between cells, borough relabel, fabricated amendments, ×100 …) → 14/14 rejected.
* **Common-mode limit:** builder and verifier share the revenue definition, bands and null convention (null money → 0). A wrong definition fools both. Both read the same file; its SHA-256 is in `evidence.json`.

## 3. Drift: caught, decided, never silent
Every finding is a typed trace event; every adaptation is repeated in `summary.json → adaptations_for_human_review` and the status becomes `ACCEPTED_WITH_ADAPTATIONS`.
| drift | decision |
|---|---|
| new numeric column | adapt iff it shrinks the aggregate `(total−tip) − Σcomponents` gap ≥30% (verifier re-proves, V7); unexplained: flag if <0.5% of revenue, else STOP |
| case-only rename; rare unseen payment code / zone id | adapt (alias / visible `UNMAPPED_*` row), verifier checks approval and share |
| new categorical column on >5% of rows (`request_source`: 31% of rows, 38% of revenue); null money | adapt + flag with shares and top values; revenue unaffected, finance may want a split. **Chosen over refuse** (deliberate): revenue is `total_amount`-based, so the number is still right, and refusing would reject real 2026-09 |
| required column missing/renamed, wrong type, tz-aware time | **STOP**, names closest candidates, never guesses |
| tip semantics (cash tip ≤1%, credit 8–30%), cash/credit fare ratio, wrong month, any missing/thin day, renumbered zones, duplicates, row/median/mix/null/negative shares, gap outside ±3% | **STOP**, value vs band in `REFUSAL.md` |
The ±3% gap band works *because* adaptation shrinks the gap first (2025-03 +2.74%, 2025-06 +3.66%, 2026-09 +4.41% before; ≤2.5% after). 2026-09 is near the limit: a small further shift would refuse. Only case-rename and `UNMAPPED_*` adaptations change the output; a fee-column adaptation (trace 2) does not move the number by design.

## 4. Escalation, and where it breaks
Exit 2 + `REFUSAL.md` (evidence, decision needed): every STOP, unavailable/unreadable source, no remedy, budget, tampered output. Exit 3 + trace: internal error. Adaptations are flagged, not blocked, and **not** written back to the contract; a person should.
Repair is bounded retry-and-escalate, not self-healing: numeric failures map to two remedies that must change the build. Trace 4: the builder diagnoses a missing month filter from the verifier's numbers (trip overshoot == out-of-month row count) and fixes it. Trace 5: a deterministic bug no remedy fixes ends in `NO_REMEDY` after 2 attempts; trace 5b adds a month-filter bug on top, so both remedies are tried and fail: `RETRIES_EXHAUSTED` after 3.
Weaknesses:
1. **Blind spot:** code swaps are caught by tip/fare semantics, but moving cash trips to "flex fare", swapping two rare codes, or two zone ids can pass. Needs an external control total (finance's ledger); month-over-month was rejected because real mixes move a lot (flex fare 5%→28%).
2. Bands come from five months plus 2026-09; a genuine shock would refuse (the intended direction, at the cost of a human).
3. Duplicate detection is exact-row; pickup time is used as given (local).
Durability: each step is committed to SQLite; `--crash-after build#1` then re-run skips finished steps (trace 6). Checkpoints are discarded if month, contract, zone lookup, source SHA, fault flag or squad/verifier code changes. Publish is never served from a checkpoint; concurrent runs on one tag are locked out.
