# Recon Sentry: design

## Goals

- Find reconciliation breaks across merchant sales, protection contracts,
  claims and servicer reimbursements, and put them in one fact table.
- Make every reported number traceable to a SQL query.
- Prove detection against ground truth: the data is synthetic and the breaks
  are planted on purpose (`planted_breaks.json`).
- Reproduce locally with no cloud account (DuckDB), with Snowflake as a
  second target.

Non-goals: fraud classification, alerting, real integrations, streaming.

## Data flow

```mermaid
flowchart LR
    G[data_generator.py] --> S[seeds: 6 CSVs]
    G --> P[planted_breaks.json]
    S --> STG[staging views]
    STG --> INT[intermediate views]
    INT --> FCT[fct_recon_breaks]
    FCT --> DAY[fct_daily_break_snapshot]
    FCT --> AN[break_aging, merchant_scorecard]
    S -- merchants --> SNAP[merchants_snapshot]
    SNAP --> DIM[dim_merchant_history]
    FCT --> APP[Streamlit app]
    DAY --> APP
    AN --> APP
    P --> APP
```

Prefect (`flows/recon_flow.py`) runs generate, seed, snapshot, run, test and
docs in that order. CI does the same work with `dbt build`.

## Model layers

| Layer | Models | Materialization | Responsibility |
|---|---|---|---|
| Raw | 6 seeds | table | CSVs as delivered; dates loaded as text |
| Staging | 4 `stg_` models | view | Type casting, one row per source row |
| Intermediate | `int_contract_lifecycle`, `int_claim_lifecycle` | view | Joins and per-row break flags |
| Snapshot | `merchants_snapshot` | dbt snapshot | SCD Type 2 capture of merchant name and category |
| Marts | `fct_recon_breaks`, `dim_merchant_history` | table | Break fact table; merchant history |
| Marts | `fct_daily_break_snapshot` | incremental | One copy of the break state per calendar day; a rebuild replaces today's |
| Analytics | `break_aging`, `merchant_scorecard` | table | Reporting aggregates |

Grain to watch: `int_claim_lifecycle` is one row per (claim, reimbursement)
pair, so a claim paid twice appears twice.

## How breaks are detected

`fct_recon_breaks` has one CTE per break type and unions them. "As of" is the
fixed date 2025-07-01, so results do not drift with the clock.

| Break type | Rule |
|---|---|
| `orphan_contract` | Contract whose `sale_id` matches no merchant sale |
| `timing_break` | Sale exists, no remittance date, contract issued more than 14 days before the as-of date |
| `amount_break` | Sale exists and remittance differs from premium by more than 0.01 |
| `orphan_claim` | Claim whose `contract_id` matches no contract |
| `duplicate_claim` | More than one reimbursement for a `claim_id` |
| `overpayment` | A reimbursement exceeds its claim amount by more than 0.01 |
| `coverage_exceeded` | Total reimbursements on a contract exceed its coverage limit |

On the committed seeds, matching by ID:

| Break type | Planted | Planted and detected | Total detected |
|---|---|---|---|
| `amount_break` | 8 | 8 | 14 |
| `coverage_exceeded` | 2 | 2 | 4 |
| `duplicate_claim` | 3 | 3 | 3 |
| `orphan_claim` | 4 | 4 | 4 |
| `orphan_contract` | 5 | 5 | 5 |
| `overpayment` | 4 | 4 | 4 |
| `timing_break` | 6 | 6 | 6 |
| Total | 32 | 32 | 40 |

`integration_tests/test_planted_breaks.py` checks this by ID. The dashboard
compares counts per type only.

### Amount at risk

Each row keeps `amount_at_risk`, the exposure behind that label. Totals sum
`counted_amount_at_risk`, which counts a contract's premium once when several
labels point at it: the 6 unpaid sales are both `timing_break` and
`amount_break`. On the committed seeds the total is 5,162.40 (5,704.73 before).

Payout breaks are not netted. 507.22 of the total is also inside
`duplicate_claim` amounts: 478.72 from two `coverage_exceeded` contracts and
28.50 from one `overpayment`.

## Merchant history (SCD Type 2)

The merchant source has no `updated_at` column, so the snapshot uses dbt's
`check` strategy on `merchant_name` and `category`. A change closes the old
row (`dbt_valid_to`) and opens a new one. `dim_merchant_history` exposes
`valid_from`, `valid_to` and `is_current`.

