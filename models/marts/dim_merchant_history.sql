-- SCD Type 2 merchant dimension. One row per merchant per attribute version.
-- valid_from / valid_to record when the pipeline observed a version, not when
-- the change happened in the source system.

with history as (
    select * from {{ ref('merchants_snapshot') }}
)

select
    dbt_scd_id                                                  as merchant_history_key,
    merchant_id,
    merchant_name,
    category,
    dbt_valid_from                                              as valid_from,
    dbt_valid_to                                                as valid_to,
    case when dbt_valid_to is null then true else false end     as is_current
from history
