-- fct_daily_break_snapshot
--
-- Point-in-time capture of the reconciliation break state.
-- One row per (snapshot_date, break_key).
--
-- Why incremental: `fct_recon_breaks` is a live "as of now" view.
-- Reconciliation trend analysis (are we accumulating breaks faster than
-- we resolve them?) needs history.
--
-- Materialization strategy:
--   - Each run replaces today's rows and leaves earlier dates untouched, so
--     a rebuild after a data change shows the latest state of the day.
--   - delete+insert keyed on snapshot_date replaces the whole day, so breaks
--     that have disappeared are removed too. With no breaks at all there are
--     no incoming keys, so a post-hook clears the day.
--   - Do not move the delete into a pre-hook: on DuckDB that fails when the
--     same run also adds a column to this table.
--   - `--full-refresh` drops the history. It cannot be rebuilt from seeds.
--
-- Snowflake portability: current_date is ANSI.

{{ config(
    materialized = 'incremental',
    unique_key = 'snapshot_date',
    incremental_strategy = 'delete+insert',
    post_hook = "delete from {{ this }} where snapshot_date = current_date and not exists (select 1 from {{ ref('fct_recon_breaks') }})",
    on_schema_change = 'append_new_columns'
) }}

with breaks as (
    select * from {{ ref('fct_recon_breaks') }}
),

todays_snapshot as (
    select
        current_date                            as snapshot_date,
        break_key,
        break_type,
        severity,
        entity_type,
        entity_id,
        merchant_id,
        servicer_id,
        opened_at,
        days_open,
        amount_at_risk,
        counted_amount_at_risk,
        description
    from breaks
)

select * from todays_snapshot
