-- A contract's premium must not be summed twice. Fails if the counted amount
-- across the premium break types exceeds the largest single exposure.

select
    entity_id                        as contract_id,
    sum(counted_amount_at_risk)      as counted_total,
    max(amount_at_risk)              as largest_exposure
from {{ ref('fct_recon_breaks') }}
where break_type in ('orphan_contract', 'timing_break', 'amount_break')
group by entity_id
having sum(counted_amount_at_risk) > max(amount_at_risk) + 0.001
