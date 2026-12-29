# Walkthrough of the changes

Plain-English notes on each change on the `scd2-idempotency-design` branch:
what it does and why.

## Merchant history

**`snapshots/merchants_snapshot.yml`**
A dbt snapshot of the merchant list. On each run it compares `merchant_name`
and `category` with what it stored last time. If either changed, it closes the
old row and adds a new one. It reads the raw seed so that `dbt snapshot` works
before any model has been built.

**`models/marts/dim_merchant_history.sql`**
A readable view of the snapshot, built as a table: `valid_from`, `valid_to`,
`is_current` and a key per version. This is SCD Type 2: keep every version
instead of overwriting. The dates say when the pipeline saw a value, not when
the business changed it. Nothing downstream joins to it yet.

**`tests/dim_merchant_history_*.sql`**
Two checks on every build: each merchant has exactly one current row, and no
two versions of a merchant are valid at the same time.

## Break table and totals

**`models/marts/fct_recon_breaks.sql`, ordering fix**
`break_key` numbers the rows. The ordering now ends with `break_type`, so two
rows for the same contract and date always sort the same way.

**`models/marts/fct_recon_breaks.sql`, counted amount**
An unpaid sale is flagged twice: `timing_break` and `amount_break`, both for
the premium. Both rows stay. The new `counted_amount_at_risk` column gives the
money to one of them and 0 to the other. Sum that column for totals.

**`break_aging.sql`, `merchant_scorecard.sql`, `app.py`, `check_snowflake.py`**
Everything that produces a total now sums `counted_amount_at_risk`. So the
`amount_break` line in break aging shows only money not already counted under
`timing_break`, while its break count is unchanged.

**`tests/premium_counted_once.sql`, `tests/report_totals_use_counted_amount.sql`**
The first fails if a contract's premium is counted twice. The second fails if
a report goes back to summing every label.

**`app.py`, table names**
The dashboard looked for tables in `marts` and `analytics` schemas that dbt
never creates on DuckDB, so it crashed at its first query. It now uses the
plain table name.

## Daily snapshot

**`models/marts/fct_daily_break_snapshot.sql`**
It used to skip a date it already had, so a rebuild after a data change kept
stale rows. Now `delete+insert` keyed on `snapshot_date` replaces today's rows
and leaves earlier dates alone. If there are no breaks at all, a post-hook
clears today.

A first attempt deleted today's rows in a pre-hook. It passed on a fresh
database but failed on an existing one, because DuckDB could not commit the
delete together with adding the new column.

## Reproducible data

**`data_generator.py`**
IDs came from `uuid4()`, which ignores the random seed. They now come from a
second seeded generator used only for IDs, so amounts and dates are the same
as before and only the IDs changed. The committed seeds were regenerated once.

## Integration tests

All of them copy the project to a temporary folder and run real dbt builds.

**`test_scd2_history.py`**
Builds, changes one merchant's category, builds again. The old row must still
exist and be closed, the new one current, and a third build must add nothing.

**`test_idempotency.py`**
Builds twice and compares row count and SHA-256 of every table and view. A
second case regenerates the data between the builds, and also checks that the
committed seeds match the generator.

**`test_daily_snapshot.py`**
Changes data and rebuilds: today's snapshot must match the break table and
yesterday's rows must not move. It then removes every break. A third case
upgrades a table that lacks the new column.

**`test_planted_breaks.py`**
Checks that each planted break is detected on the exact record it was planted
on, not only that the counts are high enough.

## Orchestration and CI

**`flows/recon_flow.py`, snapshot step**
The flow uses `dbt run`, which does not run snapshots. It now calls
`dbt snapshot` after seeding, with the same retries as other build steps.
Without it, `dim_merchant_history` would have no source on a fresh database.

**`.github/workflows/dbt.yml`**
CI now also runs `pytest integration_tests`, on Python 3.11 and Linux.

## The `break_key` bug

**Cause.** `row_number() over (order by opened_at, entity_id)`. A contract that
is both a timing and an amount break gives two rows with the same date and ID.
SQL does not define the order of tied rows, so the engine could number them
either way.

**How it was caught.** The idempotency test built the project twice. Row counts
matched (40 and 40) but the `fct_recon_breaks` checksum differed. It failed 3
times out of 3.

**Fix.** Order by `opened_at, entity_id, break_type`, which is unique per row.

**Numbers.** Running the old query 200 times with varying thread counts gave 26
different key assignments. The fixed query gave 1. The test then passed 6 times
out of 6. These were measured before the seed IDs were regenerated.

**Why it matters.** Row counts and `unique` tests both passed with the bug
present. Only comparing contents between runs showed it.