Two tests run on every build (one current row per merchant, no overlapping
versions). `integration_tests/test_scd2_history.py` changes a merchant's
category between two builds and checks that the old version survives.

## Idempotency

`integration_tests/test_idempotency.py` builds a fresh copy of the project
twice and compares row count and SHA-256 for every table and view.

It found a real defect. `break_key` was numbered by `(opened_at, entity_id)`,
which ties when one contract is both a timing and an amount break, so keys
could swap between identical runs. Adding `break_type` to the ordering fixed
it.

A second case regenerates the data between builds. The generator now draws IDs
from a seeded source, so its files are byte-identical from run to run.

Scope: the guarantee is for the same inputs on the same calendar day, on
DuckDB; two builds of the same seeds were also identical on Snowflake. A build
on a new day appends to `fct_daily_break_snapshot` by design.

## Same-day rebuilds

`fct_daily_break_snapshot` uses `delete+insert` keyed on `snapshot_date`, so
today's rows are replaced and earlier dates are untouched. A post-hook clears
today when there are no breaks. Rows written before `counted_amount_at_risk`
existed hold null in that column.

## Failure modes

| Failure | Effect | Current handling |
|---|---|---|
| Duplicate or null primary key in a source | Joins fan out | `unique` and `not_null` tests fail the build |
| Unparseable `remittance_date` | `try_cast` returns null, so the sale looks unpaid | Not detected separately |
| Unparseable value in other typed columns | `cast` errors and the model fails | Build stops |
| Transient error in generate, seed, snapshot, run or docs | Step fails | Prefect retries |
| Data-quality test failure | Real finding | Flow fails; no retry |
| Data changes and is rebuilt on the same day | Today's snapshot rows are replaced | Handled and tested |
| `--full-refresh` | Daily snapshot history is dropped | Open gap |
| DuckDB file deleted | Daily snapshot and merchant history are lost; seeds cannot rebuild them | Open gap |
| Merchant removed from the source | Its last version stays marked current | Open gap (`hard_deletes` not configured) |
| Attribute changes twice between runs | Only the latest value is recorded | Limit of snapshotting |

## How to add a new source

1. Put the CSV in `seeds/`. Add `column_types` in `dbt_project.yml` for date
   columns, so they load as text.
2. Declare it in `models/staging/sources.yml` with `unique` and `not_null` on
   the primary key.
3. Create `models/staging/stg_<name>.sql` that casts types (`try_cast` for
   dates that may be empty), and add tests in `models/staging/schema.yml`.
4. Join it in an intermediate model. Keep business rules out of `app.py`.
5. If it enables a new break type: add a CTE to `fct_recon_breaks.sql`, extend
   both `accepted_values` lists in `models/marts/schema.yml`, and add a
   planting rule to `data_generator.py`.
6. If attribute history matters, add a snapshot in `snapshots/`.
7. Run `dbt build --profiles-dir .`, `python scripts/portability_check.py` and
   `pytest integration_tests`.

If you add a column to an incremental model, also test the build against an
existing database, not only a fresh one.

## Tradeoffs

| Decision | Gained | Given up |
|---|---|---|
| DuckDB as the default target | One-command reproduction, no credentials | Says nothing about performance or concurrency at scale |
| Seeds instead of an ingestion layer | Deterministic inputs in version control | No incremental loading or late-arriving data handling |
| Full rebuild of `fct_recon_breaks` | Simple and repeatable | Cost grows with history |
| `break_key` from `row_number()` | Readable integer key | Changes when data changes; not a durable identifier across days |
| dbt snapshot for SCD2 | Little code, standard dbt behaviour | `valid_from` is when the pipeline saw the value, not when it changed |
| History only for merchants | Smallest change that shows the pattern | Scorecard still reports current attributes only |
| Fixed as-of date | Reproducible aging | Must become a variable for live data; the daily snapshot already uses `current_date` |

## Verification status

- DuckDB: build, integration tests and flow tests run locally.
- Snowflake: on 2026-12-29, two builds with identical contents, plus the
  attribute-change, same-day rebuild, added-column and zero-breaks scenarios
  (`docs/snowflake_run.md`). The pytest suites run on DuckDB only.
- BigQuery: never run; no BigQuery target exists.
