-- The reporting tables must total the counted column. Fails if either one
-- goes back to summing every label.

with expected as (
    select
        coalesce(sum(counted_amount_at_risk), 0)                          as all_breaks,
        coalesce(sum(case when merchant_id is not null
                          then counted_amount_at_risk else 0 end), 0)     as merchant_breaks
    from {{ ref('fct_recon_breaks') }}
),
aging as (
    select coalesce(sum(total_amount_at_risk), 0) as total from {{ ref('break_aging') }}
),
scorecard as (
    select coalesce(sum(total_amount_at_risk), 0) as total from {{ ref('merchant_scorecard') }}
)

select expected.all_breaks, aging.total, expected.merchant_breaks, scorecard.total as scorecard_total
from expected
cross join aging
cross join scorecard
where abs(expected.all_breaks - aging.total) > 0.01
   or abs(expected.merchant_breaks - scorecard.total) > 0.01
