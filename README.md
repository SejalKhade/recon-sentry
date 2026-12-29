# Recon Sentry

[![dbt CI](https://github.com/SejalKhade/recon-sentry/actions/workflows/dbt.yml/badge.svg)](https://github.com/SejalKhade/recon-sentry/actions/workflows/dbt.yml)

**Stack:** dbt · Snowflake · DuckDB · Python · Prefect · Streamlit · GitHub Actions

A production-pattern dbt pipeline that detects financial reconciliation breaks across a protection-plan platform — merchants, contracts, claims, and servicer reimbursements. Runs on DuckDB and Snowflake with 59 automated data tests, and CI on every push. Design notes: [`docs/design.md`](docs/design.md).

---

## Validated on Snowflake

Run on 2026-12-29:

```
dbt build --target snowflake
Done. PASS=77 WARN=0 ERROR=0 SKIP=0 TOTAL=77
```

A second build left all 18 tables and views unchanged, and `scripts/check_snowflake_scenarios.py` passed its four change scenarios. Details: [`docs/snowflake_run.md`](docs/snowflake_run.md)

---

## What it does

Detects 7 break types across the claim-reimbursement and contract-sales flow:

`orphan_contract` · `timing_break` · `amount_break` · `orphan_claim` · `duplicate_claim` · `overpayment` · `coverage_exceeded`

A Streamlit audit dashboard shows detected vs. planted breaks with the underlying SQL for every metric.

---

## Amount at risk

Totals are **not fully de-duplicated**.

- **Fixed:** an unpaid sale is flagged as both `timing_break` and `amount_break`. Both labels stay, and the premium is counted once (`counted_amount_at_risk`). This moved the total from $5,704.73 to $5,162.40.
- **Still overlapping:** $507.22 of the $5,162.40 is also inside `duplicate_claim` amounts: $478.72 from two `coverage_exceeded` contracts and $28.50 from one `overpayment`.

---

## Architecture — Medallion layers

```
Raw seeds (CSV)
  └── staging      stg_claims, stg_contracts, stg_merchant_sales, stg_servicer_reimbursements
        └── intermediate   int_contract_lifecycle, int_claim_lifecycle
              └── marts    fct_recon_breaks · fct_daily_break_snapshot (incremental, replaces the current day)
                    │         dim_merchant_history (SCD Type 2, from merchants_snapshot)
                    └── analytics   break_aging · merchant_scorecard
```

---

## Data quality — 59 tests

| Layer | Tests |
|---|---|
| Sources | not_null, unique, referential integrity on all 6 source tables |
| Staging | not_null + unique on every model |
| Marts | accepted_values, not_null, unique, including `dim_merchant_history` |
| History | one current row per merchant, no overlapping versions, unique daily snapshot rows |
| Totals | a contract premium is counted once; report totals use `counted_amount_at_risk` |
| Singular invariant | `reimbursement_never_exceeds_coverage` — a reimbursement can never exceed its contract's coverage limit |

---

## CI — runs on every push and PR

```yaml
jobs:
  dbt-ci:   dbt build (seeds + snapshot + models + 59 tests) on DuckDB — no credentials needed
  snowflake: dbt build on Snowflake — runs when SNOWFLAKE_* secrets are set
```

The DuckDB job also runs `pytest flows` and `pytest integration_tests` (SCD2 history, idempotency, same-day snapshot, planted breaks by ID).

---

## Run locally

```bash
pip install -r requirements.txt
python data_generator.py        # generates synthetic data with 32 planted breaks
dbt build --profiles-dir .      # 6 seeds + 1 snapshot + 11 models + 59 tests
streamlit run app.py            # audit dashboard
python flows/recon_flow.py      # Prefect-orchestrated pipeline with retries
```

## Run on Snowflake

```bash
pip install -r requirements-snowflake.txt
export SNOWFLAKE_ACCOUNT=<orgname-accountname> SNOWFLAKE_USER=... SNOWFLAKE_PASSWORD=...
dbt build --profiles-dir . --target snowflake
```

Credentials are read from environment variables only — never committed.

---

## Orchestration (Prefect)

```bash
python flows/recon_flow.py                       # run once
python flows/recon_flow.py --target snowflake    # run once on Snowflake
python flows/recon_flow.py --serve "0 6 * * *"   # schedule daily at 06:00
```

Transient steps (generate, seed, run, docs) retry on failure. `dbt test` does not retry — a failing test is a data finding, not a glitch.
