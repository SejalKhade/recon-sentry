-- A rebuild on the same day must not duplicate rows in the daily snapshot.

select
    snapshot_date,
    break_key,
    count(*) as row_count
from {{ ref('fct_daily_break_snapshot') }}
group by snapshot_date, break_key
having count(*) > 1
